"""Read prediction input dimensions without loading the trained model."""

from .util import read_json


def read_run_manifest(job, directory):
    manifest = read_json(directory / "manifest.json")
    if (
        job["kind"] != "task_train"
        or job["state"] != "COMPLETED"
        or not isinstance(manifest, dict)
        or manifest.get("task") != "time_series"
    ):
        return manifest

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
