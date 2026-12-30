import http.client
import json
import os
import socket
import struct
import sys
import tempfile
import threading
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path[:0] = [ROOT, os.path.join(ROOT, "scripts")]

import check_private  # noqa: E402
from outpost import __main__ as cli  # noqa: E402
from outpost import auth, demo, ha, history, model, scan  # noqa: E402
from outpost.server import App, Server  # noqa: E402
from outpost.store import SettingsError, Store  # noqa: E402
from outpost.ws import WebSocket  # noqa: E402

CODE, PASSWORD = "ABCD-2345", "correct horse"  # private-ok


class Site(unittest.TestCase):
    """Runs the real server on a spare port and talks to it as a browser would."""
    demo = False

    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.store = Store(self.folder.name)
        self.store.set(setup_code=CODE)
        self.app = App(self.store, self.demo)
        self.server = Server(("127.0.0.1", 0), self.app)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.cookie = ""

    def tearDown(self):
        self.server.shutdown()
        self.server.server_close()
        self.app.history.close()
        self.folder.cleanup()

    def ask(self, path, body=None, headers=None):
        link = http.client.HTTPConnection("127.0.0.1", self.server.server_port, timeout=10)
        given = {"Cookie": self.cookie, "X-Outpost": "1"}
        given.update(headers or {})
        link.request("GET" if body is None else "POST", path, None if body is None else json.dumps(body), given)
        reply = link.getresponse()
        text = reply.read()
        self.last = reply
        if reply.getheader("Set-Cookie"):
            self.cookie = reply.getheader("Set-Cookie").split(";")[0]
        link.close()
        return reply.status, json.loads(text.decode()) if "json" in (reply.getheader("Content-Type") or "") else text

    def join(self):
        self.assertEqual(self.ask("/api/setup", {"code": CODE, "password": PASSWORD})[0], 200)


class SignIn(Site):
    def test_nothing_is_readable_before_sign_in(self):
        self.join()
        self.cookie = ""
        for path in ("house", "energy", "settings", "found", "brands", "ha/find", "ha/callback"):
            self.assertEqual(self.ask("/api/" + path)[0], 401, path)
        for path in ("control", "scan", "flow", "device", "ha/token", "settings", "password", "ha/disconnect"):
            self.assertEqual(self.ask("/api/" + path, {})[0], 401, path)
        self.assertEqual(self.ask("/api/status")[1]["home_name"], "")

    def test_setup_needs_the_code_and_works_once(self):
        self.assertEqual(self.ask("/api/setup", {"code": "WRONG", "password": PASSWORD})[0], 400)
        self.assertEqual(self.ask("/api/setup", {"code": CODE, "password": "short"})[0], 400)
        self.join()
        self.assertEqual(self.ask("/api/status")[1]["stage"], "connect")
        self.assertEqual(self.ask("/api/setup", {"code": CODE, "password": PASSWORD})[0], 409)

    def test_guessing_is_stopped(self):
        self.join()
        for _ in range(auth.MAX_TRIES):
            self.assertEqual(self.ask("/api/login", {"password": "nope"})[0], 400)
        self.assertEqual(self.ask("/api/login", {"password": PASSWORD})[0], 429)

    def test_a_burst_of_guesses_is_stopped_too(self):
        self.join()
        self.cookie = ""
        results = []

        def guess():
            link = http.client.HTTPConnection("127.0.0.1", self.server.server_port, timeout=30)
            link.request("POST", "/api/login", json.dumps({"password": "nope"}), {"X-Outpost": "1"})
            results.append(link.getresponse().status)
            link.close()

        crowd = [threading.Thread(target=guess) for _ in range(24)]
        for one in crowd:
            one.start()
        for one in crowd:
            one.join()
        self.assertEqual((results.count(400), results.count(429)), (auth.MAX_TRIES, 24 - auth.MAX_TRIES))

    def test_doctor_can_tell_outpost_from_another_program(self):
        self.store.set(port=self.server.server_port)
        self.assertEqual(cli.running(self.store), "yes")
        with tempfile.TemporaryDirectory() as other:
            stranger = Store(other)
            stranger.set(port=self.server.server_port)
            self.assertEqual(cli.running(stranger), "other")

    def test_a_damaged_settings_file_is_explained(self):
        with tempfile.TemporaryDirectory() as folder:
            for text in ('{"port": 8686,}', '{"port": "abc"}'):
                with open(os.path.join(folder, "config.json"), "w") as f:
                    f.write(text)
                with self.assertRaisesRegex(SettingsError, "damaged"):
                    Store(folder)

    def test_other_websites_cannot_press_buttons(self):
        self.join()
        self.assertEqual(self.ask("/api/logout", {}, {"X-Outpost": ""})[0], 403)

    def test_password_change_signs_everyone_else_out(self):
        self.join()
        old = self.cookie
        self.assertEqual(self.ask("/api/password", {"old": PASSWORD, "new": "another good one"})[0], 200)
        self.assertNotEqual(old, self.cookie)
        self.assertEqual(self.ask("/api/settings")[0], 200)
        self.cookie = old
        self.assertEqual(self.ask("/api/settings")[0], 401)

    def test_reset_from_the_command_line_reaches_a_running_server(self):
        self.join()
        Store(self.folder.name).set(password=None, setup_code=CODE)
        self.assertEqual(self.ask("/api/status")[1]["stage"], "setup")
        self.assertEqual(self.ask("/api/settings")[0], 401)

    def test_saved_files_are_private_and_hold_no_password(self):
        self.join()
        for name in ("config.json", "sessions.json"):
            path = os.path.join(self.folder.name, name)
            if os.name == "posix":
                self.assertEqual(os.stat(path).st_mode & 0o077, 0, name)
            with open(path) as f:
                text = f.read()
            self.assertNotIn(PASSWORD, text)
            self.assertNotIn(self.cookie.split("=")[1], text)

    def test_files_outside_the_page_are_not_served(self):
        for path in ("/../store.py", "/config.json", "/static/app.js", "/%2e%2e/server.py"):
            self.assertIn(self.ask(path)[0], (401, 404), path)

    def test_connect_callback_needs_a_matching_sign_in(self):
        self.join()
        self.ask("/api/ha/callback?code=x&state=made-up")
        self.assertEqual((self.last.status, self.last.getheader("Location")), (303, "/#connect-failed"))
        self.assertIsNone(self.store.get("ha"))


class DemoSite(Site):
    demo = True

    def one(self, entity_id):
        return next(d for d in self.ask("/api/house")[1]["devices"] if d["id"] == entity_id)

    def test_switching_and_dimming(self):
        self.assertEqual(self.one("light.floor_lamp")["state"], "off")
        self.assertEqual(self.ask("/api/control", {"id": "light.floor_lamp", "action": "brightness", "value": 40})[0], 200)
        lamp = self.one("light.floor_lamp")
        self.assertEqual((lamp["state"], lamp["brightness"]), ("on", 40))

    def test_unsafe_or_impossible_requests_are_refused(self):
        for body in ({"id": "lock.front_door", "action": "off"}, {"id": "light.floor_lamp", "action": "brightness", "value": 900},
                     {"id": "climate.living", "action": "mode", "value": "boil"}, {"id": "switch.printer", "action": "on"},
                     {"id": "switch.desk", "action": "brightness", "value": 5}):
            self.assertEqual(self.ask("/api/control", body)[0], 400, body)
        self.assertEqual(self.ask("/api/control", {"id": "light.nope", "action": "on"})[0], 404)

    def test_adding_a_device(self):
        flow = self.ask("/api/found")[1]["found"][0]["flow_id"]
        self.assertEqual(self.ask("/api/flow", {"op": "get", "flow_id": flow})[1]["type"], "form")
        self.assertEqual(self.ask("/api/flow", {"op": "answer", "flow_id": flow, "answers": {"name": "Hall"}})[1]["type"], "create_entry")
        self.assertIn("Hall", [d["name"] for d in self.ask("/api/house")[1]["devices"]])
        self.assertEqual(len(self.ask("/api/scan", {})[1]["found"]), 4)

    def test_rooms_and_preferences(self):
        self.ask("/api/device", {"id": "light.floor_lamp", "new_room": "Attic", "hidden": True})
        lamp = self.one("light.floor_lamp")
        self.assertEqual((lamp["room"], lamp["hidden"]), ("Attic", True))

    def test_energy(self):
        energy = self.ask("/api/energy")[1]
        self.assertEqual((len(energy["meters"]), len(energy["hours"])), (4, 24))
        self.assertGreater(energy["watts"], 0)
        self.ask("/api/device", {"id": energy["meters"][0]["id"], "skip_energy": True})
        self.assertLess(self.ask("/api/energy")[1]["watts"], energy["watts"])


class Rules(unittest.TestCase):
    def test_entities_become_devices(self):
        states = [{"entity_id": "switch.plug", "state": "on", "attributes": {"friendly_name": "Plug"}},
                  {"entity_id": "sensor.plug_power", "state": "0.05", "attributes": {"device_class": "power", "unit_of_measurement": "kW"}},
                  {"entity_id": "switch.led", "state": "on", "attributes": {}}, {"entity_id": "switch.gone", "state": "on", "attributes": {}},
                  {"entity_id": "cover.garage", "state": "closed", "attributes": {"device_class": "garage", "supported_features": 3}},
                  {"entity_id": "sun.sun", "state": "up", "attributes": {}}]
        registry = {"areas": [{"area_id": "k", "name": "Kitchen"}], "devices": [{"id": "d", "area_id": "k"}], "config": {},
                    "entities": [{"entity_id": "switch.plug", "device_id": "d"}, {"entity_id": "sensor.plug_power", "device_id": "d"},
                                 {"entity_id": "switch.led", "entity_category": "config"}, {"entity_id": "switch.gone", "hidden_by": "user"}]}
        devices = {d["id"]: d for d in model.build(states, registry, {})}
        self.assertEqual(set(devices), {"switch.plug", "sensor.plug_power", "cover.garage"})
        self.assertEqual((devices["switch.plug"]["room"], devices["switch.plug"]["watts"]), ("Kitchen", 50))
        self.assertTrue(devices["cover.garage"]["confirm"])
        self.assertEqual(devices["cover.garage"]["controls"], ["close", "open"])

    def test_energy_skips_gaps(self):
        rows = [("a", 0, 1000), ("a", 60, 1000), ("a", 7200, 1000), ("a", 7260, 1000)]
        self.assertAlmostEqual(history.usage(rows)["a"], 120 / 3600.0)
        bars = history.hourly([("a", 86400 - 60, 600), ("a", 86400 - 1, 600)], 86400)
        self.assertGreater(bars[23]["kwh"], 0)
        self.assertEqual(bars[0]["recorded"], 0)

    def test_addresses(self):
        self.assertEqual(ha.clean_url("homeassistant.local"), "http://homeassistant.local:8123")
        self.assertEqual(ha.clean_url("https://ha.example.com/"), "https://ha.example.com")
        self.assertEqual(ha.clean_url("http://[2001:db8::1]:8123/lovelace"), "http://[2001:db8::1]:8123")
        for bad in ("", "ftp://x", "http://", "http://user:pw@host", "http://host:99999"):
            with self.assertRaises(ha.HaError, msg=bad):
                ha.clean_url(bad)

    def test_announcements_are_understood(self):
        service = "_esphomelib._tcp.local"
        name = b"\x04node" + b"\xc0\x0c"
        text = b"\x10mac=aabbccddeeff"
        packet = (struct.pack("!6H", 0, 0x8400, 0, 2, 0, 0) + scan.encode_name(service) + struct.pack("!HHIH", 12, 1, 60, len(name)) + name
                  + name + struct.pack("!HHIH", 16, 1, 60, len(text)) + text)
        self.assertEqual(scan.read_dns(packet), [(service, "PTR", "node." + service), ("node." + service, "TXT", {"mac": "aabbccddeeff"})])
        with self.assertRaises((ValueError, IndexError, struct.error)):
            scan.read_dns(struct.pack("!6H", 0, 0, 0, 1, 0, 0) + b"\xc0\x0c" + bytes(20))
        self.assertEqual(scan.kasa_cipher(scan.kasa_cipher(b"hello"), True), b"hello")

    def test_websocket_handles_split_and_long_messages(self):
        listener = socket.socket()
        listener.bind(("127.0.0.1", 0))
        listener.listen(1)
        long = json.dumps({"text": "x" * 70000}).encode()

        def serve():
            link, _ = listener.accept()
            while b"\r\n\r\n" not in link.recv(4096):
                pass
            link.sendall(b"HTTP/1.1 101 Switching Protocols\r\n\r\n")
            link.sendall(b"\x01\x05{\"a\":" + b"\x89\x00" + b"\x80\x02" + b"1}")  # one message in two parts, with a ping between
            link.sendall(b"\x81\x7f" + struct.pack("!Q", len(long)) + long)
            link.recv(4096)
            link.close()

        threading.Thread(target=serve, daemon=True).start()
        with WebSocket("http://127.0.0.1:%d/api/websocket" % listener.getsockname()[1], 5) as ws:
            self.assertEqual(ws.receive(), {"a": 1})
            self.assertEqual(len(ws.receive()["text"]), 70000)
        listener.close()


class Privacy(unittest.TestCase):
    def test_private_details_are_caught(self):
        dot = "."
        for text in ("192.168" + dot + "1.20", "100" + dot + "80.1.2", "someone@gma" + "il.com", "aa:bb:cc" + ":dd:ee:ff", "/Us" + "ers/sam/x",
                     "ey" + "JhbGciOiJIUzI1.eyJpc3MiOiIx" + "MjM0NTY3", 'token = "' + 'abcdefghijklmnop"', "box.tail1234" + ".ts.net"):
            self.assertTrue(list(check_private.problems_in("f", text)), text)
        for text in ("192.0.2.31", "sam@example.com", "10.0.0.0/8", "http://homeassistant.local:8123", "version 1.2.3"):
            self.assertFalse(list(check_private.problems_in("f", text)), text)


class DemoMatchesReal(unittest.TestCase):
    def test_the_demo_offers_everything_the_real_one_does(self):
        for name in ("states", "registry", "call", "set_area", "create_area", "discovered", "brands", "flow_start", "flow_get", "flow_answer", "flow_cancel", "forget"):
            self.assertTrue(callable(getattr(demo.DemoHome, name)) and callable(getattr(ha.HomeAssistant, name)), name)


if __name__ == "__main__":
    unittest.main()
