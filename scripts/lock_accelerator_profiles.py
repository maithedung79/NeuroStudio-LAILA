"""Regenerate native ROCm/XPU/Metal locks using trusted upstream indexes.

CUDA/legacy CUDA and CPU keep their existing locks. No wheel is installed into
the running app. All transitive requirements are pinned with hashes by uv.
"""

import argparse
import html
from pathlib import Path
import re
import subprocess
from tempfile import TemporaryDirectory
from urllib.parse import unquote, urljoin, urlsplit
from urllib.request import urlopen

from packaging.utils import parse_wheel_filename
from packaging.version import Version


ROOT = Path(__file__).resolve().parents[1]
PROFILES = {
    "rocm": ("x86_64-manylinux_2_28", "https://download.pytorch.org/whl/rocm6.4", "2.8.0+rocm6.4", "0.23.0+rocm6.4"),
    "xpu": ("x86_64-manylinux_2_28", "https://download.pytorch.org/whl/xpu", "2.8.0+xpu", "0.23.0+xpu"),
    "mps": ("aarch64-apple-darwin", None, "2.8.0", "0.23.0"),
}


def wheel_requirement(index, name, version, *, windows=False):
    """Bind PyTorch-only packages to their official wheel; all other deps use PyPI."""
    with urlopen(index + "/" + name + "/", timeout=30) as response:
        page = response.read(4 * 1024**2).decode()
    for href in re.findall(r'href=[\"\']([^\"\']+)', page):
        url = urljoin(index + "/", html.unescape(href))
        if urlsplit(url).scheme != "https" or urlsplit(url).hostname not in {"download.pytorch.org", "download-r2.pytorch.org"}:
            continue
        filename = unquote(Path(urlsplit(url).path).name)
        try:
            package, found, _, tags = parse_wheel_filename(filename)
        except ValueError:
            continue
        if package == name and found == Version(version) and any(tag.interpreter in {"cp312", "py3"} and (tag.platform=='win_amd64' if windows else "x86_64" in tag.platform and "linux" in tag.platform) for tag in tags):
            if not urlsplit(url).fragment.startswith("sha256="):
                raise RuntimeError("Upstream wheel is missing its digest")
            return name + " @ " + url
    raise RuntimeError(f"No trusted CPython 3.12 Linux wheel: {name}=={version}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("profile", choices=PROFILES)
    parser.add_argument("--windows", action="store_true", help="Generate the Windows Intel XPU lock")
    args = parser.parse_args()
    platform, index, torch, vision = PROFILES[args.profile]
    if args.windows:
        if args.profile!='xpu':
            parser.error('--windows is supported only for xpu')
        platform='x86_64-pc-windows-msvc'
    folder = ROOT / "src/neurostudio"
    with TemporaryDirectory(dir=ROOT, prefix=".gpu-lock-") as temp:
        requirements = Path(temp) / "requirements.in"
        packages = [("torch", torch), ("torchvision", vision)]
        if index:
            packages.append(("pytorch-triton-" + args.profile, "3.4.0"))
        requirements.write_text(f"-r {folder/'core-runtime.lock'}\n-r {folder/'engine-base.lock'}\n" +
            "\n".join(wheel_requirement(index, name, version,windows=args.windows) if index else name + "==" + version for name, version in packages) + "\n")
        suffix='xpu-windows' if args.windows else args.profile
        output = folder / f"torch-{suffix}.lock"
        command = ["uv", "pip", "compile", "--python-version", "3.12", "--python-platform", platform,
                   "--generate-hashes", "--no-header", "--no-annotate", "--emit-index-url", str(requirements), "-o", str(output)]
        subprocess.run(command, check=True)


if __name__ == "__main__":
    main()
