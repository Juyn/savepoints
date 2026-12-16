"""HTTP API and static files, on the standard library only.

Two listeners share one handler:
- local: http://127.0.0.1:8081, for the kiosk on the tablet itself. Trusted (nothing else
  reaches the loopback), so it only allows what the child does: read the board, check tasks.
- public: https://<host>, for the adults' PWA. Every /api call needs a device key (Bearer),
  except /api/pair which turns a one-time pairing code into a key.
"""
from __future__ import annotations

import json
import logging
import mimetypes
import re
import threading
from datetime import datetime
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

from . import board as board_mod
from . import clock, store
from .db import Database
from .notifier import Notifier
from .webpush import Vapid

log = logging.getLogger("savepoints.api")
MAX_BODY = 64 * 1024
MAX_PHOTO_BODY = 8 * 1024 * 1024     # a homework photo, already downscaled by the browser


class App:
    """Shared state of both listeners."""

    def __init__(self, db: Database, *, public_url: str, static_pwa: Path, static_kiosk: Path,
                 static_vendor: Path, kiosk_origins: list[str], vapid: Vapid | None, notifier: Notifier | None,
                 voice=None, missions=None, static_missions: Path | None = None):
        self.db = db
        self.missions = missions
        self.voice = voice
        self.public_url = public_url.rstrip("/")
        self.static = {"pwa": static_pwa, "kiosk": static_kiosk, "vendor": static_vendor,
                       "missions": static_missions or static_pwa.parent / "missions"}
        self.kiosk_origins = kiosk_origins
        self.vapid = vapid
        self.notifier = notifier
        self.kiosk_pairing: tuple[str, datetime] | None = None
        self.lock = threading.Lock()

    def pairing_url(self, token: str) -> str:
        return f"{self.public_url}/#pair={token}"

    def new_pairing(self, for_kiosk: bool = False) -> dict:
        token, expires = store.create_pairing(self.db)
        if for_kiosk:
            with self.lock:
                self.kiosk_pairing = (token, expires)
        return {"url": self.pairing_url(token), "expires": expires.isoformat()}

    def kiosk_pairing_url(self) -> dict | None:
        with self.lock:
            p = self.kiosk_pairing
        if not p:
            return None
        token, expires = p
        used = self.db.one("SELECT used_at FROM pairing_tokens WHERE token_hash = ?", (store._hash(token),))
        if expires < clock.now() or (used and used["used_at"]):
            with self.lock:
                self.kiosk_pairing = None
            return None
        return {"url": self.pairing_url(token), "expires": expires.isoformat()}


Route = tuple[str, re.Pattern, str]


def route(method: str, pattern: str, name: str) -> Route:
    return method, re.compile("^" + pattern + "$"), name


LOCAL_ROUTES = [
    route("GET", r"/api/board", "board"),
    route("POST", r"/api/tasks/(\d+)/check", "check"),
    route("POST", r"/api/tasks/(\d+)/uncheck", "uncheck"),
    route("GET", r"/api/pairing/kiosk", "kiosk_pairing"),
    route("POST", r"/local/pairing", "local_pairing"),
    route("GET", r"/healthz", "health"),
]

PUBLIC_ROUTES = [
    route("POST", r"/api/pair", "pair"),
    route("GET", r"/api/vapid", "vapid"),
    route("GET", r"/healthz", "health"),
    # authenticated below
    route("GET", r"/api/board", "board"),
    route("POST", r"/api/tasks/(\d+)/check", "check"),
    route("POST", r"/api/tasks/(\d+)/uncheck", "uncheck"),
    route("GET", r"/api/tasks", "tasks"),
    route("POST", r"/api/tasks", "create_task"),
    route("PUT", r"/api/tasks/order", "reorder_tasks"),
    route("PATCH", r"/api/tasks/(\d+)", "update_task"),
    route("DELETE", r"/api/tasks/(\d+)", "delete_task"),
    route("POST", r"/api/bonus/(\d+)/require", "require_bonus"),
    route("GET", r"/api/slots", "slots"),
    route("PUT", r"/api/slots", "replace_slots"),
    route("GET", r"/api/me", "me"),
    route("PUT", r"/api/me/push", "set_push"),
    route("PUT", r"/api/me/notify", "set_notify"),
    route("POST", r"/api/me/test-push", "test_push"),
    route("GET", r"/api/devices", "devices"),
    route("DELETE", r"/api/devices/(\d+)", "revoke_device"),
    route("POST", r"/api/pairing", "create_pairing"),
    route("PUT", r"/api/mascot", "set_mascot"),
    route("PUT", r"/api/bonus-access", "set_bonus_access"),
    route("GET", r"/api/child", "child"),
    route("PUT", r"/api/child", "set_child"),
    route("GET", r"/api/voice", "voice"),
    route("GET", r"/api/stars", "stars"),
    route("POST", r"/api/stars/spend", "spend_stars"),
    route("GET", r"/api/missions/info", "missions_info"),
    route("GET", r"/api/missions/profile", "missions_profile"),
    route("PUT", r"/api/missions/profile", "set_missions_profile"),
    route("GET", r"/api/missions/open", "missions_open"),
    route("GET", r"/api/missions", "missions"),
    route("POST", r"/api/missions", "create_mission"),
    route("GET", r"/api/missions/(\d+)", "mission"),
    route("PATCH", r"/api/missions/(\d+)/reading", "correct_mission"),
    route("POST", r"/api/missions/(\d+)/build", "build_mission"),
    route("PUT", r"/api/missions/(\d+)/progress", "mission_progress"),
    route("POST", r"/api/missions/(\d+)/finish", "finish_mission"),
    route("GET", r"/api/treasures", "treasures"),
    route("DELETE", r"/api/treasures/(\d+)", "revoke_treasure"),
]
OPEN_PUBLIC = {"pair", "vapid", "health"}


def make_handler(app: App, local: bool):
    routes = LOCAL_ROUTES if local else PUBLIC_ROUTES

    class Handler(BaseHTTPRequestHandler):
        server_version = "savepoints"
        sys_version = ""
        device: dict | None = None

        def log_message(self, fmt, *args):  # quieter, and never logs query strings
            log.debug("%s %s", self.command, urlparse(self.path).path)

        # ---------------------------------------------------- plumbing

        def _cors(self):
            origin = self.headers.get("Origin")
            if local and origin in app.kiosk_origins:
                self.send_header("Access-Control-Allow-Origin", origin)
                self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
                self.send_header("Access-Control-Allow-Headers", "Content-Type")
                self.send_header("Vary", "Origin")

        def _send(self, status: int, body: bytes, ctype: str, extra: dict | None = None):
            self.send_response(status)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("X-Content-Type-Options", "nosniff")
            if not local:
                self.send_header("Strict-Transport-Security", "max-age=31536000")
            for k, v in (extra or {}).items():
                self.send_header(k, v)
            self._cors()
            self.end_headers()
            if self.command != "HEAD":
                self.wfile.write(body)

        def json(self, data, status: int = 200):
            self._send(status, json.dumps(data, ensure_ascii=False).encode(), "application/json; charset=utf-8",
                       {"Cache-Control": "no-store"})

        def error(self, status: int, message: str):
            self.json({"error": message}, status)

        def body(self, limit: int = MAX_BODY) -> dict:
            n = int(self.headers.get("Content-Length") or 0)
            if n > limit:
                raise store.Invalid("body too large")
            if not n:
                return {}
            data = json.loads(self.rfile.read(n) or b"{}")
            if not isinstance(data, dict):
                raise store.Invalid("a JSON object is expected")
            return data

        def static(self, path: str):
            if local:
                parts = path.lstrip("/").split("/", 1)
                if len(parts) != 2 or parts[0] not in ("kiosk", "vendor"):
                    return self.error(404, "not found")
                root, rel = app.static[parts[0]], parts[1]
            elif path.startswith("/vendor/"):
                root, rel = app.static["vendor"], path[len("/vendor/"):]
            elif path in ("/missions/pistache.js", "/missions/pistache.webp"):
                # the mascot module and its still image live with the kiosk view: one copy of her
                root, rel = app.static["kiosk"], "pistache.js" if path.endswith(".js") else "assets/pistache.webp"
            elif path == "/missions":
                return self._send(301, b"", "text/plain", {"Location": "/missions/"})
            elif path.startswith("/missions/"):
                root, rel = app.static["missions"], path[len("/missions/"):] or "index.html"
            else:
                root, rel = app.static["pwa"], path.lstrip("/") or "index.html"
            target = (root / rel).resolve()
            if not str(target).startswith(str(root.resolve())) or not target.is_file():
                if not local and "." not in rel.rsplit("/", 1)[-1]:
                    target = (root / "index.html").resolve()   # SPA fallback
                else:
                    return self.error(404, "not found")
            ctype = mimetypes.guess_type(target.name)[0] or "application/octet-stream"
            if target.suffix == ".webmanifest":
                ctype = "application/manifest+json"
            if ctype.startswith("text/") or ctype in ("application/javascript", "application/json"):
                ctype += "; charset=utf-8"
            headers = {"Cache-Control": "no-cache"}
            if target.name == "sw.js":
                headers["Service-Worker-Allowed"] = "/"
            self._send(200, target.read_bytes(), ctype, headers)

        def dispatch(self):
            u = urlparse(self.path)
            for method, pattern, name in routes:
                m = pattern.match(u.path)
                if m and method == self.command:
                    break
            else:
                if self.command in ("GET", "HEAD") and not u.path.startswith("/api/"):
                    return self.static(u.path)
                return self.error(404, "not found")
            if not local and name not in OPEN_PUBLIC:
                auth = self.headers.get("Authorization", "")
                key = auth[7:] if auth.startswith("Bearer ") else ""
                self.device = store.device_for_key(app.db, key) if key else None
                if not self.device:
                    return self.error(401, "pair this phone first")
            try:
                getattr(self, "r_" + name)(*m.groups(), query=parse_qs(u.query))
            except store.Invalid as e:
                self.error(400, str(e))
            except json.JSONDecodeError:
                self.error(400, "invalid JSON")
            except Exception:
                log.exception("error on %s %s", self.command, u.path)
                self.error(500, "internal error")

        do_GET = do_POST = do_PUT = do_PATCH = do_DELETE = do_HEAD = dispatch

        def do_OPTIONS(self):
            self._send(204, b"", "text/plain")

        # ---------------------------------------------------- routes

        def r_health(self, query):
            self.json({"ok": True})

        def r_board(self, query):
            self.json(board_mod.board(app.db))

        def r_check(self, task_id, query):
            task = app.db.one("SELECT kind FROM tasks WHERE id = ? AND active = 1", (int(task_id),))
            if task and task["kind"] == "bonus":
                now = clock.now()
                slots, _ = board_mod.build_day(app.db, now.date())
                if board_mod.bonus_lock(slots, now, store.bonus_access(app.db)):
                    raise store.Invalid("bonus locked: finish the routine first")
            res = store.check(app.db, int(task_id))
            if res.get("kind") == "bonus" and app.notifier:
                app.notifier.bonus_done(res["title"])
            self.json(board_mod.board(app.db))

        def r_uncheck(self, task_id, query):
            store.uncheck(app.db, int(task_id), self.device["id"] if self.device else None)
            self.json(board_mod.board(app.db))

        def r_kiosk_pairing(self, query):
            self.json(app.kiosk_pairing_url())

        def r_local_pairing(self, query):
            self.json(app.new_pairing(for_kiosk=True))

        def r_pair(self, query):
            data = self.body()
            key = store.pair(app.db, str(data.get("token", "")), str(data.get("name", "")))
            self.json({"key": key})

        def r_vapid(self, query):
            self.json({"publicKey": app.vapid.public_key if app.vapid else None})

        def r_tasks(self, query):
            self.json(store.list_tasks(app.db, (query.get("kind") or [None])[0]))

        def r_create_task(self, query):
            self.json(store.create_task(app.db, self.body(), self.device["id"]), 201)

        def r_update_task(self, task_id, query):
            self.json(store.update_task(app.db, int(task_id), self.body()))

        def r_reorder_tasks(self, query):
            store.reorder_tasks(app.db, self.body().get("ids"))
            self.json({"ok": True})

        def r_delete_task(self, task_id, query):
            store.delete_task(app.db, int(task_id))
            self.json({"ok": True})

        def r_require_bonus(self, bonus_id, query):
            data = self.body()
            self.json(store.require_bonus(app.db, int(bonus_id), data.get("date"), data.get("slot"),
                                          self.device["id"]), 201)

        def r_stars(self, query):
            self.json(store.stars(app.db, history=20))

        def r_spend_stars(self, query):
            data = self.body()
            amount = None if data.get("all") else data.get("amount")
            if amount is None and not data.get("all"):
                raise store.Invalid("amount or all is required")
            self.json(store.spend_stars(app.db, amount, str(data.get("note", "")), self.device["id"]))

        def r_slots(self, query):
            self.json(store.list_slots(app.db))

        def r_replace_slots(self, query):
            slots = self.body().get("slots")
            if not isinstance(slots, list):
                raise store.Invalid("slots must be a list")
            self.json(store.replace_slots(app.db, slots))

        def r_me(self, query):
            self.json(self.device)

        def r_set_push(self, query):
            store.set_push(app.db, self.device["id"], self.body().get("subscription"))
            self.json({"ok": True})

        def r_set_notify(self, query):
            kinds = self.body().get("kinds")
            if not isinstance(kinds, list):
                raise store.Invalid("kinds must be a list")
            store.set_notify(app.db, self.device["id"], [str(k) for k in kinds])
            self.json({"ok": True})

        def r_test_push(self, query):
            n = app.notifier.notify_device(self.device["id"]) if app.notifier else 0
            self.json({"sent": n})

        def r_devices(self, query):
            self.json(store.list_devices(app.db))

        def r_revoke_device(self, device_id, query):
            store.revoke_device(app.db, int(device_id))
            self.json({"ok": True})

        def r_create_pairing(self, query):
            self.json(app.new_pairing())

        def r_set_bonus_access(self, query):
            self.json(store.set_bonus_access(app.db, self.body()))

        def r_set_mascot(self, query):
            before = app.db.one("SELECT name FROM mascot WHERE id = 1")["name"]
            out = store.set_mascot(app.db, self.body())
            if app.voice and out["name"] != before:
                app.voice.profile_changed()
            self.json(out)

        def r_child(self, query):
            self.json(store.get_child(app.db))

        def r_set_child(self, query):
            out = store.set_child(app.db, self.body())
            if app.voice:
                app.voice.profile_changed()
            self.json(out)

        # -- homework missions

        def _missions(self):
            if not app.missions:
                raise store.Invalid("missions are off")
            return app.missions

        def r_missions_info(self, query):
            self.json(self._missions().info())

        def r_missions_profile(self, query):
            from . import missions as m
            self.json(m.get_profile(app.db))

        def r_set_missions_profile(self, query):
            from . import missions as m
            self.json(m.set_profile(app.db, self.body()))

        def r_missions_open(self, query):
            self.json(self._missions().open_drafts())

        def r_missions(self, query):
            from . import missions as m
            self.json(m.list_missions(app.db))

        def r_create_mission(self, query):
            self.json(self._missions().create(self.body(MAX_PHOTO_BODY), self.device["id"]), 201)

        def r_mission(self, mid, query):
            from . import missions as m
            self.json(m.get(app.db, int(mid)))

        def r_correct_mission(self, mid, query):
            self.json(self._missions().correct(int(mid), self.body()))

        def r_build_mission(self, mid, query):
            self.json(self._missions().build(int(mid), self.body()))

        def r_mission_progress(self, mid, query):
            self.json(self._missions().save_progress(int(mid), self.body().get("progress")))

        def r_finish_mission(self, mid, query):
            self.json(self._missions().finish(int(mid), self.body()))

        def r_treasures(self, query):
            from . import missions as m
            self.json(m.treasures(app.db))

        def r_revoke_treasure(self, tid, query):
            from . import missions as m
            m.revoke_treasure(app.db, int(tid))
            self.json({"ok": True})

        def r_voice(self, query):
            self.json(app.voice.info() if app.voice else {"status": "off", "generatedAt": None})

    return Handler


class TLSServer(ThreadingHTTPServer):
    """TLS handshake in the request's own thread, so a slow client never blocks accept()."""

    ssl_context = None

    def finish_request(self, request, client_address):
        import ssl

        try:
            request = self.ssl_context.wrap_socket(request, server_side=True)
        except (ssl.SSLError, OSError):
            return
        super().finish_request(request, client_address)


def serve(app: App, host: str, port: int, *, local: bool, ssl_context=None) -> ThreadingHTTPServer:
    cls = TLSServer if ssl_context is not None else ThreadingHTTPServer
    httpd = cls((host, port), make_handler(app, local))
    httpd.daemon_threads = True
    if ssl_context is not None:
        httpd.ssl_context = ssl_context
    threading.Thread(target=httpd.serve_forever, daemon=True, name=f"http-{port}").start()
    log.info("listening on %s://%s:%s", "https" if ssl_context else "http", host, port)
    return httpd
