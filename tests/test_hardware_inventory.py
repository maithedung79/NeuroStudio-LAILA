"""Inventory fixtures validate selection, not GPU hardware compatibility."""
import json
import subprocess
from types import SimpleNamespace

import pytest

from neurostudio import hardware


@pytest.mark.parametrize("entries,expected", [
    ([{"Name": "AMD", "PNPDeviceID": "PCI\\VEN_1002"},
      {"Name": "Intel", "PNPDeviceID": "PCI\\VEN_8086"}], "xpu"),
    ([{"Name": "AMD", "PNPDeviceID": "PCI\\VEN_1002"}], "cpu"),
    ([{"Name": "Intel", "PNPDeviceID": "PCI\\VEN_8086"}], "xpu"),
])
def test_windows_unsupported_rocm_does_not_hide_supported_xpu(monkeypatch, entries, expected):
    monkeypatch.setattr(hardware.sys, "platform", "win32")
    def run(command, **kwargs):
        if command[0] == "nvidia-smi":
            raise FileNotFoundError
        return SimpleNamespace(stdout=json.dumps(entries))
    monkeypatch.setattr(hardware.subprocess, "run", run)
    result = hardware.hardware_inventory()
    assert result["recommended_profile"] == expected
    assert bool(result["error"]) == (expected == "cpu")


def test_empty_nvidia_inventory_still_discovers_linux_drm(monkeypatch, tmp_path):
    device = tmp_path / "card0" / "device"
    device.mkdir(parents=True)
    (device / "vendor").write_text("0x8086")
    monkeypatch.setattr(hardware.sys, "platform", "linux")
    monkeypatch.setattr(hardware.Path, "glob", lambda self, pattern: [device])
    monkeypatch.setattr(hardware.subprocess, "run", lambda *a, **k: SimpleNamespace(stdout=""))
    result = hardware.hardware_inventory()
    assert result["recommended_profile"] == "xpu"
    assert result["gpus"][0]["backend"] == "xpu"


def test_nvidia_runtime_inventory_still_picks_legacy_for_older_driver(monkeypatch):
    monkeypatch.setattr(hardware.subprocess, "run", lambda *a, **k: SimpleNamespace(stdout="0, NVIDIA fixture, 4096, 550.1, 7.5\n"))
    assert hardware.hardware_inventory()["recommended_profile"] == "cuda-legacy"
    def missing(*a, **k):
        raise subprocess.TimeoutExpired("nvidia-smi", 5)
    monkeypatch.setattr(hardware.subprocess, "run", missing)
    monkeypatch.setattr(hardware.sys, "platform", "darwin")
    monkeypatch.setattr(hardware.platform, "machine", lambda: "arm64")
    assert hardware.hardware_inventory()["recommended_profile"] == "mps"
