"""Model Cards preserve verification evidence without serializing a user's project."""

import hashlib
import json
from zipfile import ZipFile

from neurostudio.api import create_app
from neurostudio.compiler import compile_project, export_run
from neurostudio.core.templates import template
from neurostudio.engine.portable import train
from neurostudio.model_card import build_card, markdown
from neurostudio.storage import Store
from neurostudio.util import atomic_json, read_json
from test_account_workspace import API, account, assert_denied, create


def test_card_from_training_and_export(tmp_path):
    root = tmp_path / "run"
    project = template("iris")
    spec = compile_project(project, root / "compiled-project")
    train(spec, Store(tmp_path).dataset("iris"), root)
    card = build_card(root)
    assert card["dataset"]["source"] == "iris"
    assert len(card["dataset"]["sha256"]) == 64
    assert card["split"]["indices_disjoint"] and card["split"]["hash_matches"]
    assert card["split"]["duplicate_check_passed"] is True
    assert sum(card["split"]["counts"].values()) == 150
    assert card["test"] is None
    assert card["validation"]["accuracy"] > 0
    assert card["versions"]["scikit-learn"]
    assert card["architecture"]["layers"][0]["type"] == "LogisticRegression"
    with ZipFile(export_run(root, tmp_path / "export")) as archive:
        data = archive.read("MODEL_CARD.md")
        assert markdown(card).encode() in data
        assert b"Limitations" in data
        hashes = json.loads(archive.read("manifest.json"))["files"]
        assert hashes["MODEL_CARD.md"] == hashlib.sha256(data).hexdigest()
    splits = read_json(root / "splits.json")
    splits["train"].append(splits["test"][0])
    atomic_json(root / "splits.json", splits)
    damaged = build_card(root)["split"]
    assert not damaged["indices_disjoint"] and not damaged["hash_matches"]


def test_download_is_scoped_and_excludes_private_data(tmp_path):
    app = create_app(tmp_path, accounts=True, start_worker=False)
    with account(app, "alice") as a, account(app, "bob") as b:
        project = create(a)
        store = app.state.store.for_owner(a.headers["X-Neuro-Account"])
        job = store.enqueue(
            "train",
            {"project": project["project"], "dataset": store.dataset("iris")},
            project["id"],
        )
        url = f"{API}/runs/{job['id']}/model-card."
        assert a.get(url + "json").status_code == 409
        store.state(job["id"], "COMPLETED")
        root = tmp_path / "runs" / job["id"]
        root.mkdir(parents=True, exist_ok=True)
        private = "/home/alice/private.csv"
        atomic_json(
            root / "manifest.json",
            dict(
                completed=True,
                dataset_kind="csv",
                dataset_hash="a" * 64,
                features=[private],
                labels=["secret-row"],
                versions={"torch": private, private: "1.0"},
            ),
        )
        atomic_json(
            root / "config.json",
            dict(
                name=private,
                training={"loss_code": private},
                graphs=[
                    dict(
                        kind="model",
                        nodes=[
                            dict(
                                id=private,
                                type="Linear",
                                params={"in_features": private},
                            )
                        ],
                    )
                ],
            ),
        )
        atomic_json(
            root / "evaluation.json",
            {"accuracy": 0.8, "predictions": [{"actual": "secret-row"}]},
        )
        atomic_json(root / "test-evaluation.json", {"r2": -0.1, "report": {private: 1}})
        for ext in ("md", "json"):
            assert_denied(b.get(url + ext))
            response = a.get(url + ext + "?lang=en")
            assert response.status_code == 200
            assert f"model-card.{ext}" in response.headers["content-disposition"]
            assert private not in response.text and "secret-row" not in response.text
            assert "a" * 64 in response.text
        card = response.json()
        assert card["split"]["indices_disjoint"] is None
        assert card["test"] == {"r2": -0.1}
        assert card["validation"] == {"accuracy": 0.8}
