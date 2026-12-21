"""Run the actual delivered one-shot kit, then verify reports and automatic deletion."""
import argparse
import json
import os
from pathlib import Path
import subprocess
from zipfile import ZipFile


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    args = parser.parse_args()
    root = args.directory.resolve()
    # This user file is deliberately unlisted: cleanup must preserve it.
    sentinel = root / "user-file-do-not-delete.txt"
    sentinel.write_text("keep", encoding="utf-8")
    report_root = root / "Reports"
    report_root.mkdir(exist_ok=True)
    older = report_root / "previous-report.zip"
    with ZipFile(older, "w") as archive:
        archive.writestr("report.json", '{"kind":"prior unfinished report fixture; must remain unchanged"}')
    original_report = older.read_bytes()
    (report_root / ".pending-launcher-report.json").write_text(json.dumps({"archive": older.name}), encoding="utf-8")
    command = (["cmd.exe", "/d", "/c", "call", "Run-Local-Acceptance.bat", "--automated-only"]
               if os.name == "nt" else ["bash", "Run-Local-Acceptance.sh", "--automated-only"])
    env = dict(os.environ, LAILA_LOCAL_TEST_NO_PAUSE="1")
    result = subprocess.run(command, cwd=root, env=env, timeout=5100)
    reports = list((root / "Reports").glob("*/report.json"))
    assert len(reports) == 1, reports
    report = json.loads(reports[0].read_text(encoding="utf-8"))
    print(json.dumps(report, ensure_ascii=False, indent=2), flush=True)
    residue = [p.relative_to(root).as_posix() for p in root.rglob("*")
               if p.is_file() and not p.is_relative_to(root / "Reports") and p != sentinel]
    if residue:
        value = {"count": len(residue), "paths": residue[:100]}
        (reports[0].parent / "kit-residue.json").write_text(json.dumps(value, ensure_ascii=False, indent=2), encoding="utf-8")
        print("Unexpected kit residue: " + json.dumps(value, ensure_ascii=False), flush=True)
    assert result.returncode == 0, result.returncode
    assert report["automated_status"] == "PASSED"
    expected = {"tabular", "analysis", "cpu", "side-by-side-upgrade-rollback", "test-runtime", "source-install",
                "wheel-install", "cpu-advanced", "signed-cli-upgrade", "upgrade-faults", "browser-local"}
    assert {c["id"] for c in report["cases"]} == expected
    assert all(c["status"] == "PASSED" for c in report["cases"])
    assert report["status"] == "NEEDS_MANUAL_REVIEW" and report["manual"] is None
    assert report["network"]["physical_disconnect"] == "not_observed"
    assert report["cleanup"]["test_data_deleted"] is True
    assert report["bundles"]["tabular"]["build"]["build_id"] != report["bundles"]["previous"]["build"]["build_id"]
    receipt = json.loads((root / "Reports/cleanup.json").read_text(encoding="utf-8-sig"))
    assert receipt["sealed_files_deleted"] is True, receipt
    assert sentinel.read_text() == "keep"
    assert older.read_bytes() == original_report, "Cleanup modified a previous report"
    assert not (report_root / ".pending-launcher-report.json").exists()
    assert {p.name for p in root.iterdir()} == {"Reports", sentinel.name}, list(root.iterdir())
    archives = [path for path in (root / "Reports").glob("*.zip") if path != older]
    assert len(archives) == 1
    with ZipFile(archives[0]) as archive:
        assert json.loads(archive.read("launcher-cleanup.json").decode("utf-8-sig"))["sealed_files_deleted"] is True
        assert not any(name.endswith((".csv", ".db", ".whl")) for name in archive.namelist())
    print("PASS actual final launcher: source/wheel/three ZIP profiles/CPU tasks/real CLI upgrade/faults/browser, honest manual gaps and cleanup")


if __name__ == "__main__":
    main()
