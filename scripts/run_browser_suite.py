"""Run a list of Playwright regression scripts and emit a redacted JSON + Markdown summary report."""

from __future__ import annotations

import argparse
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import platform
import re
import subprocess
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
_TOKEN_RE = re.compile(
    r"(?i)(neuro_(?:session|auth)=|x-neurostudio\s*:\s*|bearer\s+|(?:password|token|csrf|secret)[\"']?\s*[:=]\s*[\"']?)[^\s;\"',}]+"
)
_EMAIL_RE = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
_HOME_RE = re.compile(r"(?:[A-Za-z]:\\Users\\[^\\\s]+|/(?:home|Users)/[^/\s]+)")


def redact_text(text: str) -> str:
    cleaned = _HOME_RE.sub("<home>", text)
    cleaned = _TOKEN_RE.sub(lambda m: f"{m.group(1)}<redacted>", cleaned)
    cleaned = _EMAIL_RE.sub("<email>", cleaned)
    return cleaned


def probe_browser_version(browser_name: str, chromium_path: str | None = None) -> str:
    from playwright.sync_api import sync_playwright

    with sync_playwright() as pw:
        launcher = getattr(pw, browser_name)
        kwargs = {"executable_path": chromium_path} if chromium_path and browser_name == "chromium" else {}
        browser = launcher.launch(**kwargs)
        try:
            version = str(browser.version)
        finally:
            browser.close()
    if not version:
        raise RuntimeError(f"Playwright {browser_name} reported an empty version.")
    return version


def resolve_commit_sha() -> str:
    if sha := os.environ.get("GITHUB_SHA"):
        return sha[:12]
    try:
        out = subprocess.check_output(
            ["git", "rev-parse", "--short=12", "HEAD"],
            cwd=ROOT,
            text=True,
            stderr=subprocess.DEVNULL,
            timeout=5,
        ).strip()
        if out:
            return out
    except (OSError, subprocess.SubprocessError):
        pass
    return "unknown"


def resolve_build_id(python_exe: str) -> str:
    try:
        out = subprocess.check_output(
            [python_exe, "-c", "import json; from neurostudio.build_info import get_build_info; print(get_build_info()['build_id'])"],
            cwd=ROOT,
            text=True,
            stderr=subprocess.DEVNULL,
            timeout=15,
        ).strip()
        if out:
            return out
    except (OSError, subprocess.SubprocessError):
        pass
    return "unknown"


def _tail_lines(output: str, max_lines: int = 25) -> list[str]:
    # A long accessibility snapshot can hide the assertion and expose page contents.
    output = output.partition("Aria snapshot:")[0]
    lines = [redact_text(line.rstrip()) for line in output.splitlines() if line.strip()]
    if len(lines) <= max_lines:
        return lines
    frames = [line for line in lines if 'File "' in line and "tests/browser/" in line.replace("\\", "/")]
    return frames[-3:] + lines[-(max_lines - 3):] if frames else lines[-max_lines:]


def format_markdown_summary(report: dict) -> str:
    lines = [
        f"### Browser Suite: `{report['suite']}`",
        "",
        f"- **OS:** `{report['os']}`",
        f"- **Commit:** `{report['commit_sha']}` | **Build ID:** `{report['build_id']}`",
        f"- **Engine:** `{report['browser']}` `{report['browser_version']}`",
        f"- **Totals:** {report['passed']} passed, {report['failed']} failed, {report['skipped']} skipped ({report['duration_seconds']:.1f}s)",
    ]
    if report.get("note"):
        lines.append(f"- **Scope note:** {report['note']}")
    lines.extend(
        [
            "",
            "| Script | Status | Duration (s) |",
            "|---|---|---:|",
        ]
    )
    for row in report["results"]:
        lines.append(f"| `{row['script']}` | `{row['status']}` | {row['duration_seconds']:.2f} |")
    lines.append("")
    return "\n".join(lines)


def run_suite(args: argparse.Namespace) -> int:
    for script_str in args.scripts:
        script_path = ROOT / script_str
        if not script_path.is_file():
            raise FileNotFoundError(f"Browser suite script not found: {script_path}")

    browser_version = probe_browser_version(args.browser, args.chromium)
    commit_sha = resolve_commit_sha()
    # Studios change cwd to a temporary workspace. Preserve the venv symlink.
    python_exe = os.path.abspath(ROOT / args.python)
    build_id = resolve_build_id(python_exe)
    suite_start = time.monotonic()
    results: list[dict] = []

    env = {**os.environ, "PYTHONUTF8": "1", "PYTHONIOENCODING": "utf-8"}
    for script_str in args.scripts:
        script_path = ROOT / script_str
        cmd = [sys.executable, "-u", str(script_path), "--python", python_exe, "--browser", args.browser]
        if args.chromium and args.browser == "chromium":
            cmd.extend(["--chromium", args.chromium])

        print(f"=== [{args.browser} {browser_version}] Running {script_str} ===", flush=True)
        started = time.monotonic()
        try:
            proc = subprocess.run(
                cmd,
                cwd=ROOT,
                env=env,
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=args.timeout,
            )
            duration = round(time.monotonic() - started, 2)
            combined = (proc.stdout or "") + ("\n" + proc.stderr if proc.stderr else "")
            if proc.returncode == 0:
                for line in combined.splitlines():
                    print(redact_text(line), flush=True)
                results.append(
                    {
                        "script": script_str,
                        "status": "passed",
                        "exit_code": 0,
                        "duration_seconds": duration,
                        "error_tail": [],
                    }
                )
            else:
                tail = _tail_lines(combined)
                for line in tail:
                    print(line, flush=True)
                results.append(
                    {
                        "script": script_str,
                        "status": "failed",
                        "exit_code": proc.returncode,
                        "duration_seconds": duration,
                        "error_tail": tail,
                    }
                )
        except subprocess.TimeoutExpired as exc:
            duration = round(time.monotonic() - started, 2)
            out_txt = exc.stdout.decode("utf-8", "replace") if isinstance(exc.stdout, bytes) else exc.stdout or ""
            err_txt = exc.stderr.decode("utf-8", "replace") if isinstance(exc.stderr, bytes) else exc.stderr or ""
            tail = _tail_lines(out_txt + "\n" + err_txt)
            tail.append(f"TIMEOUT after {args.timeout}s")
            results.append(
                {
                    "script": script_str,
                    "status": "failed",
                    "exit_code": 124,
                    "duration_seconds": duration,
                    "error_tail": tail,
                }
            )

    passed = sum(1 for r in results if r["status"] == "passed")
    failed = sum(1 for r in results if r["status"] == "failed")
    report = {
        "schema": "neurostudio-browser-report-v1",
        "generated_at": datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
        "suite": args.suite,
        "os": platform.platform(),
        "commit_sha": commit_sha,
        "build_id": build_id,
        "browser": args.browser,
        "browser_version": browser_version,
        "passed": passed,
        "failed": failed,
        "skipped": 0,
        "duration_seconds": round(time.monotonic() - suite_start, 2),
        "note": args.note or None,
        "results": results,
    }

    if args.report:
        report_path = Path(args.report)
        report_path.parent.mkdir(parents=True, exist_ok=True)
        report_path.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    summary_md = format_markdown_summary(report)
    if summary_file := os.environ.get("GITHUB_STEP_SUMMARY"):
        with Path(summary_file).open("a", encoding="utf-8") as handle:
            handle.write(summary_md)

    print(summary_md, flush=True)
    return 0 if failed == 0 and passed == len(results) else 1


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--python", required=True, help="Target neurostudio Python executable")
    parser.add_argument("--browser", default="chromium", choices=["chromium", "firefox", "webkit"])
    parser.add_argument("--chromium", help="Optional system Chromium executable path")
    parser.add_argument("--suite", default="browser-suite")
    parser.add_argument("--report", help="Write redacted JSON summary report to this path")
    parser.add_argument("--timeout", type=int, default=420)
    parser.add_argument("--note", default="")
    parser.add_argument("scripts", nargs="+", help="Relative script paths under tests/browser/")
    raise SystemExit(run_suite(parser.parse_args()))


if __name__ == "__main__":
    main()
