"""A pretend house, so anyone can try Outpost before connecting anything."""
import math
import time

from .ha import HaError

ROOMS = {"living": "Living room", "kitchen": "Kitchen", "bedroom": "Bedroom", "study": "Study", "outside": "Outside"}
C = {"supported_color_modes": ["color_temp"], "min_color_temp_kelvin": 2200, "max_color_temp_kelvin": 6500}
# id, room, state, name, attributes, typical watts when on
THINGS = [
    ("light.ceiling", "living", "on", "Ceiling light", dict(C, brightness=178, color_temp_kelvin=3000), None),
    ("light.floor_lamp", "living", "off", "Floor lamp", dict(C), None),
    ("switch.tv_plug", "living", "on", "TV plug", {}, 84),
    ("media_player.speaker", "living", "playing", "Speaker", {"supported_features": 1 | 4 | 128 | 256 | 16384, "volume_level": 0.35, "media_title": "Morning radio"}, None),
    ("climate.living", "living", "cool", "Air conditioner", {"supported_features": 1, "temperature": 24, "current_temperature": 25.5, "hvac_modes": ["off", "cool", "fan_only", "dry"], "min_temp": 16, "max_temp": 30, "target_temp_step": 1}, None),
    ("cover.curtain", "living", "open", "Curtain", {"supported_features": 11, "device_class": "curtain"}, None),
    ("switch.fridge", "kitchen", "on", "Fridge", {}, 62),
    ("switch.kettle", "kitchen", "off", "Kettle", {}, 1850),
    ("light.counter", "kitchen", "on", "Counter lights", {"supported_color_modes": ["brightness"], "brightness": 255}, None),
    ("binary_sensor.leak", "kitchen", "off", "Sink leak sensor", {"device_class": "moisture"}, None),
    ("light.bedside", "bedroom", "off", "Bedside light", dict(C), None),
    ("fan.ceiling_fan", "bedroom", "on", "Ceiling fan", {"supported_features": 1, "percentage": 50}, None),
    ("sensor.bedroom_temperature", "bedroom", "23.4", "Bedroom temperature", {"device_class": "temperature", "unit_of_measurement": "°C"}, None),
    ("sensor.bedroom_humidity", "bedroom", "58", "Bedroom humidity", {"device_class": "humidity", "unit_of_measurement": "%"}, None),
    ("switch.desk", "study", "on", "Desk", {}, 118),
    ("light.desk_lamp", "study", "on", "Desk lamp", dict(C, brightness=128, color_temp_kelvin=4200), None),
    ("switch.printer", "study", "unavailable", "Printer plug", {}, None),
    ("lock.front_door", "outside", "locked", "Front door", {}, None),
    ("cover.garage", "outside", "closed", "Garage door", {"supported_features": 11, "device_class": "garage"}, None),
    ("binary_sensor.porch", "outside", "on", "Porch motion", {"device_class": "motion"}, None),
    ("scene.movie_night", "", "unknown", "Movie night", {}, None),
    ("scene.good_night", "", "unknown", "Good night", {}, None),
]


class DemoHome:
    demo = True
    connected = True

    def __init__(self):
        self.things = [{"id": i, "room": r, "state": s, "name": n, "attributes": dict(a), "watts": w}
                       for i, r, s, n, a, w in THINGS]
        self.rooms = dict(ROOMS)
        self.pending = [
            {"flow_id": "demo-wiz", "handler": "wiz", "name": "Hallway bulb", "brand": "WiZ", "detail": "192.0.2.31"},
            {"flow_id": "demo-hue", "handler": "hue", "name": "Hue Bridge", "brand": "Philips Hue", "detail": "192.0.2.20"},
        ]

    def forget(self):
        pass

    changed = forget

    @staticmethod
    def power(thing, when):
        if thing["watts"] is None or thing["state"] != "on":
            return 0.0
        wave = math.sin(when / 900.0 + len(thing["id"])) * 0.12 + math.sin(when / 7000.0) * 0.18
        return round(thing["watts"] * (1 + wave), 1)

    def states(self, fresh=False):
        out = []
        for t in self.things:
            out.append({"entity_id": t["id"], "state": t["state"], "attributes": dict(t["attributes"], friendly_name=t["name"])})
            if t["watts"] is not None:
                out.append({"entity_id": "sensor.%s_power" % t["id"].split(".")[1], "state": str(self.power(t, time.time())),
                            "attributes": {"device_class": "power", "unit_of_measurement": "W", "friendly_name": t["name"] + " power"}})
        return out

    def registry(self):
        entities = []
        for t in self.things:
            for key in [t["id"]] + (["sensor.%s_power" % t["id"].split(".")[1]] if t["watts"] is not None else []):
                entities.append({"entity_id": key, "device_id": t["id"], "area_id": None})
        return {"areas": [{"area_id": k, "name": v} for k, v in self.rooms.items()],
                "devices": [{"id": t["id"], "area_id": t["room"] or None} for t in self.things],
                "entities": entities, "config": {"currency": "USD", "unit_system": {"temperature": "°C"}, "version": "demo"}}

    def past(self, now):
        """A day of made-up power readings for the Energy page."""
        for when in range(int(now) - 86400, int(now), 240):
            hour = time.localtime(when).tm_hour
            quiet = 0.25 if hour < 7 else 1.0
            yield when, {"sensor.%s_power" % t["id"].split(".")[1]: self.power(t, when) * (1 if "fridge" in t["id"] else quiet)
                         for t in self.things if t["watts"] is not None}

    def call(self, domain, service, data):
        t = next(t for t in self.things if t["id"] == data["entity_id"])
        a = t["attributes"]
        if service in ("turn_on", "turn_off") and domain not in ("scene", "script"):
            t["state"] = "playing" if domain == "media_player" and service == "turn_on" else service[5:]
            if domain == "light" and service == "turn_on":
                a["brightness"] = round(data.get("brightness_pct", 0) * 2.55) or a.get("brightness") or 200
                if "color_temp_kelvin" in data:
                    a["color_temp_kelvin"] = data["color_temp_kelvin"]
        elif domain == "cover" and service != "stop_cover":
            t["state"] = {"open_cover": "open", "close_cover": "closed"}[service]
        elif service == "set_temperature":
            a["temperature"] = data["temperature"]
        elif service == "set_hvac_mode":
            t["state"] = data["hvac_mode"]
        elif service == "set_percentage":
            a["percentage"] = data["percentage"]
            t["state"] = "on" if data["percentage"] else "off"
        elif service == "volume_set":
            a["volume_level"] = data["volume_level"]
        elif service == "media_play_pause":
            t["state"] = "paused" if t["state"] == "playing" else "playing"

    def set_area(self, entity_id, area_id):
        next(t for t in self.things if t["id"] == entity_id)["room"] = area_id or ""

    def create_area(self, name):
        key = name.lower().replace(" ", "_")
        self.rooms[key] = name
        return key

    def discovered(self):
        return list(self.pending)

    def brands(self):
        names = {"wiz": "WiZ", "hue": "Philips Hue", "tplink": "TP-Link Smart Home", "tuya": "Tuya", "shelly": "Shelly",
                 "cast": "Google Cast", "matter": "Matter", "esphome": "ESPHome"}
        return {k: {"name": v, "handler": k} for k, v in names.items()}

    def _form(self, handler, flow_id):
        name = self.brands().get(handler, {}).get("name", handler)
        return {"flow_id": flow_id, "handler": handler, "type": "form", "step_id": "user", "brand": name, "title": "",
                "description": "This is a demo. In a real house, Home Assistant asks its questions here.",
                "fields": [{"name": "name", "type": "string", "required": True, "default": name + " light"}],
                "labels": {"name": "Name"}, "help": {}, "errors": {}}

    def flow_start(self, handler):
        return self._form(handler, "demo-new-" + handler)

    def flow_get(self, flow_id):
        return self._form(flow_id.rsplit("-", 1)[-1], flow_id)

    def flow_answer(self, flow_id, answers):
        name = str(answers.get("name") or "").strip()[:60]
        if not name:
            raise HaError("Give it a name first.", 400)
        self.pending = [f for f in self.pending if f["flow_id"] != flow_id]
        self.things.append({"id": "light.demo_%d" % len(self.things), "room": "", "state": "off", "name": name,
                            "attributes": dict(C), "watts": None})
        return {"flow_id": flow_id, "type": "create_entry", "message": name, "handler": "", "brand": ""}

    def flow_cancel(self, flow_id):
        pass


def demo_scan():
    rows = [("192.0.2.31", "wiz", "WiZ light or plug", "", ""), ("192.0.2.20", "hue", "Philips Hue bridge", "Hue Bridge", "BSB002"),
            ("192.0.2.44", "tplink", "TP-Link Tapo or Kasa device", "", "P110"), ("192.0.2.52", "cast", "Google Cast speaker or TV", "Kitchen display", "Nest Hub")]
    return {"found": [{"ip": a, "handler": b, "label": c, "name": d, "model": e, "mac": ""} for a, b, c, d, e in rows],
            "problems": [], "address": "192.0.2.10"}
