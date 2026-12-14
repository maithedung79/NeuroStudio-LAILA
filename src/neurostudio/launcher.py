from __future__ import annotations
import argparse
import os
from pathlib import Path
import socket
import threading
import time
import webbrowser
from .util import data_home, read_json


def main():
    parser = argparse.ArgumentParser(
        description="Neuro Studio — local visual ML studio"
    )
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument("--no-browser", action="store_true")
    parser.add_argument(
        "--production",
        action="store_true",
        help="Linux HTTPS service with verified email and an independent CPU broker",
    )
    parser.add_argument("--data-dir", type=Path)
    parser.add_argument(
        "--local",
        action="store_true",
        help="Open legacy local data and machine maintenance on loopback only",
    )
    parser.add_argument("--host", choices=("127.0.0.1", "0.0.0.0"), default="127.0.0.1")
    parser.add_argument(
        "--trusted-origin",
        default=os.environ.get("NEUROSTUDIO_TRUSTED_ORIGIN"),
        help="Exact external HTTPS origin of the private reverse proxy",
    )
    worker = parser.add_mutually_exclusive_group()
    worker.add_argument(
        "--worker-image",
        help="Local Docker image for isolated tabular CPU workers on Linux",
    )
    worker.add_argument(
        "--worker-socket",
        type=Path,
        help="Unix socket of the separate Linux CPU broker",
    )
    args = parser.parse_args()
    if args.worker_socket is not None and (args.local or os.name == "nt"):
        parser.error("--worker-socket requires account mode on Linux")
    if args.worker_image is not None and (args.local or not args.worker_image.strip()):
        parser.error("--worker-image requires account mode and a local image name")
    if args.local and (args.host != "127.0.0.1" or args.trusted_origin):
        parser.error("--local only supports loopback without --trusted-origin")
    if args.host != "127.0.0.1" and not args.trusted_origin:
        parser.error("A private HTTPS --trusted-origin is required with --host 0.0.0.0")
    if args.production and (
        args.local
        or args.host != "127.0.0.1"
        or not args.worker_socket
        or not args.trusted_origin
    ):
        parser.error(
            "--production requires loopback, --trusted-origin and --worker-socket"
        )
    root = (args.data_dir or data_home()).resolve()
    root.mkdir(mode=0o700, parents=True, exist_ok=True)
    lock = open(root / "workspace.lock", "a+b")
    try:
        if os.name == "nt":
            import msvcrt

            lock.seek(0)
            lock.write(b"0")
            lock.flush()
            lock.seek(0)
            msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 1)
        else:
            import fcntl

            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        print(
            "Neuro Studio đang chạy với thư mục này. Mở cửa sổ đang có hoặc chọn --data-dir khác."
        )
        return
    from .api import create_app
    import uvicorn

    engine = read_json(root / "engine.json", {}).get("python")
    if engine and not Path(engine).exists():
        engine = None
    try:
        app = create_app(
            root,
            os.environ.get("NEUROSTUDIO_ENGINE_PYTHON") or engine,
            accounts=not args.local,
            production=args.production,
            worker_image=args.worker_image,
            worker_socket=args.worker_socket,
            trusted_origin=args.trusted_origin,
        )
    except ValueError as error:
        parser.error(str(error))
    sock = socket.socket()
    sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    try:
        sock.bind((args.host, args.port))
    except OSError:
        if args.trusted_origin:
            raise
        sock.bind((args.host, 0))
    sock.listen(128)
    port = sock.getsockname()[1]
    url = args.trusted_origin or f"http://127.0.0.1:{port}"
    print(
        f"Neuro Studio: {url}\nDữ liệu: {root}\nĐóng tab vẫn tiếp tục train. Ctrl+C dừng ứng dụng và worker có kiểm soát.",
        flush=True,
    )
    if not args.no_browser and not args.trusted_origin:

        def open_when_ready():
            import urllib.request

            for _ in range(50):
                try:
                    urllib.request.urlopen(url, timeout=1)
                    webbrowser.open(url)
                    return
                except Exception:
                    time.sleep(0.2)

        threading.Thread(target=open_when_ready, daemon=True).start()
    try:
        uvicorn.Server(
            uvicorn.Config(
                app,
                host=args.host,
                port=port,
                log_level="info",
                access_log=not args.production,
            )
        ).run(sockets=[sock])
    except KeyboardInterrupt:
        print(
            "Neuro Studio đã dừng. Dự án và checkpoint đã lưu được giữ lại.", flush=True
        )
    finally:
        lock.close()
        sock.close()


if __name__ == "__main__":
    main()
