"""Disposable loopback HTTPS proxy and TLS SMTP inbox for release tests.

No real DNS, provider or user account. The inbox accepts only example.org
recipients, has no delivery facility and never writes the message to disk.
"""

from contextlib import contextmanager
from email import policy
from email.parser import BytesParser
import os
from pathlib import Path
from queue import Queue
import re
import socket
from socketserver import StreamRequestHandler, ThreadingTCPServer
import ssl
import subprocess
import threading
import time
from urllib.error import URLError
from urllib.request import urlopen


ROOT = Path(__file__).resolve().parents[2]


def unused_port():
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


class InboxHandler(StreamRequestHandler):
    def handle(self):
        self.connection.settimeout(8)
        self.wfile.write(b"220 localhost LAILA test inbox\r\n")
        while line := self.rfile.readline(4096):
            command = line.strip().split(b" ", 1)[0].upper()
            if command in (b"EHLO", b"HELO"):
                self.wfile.write(b"250-localhost\r\n250 STARTTLS\r\n")
            elif command == b"STARTTLS":
                self.wfile.write(b"220 ready\r\n")
                self.connection = self.server.context.wrap_socket(
                    self.connection, server_side=True
                )
                self.rfile = self.connection.makefile("rb")
                self.wfile = self.connection.makefile("wb", buffering=0)
            elif command == b"QUIT":
                self.wfile.write(b"221 bye\r\n")
                break
            elif not isinstance(self.connection, ssl.SSLSocket):
                self.wfile.write(b"530 TLS required\r\n")
            elif command == b"RCPT" and not line.lower().strip().endswith(
                b"@example.org>"
            ):
                self.wfile.write(b"550 example.org only\r\n")
            elif command in (b"MAIL", b"RCPT"):
                self.wfile.write(b"250 ok\r\n")
            elif command == b"DATA":
                self.wfile.write(b"354 message\r\n")
                payload = bytearray()
                while (line := self.rfile.readline(4096)) and line != b".\r\n":
                    payload.extend(line)
                    if len(payload) > 65536:
                        return
                self.server.messages.put(
                    BytesParser(policy=policy.default).parsebytes(bytes(payload))
                )
                self.wfile.write(b"250 received\r\n")
            else:
                self.wfile.write(b"500 unsupported\r\n")


class Inbox(ThreadingTCPServer):
    daemon_threads = True

    def __init__(self, cert, key, mode):
        self.messages = Queue()
        self.context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        self.context.load_cert_chain(cert, key)
        super().__init__(("127.0.0.1", 0), InboxHandler)
        if mode == "ssl":
            self.socket = self.context.wrap_socket(self.socket, server_side=True)

    def link(self, origin, purpose, recipient):
        msg = self.messages.get(timeout=15)
        assert str(msg["To"]) == recipient
        assert purpose in {"verify", "reset", "change"}
        match = re.search(
            re.escape(origin + "/#" + purpose + "=") + r"[a-zA-Z0-9_-]{43}",
            msg.get_content(),
        )
        assert match, "Mail did not contain the configured origin and purpose"
        return match.group()


@contextmanager
def process(command, folder, env, log_name):
    with (folder / log_name).open("ab") as log:
        proc = subprocess.Popen(command, cwd=folder, env=env, stdout=log, stderr=log)
        try:
            yield proc
        finally:
            if proc.poll() is None:
                proc.terminate()
                try:
                    proc.wait(timeout=12)
                except subprocess.TimeoutExpired:
                    proc.kill()
                    proc.wait()


def certificate(folder):
    cert, key = folder / "local.crt", folder / "local.key"
    subprocess.run(
        [
            "openssl",
            "req",
            "-x509",
            "-newkey",
            "rsa:2048",
            "-sha256",
            "-nodes",
            "-days",
            "1",
            "-keyout",
            str(key),
            "-out",
            str(cert),
            "-subj",
            "/CN=localhost",
            "-addext",
            "subjectAltName=DNS:localhost,IP:127.0.0.1",
        ],
        check=True,
        stderr=subprocess.DEVNULL,
    )
    return cert, key


@contextmanager
def https_studio(
    folder,
    python,
    nginx,
    *,
    mode="starttls",
    worker_socket=None,
    production=False,
    limits=None,
):
    cert, key = certificate(folder)
    backend = unused_port()
    frontend = unused_port()
    while backend == frontend:
        frontend = unused_port()
    origin = f"https://127.0.0.1:{frontend}"
    site = (ROOT / "docs" / "nginx-private.conf").read_text()
    site = (
        site.replace("studio.example.org", "127.0.0.1")
        .replace("127.0.0.1:8443", f"127.0.0.1:{frontend}")
        .replace("127.0.0.1:8765", f"127.0.0.1:{backend}")
        .replace("/etc/neurostudio/fullchain.pem", str(cert))
        .replace("/etc/neurostudio/privkey.pem", str(key))
    )
    config = folder / "nginx.conf"
    config.write_text(f"""pid {folder}/nginx.pid;
error_log {folder}/nginx-error.log warn;
events {{ worker_connections 1024; }}
http {{
    access_log off;
    client_body_temp_path {folder}/body;
    proxy_temp_path {folder}/proxy;
    fastcgi_temp_path {folder}/fastcgi;
    uwsgi_temp_path {folder}/uwsgi;
    scgi_temp_path {folder}/scgi;
    {site}
}}
""")
    proxy = [nginx, "-p", str(folder), "-c", str(config), "-e", "stderr"]
    subprocess.run([*proxy, "-t"], check=True)
    with Inbox(cert, key, mode) as inbox:
        thread = threading.Thread(target=inbox.serve_forever, daemon=True)
        thread.start()
        env = {
            k: v
            for k, v in os.environ.items()
            if not k.startswith("NEUROSTUDIO_") and k != "PYTHONPATH"
        }
        env.update(
            NEUROSTUDIO_SMTP_HOST="127.0.0.1",
            NEUROSTUDIO_SMTP_PORT=str(inbox.server_address[1]),
            NEUROSTUDIO_SMTP_FROM="noreply@example.org",
            NEUROSTUDIO_SMTP_SECURITY=mode,
            NEUROSTUDIO_SMTP_CA_FILE=str(cert),
            **(limits or {}),
        )
        cmd = [
            python,
            "-I",
            "-m",
            "neurostudio.launcher",
            "--no-browser",
            "--data-dir",
            str(folder / "data"),
            "--port",
            str(backend),
            "--trusted-origin",
            origin,
        ]
        if worker_socket:
            cmd.extend(["--worker-socket", str(worker_socket)])
        if production:
            cmd.append("--production")
        context = ssl.create_default_context(cafile=str(cert))
        try:
            with (
                process(cmd, folder, env, "web.log") as web,
                process(
                    [*proxy, "-g", "daemon off;"],
                    folder,
                    os.environ.copy(),
                    "proxy.log",
                ) as gateway,
            ):
                for _ in range(200):
                    if web.poll() is not None or gateway.poll() is not None:
                        raise RuntimeError("Test application or proxy did not start")
                    try:
                        with urlopen(
                            origin + "/api/v1/session", context=context, timeout=2
                        ) as response:
                            if response.status == 200:
                                break
                    except URLError:
                        time.sleep(0.1)
                else:
                    raise TimeoutError("Loopback HTTPS startup timeout")
                yield origin, inbox, context
        finally:
            inbox.shutdown()
            thread.join(timeout=3)
