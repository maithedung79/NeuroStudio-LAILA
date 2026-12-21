"""Read-only network/OS observations; never disconnect the user's machine."""
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import platform
import subprocess


def distribution():
    if os.name == "nt":
        return {"id": "windows", "version": platform.version()}
    try:
        data = platform.freedesktop_os_release()
        return {key: str(data.get(source, ""))[:160] for key, source in
                (("id", "ID"), ("version", "VERSION_ID"), ("name", "PRETTY_NAME"))}
    except OSError:
        return {"id": "unknown", "version": ""}


def snapshot():
    result = {"at": datetime.now(timezone.utc).isoformat(), "method": "read-only-interface-state",
              "supported": False, "non_loopback_up": None}
    try:
        if os.name == "nt":
            ps = Path(os.environ.get("SystemRoot", r"C:\Windows")) / "System32/WindowsPowerShell/v1.0/powershell.exe"
            script = ("$n=@([Net.NetworkInformation.NetworkInterface]::GetAllNetworkInterfaces() | "
                      "Where-Object { $_.NetworkInterfaceType -ne 'Loopback' -and $_.OperationalStatus -eq 'Up' });"
                      "@{non_loopback_up=$n.Count} | ConvertTo-Json -Compress")
            value = json.loads(subprocess.check_output([str(ps), "-NoProfile", "-Command", script], timeout=20))
            result.update(supported=True, non_loopback_up=int(value["non_loopback_up"]))
        else:
            count = 0
            for interface in Path("/sys/class/net").iterdir():
                if int((interface / "type").read_text().strip()) == 772:
                    continue
                flags = int((interface / "flags").read_text().strip(), 16)
                if flags & 1 and (interface / "operstate").read_text().strip() != "down":
                    count += 1
            result.update(supported=True, non_loopback_up=count)
    except (OSError, ValueError, subprocess.SubprocessError):
        result["error"] = "Interface observation unavailable; no offline claim inferred"
    return result


def observe_start(*, interactive):
    result = {"dependency_install": "offline-no-index-fresh-cache", "physical_disconnect": "not_observed",
              "operator_confirmation": "not_observed", "before": snapshot()}
    if interactive:
        print("\nOFFLINE TEST: turn off Wi-Fi/unplug network BEFORE continuing. Do not change a remote server's network.", flush=True)
        print("Type OFFLINE after disconnecting, or SKIP to record this criterion as not tested.", flush=True)
        while True:
            answer = input("OFFLINE / SKIP: ").strip().upper()
            if answer in {"OFFLINE", "SKIP"}:
                break
        result["operator_confirmation"] = "disconnected_before_tests" if answer == "OFFLINE" else "not_observed"
        result["before"] = snapshot()
        if answer == "OFFLINE":
            result["physical_disconnect"] = "operator_confirmed"
            if result["before"]["non_loopback_up"]:
                print("Some non-loopback interfaces are still up. This observation stays in the report for review.", flush=True)
    return result
