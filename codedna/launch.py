"""Local presentation launcher with a separate, reusable example registry."""

import argparse
import os
import socket
import webbrowser

import uvicorn

from .demo import create
from .store import Store


def seed():
    store = Store(os.environ["CODEDNA_STATE"])
    if not any(item["name"] == "invoice-ledger" for item in store.list()):
        create()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--no-browser", action="store_true")
    parser.add_argument("--port", type=int, default=0)
    args = parser.parse_args()
    os.environ.setdefault("CODEDNA_STATE", ".codedna/showcase")
    seed()
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", args.port))
        sock.listen()
        url = f"http://127.0.0.1:{sock.getsockname()[1]}"
        print(f"CodeDNA X at {url}  |  Press Ctrl+C to stop", flush=True)
        if not args.no_browser:
            webbrowser.open(url)
        server = uvicorn.Server(uvicorn.Config("codedna.app:app", access_log=False))
        server.run(sockets=[sock])


if __name__ == "__main__":
    main()
