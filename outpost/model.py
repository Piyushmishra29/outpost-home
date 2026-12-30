"""Turns Home Assistant's long list of entities into rooms and devices a person recognises."""

# What Outpost can do to each kind of device. Anything not listed is shown but never controlled.
ACTIONS = {
    "light": {"on", "off", "brightness", "warmth"},
    "switch": {"on", "off"},
    "input_boolean": {"on", "off"},
    "fan": {"on", "off", "speed"},
    "humidifier": {"on", "off"},
    "cover": {"open", "close", "stop"},
    "climate": {"temperature", "mode"},
    "media_player": {"on", "off", "play_pause", "volume"},
    "vacuum": {"start", "dock"},
    "scene": {"run"},
    "script": {"run"},
}
TOGGLES = ("light", "switch", "input_boolean", "fan", "humidifier")
VIEW_ONLY = ("lock", "sensor", "binary_sensor")
SENSORS = {"temperature", "humidity", "power", "carbon_dioxide", "pm25", "illuminance", "battery"}
BINARY = {
    "motion": ("Motion", "Clear"), "occupancy": ("Occupied", "Empty"), "presence": ("Home", "Away"),
    "door": ("Open", "Closed"), "window": ("Open", "Closed"), "garage_door": ("Open", "Closed"),
    "opening": ("Open", "Closed"), "smoke": ("Smoke!", "Clear"), "gas": ("Gas!", "Clear"),
    "carbon_monoxide": ("CO!", "Clear"), "moisture": ("Wet!", "Dry"),
}
RISKY_COVERS = {"garage", "door", "gate"}
OFFLINE = ("unavailable", "unknown")


class BadRequest(Exception):
    pass


def number(value):
    try:
        value = float(value)
    except (TypeError, ValueError):
        return None
    return value if value == value and abs(value) != float("inf") else None


def watts(state):
    attributes = state.get("attributes") or {}
    if attributes.get("device_class") != "power":
        return None
    value = number(state.get("state"))
    scale = {"W": 1, "kW": 1000, "mW": 0.001}.get(attributes.get("unit_of_measurement"))
    return None if value is None or scale is None else value * scale


def _supports(attributes, bit):
    return bool(int(attributes.get("supported_features") or 0) & bit)


def _controls(domain, attributes):
    out = set(ACTIONS.get(domain, ()))
    if domain == "light":
        modes = set(attributes.get("supported_color_modes") or [])
        if not modes - {"onoff", "unknown"}:
            out.discard("brightness")
        if "color_temp" not in modes:
            out.discard("warmth")
    elif domain == "fan" and not _supports(attributes, 1):
        out.discard("speed")
    elif domain == "cover":
        out = {a for a, bit in (("open", 1), ("close", 2), ("stop", 8)) if _supports(attributes, bit)}
    elif domain == "climate" and not _supports(attributes, 1):
        out.discard("temperature")
    elif domain == "media_player":
        needs = {"on": 128, "off": 256, "volume": 4, "play_pause": 1 | 16384}
        out = {a for a, bits in needs.items() if _supports(attributes, bits)}
    return sorted(out)


def build(states, registry, prefs):
    areas = {a["area_id"]: a["name"] for a in registry["areas"]}
    devices = {d["id"]: d for d in registry["devices"]}
    entities = {e["entity_id"]: e for e in registry["entities"]}
    out = []
    for state in states:
        entity_id = state["entity_id"]
        domain = entity_id.split(".", 1)[0]
        attributes = state.get("attributes") or {}
        kind = attributes.get("device_class")
        if domain not in ACTIONS and domain not in VIEW_ONLY:
            continue
        if domain == "sensor" and kind not in SENSORS or domain == "binary_sensor" and kind not in BINARY:
            continue
        entry = entities.get(entity_id) or {}
        if entry.get("hidden_by") or entry.get("disabled_by"):
            continue
        # Settings and diagnostics are clutter, except power and battery readings.
        if entry.get("entity_category") and kind not in ("power", "battery"):
            continue
        device = devices.get(entry.get("device_id")) or {}
        area = entry.get("area_id") or device.get("area_id")
        mine = prefs.get(entity_id) or {}
        value = state.get("state")
        item = {
            "id": entity_id, "domain": domain, "kind": kind,
            "name": attributes.get("friendly_name") or entity_id,
            "room": areas.get(area, ""), "room_id": area if area in areas else "",
            "device_id": entry.get("device_id") or "", "movable": bool(entry),
            "state": value, "online": value != "unavailable" and not (domain == "sensor" and value in OFFLINE),
            "controls": _controls(domain, attributes),
            "hidden": bool(mine.get("hidden")), "skip_energy": bool(mine.get("skip_energy")),
            "confirm": bool(mine.get("confirm")) or domain == "cover" and kind in RISKY_COVERS,
        }
        if domain == "light" and attributes.get("brightness") is not None:
            item["brightness"] = max(1, round(attributes["brightness"] / 255 * 100))
        if "warmth" in item["controls"]:
            item["warmth"] = attributes.get("color_temp_kelvin")
            item["warmth_range"] = [attributes.get("min_color_temp_kelvin") or 2200,
                                    attributes.get("max_color_temp_kelvin") or 6500]
        if domain == "fan":
            item["speed"] = attributes.get("percentage")
        if domain == "climate":
            item.update(target=attributes.get("temperature"), current=attributes.get("current_temperature"),
                        modes=attributes.get("hvac_modes") or [], unit=registry["config"].get("unit_system", {}).get("temperature", "°"),
                        limits=[attributes.get("min_temp", 7), attributes.get("max_temp", 35)],
                        step=attributes.get("target_temp_step") or 0.5)
        if domain == "media_player":
            item["title"] = attributes.get("media_title") or ""
            if attributes.get("volume_level") is not None:
                item["volume"] = round(attributes["volume_level"] * 100)
        if domain == "sensor":
            reading = number(value)
            if reading is None:
                item["online"] = False
            else:
                item["reading"] = round(reading, 1)
            item["unit"] = attributes.get("unit_of_measurement") or ""
            if kind == "power":
                item["watts"] = watts(state)
        if domain == "binary_sensor":
            item["text"] = BINARY[kind][0 if value == "on" else 1] if value in ("on", "off") else "No signal"
        out.append(item)
    # A plug and its power meter share a device: show the watts on the switch.
    meters = {}
    for item in out:
        if item.get("watts") is not None and item["device_id"]:
            meters.setdefault(item["device_id"], []).append(item)
    for item in out:
        found = meters.get(item["device_id"], [])
        if item["domain"] in ("switch", "light") and len(found) == 1:
            item["watts"] = found[0]["watts"]
    out.sort(key=lambda d: (d["room"] == "", d["room"].lower(), d["domain"] in VIEW_ONLY, d["name"].lower()))
    return out


def _amount(value, low, high):
    value = number(value)
    if value is None or not low <= value <= high:
        raise BadRequest("That value is out of range.")
    return value


def command(item, action, value=None):
    """Checks a request against what the device can do. Returns (domain, service, data)."""
    if action not in item["controls"]:
        raise BadRequest("%s can't do that." % item["name"])
    if not item["online"]:
        raise BadRequest("%s isn't answering right now." % item["name"])
    domain, data = item["domain"], {"entity_id": item["id"]}
    if action in ("on", "off"):
        return domain, "turn_" + action, data
    if action == "brightness":
        return domain, "turn_on", dict(data, brightness_pct=int(_amount(value, 1, 100)))
    if action == "warmth":
        return domain, "turn_on", dict(data, color_temp_kelvin=int(_amount(value, *item["warmth_range"])))
    if action == "speed":
        return domain, "set_percentage", dict(data, percentage=int(_amount(value, 0, 100)))
    if domain == "cover":
        return domain, action + "_cover", data
    if action == "temperature":
        return domain, "set_temperature", dict(data, temperature=_amount(value, *item["limits"]))
    if action == "mode":
        if value not in item["modes"]:
            raise BadRequest("%s doesn't have that mode." % item["name"])
        return domain, "set_hvac_mode", dict(data, hvac_mode=value)
    if action == "play_pause":
        return domain, "media_play_pause", data
    if action == "volume":
        return domain, "volume_set", dict(data, volume_level=_amount(value, 0, 100) / 100)
    if domain == "vacuum":
        return domain, {"start": "start", "dock": "return_to_base"}[action], data
    return domain, "turn_on", data
