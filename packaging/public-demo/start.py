"""Small, account-based CPU demo; public HTTPS is terminated by the host."""

import os
from pathlib import Path
from urllib.parse import urlsplit

from neurostudio import body_limit
from neurostudio.auth.bootstrap import parse_origin
from neurostudio.launcher import main


def arguments(environ):
    origin = environ.get("NEUROSTUDIO_TRUSTED_ORIGIN")
    if not origin:
        hostname = environ.get("RAILWAY_PUBLIC_DOMAIN") or environ.get(
            "RENDER_EXTERNAL_HOSTNAME"
        )
        if not hostname or any(c in hostname for c in "/:@?#\\"):
            raise ValueError("A public HTTPS hostname is required before starting the demo.")
        origin = "https://" + hostname
    parsed = parse_origin(origin)
    if parsed is None or urlsplit(parsed.geturl()).hostname in {"localhost", "127.0.0.1", "::1"}:
        raise ValueError("The public demo requires its exact external HTTPS origin.")
    port = int(environ.get("PORT", "8080"))
    if not 1 <= port <= 65535:
        raise ValueError("PORT must be between 1 and 65535.")
    root = Path(environ.get("LAILA_DEMO_DATA_DIR", "/app/data"))
    if not root.is_absolute():
        raise ValueError("LAILA_DEMO_DATA_DIR must be absolute.")
    return ["--host", "0.0.0.0", "--port", str(port), "--no-browser",
            "--trusted-origin", parsed.geturl(), "--data-dir", str(root)]


if __name__ == "__main__":
    # Keep the existing body counter, including streamed/multipart input checks.
    # The deployment only lowers the normal app ceiling; auth keeps its 16 KiB cap.
    body_limit.API_LIMIT = 2 * 1024**2
    main(arguments(os.environ))
