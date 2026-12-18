from __future__ import annotations
import io
import hashlib
import json
from pathlib import Path, PurePosixPath
import stat
import zipfile


def extract_images(archive, destination):
    from PIL import Image
    dest=Path(destination);dest.mkdir(parents=True,exist_ok=True)
    with zipfile.ZipFile(archive) as z:
        files=z.infolist()
        if len(files)>30000 or sum(f.file_size for f in files)>2*1024**3:raise ValueError("ARCHIVE_LIMIT: ZIP vượt giới hạn 30.000 file / 2 GB giải nén.")
        for f in files:
            path=PurePosixPath(f.filename.replace("\\","/"))
            if path.is_absolute() or any(p in ("..","") or ":" in p for p in path.parts) or stat.S_ISLNK(f.external_attr>>16):raise ValueError("UNSAFE_ARCHIVE: Đường dẫn ZIP không an toàn.")
            if f.is_dir():continue
            if f.file_size>20*1024**2 or f.file_size/max(f.compress_size,1)>250:raise ValueError("ARCHIVE_LIMIT: File ảnh hoặc tỷ lệ nén quá lớn.")
            if path.suffix.lower() not in (".png",".jpg",".jpeg",".bmp",".webp"):continue
            if len(path.parts)!=2:raise ValueError("IMAGE_LAYOUT: ZIP cần class_name/image.jpg, không thêm folder gốc.")
            raw=z.read(f)
            with Image.open(io.BytesIO(raw)) as image:
                if image.width*image.height>16000000:raise ValueError("IMAGE_SIZE: Ảnh quá lớn.")
                image.verify()
            target=dest.joinpath(*path.parts);target.parent.mkdir(exist_ok=True);target.write_bytes(raw)
    if not list(dest.glob('*/*')):raise ValueError("EMPTY_DATASET: Không có ảnh trong ZIP.")


def deduplicate_dataset(source, output):
    import numpy as np
    from .portable import resolved_splits, tabular_frame, verify_dataset
    from ..util import file_hash

    verify_dataset(source)
    frame = tabular_frame(source)
    clean = frame.drop_duplicates()
    metadata = {key: source[key] for key in ('task', 'target') if key in source}
    if source.get('splits'):
        splits = resolved_splits(np.empty(len(frame)), {}, 0, source)
        mapping = {int(old): new for new, old in enumerate(clean.index)}
        rebound = {key: [mapping[index] for index in rows if index in mapping] for key, rows in splits.items()}
        # Refuse to publish an empty/incomplete split rather than silently
        # reverting to random splitting after cleaning.
        resolved_splits(np.empty(len(clean)), {}, 0, {'splits': rebound})
        metadata.update(splits=rebound, split_counts={key: len(rows) for key, rows in rebound.items()},
                        split_policy=source.get('split_policy', 'preserved'))
    clean.to_csv(output['path'], index=False)
    return {**output, **metadata, 'hash': file_hash(output['path']),
            'cleaning_policy': 'exact_rows_keep_first', 'removed_rows': len(frame)-len(clean)}


def profile(descriptor, target="target"):
    import numpy as np
    from .portable import verify_dataset
    if descriptor.get('hash') or descriptor.get('inventory_path'):verify_dataset(descriptor)
    if descriptor["kind"] in {"iris", "diabetes", "csv"}:
        from .portable import tabular_frame
        frame = tabular_frame(descriptor, nrows=250001)
    else:
        from PIL import Image
        if descriptor["kind"]=="cifar10":
            return dict(kind="image",rows=60000,classes=10,class_counts={k:6000 for k in ['airplane','automobile','bird','cat','deer','dog','frog','horse','ship','truck']},
                official_split={"train_pool":50000,"test":10000},preview=[],warnings=["Giữ nguyên 10.000 ảnh test chính thức. train/validation chia trong 50.000 ảnh train."])
        paths=sorted(Path(descriptor["path"]).glob('*/*'));counts={};resolutions={};previews=[]
        for p in paths:
            counts[p.parent.name]=counts.get(p.parent.name,0)+1
            with Image.open(p) as im:
                key=f"{im.width}×{im.height}";resolutions[key]=resolutions.get(key,0)+1
            if len(previews)<24:
                relative=str(p.relative_to(descriptor['path']));previews.append(relative)
                thumbnail=Path(descriptor['path']).parent/'thumbnails'/(relative+'.png');thumbnail.parent.mkdir(parents=True,exist_ok=True)
                if not thumbnail.exists():
                    with Image.open(p) as source:
                        image=source.convert('RGB');image.thumbnail((180,180));image.save(thumbnail,format='PNG')
        return dict(kind="image",rows=len(paths),classes=len(counts),class_counts=counts,resolutions=resolutions,preview=previews,warnings=[])
    if len(frame)==0:raise ValueError("EMPTY_DATASET: File không có dòng dữ liệu.")
    if len(frame)>250000 or len(frame.columns)>500:raise ValueError("DATASET_LIMIT: Alpha tối đa 250.000 dòng và 500 cột CSV.")
    valid_counts = frame[target].dropna().astype(str).value_counts().to_dict() if target in frame else {}
    target_missing=int(frame[target].isna().sum()) if target in frame else 0
    counts = valid_counts.copy()
    # Keep the legacy display bucket only when it cannot mask a real label.
    if target_missing:
        counts.setdefault("(missing)", target_missing)
    numeric=frame.select_dtypes(include="number");summaries={};histograms={}
    for c in numeric.columns:
        vals=numeric[c].dropna().to_numpy();vals=vals[np.isfinite(vals)]
        if len(vals):
            hist,bins=np.histogram(vals,bins=12);histograms[c]=dict(counts=hist.tolist(),bins=bins.tolist())
            summaries[c]=dict(mean=float(vals.mean()),min=float(vals.min()),max=float(vals.max()),std=float(vals.std()))
    warnings=[]
    duplicates=int(frame.duplicated().sum())
    feature_duplicates=int(frame.drop(columns=[target]).duplicated().sum()) if target in frame and len(frame.columns)>1 else duplicates
    if target_missing:warnings.append(f"TARGET_MISSING: Cột nhãn '{target}' có {target_missing} giá trị trống; cần xử lý trước khi huấn luyện.")
    if target in frame and len(valid_counts)<2:warnings.append(f"CLASS_COUNT: Cột '{target}' chỉ có {len(valid_counts)} giá trị duy nhất; phân loại cần ít nhất 2 lớp.")
    if duplicates:warnings.append(f"Có {duplicates} dòng trùng; cần xử lý trước train để tránh overlap.")
    if feature_duplicates>duplicates:warnings.append(f"DATA_LEAKAGE: Có {feature_duplicates-duplicates} dòng trùng đặc trưng nhưng khác nhãn; có thể gây rò rỉ giữa các tập.")
    if valid_counts and len(valid_counts)>=2 and min(valid_counts.values())/max(valid_counts.values())<0.2:warnings.append("Dữ liệu mất cân bằng lớp; xem macro-F1 và per-class report.")
    return dict(kind="tabular",rows=len(frame),columns=[dict(name=c,dtype=str(frame[c].dtype),missing=int(frame[c].isna().sum()),nonfinite=int(np.isinf(numeric[c].to_numpy(dtype=float)).sum()) if c in numeric else 0) for c in frame],
        class_counts=counts,classes=len(valid_counts),target_missing=target_missing,duplicates=duplicates,feature_duplicates=feature_duplicates,summary=summaries,histograms=histograms,
        correlation=json.loads(numeric.iloc[:,:12].sample(n=min(len(numeric),10000),random_state=42).corr().to_json()),correlation_policy='First 12 numeric columns; deterministic sample up to 10,000 rows',preview=json.loads(frame.head(30).to_json(orient="records")),warnings=warnings)
