"""Portable CPU clustering and projections. Exploration is not supervised evaluation."""
import json
from pathlib import Path
import time

if __package__:
    from .tabular_inference import categorical_booleans, feature_dtypes
else:  # Standalone export, alongside runtime.py.
    from tabular_inference import categorical_booleans, feature_dtypes


def example_rows(columns, dtypes):
    return [
        {
            c: {"numeric": i + 0.125, "boolean": bool(i)}.get(dtypes.get(c), f"example-{i}")
            for c in columns
        }
        for i in range(2)
    ]


def frame_data(descriptor,target='target'):
    import pandas as pd
    if __package__:
        from .portable import verify_dataset
    else:
        def verify_dataset(data):
            import hashlib
            if data['kind']=='csv' and hashlib.sha256(Path(data['path']).read_bytes()).hexdigest()!=data['hash']:raise ValueError('DATASET_CHANGED: File dữ liệu đã thay đổi. Nhập thành version mới.')
    if descriptor.get('hash') or descriptor.get('inventory_path'):verify_dataset(descriptor)
    if descriptor['kind'] in ['iris','diabetes']:
        from sklearn.datasets import load_iris,load_diabetes
        frame=(load_iris if descriptor['kind']=='iris' else load_diabetes)(as_frame=True).data
    else:
        frame=pd.read_csv(descriptor['path'],encoding='utf-8-sig',dtype=descriptor.get('csv_dtypes'))
    if target in frame:frame=frame.drop(columns=target)
    return frame


def run_exploration(config,descriptor,out,control=lambda:None):
    import numpy as np
    import pandas as pd
    from sklearn.compose import ColumnTransformer
    from sklearn.pipeline import make_pipeline
    from sklearn.impute import SimpleImputer
    from sklearn.preprocessing import StandardScaler,OneHotEncoder
    from sklearn.decomposition import PCA
    from sklearn.cluster import KMeans,DBSCAN,AgglomerativeClustering
    from sklearn.metrics import silhouette_score,davies_bouldin_score
    from joblib import dump
    began=time.monotonic();out=Path(out);out.mkdir(parents=True,exist_ok=True)
    frame=frame_data(descriptor,config.get('target','target'))
    requested_features=config.get('features') or []
    if requested_features:
        missing=[col for col in requested_features if col not in frame.columns]
        if missing:
            raise ValueError(f"EXPLORATION_FEATURES: Không tìm thấy cột đặc trưng ({', '.join(missing)}). Các cột khả dụng: {', '.join(map(str,frame.columns))}.")
        frame=frame[requested_features]
    if not 2<=len(frame)<=250000 or not 1<=len(frame.columns)<=200:raise ValueError('EXPLORATION_SIZE: Cần 2–250.000 dòng và 1–200 đặc trưng.')
    indices=np.random.default_rng(config['seed']).choice(len(frame),min(config['sample_limit'],len(frame)),replace=False)
    dtypes = feature_dtypes(frame)
    frame = categorical_booleans(frame.iloc[indices])
    control()
    numeric = [c for c in frame if dtypes[c] == "numeric"]
    categorical = [c for c in frame if dtypes[c] != "numeric"]
    transformations=[]
    if numeric:transformations.append(('numeric',make_pipeline(SimpleImputer(strategy='median',keep_empty_features=True),StandardScaler()),numeric))
    if categorical:transformations.append(('category',make_pipeline(SimpleImputer(strategy='most_frequent'),OneHotEncoder(handle_unknown='ignore',sparse_output=False,max_categories=32)),categorical))
    prep=ColumnTransformer(transformations);matrix=prep.fit_transform(frame)
    if matrix.shape[1]>512 or not np.isfinite(matrix).all():raise ValueError('EXPLORATION_FEATURES: Tối đa 512 đặc trưng hữu hạn sau encoding.')
    method=config['method']
    if method=='kmeans':
        if config['clusters']>=len(matrix):raise ValueError(f"CLUSTERS: Số cụm ({config['clusters']}) phải nhỏ hơn số mẫu ({len(matrix)}).")
        model=KMeans(n_clusters=config['clusters'],random_state=config['seed'],n_init=10)
    elif method=='dbscan':model=DBSCAN(eps=config['eps'],min_samples=config['min_samples'],n_jobs=1)
    else:
        if config['clusters']>=len(matrix):raise ValueError(f"CLUSTERS: Số cụm ({config['clusters']}) phải nhỏ hơn số mẫu ({len(matrix)}).")
        model=AgglomerativeClustering(n_clusters=config['clusters'])
    labels=model.fit_predict(matrix);control()
    projection=config['projection'];note=''
    if projection=='pca':
        dims=min(2,*matrix.shape);reducer=PCA(n_components=dims,random_state=config['seed']);points=reducer.fit_transform(matrix)
        if dims==1:points=np.column_stack([points,np.zeros(len(matrix))])
        note='Explained variance: '+str(reducer.explained_variance_ratio_.tolist())
    elif projection=='tsne':
        from sklearn.manifold import TSNE
        if config['perplexity']>=len(matrix):raise ValueError(f"PERPLEXITY: Perplexity ({config['perplexity']}) phải nhỏ hơn số mẫu ({len(matrix)}).")
        reducer=TSNE(n_components=2,perplexity=config['perplexity'],random_state=config['seed'],init='random',learning_rate='auto',max_iter=500,n_jobs=1)
        points=reducer.fit_transform(matrix);note='t-SNE is transductive; distances between distant groups are not calibrated.'
    else:
        try:from umap import UMAP
        except ImportError as e:raise ValueError('UMAP_REQUIRED: Thiếu gói umap-learn. Mở Máy & cài đặt → Cài công cụ khám phá · UMAP, hoặc chọn phép chiếu PCA / t-SNE sẵn có.') from e
        if len(matrix)<3:raise ValueError('UMAP_SAMPLES: UMAP cần ít nhất 3 mẫu.')
        if config['neighbors']>=len(matrix):raise ValueError(f"NEIGHBORS: Số láng giềng UMAP ({config['neighbors']}) phải nhỏ hơn số mẫu ({len(matrix)}). Giảm neighbors hoặc chọn PCA.")
        # Spectral initialization needs three eigenvectors for a 2D plot,
        # and scipy's sparse solver requires fewer eigenvectors than rows.
        init = 'random' if len(matrix) == 3 else 'spectral'
        reducer=UMAP(n_components=2,n_neighbors=config['neighbors'],random_state=config['seed'],n_jobs=1,init=init)
        points=reducer.fit_transform(matrix);note='UMAP is stochastic; the seed and preprocessing are recorded.'
    selected=labels>=0;k=len(set(labels[selected]))
    cluster_counts={}
    for label in sorted(set(int(v) for v in labels)):
        cluster_counts[str(label)]=int((labels==label).sum())
    metrics={'clusters':k,'noise_samples':int((labels<0).sum()),'samples':len(frame),'features':matrix.shape[1]}
    if 1<k<int(selected.sum()):
        rng=np.random.default_rng(config['seed']);eligible=np.flatnonzero(selected)
        representatives=np.array([rng.choice(np.flatnonzero(labels==label)) for label in sorted(set(labels[selected]))])
        if len(representatives)>1000:representatives=rng.choice(representatives,1000,replace=False)
        remaining=np.setdiff1d(eligible,representatives)
        sample=np.concatenate([representatives,rng.choice(remaining,min(1000-len(representatives),len(remaining)),replace=False)])
        if 1<len(set(labels[sample]))<len(sample):metrics['silhouette']=float(silhouette_score(matrix[sample],labels[sample]))
        else:metrics['silhouette_unavailable']='Sample needs between 2 and n-1 clusters.'
        metrics['davies_bouldin']=float(davies_bouldin_score(matrix[selected],labels[selected]))
    if method=='kmeans':metrics['inertia']=float(model.inertia_)
    supports=dict(clustering=method=='kmeans',projection=projection in {'pca','umap'})
    result=dict(metrics=metrics,cluster_counts=cluster_counts,supports_new_samples=supports,input_columns=frame.columns.tolist(),points=[dict(x=float(p[0]),y=float(p[1]),cluster=int(label),row=int(index)) for p,label,index in zip(points,labels,indices)],projection=projection,method=method,note=note,supervised_score=False,elapsed_seconds=time.monotonic()-began,features=prep.get_feature_names_out().tolist())
    dump(dict(preprocessor=prep,model=model,reducer=reducer,method=method,projection=projection,input_columns=frame.columns.tolist()),out/'pipeline.joblib')
    result["feature_dtypes"] = dtypes
    (out/'sample.json').write_text(json.dumps(example_rows(frame.columns, dtypes),allow_nan=False,indent=2)+'\n',encoding='utf-8')
    for name,value in [('config.json',config),('result.json',result),('dataset-source.json',descriptor)]:
        (out/name).write_text(json.dumps(value,allow_nan=False,indent=2)+'\n', encoding='utf-8')
    pd.DataFrame(result['points']).to_csv(out/'clusters.csv',index=False)
    return result


def _transform_samples(state, rows):
    import pandas as pd

    cols=state.get('input_columns')
    frame=pd.DataFrame(rows)
    if cols:
        missing=[c for c in cols if c not in frame.columns]
        if missing:raise ValueError(f"EXPLORATION_FEATURES: Thiếu cột đầu vào: {', '.join(missing)}.")
        frame=frame[cols]
    return state['preprocessor'].transform(categorical_booleans(frame))


def predict_clusters(directory,rows):
    from joblib import load
    state=load(Path(directory)/'pipeline.joblib')
    if state['method']!='kmeans':raise ValueError('NO_PREDICT: DBSCAN/Agglomerative chỉ gán cụm cho dữ liệu đã fit; dùng clusters.csv.')
    return state['model'].predict(_transform_samples(state, rows)).tolist()


def transform_projection(directory,rows):
    import numpy as np
    from joblib import load
    state=load(Path(directory)/'pipeline.joblib')
    proj=state.get('projection')
    if proj not in {'pca','umap'}:
        raise ValueError('NO_TRANSFORM: t-SNE không hỗ trợ chiếu mẫu mới; dùng PCA hoặc UMAP nếu cần biến đổi dữ liệu mới.')
    coords=state['reducer'].transform(_transform_samples(state, rows))
    if coords.shape[1]==1:
        coords=np.column_stack([coords,np.zeros(len(coords))])
    return [dict(x=float(p[0]),y=float(p[1])) for p in coords]
