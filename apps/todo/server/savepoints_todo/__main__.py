"""Entry point.

    python3 -m savepoints_todo serve        # run the server (systemd does this)
    python3 -m savepoints_todo pair         # show a pairing QR code on the tablet for 10 minutes
    python3 -m savepoints_todo board        # print today's board as JSON

Configuration by environment variables (see deploy/savepoints-todo.env.example).
"""
from __future__ import annotations

import argparse
import json
import logging
import os
import signal
import ssl
import sys
import threading
import urllib.request
from pathlib import Path

from . import board as board_mod
from .api import App, serve
from .db import Database
from .notifier import Notifier
from .seed import seed
from .voice import Voice
from .webpush import Vapid

APP_ROOT = Path(__file__).resolve().parents[2]          # apps/todo
REPO_ROOT = APP_ROOT.parents[1]


def env(name: str, default: str = "") -> str:
    return os.environ.get(name, default)


def data_dir() -> Path:
    return Path(env("SAVEPOINTS_DATA", str(Path.home() / ".local/share/savepoints-todo")))


def open_db() -> Database:
    db = Database(data_dir() / "todo.sqlite3")
    for f in sorted(data_dir().glob("child-*.sqlite3")):
        if f.stem[6:].isdigit():
            db.open_child(int(f.stem[6:]))
    for child in db.children.values():
        seed(child)
    return db


def voice_context(db: Database, now) -> dict:
    """What the mascot's voice may talk about: today's routines (holiday-aware)."""
    return {"routines": [s.label for s in board_mod.build_day(db, now.date())[0]]}


def cmd_serve(args) -> int:
    logging.basicConfig(level=env("SAVEPOINTS_LOG", "INFO"), format="%(asctime)s %(name)s %(levelname)s %(message)s")
    db = open_db()
    vapid = Vapid.load_or_create(data_dir() / "vapid.pem", env("SAVEPOINTS_VAPID_SUBJECT", "mailto:admin@localhost"))
    notifier = Notifier(db, vapid)
    host = env("SAVEPOINTS_HOST", "localhost")
    public_port = int(env("SAVEPOINTS_PUBLIC_PORT", "443"))
    dev_port = env("SAVEPOINTS_DEV_HTTP_PORT")
    cert, key = env("SAVEPOINTS_TLS_CERT"), env("SAVEPOINTS_TLS_KEY")
    tls = bool(cert and key and Path(cert).is_file() and Path(key).is_file())
    plain = not tls and env("SAVEPOINTS_PLAIN_HTTP") == "1"
    if dev_port:
        # Local testing only: browsers treat http://localhost as secure, so the PWA, its service
        # worker and push notifications work without a certificate. Bound to the loopback.
        public_url = f"http://localhost:{dev_port}"
    else:
        scheme, default_port = ("http", 80) if plain else ("https", 443)
        public_url = f"{scheme}://{host}" + ("" if public_port == default_port else f":{public_port}")
    app = App(
        db, public_url=public_url,
        static_pwa=APP_ROOT / "pwa", static_kiosk=APP_ROOT / "kiosk", static_vendor=REPO_ROOT / "packages/web-vendor",
        kiosk_origins=[o.strip() for o in env("SAVEPOINTS_KIOSK_ORIGINS", "http://127.0.0.1:8080,http://localhost:8080").split(",")],
        vapid=vapid, notifier=notifier, new_voice=lambda child: Voice(child, lambda now: voice_context(child, now)),
    )
    serve(app, "127.0.0.1", int(env("SAVEPOINTS_LOCAL_PORT", "8081")), local=True)
    if dev_port:
        serve(app, "127.0.0.1", int(dev_port), local=False)
    elif tls:
        ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        ctx.minimum_version = ssl.TLSVersion.TLSv1_2
        ctx.load_cert_chain(cert, key)
        serve(app, env("SAVEPOINTS_PUBLIC_BIND", "0.0.0.0"), public_port, local=False, ssl_context=ctx)
    elif plain:
        serve(app, env("SAVEPOINTS_PUBLIC_BIND", "0.0.0.0"), public_port, local=False)
    else:
        # also the first start on the tablet, before the certificate exists: the tablet view works
        logging.warning("no TLS certificate: the parents' app is disabled (SAVEPOINTS_TLS_CERT / SAVEPOINTS_TLS_KEY)")
    notifier.start()
    for voice in app.voices.values():
        voice.start()
    stop = threading.Event()
    signal.signal(signal.SIGTERM, lambda *_: stop.set())
    signal.signal(signal.SIGINT, lambda *_: stop.set())
    stop.wait()
    return 0


def cmd_pair(args) -> int:
    port = env("SAVEPOINTS_LOCAL_PORT", "8081")
    req = urllib.request.Request(f"http://127.0.0.1:{port}/local/pairing", method="POST")
    with urllib.request.urlopen(req, timeout=5) as r:
        data = json.load(r)
    print("Un QR code s'affiche sur la tablette pendant 10 minutes (vue Todo).")
    print("Lien d'appairage :", data["url"])
    return 0


def cmd_board(args) -> int:
    print(json.dumps(board_mod.board(open_db()), ensure_ascii=False, indent=2))
    return 0


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="savepoints_todo")
    sub = p.add_subparsers(dest="cmd", required=True)
    sub.add_parser("serve").set_defaults(fn=cmd_serve)
    sub.add_parser("pair").set_defaults(fn=cmd_pair)
    sub.add_parser("board").set_defaults(fn=cmd_board)
    args = p.parse_args(argv)
    return args.fn(args)


if __name__ == "__main__":
    sys.exit(main())
