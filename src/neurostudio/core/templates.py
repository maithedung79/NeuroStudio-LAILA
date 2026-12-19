from .schema import Project


def chain(kind, specs):
    nodes = [dict(id=f"n{i}", type=t, params=p, position={"x": i * 210, "y": 100}) for i, (t, p) in enumerate(specs)]
    return dict(kind=kind, nodes=nodes, edges=[dict(source=nodes[i]["id"], target=nodes[i+1]["id"]) for i in range(len(nodes)-1)])


def template(name="iris"):
    data = chain("data", [("Dataset", {}), ("Split", {}), ("Imputer", {}), ("StandardScaler", {}), ("OneHotEncoder", {})])
    exp = chain("experiment", [("Train", {}), ("Evaluate", {}), ("Export", {})])
    demos={
        'iris_rf':('Iris · Random forest','RandomForest',{'n_estimators':100,'max_depth':5}),
        'iris_svm':('Iris · Support vector machine','SVM',{'C':1.,'kernel':'rbf'}),
        'iris_pca':('Iris · PCA + logistic regression','LogisticRegression',{'C':1.,'max_iter':500}),
        'diabetes_forest':('Diabetes · Random forest regression','RandomForestRegressor',{'n_estimators':100,'max_depth':8}),
    }
    if name in demos:
        title,model,params=demos[name]
        regression=name=='diabetes_forest'
        if name=='iris_pca':data=chain('data',[(n['type'],n['params']) for n in data['nodes']]+[('PCA',{'n_components':2})])
        return Project(name=title,task='regression' if regression else 'classification',data={'dataset_id':'diabetes' if regression else 'iris','target':'target','stratify':not regression},graphs=[data,chain('model',[(model,params)]),exp])
    if name == "iris":
        return Project(name="Iris • Bông hoa đầu tiên", graphs=[data, chain("model", [("LogisticRegression", {"C": 1.0, "max_iter": 500})]), exp])
    if name=='regression':
        return Project(name='Hồi quy · Giá trị liên tục',task='regression',data={'dataset_id':'diabetes','target':'target','stratify':False},graphs=[data,chain('model',[('Ridge',{'alpha':1.})]),exp])
    if name == "iris_mlp":
        return Project(
            name="Iris · PyTorch MLP",
            backend="torch",
            classes=3,
            data={"dataset_id": "iris", "target": "target", "input_mode": "tabular"},
            training={"epochs": 8, "batch_size": 16, "learning_rate": 0.01, "device": "auto"},
            graphs=[
                data,
                chain(
                    "model",
                    [
                        ("Input", {"shape": ["B", 4]}),
                        ("Linear", {"in_features": 4, "out_features": 16, "bias": True}),
                        ("ReLU", {}),
                        ("Linear", {"in_features": 16, "out_features": 3, "bias": True}),
                        ("Output", {}),
                    ],
                ),
                exp,
            ],
        )
    if name == "iris_seq":
        return Project(
            name="Iris · Conv1D + GRU 1D",
            backend="torch",
            classes=3,
            data={"dataset_id": "iris", "target": "target", "input_mode": "sequence_cl"},
            training={"epochs": 8, "batch_size": 16, "learning_rate": 0.01, "device": "auto"},
            graphs=[
                data,
                chain(
                    "model",
                    [
                        ("Input", {"shape": ["B", 1, 4]}),
                        (
                            "Conv1D",
                            {
                                "in_channels": 1,
                                "out_channels": 8,
                                "kernel_size": 3,
                                "stride": 1,
                                "padding": 1,
                                "dilation": 1,
                                "groups": 1,
                                "bias": True,
                                "padding_mode": "zeros",
                            },
                        ),
                        ("ReLU", {}),
                        ("Permute", {"dims": [0, 2, 1]}),
                        (
                            "GRU",
                            {
                                "input_size": 8,
                                "hidden_size": 8,
                                "num_layers": 1,
                                "bias": True,
                                "batch_first": True,
                                "dropout": 0.0,
                                "bidirectional": False,
                                "output_mode": "last",
                            },
                        ),
                        ("Linear", {"in_features": 8, "out_features": 3, "bias": True}),
                        ("Output", {}),
                    ],
                ),
                exp,
            ],
        )
    if name == "iris_res_mlp":
        nodes = [
            {"id": "in0", "type": "Input", "params": {"shape": ["B", 4]}, "position": {"x": 0, "y": 120}},
            {"id": "proj", "type": "Linear", "params": {"in_features": 4, "out_features": 16, "bias": True}, "position": {"x": 200, "y": 120}},
            {"id": "stem", "type": "ReLU", "params": {}, "position": {"x": 400, "y": 120}},
            {"id": "r1", "type": "Linear", "params": {"in_features": 16, "out_features": 16, "bias": True}, "position": {"x": 600, "y": 40}},
            {"id": "r2", "type": "ReLU", "params": {}, "position": {"x": 800, "y": 40}},
            {"id": "r3", "type": "Linear", "params": {"in_features": 16, "out_features": 16, "bias": True}, "position": {"x": 1000, "y": 40}},
            {"id": "res_add", "type": "Add", "params": {}, "position": {"x": 1200, "y": 120}},
            {"id": "head_act", "type": "ReLU", "params": {}, "position": {"x": 1400, "y": 120}},
            {"id": "head", "type": "Linear", "params": {"in_features": 16, "out_features": 3, "bias": True}, "position": {"x": 1600, "y": 120}},
            {"id": "out", "type": "Output", "params": {}, "position": {"x": 1800, "y": 120}},
        ]
        edges = [
            {"source": "in0", "target": "proj", "order": 0},
            {"source": "proj", "target": "stem", "order": 0},
            {"source": "stem", "target": "r1", "order": 0},
            {"source": "r1", "target": "r2", "order": 0},
            {"source": "r2", "target": "r3", "order": 0},
            {"source": "r3", "target": "res_add", "order": 0},
            {"source": "stem", "target": "res_add", "order": 1},
            {"source": "res_add", "target": "head_act", "order": 0},
            {"source": "head_act", "target": "head", "order": 0},
            {"source": "head", "target": "out", "order": 0},
        ]
        return Project(
            name="Iris · Residual Skip MLP (Add)",
            backend="torch",
            classes=3,
            data={"dataset_id": "iris", "target": "target", "input_mode": "tabular"},
            training={"epochs": 8, "batch_size": 16, "learning_rate": 0.01, "device": "auto"},
            graphs=[data, {"kind": "model", "nodes": nodes, "edges": edges}, exp],
        )
    if name == "iris_concat_mlp":
        nodes = [
            {"id": "in0", "type": "Input", "params": {"shape": ["B", 4]}, "position": {"x": 0, "y": 120}},
            {"id": "b1", "type": "Linear", "params": {"in_features": 4, "out_features": 8, "bias": True}, "position": {"x": 220, "y": 40}},
            {"id": "a1", "type": "ReLU", "params": {}, "position": {"x": 420, "y": 40}},
            {"id": "b2", "type": "Linear", "params": {"in_features": 4, "out_features": 8, "bias": True}, "position": {"x": 220, "y": 220}},
            {"id": "a2", "type": "Tanh", "params": {}, "position": {"x": 420, "y": 220}},
            {"id": "cat", "type": "Concatenate", "params": {"dim": 1}, "position": {"x": 640, "y": 120}},
            {"id": "head", "type": "Linear", "params": {"in_features": 16, "out_features": 3, "bias": True}, "position": {"x": 860, "y": 120}},
            {"id": "out", "type": "Output", "params": {}, "position": {"x": 1060, "y": 120}},
        ]
        edges = [
            {"source": "in0", "target": "b1", "order": 0},
            {"source": "b1", "target": "a1", "order": 0},
            {"source": "in0", "target": "b2", "order": 0},
            {"source": "b2", "target": "a2", "order": 0},
            {"source": "a1", "target": "cat", "order": 0},
            {"source": "a2", "target": "cat", "order": 1},
            {"source": "cat", "target": "head", "order": 0},
            {"source": "head", "target": "out", "order": 0},
        ]
        return Project(
            name="Iris · Dual Branch Concat MLP",
            backend="torch",
            classes=3,
            data={"dataset_id": "iris", "target": "target", "input_mode": "tabular"},
            training={"epochs": 8, "batch_size": 16, "learning_rate": 0.01, "device": "auto"},
            graphs=[data, {"kind": "model", "nodes": nodes, "edges": edges}, exp],
        )
    if name == "diabetes_mlp":
        return Project(
            name="Diabetes · PyTorch Regression MLP",
            task="regression",
            backend="torch",
            classes=2,
            data={"dataset_id": "diabetes", "target": "target", "input_mode": "tabular", "stratify": False},
            training={
                "epochs": 10,
                "batch_size": 32,
                "learning_rate": 0.02,
                "device": "auto",
                "loss": "mse",
                "metrics": ["rmse", "mae", "r2"],
                "primary_metric": "rmse",
            },
            graphs=[
                data,
                chain(
                    "model",
                    [
                        ("Input", {"shape": ["B", 10]}),
                        ("Linear", {"in_features": 10, "out_features": 32, "bias": True}),
                        ("ReLU", {}),
                        ("Linear", {"in_features": 32, "out_features": 16, "bias": True}),
                        ("ReLU", {}),
                        ("Linear", {"in_features": 16, "out_features": 1, "bias": True}),
                        ("Output", {}),
                    ],
                ),
                exp,
            ],
        )
    if name == "diabetes_seq_reg":
        return Project(
            name="Diabetes · Conv1D Regression",
            task="regression",
            backend="torch",
            classes=2,
            data={"dataset_id": "diabetes", "target": "target", "input_mode": "sequence_cl", "stratify": False},
            training={
                "epochs": 10,
                "batch_size": 32,
                "learning_rate": 0.02,
                "device": "auto",
                "loss": "huber",
                "metrics": ["rmse", "mae", "r2"],
                "primary_metric": "rmse",
            },
            graphs=[
                data,
                chain(
                    "model",
                    [
                        ("Input", {"shape": ["B", 1, 10]}),
                        (
                            "Conv1D",
                            {
                                "in_channels": 1,
                                "out_channels": 8,
                                "kernel_size": 3,
                                "stride": 1,
                                "padding": 1,
                                "dilation": 1,
                                "groups": 1,
                                "bias": True,
                                "padding_mode": "zeros",
                            },
                        ),
                        ("ReLU", {}),
                        ("AdaptiveAvgPool1D", {"output_size": 1}),
                        ("Flatten", {}),
                        ("Linear", {"in_features": 8, "out_features": 1, "bias": True}),
                        ("Output", {}),
                    ],
                ),
                exp,
            ],
        )
    if name != "cifar10":
        raise ValueError("UNKNOWN_TEMPLATE")
    return Project(name="CIFAR-10 • CNN của tôi", backend="torch", classes=10,
        data={"dataset_id": "cifar10", "target": "target"},
        graphs=[chain("data", [("Dataset", {}), ("Split", {})]), chain("model", [
            ("Input", {"shape": ["B", 3, 32, 32]}),
            ("Conv2D", {"in_channels": 3, "out_channels": 16, "kernel_size": 3, "stride": 1, "padding": 1, "dilation": 1, "bias": True}),
            ("ReLU", {}), ("MaxPool2D", {"kernel_size": 2, "stride": 2, "padding": 0}),
            ("AdaptiveAvgPool2D", {"output_size": 1}), ("Flatten", {}),
            ("Linear", {"in_features": 16, "out_features": 10, "bias": True}), ("Output", {})]), exp])
