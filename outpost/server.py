"""The web server: serves the page, checks who's asking, and passes requests on."""
import json
import os
import re
import secrets
import sys
import threading
import time
from http.cookies import CookieError, SimpleCookie
from http.server import BaseHTTPRequestHandler, HTTPServer
from socketserver import ThreadingMixIn
from urllib.parse import parse_qs, urlencode, urlsplit

from . import __version__, auth, ha, model, scan
from .demo import DemoHome, demo_scan
from .history import History, hourly, midnight, usage

STATIC = os.path.join(os.path.dirname(os.path.abspath(__file__)), "static")
FILES = {
    "/": ("index.html", "text/html; charset=utf-8"), "/app.js": ("app.js", "text/javascript; charset=utf-8"),
    "/style.css": ("style.css", "text/css; charset=utf-8"), "/icon.svg": ("icon.svg", "image/svg+xml"),
    "/geologica.woff2": ("geologica.woff2", "font/woff2"), "/manifest.json": ("manifest.json", "application/manifest+json"),
}
MAX_BODY = 65536
LOOPBACK = ("127.0.0.1", "localhost", "::1")
HOST = re.compile(r"^(\[[0-9a-fA-F:]+\]|[A-Za-z0-9._-]+)(:\d{1,5})?$")


class Problem(Exception):
    def __init__(self, message, status=400):
        super().__init__(message)
        self.status = status


class App:
    def __init__(self, store, demo=False):
        self.store = store
        self.demo = demo
        self.home = DemoHome() if demo else ha.HomeAssistant(store)
        self.sessions = auth.Sessions(store.folder)
        self.throttle = auth.Throttle()
        self.history = History(store.folder)
        self.pending = {}  # sign-ins with Home Assistant that are part way through
        self.scan_lock = threading.Lock()
        self.stop = threading.Event()
        if demo:
            for when, readings in self.home.past(time.time()):
                self.history.add(readings, when)

    def start_recording(self):
        threading.Thread(target=self._record, daemon=True).start()

    def _record(self):
        while not self.stop.is_set():
            if self.home.connected:
                try:
                    readings = {s["entity_id"]: model.watts(s) for s in self.home.states()}
                    self.history.add({k: v for k, v in readings.items() if v is not None})
                except Exception as error:  # noqa: BLE001 - keep recording after any hiccup
                    print("Power reading skipped: %s" % error, file=sys.stderr)
            self.stop.wait(60)

    def stage(self, signed_in):
        if self.demo:
            return "ready"
        if not self.store.get("password"):
            return "setup"
        if not signed_in:
            return "login"
        return "ready" if self.home.connected else "connect"

    def devices(self, fresh=False):
        return model.build(self.home.states(fresh), self.home.registry(), self.store.get("devices"))

    def device(self, entity_id):
        for item in self.devices():
            if item["id"] == entity_id:
                return item
        raise Problem("Outpost doesn't know that device.", 404)

    def house(self):
        registry = self.home.registry()
        return {"devices": self.devices(), "rooms": sorted(({"id": a["area_id"], "name": a["name"]} for a in registry["areas"]),
                                                            key=lambda r: r["name"].lower()),
                "home_name": self.store.get("home_name"), "time": time.time()}

    def energy(self):
        now = time.time()
        devices = self.devices()
        meters = [d for d in devices if d["domain"] == "sensor" and d["kind"] == "power"]
        counted = {d["id"] for d in meters if not d["skip_energy"]}
        rows = self.history.rows(now - 86400)
        today = usage([r for r in rows if r[1] >= midnight(now)])
        price = self.store.get("price_per_kwh") or 0
        currency = self.store.get("currency") or self.home.registry()["config"].get("currency") or ""
        out = [{"id": d["id"], "name": re.sub(r"\s+(current\s+)?(power|consumption)$", "", d["name"], flags=re.I) or d["name"],
                "room": d["room"], "watts": d.get("watts"), "today": round(today.get(d["id"], 0), 3),
                "counted": d["id"] in counted} for d in meters]
        total = sum(v for k, v in today.items() if k in counted)
        return {"meters": sorted(out, key=lambda m: -(m["watts"] or 0)), "watts": round(sum(m["watts"] or 0 for m in out if m["counted"]), 1),
                "today": round(total, 3), "cost": round(total * price, 2) if price else None, "price": price, "currency": currency,
                "hours": hourly(rows, now, counted)}


class Handler(BaseHTTPRequestHandler):
    server_version = "Outpost"
    sys_version = ""
    protocol_version = "HTTP/1.1"
    timeout = 60

    @property
    def app(self):
        return self.server.app

    def log_message(self, *args):
        pass  # request logs would collect addresses and sign-in codes

    # Small helpers

    def reply(self, status, body, kind="application/json", headers=()):
        if not isinstance(body, bytes):
            body = json.dumps(body).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("X-Frame-Options", "DENY")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("Content-Security-Policy", "default-src 'self'; img-src 'self' data:; frame-ancestors 'none'; base-uri 'none'")
        self.send_header("Cache-Control", "no-cache" if kind != "application/json" else "no-store")
        for name, value in headers:
            self.send_header(name, value)
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(body)

    def cookie(self):
        try:
            jar = SimpleCookie(self.headers.get("Cookie") or "")
        except CookieError:
            return ""
        return jar["outpost"].value if "outpost" in jar else ""

    def signed_in(self):
        return self.app.demo or bool(self.app.store.get("password")) and self.app.sessions.valid(self.cookie())

    def secure(self):
        return self.headers.get("X-Forwarded-Proto", "").lower() == "https"

    def origin(self):
        host = self.headers.get("Host") or ""
        if not HOST.match(host):
            raise Problem("Bad address")
        return ("https://" if self.secure() else "http://") + host

    def browser_url(self, url):
        """Home Assistant on this same machine is 'localhost' to us but not to someone's phone."""
        parts = urlsplit(url)
        if parts.hostname in LOOPBACK:
            name = urlsplit(self.origin()).hostname
            name = "[%s]" % name if ":" in name else name
            return "%s://%s:%d" % (parts.scheme, name, parts.port or 8123)
        return url

    def sign_in(self, body):
        cookie = "outpost=%s; Path=/; HttpOnly; SameSite=Lax; Max-Age=%d" % (self.app.sessions.create(), auth.SESSION_DAYS * 86400)
        self.reply(200, body, headers=[("Set-Cookie", cookie + ("; Secure" if self.secure() else ""))])

    def body(self):
        try:
            size = int(self.headers.get("Content-Length") or 0)
        except ValueError:
            size = -1
        if not 0 <= size <= MAX_BODY:
            self.close_connection = True
            raise Problem("Request too large", 413)
        raw = self.rfile.read(size)
        # Other websites can't send this header, so they can't press buttons here for you.
        if self.headers.get("X-Outpost") != "1":
            raise Problem("Request not allowed", 403)
        try:
            data = json.loads(raw.decode("utf-8") or "{}")
        except ValueError:
            data = None
        if not isinstance(data, dict):
            raise Problem("Request not understood")
        return data

    def handle_safely(self, work):
        try:
            work()
        except (Problem, ha.HaError) as error:
            self.reply(error.status if error.status != 401 or isinstance(error, Problem) else 502, {"error": str(error)})
        except model.BadRequest as error:
            self.reply(400, {"error": str(error)})
        except (BrokenPipeError, ConnectionResetError, TimeoutError):
            self.close_connection = True
        except Exception as error:  # noqa: BLE001 - one bad request must not take the page down
            print("Unexpected problem on %s: %s: %s" % (urlsplit(self.path).path, type(error).__name__, error), file=sys.stderr)
            self.reply(500, {"error": "Something went wrong inside Outpost. Run 'python3 -m outpost doctor' for a check-up."})

    def do_HEAD(self):
        self.handle_safely(self.get)

    def do_GET(self):
        self.handle_safely(self.get)

    def do_POST(self):
        self.handle_safely(self.post)

    # Pages and readings

    def get(self):
        path = urlsplit(self.path).path
        if path in FILES:
            name, kind = FILES[path]
            with open(os.path.join(STATIC, name), "rb") as f:
                return self.reply(200, f.read(), kind)
        app = self.app
        if path == "/api/status":
            inside = self.signed_in()
            return self.reply(200, {"stage": app.stage(inside), "demo": app.demo, "version": __version__, "install": app.store.install_id,
                                    "home_name": app.store.get("home_name") if inside else ""})
        if not self.signed_in():
            raise Problem("Please sign in.", 401)
        if path == "/api/house":
            return self.reply(200, app.house())
        if path == "/api/energy":
            return self.reply(200, app.energy())
        if path == "/api/found":
            return self.reply(200, {"found": app.home.discovered()})
        if path == "/api/brands":
            return self.reply(200, {"brands": sorted(({"id": k, "name": v["name"], "handler": v["handler"]}
                                                       for k, v in app.home.brands().items()), key=lambda b: b["name"].lower())})
        if path == "/api/settings":
            settings = app.store.get("ha") or {}
            return self.reply(200, {"home_name": app.store.get("home_name"), "price_per_kwh": app.store.get("price_per_kwh"),
                                    "currency": app.store.get("currency"), "version": __version__,
                                    "ha_url": self.browser_url(settings["url"]) if settings else ""})
        if path == "/api/ha/find":
            return self.reply(200, {"found": [] if app.demo else scan.find_home_assistant()})
        if path == "/api/ha/callback":
            return self.finish_connect()
        raise Problem("Not found", 404)

    def finish_connect(self):
        query = parse_qs(urlsplit(self.path).query)
        waiting = self.app.pending.pop((query.get("state") or [""])[0], None)
        where = "/#connect-failed"
        if waiting and waiting["until"] > time.time() and waiting["session"] == self.cookie() and query.get("code"):
            try:
                settings = ha.exchange_code(waiting["url"], query["code"][0], waiting["client_id"])
                ha.HomeAssistant.check(settings)
                self.app.store.set(ha=settings)
                self.app.home.forget()
                where = "/#connected"
            except ha.HaError as error:
                print("Connecting to Home Assistant failed: %s" % error, file=sys.stderr)
                if "administrator" in str(error):
                    where = "/#connect-admin"
        self.reply(303, b"", "text/plain", [("Location", where)])

    # Changes

    def post(self):
        path = urlsplit(self.path).path
        data = self.body()
        app = self.app
        if path == "/api/setup":
            return self.first_run(data)
        if path == "/api/login":
            return self.login(data)
        if not self.signed_in():
            raise Problem("Please sign in.", 401)
        if path == "/api/control":
            item = app.device(data.get("id"))
            app.home.call(*model.command(item, data.get("action"), data.get("value")))
            return self.reply(200, {"ok": True})
        if path == "/api/device":
            return self.change_device(data)
        if path == "/api/scan":
            if not app.scan_lock.acquire(False):
                raise Problem("A scan is already running.", 409)
            try:
                return self.reply(200, self.label_scan(demo_scan() if app.demo else scan.scan()))
            finally:
                app.scan_lock.release()
        if path == "/api/flow":
            return self.flow(data)
        if app.demo:
            raise Problem("This is a demo, so settings aren't saved.")
        if path == "/api/settings":
            changes = {}
            if "home_name" in data:
                changes["home_name"] = str(data["home_name"]).strip()[:40] or "Home"
            if "currency" in data:
                changes["currency"] = str(data["currency"]).strip()[:8]
            if "price_per_kwh" in data:
                price = model.number(data["price_per_kwh"] or 0)
                if price is None or not 0 <= price < 100000:
                    raise Problem("That price doesn't look right.")
                changes["price_per_kwh"] = price
            app.store.set(**changes)
            return self.reply(200, {"ok": True})
        if path == "/api/password":
            if not auth.check_password(str(data.get("old") or ""), app.store.get("password")):
                raise Problem("The current password isn't right.")
            app.store.set(password=auth.hash_password(self.new_password(data.get("new"))))
            app.sessions.drop_all()
            return self.sign_in({"ok": True})
        if path == "/api/logout":
            app.sessions.drop(self.cookie())
            return self.reply(200, {"ok": True})
        if path == "/api/ha/start":
            return self.start_connect(data)
        if path == "/api/ha/token":
            url = ha.clean_url(data.get("url"))
            token = str(data.get("token") or "").strip()
            if not token:
                raise Problem("Paste the token first.")
            ha.HomeAssistant.check({"url": url, "token": token})
            app.store.set(ha={"url": url, "token": token})
            app.home.forget()
            return self.reply(200, {"ok": True})
        if path == "/api/ha/disconnect":
            app.store.set(ha=None)
            app.home.forget()
            return self.reply(200, {"ok": True})
        raise Problem("Not found", 404)

    @staticmethod
    def new_password(text):
        text = str(text or "")
        if not 8 <= len(text) <= 200:
            raise Problem("Use a password of at least 8 characters.")
        return text

    def check_throttle(self):
        wait = self.app.throttle.try_once(self.client_address[0])
        if wait:
            raise Problem("Too many tries. Wait %d minutes and try again." % (wait // 60 + 1), 429)

    def first_run(self, data):
        store = self.app.store
        if store.get("password") or self.app.demo:
            raise Problem("Outpost is already set up.", 409)
        self.check_throttle()
        given = re.sub(r"[^A-Z0-9]", "", str(data.get("code") or "").upper())
        wanted = (store.get("setup_code") or "").replace("-", "")
        if not wanted or not secrets.compare_digest(given, wanted):
            raise Problem("That setup code isn't right. It's shown in the window where Outpost was installed.")
        name = str(data.get("home_name") or "").strip()[:40] or "Home"
        password = self.new_password(data.get("password"))
        self.app.throttle.clear(self.client_address[0])
        store.set(password=auth.hash_password(password), setup_code=None, home_name=name)
        self.app.sessions.drop_all()
        self.sign_in({"ok": True})

    def login(self, data):
        self.check_throttle()
        if not auth.check_password(str(data.get("password") or ""), self.app.store.get("password")):
            raise Problem("That password isn't right.")
        self.app.throttle.clear(self.client_address[0])
        self.sign_in({"ok": True})

    def start_connect(self, data):
        url = ha.clean_url(data.get("url"))
        if not ha.looks_like_ha(url, timeout=8):
            raise Problem("Home Assistant didn't answer at %s. Check the address and that it's switched on." % url)
        now, client = time.time(), self.origin() + "/"
        pending = self.app.pending
        for key in [k for k, v in list(pending.items()) if v["until"] < now]:
            pending.pop(key, None)
        state = secrets.token_urlsafe(24)
        pending[state] = {"url": url, "client_id": client, "session": self.cookie(), "until": now + 900}
        query = urlencode({"client_id": client, "redirect_uri": client + "api/ha/callback", "state": state, "response_type": "code"})
        self.reply(200, {"go": self.browser_url(url) + "/auth/authorize?" + query})

    def change_device(self, data):
        app = self.app
        item = app.device(data.get("id"))
        prefs = {k: bool(data[k]) for k in ("hidden", "confirm", "skip_energy") if k in data}
        if prefs:
            app.store.set_device(item["id"], prefs)
        if "room_id" in data or data.get("new_room"):
            if not item["movable"]:
                raise Problem("This device's room can only be changed in Home Assistant.")
            new = str(data.get("new_room") or "").strip()[:40]
            room = app.home.create_area(new) if new else data.get("room_id")
            app.home.set_area(item["id"], room)
        self.reply(200, {"ok": True})

    def label_scan(self, result):
        """Marks gear Home Assistant already has, matching on hardware address."""
        known, handlers, linked = set(), None, self.app.home.connected
        if linked:
            for device in self.app.home.registry()["devices"]:
                for pair in device.get("connections") or []:
                    if pair and pair[0] == "mac":
                        known.add(scan.plain_mac(pair[1]))
            handlers = {b["handler"] for b in self.app.home.brands().values()}
        for item in result["found"]:
            item["added"] = bool(item["mac"]) and item["mac"] in known
            item["can_add"] = handlers is not None and item["handler"] in handlers
        return result

    def flow(self, data):
        home, op, flow_id = self.app.home, data.get("op"), str(data.get("flow_id") or "")
        if op == "start":
            handler = str(data.get("handler") or "")
            if not re.match(r"^[a-z0-9_]{1,64}$", handler):
                raise Problem("Outpost doesn't know that brand.")
            return self.reply(200, home.flow_start(handler))
        if not flow_id:
            raise Problem("That step has expired. Please start again.")
        if op == "get":
            return self.reply(200, home.flow_get(flow_id))
        if op == "answer":
            answers = data.get("answers")
            return self.reply(200, home.flow_answer(flow_id, answers if isinstance(answers, dict) else {}))
        if op == "cancel":
            home.flow_cancel(flow_id)
            return self.reply(200, {"ok": True})
        raise Problem("Request not understood")


class Server(ThreadingMixIn, HTTPServer):
    daemon_threads = True
    allow_reuse_address = os.name != "nt"
    request_queue_size = 32

    def __init__(self, address, app):
        self.app = app
        super().__init__(address, Handler)

    def handle_error(self, request, client_address):
        pass  # a browser hanging up is not news
