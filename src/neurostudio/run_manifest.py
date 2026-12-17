"""Read saved input metadata without loading fitted models in the web process."""

from .engine.tabular_inference import needs_dtype_recovery
from .util import read_json


def _profile(store, dataset):
    job = store.dataset_profile_job(dataset["id"])
    if not job:
        return {}
    try:
        result = read_json(store.root / "runs" / job["id"] / "result.json")
    except (OSError, ValueError):
        return {}  # A damaged optional profile must not hide a completed run.
    if not isinstance(result, dict):
        return {}
    if job["kind"] == "profile":
        source = job["spec"]["dataset"]
        profile = result
    else:
        source = result.get("dataset", {})
        profile = result.get("profile", {})
    if not isinstance(source, dict) or not isinstance(profile, dict):
        return {}
    if source.get("id") != dataset["id"] or source.get("hash") != dataset["hash"]:
        return {}
    return profile if isinstance(profile.get("columns"), list) else {}


def read_run_manifest(store, job, directory):
    manifest = read_json(directory / "manifest.json")
    if not isinstance(manifest, dict) or job["state"] != "COMPLETED":
        return manifest
    if job["kind"] == "task_train" and manifest.get("task") == "time_series":
        return _series_input(manifest, directory)
    if (
        job["kind"] != "train"
        or manifest.get("backend") != "sklearn"
        or not needs_dtype_recovery(manifest)
    ):
        return manifest
    dataset = job["spec"].get("dataset", {})
    if (
        dataset.get("kind") != "csv"
        or not dataset.get("id")
        or not dataset.get("hash")
        or dataset["hash"] != manifest.get("dataset_hash")
    ):
        return manifest

    # Training and the import profile read the same CSV. Only expose column
    # types, never values from the profile or a previous validation sample.
    profile = _profile(store, dataset)
    dtypes = dict(manifest.get("feature_dtypes") or {})
    features = set(manifest["features"])
    for column in profile.get("columns", []):
        if not isinstance(column, dict):
            continue
        name, dtype = column.get("name"), column.get("dtype")
        if (
            not isinstance(name, str)
            or name not in features
            or not isinstance(dtype, str)
        ):
            continue
        if dtype == "bool" or (
            dtype == "object"
            and isinstance(profile.get("preview"), list)
            and any(
                isinstance(row, dict) and isinstance(row.get(name), bool)
                for row in profile["preview"]
            )
        ):
            dtypes[name] = "boolean"
        elif name not in dtypes:
            dtypes[name] = (
                "numeric"
                if dtype.startswith(("int", "uint", "float"))
                else "categorical"
            )
    return {**manifest, "feature_dtypes": dtypes} if dtypes else manifest


def _series_input(manifest, directory):
    # The fitted window comes from the rows, not the optional ZIP hints.
    # A missing or damaged auxiliary file must not hide historical results.
    try:
        config = read_json(directory / "config.json")
    except (OSError, ValueError):
        return manifest
    scaler = config.get("series_scaler") if isinstance(config, dict) else None
    if not isinstance(scaler, dict):
        return manifest
    window, horizon = scaler.get("window"), scaler.get("horizon", 1)
    if any(type(value) is not int or value < 1 for value in (window, horizon)):
        return manifest
    return {**manifest, "series_input": {"window": window, "horizon": horizon}}
