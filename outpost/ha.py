"""Everything Outpost says to Home Assistant goes through this file."""
import json
import re
import threading
import time
import urllib.error
import urllib.request
from urllib.parse import quote, urlencode, urlsplit

from .ws import WebSocket, WsError

STATE_SECONDS = 3
REGISTRY_SECONDS = 60
# Sources that mean "Home Assistant noticed this by itself", as opposed to "someone started adding it".
DISCOVERY_SOURCES = {"zeroconf", "ssdp", "dhcp", "homekit", "bluetooth", "usb", "mqtt", "discovery",
                     "integration_discovery", "esphome", "hassio", "hardware"}


class HaError(Exception):
    """A problem worth showing to a person, in words they can act on."""

    def __init__(self, message, status=502):
        super().__init__(message)
        self.status = status


class NotConnected(HaError):
    def __init__(self, message="Home Assistant isn't connected yet."):
        super().__init__(message, 409)


def clean_url(text):
    text = str(text or "").strip()
    if text and "://" not in text:
        text = "http://" + text
    parts = urlsplit(text)
    try:
        port = parts.port
    except ValueError:
        port = None
        text = ""
    if parts.scheme not in ("http", "https") or not parts.hostname or not text or parts.username:
        raise HaError("That address doesn't look right. Try something like http://homeassistant.local:8123", 400)
    host = parts.hostname
    if ":" in host:
        host = "[" + host + "]"
    if port is None and parts.scheme == "http":
        port = 8123
    return parts.scheme + "://" + host + (":%d" % port if port else "")


def request(url, method="GET", body=None, token=None, form=False, timeout=20):
    headers, data = {}, None
    if body is not None:
        data = (urlencode(body) if form else json.dumps(body)).encode("utf-8")
        headers["Content-Type"] = "application/x-www-form-urlencoded" if form else "application/json"
    if token:
        headers["Authorization"] = "Bearer " + token
    try:
        with urllib.request.urlopen(urllib.request.Request(url, data, headers, method=method), timeout=timeout) as reply:
            raw = reply.read()
            return json.loads(raw.decode("utf-8")) if raw else {}
    except urllib.error.HTTPError as error:
        if error.code == 401:
            raise HaError("Home Assistant didn't accept the sign-in. Connect it again in Settings.", 401)
        if error.code == 403:
            raise HaError("That Home Assistant account isn't allowed to do this. Use an administrator account.", 403)
        try:
            detail = json.loads(error.read().decode("utf-8")).get("message") or ""
        except (ValueError, AttributeError):
            detail = ""
        raise HaError("Home Assistant said no (%d). %s" % (error.code, str(detail)[:200]), 502)
    except ValueError:
        raise HaError("That address answered, but not like Home Assistant.")
    except OSError:
        raise HaError("Can't reach Home Assistant. Is it switched on and on the same network?")


def looks_like_ha(url, timeout=3):
    """Checks the public manifest, so no sign-in is needed."""
    try:
        name = request(url + "/manifest.json", timeout=timeout).get("name", "")
        return "home assistant" in name.lower()
    except (HaError, AttributeError):
        return False


def exchange_code(url, code, client_id):
    reply = request(url + "/auth/token", "POST",
                    {"grant_type": "authorization_code", "code": code, "client_id": client_id}, form=True)
    if "refresh_token" not in reply:
        raise HaError("Home Assistant didn't finish the sign-in. Please try again.")
    return {"url": url, "client_id": client_id, "refresh_token": reply["refresh_token"]}


class HomeAssistant:
    demo = False

    def __init__(self, store):
        self.store = store
        self.lock = threading.RLock()
        self.forget()

    @staticmethod
    def check(settings):
        """Makes sure a new link works and is an administrator's, before it is saved."""
        class Trial:
            def get(self, key):
                return settings if key == "ha" else None
        user = HomeAssistant(Trial()).ask({"type": "auth/current_user"})[0] or {}
        if not user.get("is_admin"):
            raise HaError("That Home Assistant account isn't an administrator, so it can't add devices or see rooms. "
                          "Sign in with an administrator account. The first account made in Home Assistant is one.", 400)

    def forget(self):
        with self.lock:
            self._token = None
            self._token_until = 0
            self._states = (0, None)
            self._registry = (0, None)
            self._names = None

    @property
    def connected(self):
        return bool(self.store.get("ha"))

    def _settings(self):
        settings = self.store.get("ha")
        if not settings:
            raise NotConnected()
        return settings

    def token(self):
        settings = self._settings()
        if settings.get("token"):
            return settings["token"]
        with self.lock:
            if not self._token or time.time() > self._token_until:
                try:
                    reply = request(settings["url"] + "/auth/token", "POST", {
                        "grant_type": "refresh_token", "refresh_token": settings["refresh_token"],
                        "client_id": settings["client_id"]}, form=True)
                except HaError as error:
                    if "(400)" in str(error):
                        raise HaError("Home Assistant no longer recognises Outpost. Connect it again in Settings.", 401)
                    raise
                self._token = reply["access_token"]
                self._token_until = time.time() + reply.get("expires_in", 1800) - 60
            return self._token

    def api(self, path, method="GET", body=None, timeout=20):
        return request(self._settings()["url"] + path, method, body, self.token(), timeout=timeout)

    def ask(self, *commands):
        """Runs WebSocket commands and returns their results in order (None if one is refused)."""
        url = self._settings()["url"]
        token = self.token()
        try:
            with WebSocket(url + "/api/websocket") as ws:
                ws.receive()
                ws.send({"type": "auth", "access_token": token})
                if ws.receive().get("type") != "auth_ok":
                    raise HaError("Home Assistant didn't accept the sign-in. Connect it again in Settings.", 401)
                results = []
                for number, command in enumerate(commands, 1):
                    ws.send(dict(command, id=number))
                    while True:
                        reply = ws.receive()
                        if reply.get("id") == number and reply.get("type") == "result":
                            results.append(reply.get("result") if reply.get("success") else None)
                            break
                return results
        except (WsError, OSError, ValueError) as error:
            raise HaError("Lost the connection to Home Assistant (%s)." % type(error).__name__)

    # Reading the house

    def states(self, fresh=False):
        with self.lock:
            when, saved = self._states
            if fresh or saved is None or time.time() - when > STATE_SECONDS:
                saved = self.api("/api/states")
                self._states = (time.time(), saved)
            return saved

    def registry(self):
        with self.lock:
            when, saved = self._registry
            if saved is None or time.time() - when > REGISTRY_SECONDS:
                areas, devices, entities, config = self.ask(
                    {"type": "config/area_registry/list"}, {"type": "config/device_registry/list"},
                    {"type": "config/entity_registry/list"}, {"type": "get_config"})
                saved = {"areas": areas or [], "devices": devices or [], "entities": entities or [], "config": config or {}}
                self._registry = (time.time(), saved)
            return saved

    def changed(self):
        with self.lock:
            self._states = (0, None)
            self._registry = (0, None)

    # Acting on it

    def call(self, domain, service, data):
        self.api("/api/services/%s/%s" % (domain, service), "POST", data, timeout=30)
        with self.lock:
            self._states = (0, None)

    def set_area(self, entity_id, area_id):
        entry = next((e for e in self.registry()["entities"] if e["entity_id"] == entity_id), {})
        # Move the whole device, so a plug and its power meter stay together.
        if entry.get("device_id"):
            commands = [{"type": "config/device_registry/update", "device_id": entry["device_id"], "area_id": area_id or None}]
            if entry.get("area_id"):  # an old room on just this part would win over the device's room
                commands.append({"type": "config/entity_registry/update", "entity_id": entity_id, "area_id": None})
        else:
            commands = [{"type": "config/entity_registry/update", "entity_id": entity_id, "area_id": area_id or None}]
        if None in self.ask(*commands):
            raise HaError("Home Assistant couldn't move that device to another room.")
        self.changed()

    def create_area(self, name):
        for area in self.registry()["areas"]:
            if area["name"].lower() == name.lower():
                return area["area_id"]
        reply = self.ask({"type": "config/area_registry/create", "name": name})[0]
        if reply is None:
            raise HaError("Home Assistant couldn't create that room. It may already exist.", 400)
        self.changed()
        return reply["area_id"]

    # Adding devices. Home Assistant calls each add-device conversation a "flow".

    def discovered(self):
        found = []
        for flow in self.ask({"type": "config_entries/flow/progress"})[0] or []:
            context = flow.get("context") or {}
            if context.get("source") not in DISCOVERY_SOURCES:
                continue
            hints = context.get("title_placeholders") or {}
            name = hints.get("name") or self.brand_name(flow["handler"])
            detail = " ".join(str(hints[k]) for k in ("model", "host") if hints.get(k))
            found.append({"flow_id": flow["flow_id"], "handler": flow["handler"], "name": name,
                          "brand": self.brand_name(flow["handler"]), "detail": detail})
        return found

    def brands(self):
        """Every kind of device this Home Assistant can add, as {handler: name}."""
        with self.lock:
            if self._names is None:
                reply = self.ask({"type": "integration/descriptions"})[0] or {}
                names = {}
                for part in ("core", "custom"):
                    for key, item in ((reply.get(part) or {}).get("integration") or {}).items():
                        group = item.get("integrations")
                        for handler, one in (group or {key: item}).items():
                            target = one.get("supported_by") or handler
                            if not (one.get("config_flow") or one.get("supported_by")):
                                continue
                            name = one.get("name") or handler.replace("_", " ").title()
                            names[handler] = {"name": name, "handler": target}
                self._names = names
            return self._names

    def brand_name(self, handler):
        try:
            return self.brands().get(handler, {}).get("name") or handler.replace("_", " ").title()
        except HaError:
            return handler.replace("_", " ").title()

    def flow_start(self, handler):
        return self._describe(self.api("/api/config/config_entries/flow", "POST",
                                       {"handler": handler, "show_advanced_options": False}, timeout=60))

    def flow_get(self, flow_id):
        return self._describe(self.api("/api/config/config_entries/flow/" + quote(flow_id, safe=""), timeout=60))

    def flow_answer(self, flow_id, answers):
        return self._describe(self.api("/api/config/config_entries/flow/" + quote(flow_id, safe=""), "POST",
                                       answers, timeout=90))

    def flow_cancel(self, flow_id):
        self.api("/api/config/config_entries/flow/" + quote(flow_id, safe=""), "DELETE")

    def _describe(self, step):
        """Adds Home Assistant's own human wording to a step, so the page can show a normal form."""
        handler = step.get("handler")
        handler = handler if isinstance(handler, str) else ""
        reply = self.ask({"type": "frontend/get_translations", "language": "en", "category": "config",
                          "integration": [handler], "config_flow": True})[0] if handler else None
        words = (reply or {}).get("resources") or {}
        hints = step.get("description_placeholders") or {}
        base = "component.%s.config." % handler
        here = base + "step.%s." % (step.get("step_id") or "")

        def text(key):
            value = words.get(key) or ""
            value = re.sub(r"\{(\w+)\}", lambda m: str(hints.get(m.group(1), "")), value)
            value = re.sub(r"\[([^\]]+)\]\(([^)]+)\)", r"\1 (\2)", value)
            return re.sub(r"[*`]{1,2}", "", value).strip()

        kind = step.get("type")
        out = {"flow_id": step.get("flow_id"), "handler": handler, "type": kind, "step_id": step.get("step_id"),
               "brand": self.brand_name(handler) if handler else "", "title": text(here + "title"),
               "description": text(here + "description")}
        if kind == "form":
            fields = step.get("data_schema") or []
            out["fields"] = fields
            out["labels"] = {f["name"]: text(here + "data." + f["name"]) for f in fields if "name" in f}
            out["help"] = {f["name"]: text(here + "data_description." + f["name"]) for f in fields if "name" in f}
            out["errors"] = {k: text(base + "error." + v) or "Something went wrong (%s)." % v
                             for k, v in (step.get("errors") or {}).items()}
        elif kind == "menu":
            options = step.get("menu_options") or []
            pairs = options.items() if isinstance(options, dict) else [(o, "") for o in options]
            out["options"] = [{"id": k, "label": text(here + "menu_options." + k) or v or k.replace("_", " ").title()}
                              for k, v in pairs]
        elif kind == "abort":
            reason = step.get("reason") or ""
            common = {"already_configured": "This is already added to Home Assistant.",
                      "already_in_progress": "This is already being added. Look under Found by Home Assistant.",
                      "missing_credentials": "This brand needs a developer key first. Add it in Home Assistant itself.",
                      "single_instance_allowed": "This is already added to Home Assistant."}
            out["message"] = text(base + "abort." + reason) or common.get(reason) or "Home Assistant stopped here (%s)." % reason
        elif kind == "external":
            out["url"] = step.get("url")
        elif kind == "create_entry":
            out["message"] = step.get("title") or "Added"
            self.changed()
        return out
