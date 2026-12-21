"""Additional real Local checks. No deployment, remote server or issue mutation."""
from functools import partial
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import time
import xml.etree.ElementTree as ET
import zipfile

import cases


def env_for(root, work):
    env = cases.environment(work / "tool-runner")
    temporary = work / "temporary"
    temporary.mkdir(exist_ok=True)
    env.update(TMP=str(temporary), TEMP=str(temporary), TMPDIR=str(temporary),
               XDG_CACHE_HOME=str(work / "cache"), TORCH_HOME=str(work / "torch-cache"),
               HF_HOME=str(work / "hf-cache"), MPLCONFIGDIR=str(work / "mpl-cache"),
               PLAYWRIGHT_BROWSERS_PATH=str(work / "browser"),
               UV_PYTHON=str(test_python(work) if test_python(work).is_file() else sys.executable),
               UV_FIND_LINKS=str(root / "tool-wheels"),
               PATH=str(root / "tools") + os.pathsep + env.get("PATH", ""))
    return env


def test_python(work):
    return work / "runtime" / ("python.exe" if os.name == "nt" else "bin/python3.12")


def run(command, *, root, work, log, cwd=None, timeout=1800, env=None):
    actual = list(map(str, command))
    if os.name == "nt":
        actual = [sys.executable, "-I", "-B", str(root / "cases.py"), "--owned-launch", *actual]
    with log.open("wb") as stream:
        process = subprocess.Popen(actual, cwd=cwd or root / "suite", env=env or env_for(root, work),
                                   stdin=subprocess.DEVNULL, stdout=stream, stderr=subprocess.STDOUT,
                                   start_new_session=os.name != "nt")
    try:
        code = process.wait(timeout=timeout)
        cases.require(code == 0, f"Command exited {code}; see {log.name}")
    finally:
        cases.stop(process)


def uv(root):
    path = root / "tools" / ("uv.exe" if os.name == "nt" else "uv")
    if os.name != "nt":
        path.chmod(path.stat().st_mode | 0o100)
    return path


def prepare(root, manifest, work, emit):
    work.mkdir(exist_ok=True)
    # Isolated/-E subprocesses can ignore PYTHONDONTWRITEBYTECODE. Keep their
    # base stdlib in disposable work too, so generated caches never touch the kit.
    shutil.copytree(root / "python", work / "runtime")
    runner = work / "runner"
    runner.mkdir()
    command = uv(root)
    run([command, "venv", runner / ".venv", "--python", test_python(work)],
        root=root, work=work, log=work / "tools-venv.log")
    python = cases.interpreter(runner)
    run([command, "pip", "install", "--python", python, "--no-index", "--require-hashes", "--find-links",
         root / "tool-wheels", "-r", root / "tool-requirements.lock"],
        root=root, work=work, log=work / "tools-install.log")
    run([command, "pip", "install", "--python", python, "--no-index", "--no-deps", root / manifest["closure"]["wheel"]],
        root=root, work=work, log=work / "wheel-install.log")
    run([command, "pip", "check", "--python", python], root=root, work=work, log=work / "wheel-pip-check.log")
    shutil.copytree(root / "browser", work / "browser")
    if os.name != "nt":
        for path in (work / "browser").rglob("*"):
            if path.is_file() and path.name in {"headless_shell", "chrome-headless-shell", "chrome", "chrome_sandbox", "chrome_crashpad_handler", "ffmpeg-linux"}:
                path.chmod(path.stat().st_mode | 0o100)
    emit({"test_runtime": "isolated-wheel-venv", "dependencies": "hash-locked-local-wheelhouse",
          "base_python": "verified portable runtime copied into disposable work",
          "browser": "bundled-Chromium-headless", "global_python_modified": False})
    return runner


def source_check(root, manifest, work, tabular_app, emit):
    folder = work / "source-app"
    shutil.copytree(root / "suite", folder)
    tools = folder / ".tools"
    tools.mkdir(exist_ok=True)
    executable = "uv.exe" if os.name == "nt" else "uv"
    shutil.copyfile(uv(root), tools / executable)
    if os.name != "nt":
        (tools / executable).chmod(0o700)
    logs = work / "source"
    logs.mkdir()
    serve = partial(cases.service, kind="source", expected_build=manifest["bundles"]["tabular"]["build"],
                    extra_env={"UV_PYTHON_INSTALL_DIR": str(tabular_app / "tools/python"),
                               "UV_FIND_LINKS": str(root / "tool-wheels"), "UV_NO_INDEX": "1"})
    details = []
    cases.profile_check(folder, logs, "tabular", details.append, serve=serve)
    emit({"installation": "real-source-launcher-editable-install", "first_install": "offline-local-build-wheels",
          "source_build": manifest["bundles"]["tabular"]["build"], "functional": details[0]})


def wheel_check(root, manifest, work, runner, emit):
    logs = work / "wheel"
    logs.mkdir()
    serve = partial(cases.service, kind="wheel", expected_build=manifest["bundles"]["tabular"]["build"])
    details = []
    cases.profile_check(runner, logs, "tabular", details.append, serve=serve)
    emit({"installation": "non-editable-wheel", "harness_dependencies_separate_from_application_profiles": True,
          "functional": details[0]})


def browser_checks(root, work, runner, emit):
    scripts = ["local_a11y_and_help.py", "local_upgrade_guide.py", "local_import.py", "local_journey.py",
               "local_4a_e2e.py", "local_task_studio_ui.py", "local_extensions.py", "local_tabular_e2e.py",
               "local_run_history_200.py", "local_startup.py", "local_csv_preflight.py", "local_csv_acceptance.py",
               "local_automl.py", "local_automl_acceptance.py"]
    results = []
    versions = set()
    for script in scripts:
        began = time.monotonic()
        row = {"script": script, "status": "FAILED"}
        log = work / ("browser-" + Path(script).stem + ".log")
        try:
            command = [cases.interpreter(runner), "-B", "-X", "utf8", root / "suite/tests/browser" / script,
                       "--python", cases.interpreter(runner), "--browser", "chromium"]
            receipt = work / "actual-cli-receipt.json"
            if script == "local_upgrade_guide.py" and receipt.is_file():
                command.extend(["--receipt", receipt])
            run(command,
                root=root, work=work, log=log, timeout=1800)
            row["status"] = "PASSED"
        except Exception:
            row["error"] = "See " + log.name
        row["seconds"] = round(time.monotonic() - began, 3)
        results.append(row)
        if log.is_file():
            versions.update(line.strip() for line in log.read_text(encoding="utf-8", errors="replace").splitlines()
                            if line.startswith("chromium ") and len(line) < 100)
    emit({"engine": "Chromium", "scripts": scripts, "viewports": [1440, 320], "languages": ["vi", "en"],
          "results": results, "browser_versions": sorted(versions),
          "themes": ["light", "dark", "contrast"], "real_phone_tested": False,
          "additional_engines": "Firefox/WebKit covered separately by repository CI, not by this local case"})
    cases.require(all(row["status"] == "PASSED" for row in results), "One or more Local browser suites failed; see individual logs")


def sanitized_junit(path, redact):
    document = ET.parse(path).getroot()
    def clean(value):
        value = redact(value)
        for token in ("<kit>", "<test-work>", "<home>"):
            value = value.replace(token, token.replace("<", "[").replace(">", "]"))
        return value
    for node in document.iter():
        node.attrib.pop("hostname", None)
        for key, value in node.attrib.items():
            node.set(key, clean(value))
        if node.text:
            node.text = clean(node.text)
        if node.tail:
            node.tail = clean(node.tail)
    return ET.tostring(document, encoding="unicode")


def junit_summary(path):
    document = ET.parse(path).getroot()
    suites = [document] if document.tag == "testsuite" else list(document.findall("testsuite"))
    result = {key: sum(int(suite.get(key, 0)) for suite in suites) for key in ("tests", "failures", "errors", "skipped")}
    result["skip_reasons"] = [node.text or node.get("message", "") for node in document.iter("skipped")]
    return result


def pytest_checks(root, work, python, names, label, report_dir, *, allow_skips):
    output = work / (label + ".xml")
    run([python, "-B", "-X", "utf8", "-m", "pytest", "-q", "-ra", *["tests/" + n for n in names],
         "--junitxml", output, "--basetemp", work / (label + "-tmp"), "-o", "cache_dir=" + str(work / "pytest-cache")],
        root=root, work=work, log=work / (label + ".log"), timeout=2400)
    summary = junit_summary(output)
    cases.require(summary["tests"] > 0 and not summary["failures"] and not summary["errors"], "No passing test evidence")
    if not allow_skips:
        cases.require(summary["skipped"] == 0, "Required CPU/analysis tests were skipped")
    # Sanitization happens before this report XML is copied by the coordinator.
    report_dir.mkdir(exist_ok=True)
    return summary, output


def faults(root, work, runner, report_dir, emit):
    names = ["test_side_by_side_upgrade.py", "test_update_verify.py", "test_build_identity.py",
             "test_maintenance.py", "test_local3_install_and_backup.py", "test_restore_files.py", "test_backup_prune.py"]
    summary, output = pytest_checks(root, work, cases.interpreter(runner), names, "upgrade-faults", report_dir, allow_skips=True)
    emit({"junit": summary, "scripts": names, "fault_scope": "checkpoint and IO fault injection; not physical power loss",
          "raw_junit": output.name})


def signed_upgrade(root, manifest, work, runner, emit):
    log = work / "signed-cli-upgrade.log"
    run([cases.interpreter(runner), "-B", "-X", "utf8", root / "suite/tests/ops/side_by_side_upgrade.py",
         "--bundle", root / manifest["bundles"]["cli"]["path"],
         "--client-bundle", root / manifest["bundles"]["tabular"]["path"],
         "--previous-bundle", root / manifest["bundles"]["previous"]["path"]],
        root=root, work=work, log=log, timeout=2400)
    lines = log.read_text(encoding="utf-8", errors="replace").splitlines()
    values = [json.loads(line) for line in lines if line.startswith('{"result":')]
    cases.require(len(values) == 1 and values[0]["result"] == "PASS" and values[0]["distinct_builds"], "Missing two-build CLI evidence")
    value = values[0]
    cases.require(value.get("client_upgrade_after_legacy_bridge") is True, "Missing genuine Client ZIP CLI upgrade evidence")
    (work / "actual-cli-receipt.json").write_text(json.dumps(value["receipt"], ensure_ascii=False), encoding="utf-8")
    emit({key: value[key] for key in ("result", "previous_build_id", "distinct_builds", "two_csv_runs", "two_revisions",
                                    "predictions", "new_training", "old_workspace_preserved", "rollback_and_reopen",
                                    "maintenance_cli_outside_checkout", "package_profile_independent_of_engine")}
         | {"signature_scope": "ephemeral trusted test key; not a production release signature",
            "operations": ["plan twice", "apply", "status", "rollback", "reopen old and new"], "profile": "tabular",
            "legacy_bridge": "real generic package updates old CLI before it can accept renamed Client launchers",
            "client_upgrade_after_legacy_bridge": True})


def cpu_advanced(root, manifest, work, app, report_dir, emit):
    python, command = cases.interpreter(app), uv(root)
    run([command, "pip", "install", "--python", python, "--no-index", "--require-hashes", "--find-links",
         root / "tool-wheels", "-r", root / "tool-requirements.lock"], root=root, work=work, log=work / "cpu-test-tools.log")
    analysis_wheels = work / "analysis-wheels"
    analysis_wheels.mkdir()
    with zipfile.ZipFile(root / manifest["bundles"]["analysis"]["path"]) as archive:
        for name in archive.namelist():
            if name.startswith("wheels/") and name.endswith(".whl"):
                target = analysis_wheels / Path(name).name
                with archive.open(name) as source, target.open("wb") as out:
                    shutil.copyfileobj(source, out)
    run([command, "pip", "install", "--python", python, "--no-index", "--no-deps", "--require-hashes", "--find-links",
         analysis_wheels, "-r", root / "suite/src/neurostudio/engine-analysis.lock"],
        root=root, work=work, log=work / "cpu-test-analysis.log")
    run([command, "pip", "install", "--python", python, "--no-index", "--no-deps", root / manifest["closure"]["wheel"]],
        root=root, work=work, log=work / "cpu-test-wheel.log")
    names = ["test_local4b_tasks_and_torch.py", "test_local4a_exploration_learning.py", "test_offline_readiness.py"]
    summary, output = pytest_checks(root, work, python, names, "cpu-advanced", report_dir, allow_skips=False)
    emit({"junit": summary, "scripts": names, "raw_junit": output.name,
          "scope": "eight built-in CPU tasks, ModelGraph, export, exploration/learning; no external pretrained weights",
          "harness_extras": "pytest/httpx and UMAP added only to disposable test environment after the original CPU profile check"})
