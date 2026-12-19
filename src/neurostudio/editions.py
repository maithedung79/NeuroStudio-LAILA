"""Named entry points for the personal client and account server distributions."""

import argparse
import sys

from . import launcher
from .util import data_home


def client_main(argv=None):
    arguments = list(sys.argv[1:] if argv is None else argv)
    launcher.main([
        "--local", "--port", "8765", "--data-dir", str(data_home() / "client"),
        *arguments,
    ])


def server_main(argv=None):
    arguments = list(sys.argv[1:] if argv is None else argv)
    if "--local" in arguments:
        raise SystemExit("LAILA Server uses accounts. Use LAILA Client for --local.")
    launcher.main([
        "--no-browser", "--port", "8766", "--data-dir", str(data_home() / "server"),
        *arguments,
    ])


def main():
    parser = argparse.ArgumentParser(description="LAILA Client / Server")
    parser.add_argument("edition", choices=("client", "server"))
    args = parser.parse_args(sys.argv[1:2])
    (client_main if args.edition == "client" else server_main)(sys.argv[2:])


if __name__ == "__main__":
    main()
