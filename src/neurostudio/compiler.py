from __future__ import annotations
import importlib.metadata
import json
import os
import inspect
from pathlib import Path
import shutil
import zipfile
from .util import atomic_json, file_hash


def compile_project(project, destination):
    from .core.validation import resolve
    from .engine import portable
    dest=Path(destination);dest.mkdir(parents=True,exist_ok=True)
    spec=resolve(project);atomic_json(dest/"config.json",spec)
    shutil.copy2(portable.__file__,dest/"runtime.py")
    from .engine import accelerators
    shutil.copy2(accelerators.__file__,dest/'accelerators.py')
    from .engine import objectives
    shutil.copy2(objectives.__file__,dest/'objectives.py')
    from .engine import layers
    shutil.copy2(layers.__file__,dest/'layers.py')
    if project.backend == "torch":
        graph=next(g for g in spec["graphs"] if g["kind"]=="model")
        nodes={n["id"]:n for n in graph["nodes"]}
        names=layers.NN_NAMES
        lines=["import torch", "from torch import nn", "from layers import make_layer", "", "class Model(nn.Module):", "    def __init__(self):", "        super().__init__()", "        self.layers = nn.ModuleDict()"]
        for key in spec["execution_order"]["model"]:
            n=nodes[key];t=n["type"]
            if t in ("Input","Output","Add","Multiply","Concatenate"):continue
            args=", ".join(f"{k}={v!r}" for k,v in n["params"].items())
            expr=f"nn.{names[t]}({args})" if t in names else f"make_layer({t!r}, {n['params']!r})"
            lines.append(f"        self.layers[{key!r}] = {expr}")
        lines.extend(["", "    def forward(self, x):", "        values = {}"])
        for key in spec["execution_order"]["model"]:
            n=nodes[key];t=n["type"]
            parents=[e["source"] for e in sorted(graph["edges"],key=lambda e:(e["order"],e["source"])) if e["target"]==key]
            refs=[f"values[{parent!r}]" for parent in parents]
            if t=="Input":expr="x"
            elif t=="Output":lines.append(f"        return {refs[0]}");continue
            elif t=="Add":expr=f"{refs[0]} + {refs[1]}"
            elif t=="Multiply":expr=f"{refs[0]} * {refs[1]}"
            elif t=="Concatenate":expr=f"torch.cat([{', '.join(refs)}], dim={n['params']['dim']})"
            else:expr=f"self.layers[{key!r}]({refs[0]}"+(".clone()" if n["params"].get("inplace") else "")+")"
            lines.append(f"        values[{key!r}] = {expr}  # {t}")
        (dest/"model.py").write_text('\n'.join(lines)+'\n',encoding="utf-8")
        with open(dest/"runtime.py","a",encoding="utf-8") as f:
            f.write('\n# This generated Model is used for both UI execution and standalone export.\ndef build_model(spec):\n    from model import Model\n    return Model()\n')
    else:
        prep_source=inspect.getsource(portable.tabular_preprocessor)
        model_source=inspect.getsource(portable.sklearn_model).replace('def sklearn_model(spec, frame):','def build_pipeline(spec, frame):',1)
        (dest/"model.py").write_text('"""Generated preprocessing and estimator pipeline, fit on training data only."""\nfrom runtime import make_estimator\n\n'+prep_source+'\n\n'+model_source,encoding="utf-8")
        with open(dest/"runtime.py","a",encoding="utf-8") as f:
            f.write('\n# UI execution and export share this generated pipeline.\ndef sklearn_model(spec, frame):\n    from model import build_pipeline\n    return build_pipeline(spec, frame)\n')
    (dest/"dataset.py").write_text('from runtime import tabular_data, image_data, split_indices\n',encoding="utf-8")
    (dest/"train.py").write_text('''import json
from pathlib import Path
from runtime import train
if __name__ == "__main__":
    here=Path(__file__).resolve().parent
    spec=json.loads((here/"config.json").read_text(encoding='utf-8'))
    descriptor=json.loads((here/"dataset-source.json").read_text(encoding='utf-8'))
    train(spec,descriptor,here/"artifacts",emit=lambda kind,data:print(kind,data,flush=True))
''',encoding="utf-8")
    write_inference_cli(dest, project.backend)
    write_evaluate_cli(dest)
    return spec


def write_evaluate_cli(dest):
    (dest/"evaluate.py").write_text('''import json, sys
from pathlib import Path
from runtime import digest, evaluate_holdout
if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    p=Path(__file__).resolve().parent
    manifest=json.loads((p/"artifacts/manifest.json").read_text(encoding='utf-8'))
    splits=json.loads((p/"artifacts/splits.json").read_text(encoding='utf-8'))
    if digest(splits) != manifest.get('split_hash'):
        raise ValueError('SPLIT_HASH_MISMATCH: Saved split indices do not match the training manifest.')
    print(json.dumps(evaluate_holdout(json.loads((p/"config.json").read_text(encoding='utf-8')),json.loads((p/"dataset-source.json").read_text(encoding='utf-8')),p/"artifacts"),ensure_ascii=False))
''',encoding="utf-8")


def write_inference_cli(dest, backend):
    from .engine import tabular_inference

    shutil.copy2(tabular_inference.__file__, dest / "tabular_inference.py")
    module = "tabular_inference" if backend == "sklearn" else "runtime"
    (dest/"inference.py").write_text(f'''import argparse, json, sys
from pathlib import Path
from {module} import inference
if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    p=argparse.ArgumentParser();p.add_argument("--input",help="JSON rows for tabular or normalized CHW float tensor for image")
    args=p.parse_args();sample=json.loads(Path(args.input).read_text(encoding='utf-8')) if args.input else None
    if args.input and sample is None: p.error("Input JSON cannot be null")
    print(json.dumps(inference(Path(__file__).resolve().parent/"artifacts",sample),ensure_ascii=False))
''',encoding="utf-8")


def export_run(run_dir,destination):
    run_dir=Path(run_dir);dest=Path(destination)
    original_manifest=json.loads((run_dir/'manifest.json').read_text(encoding='utf-8')) if (run_dir/'manifest.json').is_file() else {}
    if not original_manifest.get('completed'):raise ValueError('RUN_NOT_COMPLETE: Chỉ xuất run đã hoàn tất.')
    shutil.copytree(run_dir/"compiled-project",dest,dirs_exist_ok=True)
    # Guard historical exports too, without replacing their fitted runtime.
    write_evaluate_cli(dest)
    artifacts=dest/"artifacts";artifacts.mkdir(exist_ok=True)
    names=["config.json","manifest.json","splits.json","pipeline.joblib","preprocessor.joblib","model.safetensors","evaluation.json","test-evaluation.json","study.json"]
    if original_manifest["backend"] == "torch" and original_manifest.get("input_mode", "image") == "image":
        # Older runs stored a real validation sample. Only retain its dimensions.
        import numpy as np
        sample = np.load(run_dir / "sample.npy", allow_pickle=False, mmap_mode="r")
        np.save(artifacts / "sample.npy", np.zeros(sample.shape, dtype=np.float32))
    for name in names:
        if (run_dir/name).is_file():shutil.copy2(run_dir/name,artifacts/name)
    if not (artifacts/"manifest.json").exists():raise ValueError("RUN_NOT_COMPLETE")
    manifest=json.loads((artifacts/"manifest.json").read_text(encoding='utf-8'));versions=manifest["versions"]
    if manifest["backend"] == "sklearn":
        from .engine import tabular_inference
        # Existing runs retain their original training code, but use the fixed demo.
        write_inference_cli(dest, manifest["backend"])
        dtypes = manifest.get("feature_dtypes") or {}
        if tabular_inference.needs_dtype_recovery(manifest) and (artifacts / "pipeline.joblib").is_file():
            try:
                import joblib
                detected = tabular_inference.infer_feature_dtypes(joblib.load(artifacts / "pipeline.joblib"))
            except ImportError:
                pass  # Keep recorded types if the optional engine is unavailable.
            else:
                # Repair only the exported copy, never the historical run on disk.
                if detected:
                    dtypes = {**dtypes, **detected}
                    manifest["feature_dtypes"] = dtypes
                    manifest["feature_dtypes_version"] = tabular_inference.FEATURE_DTYPES_VERSION
                    atomic_json(artifacts / "manifest.json", manifest)
        atomic_json(artifacts / "sample.json", tabular_inference.example_rows(manifest["features"], dtypes))
    elif manifest.get("input_mode", "image") != "image" and manifest.get("features"):
        from .engine import tabular_inference
        atomic_json(artifacts / "sample.json", tabular_inference.example_rows(manifest["features"], manifest.get("feature_dtypes") or {}))
    required={"numpy","pandas","scikit-learn","scipy","joblib","threadpoolctl"}
    if manifest["backend"]=="torch":required.update({"torch","torchvision","safetensors","pillow"})
    requirements=[f"{name}=={version}" for name,version in versions.items() if name in required]
    torch_version=versions.get("torch", "") if manifest["backend"]=="torch" else ""
    if "+cpu" in torch_version: requirements.insert(0,"--extra-index-url https://download.pytorch.org/whl/cpu")
    elif "+cu" in torch_version: requirements.insert(0,"--extra-index-url https://download.pytorch.org/whl/"+torch_version.split("+")[1])
    (dest/"requirements.txt").write_text('\n'.join(requirements)+'\n', encoding='utf-8')
    # Raw user data is intentionally not exported. Built-in Iris/Diabetes can be reconstructed.
    spec=json.loads((dest/"config.json").read_text(encoding='utf-8'))
    is_tabular_like=spec["backend"]=="sklearn" or manifest.get("input_mode","image")!="image"
    descriptor={"kind":"iris","hash":manifest["dataset_hash"]} if spec["data"]["dataset_id"]=="iris" else {"kind":"diabetes","hash":manifest["dataset_hash"]} if spec["data"]["dataset_id"]=="diabetes" else {"kind":"cifar10" if spec["data"]["dataset_id"]=="cifar10" else "csv" if is_tabular_like else "images","path":"REPLACE_WITH_LOCAL_DATASET_PATH","hash":manifest["dataset_hash"]}
    if manifest.get('explicit_splits'):descriptor['splits']=json.loads((run_dir/'splits.json').read_text(encoding='utf-8'))
    source=json.loads((run_dir/'task.json').read_text(encoding='utf-8')).get('dataset',{}) if (run_dir/'task.json').is_file() else {}
    if source.get('csv_dtypes'):descriptor['csv_dtypes']=source['csv_dtypes']
    if descriptor['kind']=='images':
        from .engine.portable import digest
        recorded=run_dir/'image-inventory.json'
        if recorded.is_file():
            inventory=json.loads(recorded.read_text(encoding='utf-8'))
            if digest(inventory)!=manifest.get('image_inventory_digest'):raise ValueError('DATASET_CHANGED: Inventory đã thay đổi.')
        else:
            if not source.get('inventory_path'):raise ValueError('IMAGE_INVENTORY_MISSING: Không thể xuất gói đánh giá ảnh khi thiếu inventory nguồn.')
            inventory_path=Path(source['inventory_path'])
            if file_hash(inventory_path)!=source['inventory_hash']:raise ValueError('DATASET_CHANGED: Inventory đã thay đổi.')
            inventory=json.loads(inventory_path.read_text(encoding='utf-8'))
        descriptor.update(inventory={k.replace(chr(92),'/'):v for k,v in inventory.items()})
        descriptor['inventory_digest']=digest(descriptor['inventory'])
        # Historical runtimes must enforce the same guard without changing fitted weights.
        from .engine import portable
        with (dest/'runtime.py').open('a',encoding='utf-8') as runtime:
            runtime.write('\n'+inspect.getsource(portable.verify_dataset)+'\n')
    atomic_json(dest/"dataset-source.json",descriptor)
    (dest/"README.md").write_text('''# Standalone Neuro Studio export
Python 3.12. Install `python -m pip install -r requirements.txt`, then run `python inference.py` or `python -m pytest tests/test_inference.py`.
No Neuro Studio installation is required. Inference uses the fitted preprocessing and labels.

For tabular data, `artifacts/sample.json` shows the schema with synthetic values. The default
demo selects valid categories from strict encoders in memory. For your own data, copy the
template to `input.json`, fill in the values (including known categories for strict encoders)
and run `python inference.py --input input.json`. Supply one JSON object or a list of rows.

Fitted models may retain training examples, categories and statistics. Evaluation and split
files can include row IDs, labels, predictions and errors. Inspect the contents before sharing.
For image input, use `python inference.py --input input.json` with normalized CHW floats.
For images, resize RGB to config.data.image_size, divide pixels by 255, then normalize (x-0.5)/0.5 if enabled; use CHW layout.
`python train.py` retrains; `python evaluate.py` evaluates holdout. Before retraining or evaluating custom datasets, set `path` in `dataset-source.json` to your local dataset file (its SHA-256 is verified against `hash` in `dataset-source.json`; built-in Iris/Diabetes need no path edit).
The raw dataset is not included. Image folders must have class_name/image.jpg layout; their relative file list and content checksums are verified against the exported inventory before training or evaluation. CIFAR-10 must already be downloaded to the indicated path.
A CUDA torch version may require its corresponding official PyTorch wheel index. CPU inference is supported.
Only load pipeline.joblib from your own trusted export: pickle/joblib can execute code. Never load an untrusted model artifact.
Training is not guaranteed bitwise reproducible across hardware/library versions. Check manifest.json and splits.json.
''',encoding="utf-8")
    tests=dest/"tests";tests.mkdir(exist_ok=True)
    (tests/"test_inference.py").write_text('''import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from inference import inference
def test_sample():
    result=inference(Path(__file__).resolve().parents[1]/"artifacts")
    assert result
    if "value" in result[0]:assert isinstance(result[0]["value"],float)
    else:assert result[0]["label"] and abs(sum(result[0]["scores"])-1)<1e-4
''', encoding='utf-8')
    from .model_card import build_card, markdown
    (dest / "MODEL_CARD.md").write_text(
        markdown(build_card(run_dir, "vi"), "vi") + "\n---\n\n" + markdown(build_card(run_dir, "en"), "en"),
        encoding="utf-8", newline="\n",
    )
    hashes={p.relative_to(dest).as_posix():file_hash(p) for p in dest.rglob('*') if p.is_file() and p!=dest/'manifest.json' and '__pycache__' not in p.parts}
    atomic_json(dest/"manifest.json",dict(format="neurostudio-export-v1",files=hashes,run=manifest))
    archive=dest.with_suffix('.zip')
    pending=archive.with_suffix('.zip.pending')
    with zipfile.ZipFile(pending,"w",zipfile.ZIP_DEFLATED) as z:
        for p in dest.rglob('*'):
            if p.is_file() and '__pycache__' not in p.parts:z.write(p,p.relative_to(dest))
    os.replace(pending,archive)
    return archive
