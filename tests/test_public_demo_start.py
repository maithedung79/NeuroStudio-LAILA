"""Deployment startup must preserve exact HTTPS origin and account mode."""

import importlib.util
from pathlib import Path
import sys

import pytest

pytestmark = pytest.mark.skipif(sys.platform != "linux", reason="Linux Docker deployment entrypoint")

PATH = Path(__file__).resolve().parents[1] / "packaging/public-demo/start.py"
SPEC = importlib.util.spec_from_file_location("public_demo_start", PATH)
MODULE = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(MODULE)


def test_railway_startup_uses_public_https_without_local_or_production_bypass():
    args = MODULE.arguments({"RAILWAY_PUBLIC_DOMAIN": "laila-demo.up.railway.app", "PORT": "4321"})
    assert args[args.index("--trusted-origin") + 1] == "https://laila-demo.up.railway.app"
    assert args[args.index("--port") + 1] == "4321"
    assert args[args.index("--host") + 1] == "0.0.0.0"
    assert "--local" not in args and "--production" not in args


@pytest.mark.parametrize("environ", [
    {},
    {"RAILWAY_PUBLIC_DOMAIN": "example.org/other"},
    {"RAILWAY_PUBLIC_DOMAIN": "user@example.org"},
    {"NEUROSTUDIO_TRUSTED_ORIGIN": "http://example.org"},
    {"NEUROSTUDIO_TRUSTED_ORIGIN": "https://*.example.org"},
    {"NEUROSTUDIO_TRUSTED_ORIGIN": "https://127.0.0.1"},
    {"NEUROSTUDIO_TRUSTED_ORIGIN": "https://example.org/path"},
    {"RAILWAY_PUBLIC_DOMAIN": "example.org", "PORT": "0"},
    {"RAILWAY_PUBLIC_DOMAIN": "example.org", "PORT": "65536"},
    {"RAILWAY_PUBLIC_DOMAIN": "example.org", "LAILA_DEMO_DATA_DIR": "relative"},
])
def test_invalid_public_configuration_stops_instead_of_relaxing_guards(environ):
    with pytest.raises(ValueError):
        MODULE.arguments(environ)
