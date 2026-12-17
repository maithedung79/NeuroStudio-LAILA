"""Read-only preflight in the selected engine. Never call download or load weights."""

import hashlib
import importlib
import json
from pathlib import Path
import re
import subprocess
import sys


def check_file(path, expected):
    try:
        with Path(path).open("rb") as stream:
            return bool(expected) and hashlib.file_digest(
                stream, "sha256"
            ).hexdigest().startswith(expected)
    except OSError:
        return False


def check(inputs):
    modules = {}
    for name in (
        "numpy",
        "pandas",
        "sklearn",
        "umap",
        "torch",
        "torchvision",
        "safetensors",
        "PIL",
    ):
        try:
            importlib.import_module(name)
            modules[name] = "ready"
        except ModuleNotFoundError as exc:
            modules[name] = "missing" if exc.name == name else "unknown"
        except Exception:
            modules[name] = "unknown"
    base = ["numpy", "pandas", "sklearn"]
    deep = [*base, "torch", "torchvision", "safetensors", "PIL"]
    rows = []

    def add(name, required, missing=None, unknown=False, size=None):
        reasons = [mod for mod in required if modules[mod] != "ready"]
        if missing:
            reasons.append(missing)
        uncertain = unknown or any(modules[m] == "unknown" for m in required)
        rows.append(
            dict(
                name=name,
                status="unknown" if uncertain else "missing" if reasons else "ready",
                reasons=reasons,
                size=size,
            )
        )

    loaded = {}
    for name in ("iris", "diabetes"):
        try:
            from sklearn import datasets

            loaded[name] = bool(getattr(datasets, "load_" + name)().data.size)
        except Exception:
            loaded[name] = False
        add(name, base, None if loaded[name] else name)
    for name, extra in (("KMeans / PCA", []), ("UMAP", ["umap"])):
        add(name, base + extra, None if loaded["iris"] else "iris")
    tables = inputs["tables"]
    if not tables:
        add("CSV", base, "CSV")
    for item in tables:
        add(
            "CSV · " + item["name"] + " · " + item["hash"][:10],
            base,
            None if check_file(item["path"], item["hash"]) else "CSV / SHA-256",
        )
    add("PyTorch CPU", deep)
    available = False
    if inputs.get("cifar") and modules["torchvision"] == "ready":
        from torchvision.datasets import CIFAR10
        from torchvision.datasets.utils import check_integrity

        folder = Path(inputs["cifar"]) / CIFAR10.base_folder
        parts = (
            CIFAR10.train_list
            + CIFAR10.test_list
            + [(CIFAR10.meta["filename"], CIFAR10.meta["md5"])]
        )
        available = all(
            check_integrity(str(folder / name), digest) for name, digest in parts
        )
    add(
        "CIFAR-10",
        deep,
        None if available else "CIFAR-10",
        size=None if available else 170,
    )
    for task in inputs["tasks"]:
        valid = False
        for item in inputs["assets"]:
            if item["task"] != task or not check_file(item["path"], item["hash"]):
                continue
            try:
                from neurostudio.engine.tasks import load_dataset

                load_dataset(item["path"], task)
                valid = True
                break
            except Exception:
                continue
        add(task, deep, None if valid else "dataset")
    for model in inputs["models"]:
        if modules["torchvision"] != "ready":
            add(model, deep, unknown=True)
            continue
        try:
            import torch
            from torchvision.models import get_model_weights

            weights = get_model_weights(model).DEFAULT
            filename = weights.url.split("/")[-1]
            digest = re.search(r"-([0-9a-f]{8,})\.", filename)
            valid = bool(digest) and check_file(
                Path(torch.hub.get_dir()) / "checkpoints" / filename, digest[1]
            )
            add(
                model,
                deep,
                None if valid else filename,
                unknown=not digest,
                size=None if valid else weights.meta.get("_file_size"),
            )
        except Exception:
            add(model, deep, unknown=True)
    add("Hugging Face", deep, "model / tokenizer", unknown=True)
    return rows


def readiness(store, executable):
    from .advanced_schema import TASK_MODELS
    from .task_datasets import catalog

    try:
        data = store.datasets()
        inputs = dict(
            tables=[d for d in data if d.get("kind") == "csv"],
            cifar=next((d["path"] for d in data if d["kind"] == "cifar10"), None),
            tasks=list(TASK_MODELS),
            assets=catalog(store),
            models=TASK_MODELS["image_classification"],
        )
        result = subprocess.run(
            [str(executable), "-I", "-X", "utf8", __file__],
            input=json.dumps(inputs),
            capture_output=True,
            text=True,
            encoding="utf-8",
            timeout=75,
            check=True,
        )
        return json.loads(result.stdout)
    except (OSError, subprocess.SubprocessError, ValueError, KeyError):
        return [dict(name="Python", status="unknown", reasons=["engine"])]


if __name__ == "__main__":

    def offline(event, args):
        if event in {"socket.connect", "socket.getaddrinfo", "socket.sendto"}:
            raise PermissionError("Offline preflight")

    sys.addaudithook(offline)
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    print(json.dumps(check(json.load(sys.stdin))))
