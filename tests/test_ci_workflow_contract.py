"""Structural contract tests for .github/workflows/ci.yml and scripts/run_browser_suite.py (#106, #109)."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import re
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import run_browser_suite as rbs  # noqa: E402


def test_ci_workflow_references_valid_scripts_and_pinned_actions():
    ci_path = ROOT / ".github" / "workflows" / "ci.yml"
    text = ci_path.read_text(encoding="utf-8")
    assert "\t" not in text, "YAML files must not contain literal tab characters"

    for required_job in (
        "  build:",
        "  browser-local-regressions:",
        "  browser-account-regressions:",
        "  torch-cpu-and-umap:",
        "  cross-browser-firefox-webkit:",
        "  docker-cpu-worker:",
    ):
        assert required_job in text, required_job

    # All external actions must stay SHA-pinned.
    uses_lines = re.findall(r"uses:\s*([^\s#]+)", text)
    assert uses_lines
    for ref in uses_lines:
        assert re.fullmatch(r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+@[0-9a-f]{40}", ref), (
            f"GitHub Action must be pinned to a 40-char commit SHA: {ref}"
        )

    # Every referenced tests/ or scripts/ file path in CI must exist on disk.
    paths = set(re.findall(r"(?:tests|scripts|packaging)/[A-Za-z0-9_./-]+\.(?:py|sh)", text))
    assert "scripts/run_browser_suite.py" in paths
    assert "packaging/worker/build.sh" in paths
    for rel in sorted(paths):
        assert (ROOT / rel).is_file(), f"CI references missing script: {rel}"


def test_run_browser_suite_redacts_secrets_and_propagates_failures(tmp_path, monkeypatch):
    monkeypatch.setattr(rbs, "probe_browser_version", lambda _b, _c=None: "test-1.0")
    monkeypatch.setattr(rbs, "resolve_commit_sha", lambda: "abc123def456")
    monkeypatch.setattr(rbs, "resolve_build_id", lambda _py: "0.0.1b1+deadbeefcafe")

    ok_script = tmp_path / "ok_script.py"
    fail_script = tmp_path / "fail_script.py"
    ok_script.write_text(
        "import sys, pathlib\n"
        "target = pathlib.Path(sys.argv[sys.argv.index('--python') + 1])\n"
        "assert target.is_absolute() and target.parent.name == 'venv-bin'\n"
        "print('PASS smoke ok')\n", encoding="utf-8",
    )
    fail_script.write_text(
        "import sys\n"
        "print('cookie neuro_session=topsecretvalue token=leakme user@example.org C:\\\\Users\\\\alice\\\\data')\n"
        "sys.exit(2)\n",
        encoding="utf-8",
    )

    monkeypatch.setattr(rbs, "ROOT", tmp_path)
    report_path = tmp_path / "report.json"
    summary_path = tmp_path / "summary.md"
    monkeypatch.setenv("GITHUB_STEP_SUMMARY", str(summary_path))

    rc = rbs.run_suite(
        argparse.Namespace(
            python="venv-bin/python",
            browser="chromium",
            chromium=None,
            suite="unit-check",
            report=str(report_path),
            timeout=30,
            note="Test scope note",
            scripts=["ok_script.py", "fail_script.py"],
        )
    )
    assert rc == 1
    report = json.loads(report_path.read_text(encoding="utf-8"))
    assert report["passed"] == 1
    assert report["failed"] == 1
    assert report["browser_version"] == "test-1.0"
    assert report["commit_sha"] == "abc123def456"
    assert report["build_id"] == "0.0.1b1+deadbeefcafe"

    raw = report_path.read_text(encoding="utf-8") + summary_path.read_text(encoding="utf-8")
    for leaked in ("topsecretvalue", "leakme", "user@example.org", "Users\\alice"):
        assert leaked not in raw
    assert "<redacted>" in raw and "<email>" in raw and "<home>" in raw


def test_failure_keeps_browser_step_without_dumping_accessibility_tree():
    output = '  File "/home/dev/tests/browser/local_4a_e2e.py", line 71, in reload\n'
    output += "internal frame\n" * 40 + "AssertionError: missing run\n"
    output += "Aria snapshot:\n" + "private page data\n" * 50
    lines = rbs._tail_lines(output)
    assert "local_4a_e2e.py" in lines[0] and "/home/dev" not in lines[0]
    assert lines[-1] == "AssertionError: missing run"
    assert len(lines) <= 25
