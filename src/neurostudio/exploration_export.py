import json,shutil,zipfile
from pathlib import Path
from .util import atomic_json,file_hash


def export_exploration(run,destination):
    from .engine import exploration, tabular_inference
    source=Path(run);dest=Path(destination);dest.mkdir(parents=True,exist_ok=True)
    for name in ['config.json','result.json','pipeline.joblib','clusters.csv']:shutil.copy2(source/name,dest/name)
    result = json.loads((source / 'result.json').read_text(encoding='utf-8'))
    columns = result['input_columns']
    # Older runs recorded only the transformed feature names.
    dtypes = result.get('feature_dtypes') or {
        c: 'numeric' for c in columns if 'numeric__' + c in result['features']
    }
    atomic_json(dest / 'sample.json', exploration.example_rows(columns, dtypes))
    shutil.copy2(exploration.__file__,dest/'runtime.py')
    shutil.copy2(tabular_inference.__file__, dest / 'tabular_inference.py')
    (dest/'inference.py').write_text('''import argparse,json,sys
from pathlib import Path
from runtime import predict_clusters,transform_projection
if hasattr(sys.stdout,'reconfigure'):sys.stdout.reconfigure(encoding='utf-8')
here=Path(__file__).resolve().parent
p=argparse.ArgumentParser();p.add_argument('--input',default=str(here/'sample.json'));p.add_argument('--project',action='store_true',help='Project samples with PCA/UMAP')
a=p.parse_args()
rows=json.loads(Path(a.input).read_text(encoding='utf-8'))
out={'projection':transform_projection(here,rows)} if a.project else predict_clusters(here,rows)
print(json.dumps(out,ensure_ascii=False))
''', encoding='utf-8')
    (dest/'train.py').write_text('''import argparse,json
from pathlib import Path
from runtime import run_exploration
p=argparse.ArgumentParser();p.add_argument('--dataset',required=True,help='Dataset descriptor JSON with kind/path');a=p.parse_args()
here=Path(__file__).resolve().parent
run_exploration(json.loads((here/'config.json').read_text(encoding='utf-8')),json.loads(Path(a.dataset).read_text(encoding='utf-8')),here/'retrained')
''', encoding='utf-8')
    import importlib.metadata
    cfg=json.loads((source/'config.json').read_text(encoding='utf-8'))
    packages=['numpy','pandas','scikit-learn','joblib']+(['umap-learn'] if cfg['projection']=='umap' else [])
    (dest/'requirements.txt').write_text('\n'.join(f'{p}=={importlib.metadata.version(p)}' for p in packages)+'\n', encoding='utf-8')
    (dest/'README.md').write_text(f'''# Clustering and projections ({cfg.get('method')} · {cfg.get('projection')})

Install `requirements.txt` in Python 3.12. View `clusters.csv` and `result.json`.

The sample is synthetic. The fitted pipeline may retain training rows, categories or statistics.
The CSV and result JSON contain row indices, cluster assignments and projections.
Review these artifacts before sharing. This export is not anonymous.

## Out-of-sample support matrix
| Step | Method | Supports new samples (`inference.py`) | Notes |
|---|---|---|---|
| Clustering | KMeans | Yes (`python inference.py --input sample.json`) | Assigns cluster IDs with fitted preprocessing + KMeans |
| Clustering | DBSCAN / Agglomerative | No (`NO_PREDICT`) | Transductive labels apply only to fitted rows in `clusters.csv` |
| Projection | PCA / UMAP | Yes (`python inference.py --input sample.json --project`) | Maps new rows to 2D exploratory coordinates |
| Projection | t-SNE | No (`NO_TRANSFORM`) | Non-parametric embedding; coordinates are for fitted rows only |

- Retrain on a new descriptor: `python train.py --dataset descriptor.json`
- Projection coordinates and silhouette/Davies-Bouldin scores are exploratory, not supervised classification accuracy.
- Raw CSV datasets are excluded. Load only your own trusted `pipeline.joblib` artifacts.
''', encoding='utf-8')
    atomic_json(dest/'manifest.json',dict(files={p.name:file_hash(p) for p in dest.iterdir() if p.is_file() and p.name!='manifest.json'}))
    archive=dest.with_suffix('.zip');pending=archive.with_suffix('.zip.pending')
    with zipfile.ZipFile(pending,'w',zipfile.ZIP_DEFLATED) as z:
        for p in dest.iterdir():
            if p.is_file():z.write(p,p.name)
    pending.replace(archive);return archive
