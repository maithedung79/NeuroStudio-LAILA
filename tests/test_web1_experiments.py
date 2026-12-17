"""Account-scoped experiment notebook, best-run choice, quota accounting and cleanup (#93)."""

import pytest
from fastapi.testclient import TestClient

from neurostudio import personal_data, quota
from neurostudio.api import create_app
from neurostudio.core.templates import template
from neurostudio.storage import Store, Workspace
from test_account_storage import cleanup, status
from test_account_workspace import API, account, assert_denied, create


def _completed_train_run(store_owner, project_id):
    project = template("iris").model_dump()
    spec = dict(project=project, dataset=store_owner.dataset("iris"), project_revision=1)
    job = store_owner.enqueue("train", spec, project_id)
    store_owner.state(job["id"], "COMPLETED")
    return job["id"]


def test_account_experiments_isolation_conflicts_and_quota(tmp_path, monkeypatch):
    local = Store(tmp_path)
    local_proj = local.create(template("iris").model_dump())
    local_run = _completed_train_run(local, local_proj["id"])

    app = create_app(tmp_path, accounts=True, start_worker=False)
    with account(app, "alice") as a, account(app, "bob") as b:
        store = app.state.store
        a_owner = a.headers["X-Neuro-Account"]
        b_owner = b.headers["X-Neuro-Account"]

        proj_a = create(a, "Alice Iris")
        proj_a2 = create(a, "Alice Second")
        proj_b = create(b, "Bob Iris")

        run_a1 = _completed_train_run(store.for_owner(a_owner), proj_a["id"])
        run_a2 = _completed_train_run(store.for_owner(a_owner), proj_a2["id"])
        run_b1 = _completed_train_run(store.for_owner(b_owner), proj_b["id"])

        exp_a = f"{API}/experiments/{proj_a['id']}"
        exp_b = f"{API}/experiments/{proj_b['id']}"
        exp_local = f"{API}/experiments/{local_proj['id']}"

        # Unauthenticated requests fail with 401
        with TestClient(app, base_url="http://localhost") as anon:
            anon.headers["X-NeuroStudio"] = anon.get(API + "/session").json()["token"]
            assert anon.get(exp_a).status_code == 401

        # Cross-account and local NULL isolation
        assert_denied(b.get(exp_a))
        assert_denied(b.put(f"{exp_a}/notes/{run_a1}", json={"title": "x", "note": "y", "revision": 0}))
        assert_denied(b.put(f"{exp_a}/selection", json={"previous": None, "chosen": run_a1}))
        assert_denied(a.put(f"{exp_a}/selection", json={"previous": None, "chosen": run_b1}))
        assert_denied(a.put(f"{exp_a}/selection", json={"previous": None, "chosen": local_run}))
        assert_denied(a.get(exp_local))

        # Legacy local route is rejected in account mode
        r_legacy = a.get(f"{API}/local/experiments/{local_proj['id']}")
        assert r_legacy.status_code == 403 and r_legacy.json()["code"] == "LOCAL_ONLY"

        # Invalid/cross-project selection returns 422, absent project returns 404
        assert b.get(f"{API}/experiments/missing-proj").status_code == 404
        assert (
            a.put(f"{exp_a}/selection", json={"previous": None, "chosen": run_a2}).status_code
            == 422
        )

        # Own CRUD, concurrency conflict (409), and quota byte counting
        base_config = status(a)["categories"]["config"]
        note_title = "Tốt nhất"
        note_body = "Cần theo dõi thêm F1."
        saved = a.put(
            f"{exp_a}/notes/{run_a1}",
            json={"title": note_title, "note": note_body, "revision": 0},
        )
        assert saved.status_code == 200 and saved.json()["revision"] == 1
        assert (
            a.put(
                f"{exp_a}/notes/{run_a1}",
                json={"title": "Cũ", "note": "Xung đột", "revision": 0},
            ).status_code
            == 409
        )

        chosen = a.put(f"{exp_a}/selection", json={"previous": None, "chosen": run_a1})
        assert chosen.status_code == 200 and chosen.json()["chosen"] == run_a1
        assert (
            a.put(
                f"{exp_a}/selection", json={"previous": None, "chosen": None}
            ).status_code
            == 409
        )

        listed = a.get(exp_a)
        assert listed.status_code == 200
        payload = listed.json()
        assert payload["chosen"] == run_a1
        assert payload["runs"][0]["title"] == note_title
        assert payload["runs"][0]["note"] == note_body
        assert payload["runs"][0]["revision"] == 1

        # Bob stays untouched
        assert b.get(exp_b).json()["chosen"] is None
        assert b.get(exp_b).json()["runs"][0]["note"] == ""

        expected_extra = len((note_title + note_body).encode("utf-8")) + len(
            (proj_a["id"] + run_a1).encode("utf-8")
        )
        assert status(a)["categories"]["config"] == base_config + expected_extra

        # Over-quota note save returns 413 STORAGE_LIMIT; clearing best-run remains allowed
        monkeypatch.setenv("NEUROSTUDIO_STORAGE_BYTES", str(base_config + expected_extra))
        over = a.put(
            f"{exp_a}/notes/{run_a1}",
            json={"title": note_title, "note": note_body + " thêm", "revision": 1},
        )
        assert over.status_code == 413 and over.json()["code"] == "STORAGE_LIMIT"
        cleared = a.put(f"{exp_a}/selection", json={"previous": run_a1, "chosen": None})
        assert cleared.status_code == 200 and cleared.json()["chosen"] is None

    # Local store notes/runs remain independent
    local_app = create_app(tmp_path, accounts=False, start_worker=False)
    with TestClient(local_app, base_url="http://localhost") as lc:
        lc.headers["X-NeuroStudio"] = lc.get(API + "/session").json()["token"]
        assert lc.get(f"{API}/experiments/{local_proj['id']}").status_code == 200
        assert (
            lc.put(
                f"{API}/local/experiments/{local_proj['id']}/notes/{local_run}",
                json={"title": "Local", "note": "Keep local", "revision": 0},
            ).status_code
            == 200
        )


@pytest.mark.parametrize("operation", ["note", "choice"])
def test_experiment_write_rechecks_run_and_project_after_concurrent_removal(
    tmp_path, monkeypatch, operation
):
    app = create_app(tmp_path, accounts=True, start_worker=False)
    with account(app, "alice") as client:
        workspace = app.state.store.for_owner(client.headers["X-Neuro-Account"])
        project = create(client, "Iris")
        pid = project["id"]
        run = _completed_train_run(workspace, pid)
        confirmation = status(client)["actions"]["runs"]["confirmation"]
        connect = Workspace.connect
        removed = False

        def remove_before_write(self, **options):
            # A second tab commits just before the notebook acquires the write lock.
            nonlocal removed
            if options.get("charge") and not removed:
                removed = True
                if operation == "note":
                    personal_data.cleanup(
                        workspace, personal_data.Cleanup(target="runs", confirmation=confirmation)
                    )
                else:
                    workspace.archive_project(pid, project["revision"])
            return connect(self, **options)

        monkeypatch.setattr(Workspace, "connect", remove_before_write)
        path = f"{API}/experiments/{pid}"
        if operation == "note":
            result = client.put(
                f"{path}/notes/{run}", json={"title": "Iris", "note": "new", "revision": 0}
            )
        else:
            result = client.put(f"{path}/selection", json={"previous": None, "chosen": run})
        assert removed
        with workspace.connect(snapshot=True) as db:
            assert db.execute("SELECT count(*) FROM experiment_notes").fetchone()[0] == 0
            assert db.execute("SELECT count(*) FROM experiment_choices").fetchone()[0] == 0
        assert result.status_code == 404


def test_cleanup_requires_fresh_confirmation_after_notebook_edits(tmp_path):
    app = create_app(tmp_path, accounts=True, start_worker=False)
    with account(app, "alice") as a, account(app, "bob") as b:
        workspace = app.state.store.for_owner(a.headers["X-Neuro-Account"])
        project = create(a, "Iris")
        pid = project["id"]
        run = _completed_train_run(workspace, pid)
        path = f"{API}/experiments/{pid}"
        other = status(b)["actions"]

        def edit(revision, text):
            reply = a.put(
                f"{path}/notes/{run}",
                json={"title": "Iris", "note": text, "revision": revision},
            )
            assert reply.status_code == 200

        edit(0, "old")
        before = status(a)
        edit(1, "new")  # Unchanged run IDs and byte count.
        assert cleanup(a, "runs", before).status_code == 409
        assert a.get(path).json()["runs"][0]["note"] == "new"
        before_choice = status(a)
        assert a.put(f"{path}/selection", json={"previous": None, "chosen": run}).is_success
        assert cleanup(a, "runs", before_choice).status_code == 409
        assert a.get(path).json()["chosen"] == run
        for target in ("trash", "unused"):
            assert status(a)["actions"][target] == before["actions"][target]

        workspace.archive_project(pid, project["revision"])
        trash = status(a)
        workspace.restore_project(pid)
        edit(2, "rev")
        workspace.archive_project(pid, workspace.project(pid)["revision"])
        assert cleanup(a, "trash", trash).status_code == 409
        assert cleanup(a, "trash").status_code == 200
        assert status(b)["actions"] == other


def test_account_cleanup_and_close_erase_experiment_metadata(tmp_path):
    local = Store(tmp_path)
    local_proj = local.create(template("iris").model_dump())
    local_run = _completed_train_run(local, local_proj["id"])
    with local.connect(write=True) as db:
        db.execute(
            "INSERT INTO experiment_notes(run_id,title,note,revision) VALUES(?,?,?,?)",
            (local_run, "L", "Local note", 1),
        )
        db.execute(
            "INSERT INTO experiment_choices(project_id,run_id) VALUES(?,?)",
            (local_proj["id"], local_run),
        )

    app = create_app(tmp_path, accounts=True, start_worker=False)
    with account(app, "alice") as a, account(app, "bob") as b:
        store = app.state.store
        a_owner = a.headers["X-Neuro-Account"]
        b_owner = b.headers["X-Neuro-Account"]
        p_trash = create(a, "Trash me")
        p_keep = create(a, "Keep project")
        p_bob = create(b, "Bob project")

        r_trash = _completed_train_run(store.for_owner(a_owner), p_trash["id"])
        r_keep = _completed_train_run(store.for_owner(a_owner), p_keep["id"])
        r_bob = _completed_train_run(store.for_owner(b_owner), p_bob["id"])

        for client, pid, rid in (
            (a, p_trash["id"], r_trash),
            (a, p_keep["id"], r_keep),
            (b, p_bob["id"], r_bob),
        ):
            assert (
                client.put(
                    f"{API}/experiments/{pid}/notes/{rid}",
                    json={"title": "Run", "note": "Details", "revision": 0},
                ).status_code
                == 200
            )
            assert (
                client.put(
                    f"{API}/experiments/{pid}/selection",
                    json={"previous": None, "chosen": rid},
                ).status_code
                == 200
            )

        assert (
            a.request("DELETE", f"{API}/projects/{p_trash['id']}", json={"revision": 1}).status_code
            == 200
        )
        assert cleanup(a, "trash").status_code == 200

        with store.connect(snapshot=True) as db:
            notes = {r[0] for r in db.execute("SELECT run_id FROM experiment_notes")}
            choices = {r[0] for r in db.execute("SELECT project_id FROM experiment_choices")}
            assert notes == {local_run, r_keep, r_bob}
            assert choices == {local_proj["id"], p_keep["id"], p_bob["id"]}

        # Cleanup runs clears remaining account notes and choices cleanly
        assert cleanup(a, "runs").json()["categories"]["config"] > 0
        with store.connect(snapshot=True) as db:
            notes = {r[0] for r in db.execute("SELECT run_id FROM experiment_notes")}
            choices = {r[0] for r in db.execute("SELECT project_id FROM experiment_choices")}
            assert notes == {local_run, r_bob}
            assert choices == {local_proj["id"], p_bob["id"]}

        # Re-add note & choice for Alice, then close account
        r_keep2 = _completed_train_run(store.for_owner(a_owner), p_keep["id"])
        assert (
            a.put(
                f"{API}/experiments/{p_keep['id']}/notes/{r_keep2}",
                json={"title": "Bye", "note": "Erase", "revision": 0},
            ).status_code
            == 200
        )
        assert (
            a.put(
                f"{API}/experiments/{p_keep['id']}/selection",
                json={"previous": None, "chosen": r_keep2},
            ).status_code
            == 200
        )
        with pytest.MonkeyPatch.context():
            closed = a.post(
                API + "/auth/close-account",
                json={"username": "alice", "password": "workspace-test"},
            )
            assert closed.status_code == 200 and closed.json()["closed"] is True

        with store.connect(snapshot=True) as db:
            notes = {r[0] for r in db.execute("SELECT run_id FROM experiment_notes")}
            choices = {r[0] for r in db.execute("SELECT project_id FROM experiment_choices")}
            assert notes == {local_run, r_bob}
            assert choices == {local_proj["id"], p_bob["id"]}
            assert quota.metadata_size(db, a_owner) == 0
