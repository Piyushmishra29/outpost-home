"""Looks around the local network for smart home gear, using only polite "who's there?" messages.

Nothing is logged in to, changed or port-scanned. The one exception is a check for Home
Assistant itself on port 8123, used only when it doesn't announce itself.
"""
import json
import re
import socket
import struct
import threading
import time
from concurrent.futures import ThreadPoolExecutor

from .ha import looks_like_ha

# Announced service -> (Home Assistant handler, what to call it)
SERVICES = {
    "_hue._tcp.local": ("hue", "Philips Hue bridge"),
    "_shelly._tcp.local": ("shelly", "Shelly device"),
    "_esphomelib._tcp.local": ("esphome", "ESPHome device"),
    "_wled._tcp.local": ("wled", "WLED light"),
    "_googlecast._tcp.local": ("cast", "Google Cast speaker or TV"),
    "_androidtvremote2._tcp.local": ("androidtv_remote", "Android TV"),
    "_sonos._tcp.local": ("sonos", "Sonos speaker"),
    "_airplay._tcp.local": ("apple_tv", "AirPlay speaker or TV"),
    "_matterc._udp.local": ("matter", "Matter device, ready to pair"),
    "_matter._tcp.local": ("matter", "Matter device"),
    "_hap._tcp.local": ("homekit_controller", "HomeKit accessory"),
    "_miio._udp.local": ("xiaomi_miio", "Xiaomi device"),
    "_nanoleafapi._tcp.local": ("nanoleaf", "Nanoleaf light"),
    "_elg._tcp.local": ("elgato", "Elgato light"),
    "_bond._tcp.local": ("bond", "Bond hub"),
    "_lutron._tcp.local": ("lutron_caseta", "Lutron bridge"),
    "_axis-video._tcp.local": ("axis", "Axis camera"),
    "_ipp._tcp.local": ("ipp", "Printer"),
}
HA_SERVICE = "_home-assistant._tcp.local"
SSDP_HINTS = (
    ("roku", "roku", "Roku"), ("samsung", "samsungtv", "Samsung TV"), ("webos", "webostv", "LG TV"),
    ("sonos", "sonos", "Sonos speaker"), ("belkin", "wemo", "Wemo device"), ("ipbridge", "hue", "Philips Hue bridge"),
)


def my_address():
    """This computer's address on the home network. No packet is actually sent."""
    probe = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        probe.connect(("192.0.2.1", 9))
        return probe.getsockname()[0]
    except OSError:
        return "127.0.0.1"
    finally:
        probe.close()


def _udp(seconds, sends, port=0, broadcast=False):
    """Sends a few datagrams, then yields (data, address) until time is up."""
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        if broadcast:
            sock.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
        else:
            sock.setsockopt(socket.IPPROTO_IP, socket.IP_MULTICAST_TTL, 2)
            try:
                sock.setsockopt(socket.IPPROTO_IP, socket.IP_MULTICAST_IF, socket.inet_aton(my_address()))
            except OSError:
                pass
        sock.bind(("", port))
        end = time.time() + seconds
        for _ in range(2 if sends else 1):  # twice, because UDP gets lost on busy Wi-Fi
            for payload, target in sends:
                try:
                    sock.sendto(payload, target)
                except OSError:
                    pass
            stop = min(end, time.time() + seconds / 2.0) if sends else end
            while time.time() < stop:
                sock.settimeout(max(0.05, stop - time.time()))
                try:
                    data, address = sock.recvfrom(65535)
                except socket.timeout:
                    break
                except OSError:
                    continue
                yield data, address[0]
    finally:
        sock.close()


# mDNS: how Hue, Shelly, Cast, HomeKit, Matter and Home Assistant announce themselves

def encode_name(name):
    return b"".join(struct.pack("B", len(p)) + p for p in (s.encode() for s in name.strip(".").split("."))) + b"\0"


def read_name(data, at):
    parts, after, hops = [], None, 0
    while True:
        size = data[at]
        if size & 0xC0 == 0xC0:
            hops += 1
            if hops > 20:
                raise ValueError("name loop")
            if after is None:
                after = at + 2
            at = (size & 0x3F) << 8 | data[at + 1]
        elif size == 0:
            return ".".join(parts), after if after is not None else at + 1
        else:
            parts.append(data[at + 1:at + 1 + size].decode("utf-8", "replace"))
            at += 1 + size


def read_dns(data):
    questions, *counts = struct.unpack("!4H", data[4:12])
    at, records = 12, []
    for _ in range(questions):
        at = read_name(data, at)[1] + 4
    for _ in range(sum(counts)):
        name, at = read_name(data, at)
        kind, _, _, size = struct.unpack("!HHIH", data[at:at + 10])
        at += 10
        body = data[at:at + size]
        if kind == 12:
            records.append((name, "PTR", read_name(data, at)[0]))
        elif kind == 33:
            records.append((name, "SRV", (struct.unpack("!H", body[4:6])[0], read_name(data, at + 6)[0])))
        elif kind == 1 and size == 4:
            records.append((name, "A", socket.inet_ntoa(body)))
        elif kind == 16:
            text, i = {}, 0
            while i < size:
                piece = body[i + 1:i + 1 + body[i]].decode("utf-8", "replace")
                i += 1 + body[i]
                if "=" in piece:
                    key, value = piece.split("=", 1)
                    text[key.lower()] = value
            records.append((name, "TXT", text))
        at += size
    return records


def mdns(seconds, services):
    query = b"".join([struct.pack("!6H", 0, 0, len(services), 0, 0, 0)]
                     + [encode_name(s) + struct.pack("!HH", 12, 0x8001) for s in services])
    found = []
    for data, address in _udp(seconds, [(query, ("224.0.0.251", 5353))]):
        try:
            records = read_dns(data)
        except (IndexError, ValueError, struct.error, OSError):
            continue
        texts = {n: v for n, k, v in records if k == "TXT"}
        ports = {n: v[0] for n, k, v in records if k == "SRV"}
        for name, kind, value in records:
            if kind == "PTR" and name.lower() in services:
                found.append({"service": name.lower(), "name": value[:-len(name) - 1] if value.endswith(name) else value,
                              "ip": address, "text": texts.get(value, {}), "port": ports.get(value)})
    return found


def scan_mdns(seconds):
    for item in mdns(seconds, list(SERVICES)):
        handler, label = SERVICES[item["service"]]
        text = item["text"]
        name = text.get("fn") or text.get("friendly_name") or item["name"]
        mac = text.get("mac") or text.get("deviceid") or ""
        yield {"ip": item["ip"], "handler": handler, "label": label, "name": name, "mac": mac,
               "model": text.get("md") or text.get("model") or ""}


# Brand-specific hellos

def scan_wiz(seconds):
    hello = json.dumps({"method": "getPilot", "params": {}}).encode()
    for data, ip in _udp(seconds, [(hello, ("255.255.255.255", 38899))], broadcast=True):
        try:
            mac = json.loads(data.decode())["result"]["mac"]
        except (ValueError, KeyError, TypeError):
            continue
        yield {"ip": ip, "handler": "wiz", "label": "WiZ light or plug", "name": "", "mac": mac}


def kasa_cipher(data, decrypt=False):
    key, out = 171, bytearray()
    for byte in data:
        out.append(byte ^ key)
        key = byte if decrypt else byte ^ key
    return bytes(out)


def scan_tplink(seconds):
    old = kasa_cipher(b'{"system":{"get_sysinfo":{}}}')
    new = bytes.fromhex("020000010000000000000000463cb5d3")
    target = "255.255.255.255"
    for data, ip in _udp(seconds, [(old, (target, 9999)), (new, (target, 20002))], broadcast=True):
        try:
            if data[:1] == b"\x02":
                info = json.loads(data[16:].decode("utf-8", "replace"))["result"]
                yield {"ip": ip, "handler": "tplink", "label": "TP-Link Tapo or Kasa device", "name": "",
                       "mac": info.get("mac") or "", "model": info.get("device_model") or ""}
            else:
                info = json.loads(kasa_cipher(data, True).decode("utf-8", "replace"))["system"]["get_sysinfo"]
                yield {"ip": ip, "handler": "tplink", "label": "TP-Link Kasa device", "name": info.get("alias") or "",
                       "mac": info.get("mac") or info.get("mic_mac") or "", "model": info.get("model") or ""}
        except (ValueError, KeyError, TypeError, AttributeError):
            continue


def scan_yeelight(seconds):
    hello = b'M-SEARCH * HTTP/1.1\r\nHOST: 239.255.255.250:1982\r\nMAN: "ssdp:discover"\r\nST: wifi_bulb\r\n'
    for data, ip in _udp(seconds, [(hello, ("239.255.255.250", 1982))]):
        if b"yeelight" in data.lower():
            yield {"ip": ip, "handler": "yeelight", "label": "Yeelight", "name": "", "mac": ""}


def scan_lifx(seconds):
    hello = struct.pack("<HHI", 36, 0x3400, 0x4F55) + bytes(24) + struct.pack("<HH", 2, 0)
    for data, ip in _udp(seconds, [(hello, ("255.255.255.255", 56700))], broadcast=True):
        if len(data) >= 36 and struct.unpack("<H", data[32:34])[0] == 3:
            yield {"ip": ip, "handler": "lifx", "label": "LIFX light", "name": "", "mac": data[8:14].hex()}


def scan_govee(seconds):
    hello = json.dumps({"msg": {"cmd": "scan", "data": {"account_topic": "reserve"}}}).encode()
    for data, ip in _udp(seconds, [(hello, ("239.255.255.250", 4001))], port=4002):
        try:
            info = json.loads(data.decode())["msg"]["data"]
        except (ValueError, KeyError, TypeError):
            continue
        yield {"ip": ip, "handler": "govee_light_local", "label": "Govee light", "name": "",
               "mac": "", "model": str(info.get("sku") or "")}


def scan_tuya(seconds):
    # Tuya gear announces itself every few seconds, so this only listens.
    for data, ip in _udp(max(seconds, 6), [], port=6667, broadcast=True):
        if data[:4] in (b"\x00\x00\x55\xaa", b"\x00\x00\x66\x99"):
            yield {"ip": ip, "handler": "tuya", "label": "Tuya or Smart Life device", "name": "", "mac": ""}


def scan_ssdp(seconds):
    hello = b'M-SEARCH * HTTP/1.1\r\nHOST: 239.255.255.250:1900\r\nMAN: "ssdp:discover"\r\nMX: 2\r\nST: ssdp:all\r\n\r\n'
    for data, ip in _udp(seconds, [(hello, ("239.255.255.250", 1900))]):
        text = data.decode("utf-8", "replace").lower()
        for hint, handler, label in SSDP_HINTS:
            if hint in text:
                yield {"ip": ip, "handler": handler, "label": label, "name": "", "mac": ""}
                break


SCANNERS = (scan_mdns, scan_wiz, scan_tplink, scan_yeelight, scan_lifx, scan_govee, scan_tuya, scan_ssdp)


def plain_mac(text):
    text = re.sub(r"[^0-9a-f]", "", str(text or "").lower())
    return text if len(text) == 12 else ""


def scan(seconds=4):
    """Runs every scanner side by side. One failing (say, a busy port) never stops the rest."""
    found, problems, lock = {}, [], threading.Lock()

    def run(scanner):
        try:
            for item in scanner(seconds):
                item["mac"] = plain_mac(item.get("mac"))
                item.setdefault("model", "")
                with lock:
                    old = found.setdefault((item["ip"], item["handler"]), item)
                    for key, value in item.items():
                        old[key] = old.get(key) or value
        except Exception as error:  # noqa: BLE001 - reported to the user below
            with lock:
                problems.append("%s: %s" % (scanner.__name__[5:], error))

    with ThreadPoolExecutor(len(SCANNERS)) as pool:
        list(pool.map(run, SCANNERS))
    return {"found": sorted(found.values(), key=lambda d: (d["label"], tuple(int(p) for p in d["ip"].split(".")))),
            "problems": problems, "address": my_address()}


def find_home_assistant(seconds=3):
    """Announcements first, then the usual addresses, then a quick look along the home network."""
    urls = []
    try:
        for item in mdns(seconds, [HA_SERVICE]):
            urls.append(item["text"].get("internal_url") or "http://%s:%d" % (item["ip"], item["port"] or 8123))
    except OSError:
        pass
    urls += ["http://127.0.0.1:8123", "http://homeassistant.local:8123"]
    urls = [u.rstrip("/") for u in dict.fromkeys(urls)]
    with ThreadPoolExecutor(32) as pool:
        good = [u for u, ok in zip(urls, pool.map(looks_like_ha, urls)) if ok]
        if "http://127.0.0.1:8123" in good:  # the same one again, under this machine's other names
            good = [u for u in good if u not in ("http://%s:8123" % my_address(), "http://homeassistant.local:8123")]
        if not good:
            here = my_address()
            if not here.startswith("127."):
                net = here.rsplit(".", 1)[0]
                near = ["http://%s.%d:8123" % (net, n) for n in range(1, 255)]
                good = [u for u, ok in zip(near, pool.map(lambda u: _open(u) and looks_like_ha(u), near)) if ok]
    return good


def _open(url):
    host, port = url.split("//")[1].split(":")
    try:
        socket.create_connection((host, int(port)), 0.6).close()
        return True
    except OSError:
        return False
