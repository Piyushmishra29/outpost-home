"""Outpost's command line. Run 'python3 -m outpost --help' to see what it can do."""
import argparse
import http.client
import ipaddress
import json
import os
import platform
import signal
import socket
import struct
import sys
import tempfile
import threading
import urllib.request
import webbrowser
from urllib.parse import urlsplit

if sys.version_info < (3, 7):
    sys.exit("Outpost needs Python 3.7 or newer. This is Python %s." % platform.python_version())

from . import __version__, auth, ha, model, scan  # noqa: E402
from .server import App, Server  # noqa: E402
from .store import SettingsError, Store  # noqa: E402


HOME_NETS = [ipaddress.ip_network(n) for n in ("10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16")]


def ensure_code(store):
    if not store.get("password") and not store.get("setup_code"):
        store.set(setup_code=auth.new_setup_code())
    return store.get("setup_code")


def show_address(store, port):
    code = ensure_code(store) if not store.get("password") else None
    end = "/#setup=" + code if code else "/"
    print("\n  Outpost is ready.\n")
    print("  On this computer:  http://localhost:%d%s" % (port, end))
    if store.get("bind") not in ("127.0.0.1", "localhost"):
        here = scan.my_address()
        if any(ipaddress.ip_address(here) in net for net in HOME_NETS):
            print("  On your phone:     http://%s:%d%s" % (here, port, end))
    if code:
        print("\n  Setup code: %s   (needed once, to choose your password)" % code)
    print()


def set_port(store, port):
    if not 1024 <= port <= 65535:
        sys.exit("Choose a port between 1024 and 65535.")
    if port != store.get("port"):
        store.set(port=port)


def running(store):
    """'yes' if this Outpost answers on its port, 'other' if something else does, 'no' if nothing does."""
    port = store.get("port")
    try:
        with urllib.request.urlopen("http://127.0.0.1:%d/api/status" % port, timeout=4) as reply:
            return "yes" if json.loads(reply.read().decode("utf-8")).get("install") == store.install_id else "other"
    except (OSError, ValueError, AttributeError, http.client.HTTPException):
        pass
    try:
        socket.create_connection(("127.0.0.1", port), 2).close()
        return "other"
    except OSError:
        return "no"


def cmd_running(_):
    return 0 if running(Store()) == "yes" else 1


def cmd_port(args):
    set_port(Store(), args.number)
    print("Outpost will use port %d. Restart it for this to take effect: ./install.sh" % args.number)


def serve(args, demo=False):
    store = Store(tempfile.mkdtemp(prefix="outpost-demo-")) if demo else Store()
    if args.port and not demo:
        set_port(store, args.port)  # remembered, so doctor and the rest look in the same place
    port = args.port or store.get("port")
    bind = "127.0.0.1" if demo else (args.bind or store.get("bind"))
    app = App(store, demo)
    try:
        server = Server((bind, port), app)
    except OSError as error:
        sys.exit("Outpost can't use port %d (%s). Is it already running? Try --port %d." % (port, error.strerror, port + 1))
    if demo:
        print("\n  Demo house (nothing real, nothing saved):  http://localhost:%d/\n  Press Ctrl+C to stop.\n" % port)
    else:
        show_address(store, port)
    sys.stdout.flush()  # so the address shows up in service logs too
    app.start_recording()

    def stop(*_):
        app.stop.set()
        threading.Thread(target=server.shutdown, daemon=True).start()

    signal.signal(signal.SIGTERM, stop)
    signal.signal(signal.SIGINT, stop)
    if args.open:
        code = "" if demo or not store.get("setup_code") else "#setup=" + store.get("setup_code")
        webbrowser.open("http://localhost:%d/%s" % (port, code))
    server.serve_forever()
    server.server_close()
    app.history.close()


def address_kind(url):
    host = urlsplit(url).hostname or ""
    if host in ("localhost", "127.0.0.1", "::1"):
        return "this computer"
    return "a home network name" if host.endswith(".local") else "another address"


def doctor(_):
    """A check-up that is safe to paste anywhere: no addresses, names, passwords or keys."""
    lines, bad = [], 0

    def say(ok, text, fix=""):
        nonlocal bad
        bad += not ok
        lines.append(("ok    " if ok else "FIX   ") + text + ("\n        -> " + fix if fix and not ok else ""))

    bits = struct.calcsize("P") * 8
    say(True, "Outpost %s, Python %s, %s %s, %d-bit" % (__version__, platform.python_version(), platform.system(), platform.machine(), bits))
    if bits == 32:
        lines.append("note  Outpost is fine on 32-bit. Home Assistant itself needs a 64-bit machine.")
    store = Store()
    say(True, "Settings folder is writable" if os.access(store.folder, os.W_OK) else "Settings folder exists")
    if os.name == "posix" and os.path.exists(store.path):
        say(os.stat(store.path).st_mode & 0o077 == 0, "Settings file is private to you", "chmod 600 ~/.outpost/config.json")
    port = store.get("port")
    state = running(store)
    say(state == "yes", {"yes": "Outpost is running on port %d", "no": "Outpost isn't running on port %d",
                         "other": "Another program is using port %d"}[state] % port,
        "Install or restart it: ./install.sh (on Windows, double-click start-windows.bat)" if state == "no"
        else "Choose another port: python3 -m outpost port %d, then ./install.sh" % (port + 1))
    say(bool(store.get("password")), "Password chosen", "Open Outpost in a browser. The code is: python3 -m outpost setup-code")
    settings = store.get("ha")
    say(bool(settings), "Home Assistant linked", "Open Outpost and choose Connect")
    if settings:
        up = ha.looks_like_ha(settings["url"], 8)
        say(up, "Home Assistant answers (at %s)" % address_kind(settings["url"]),
            "Check it's switched on. If its address changed, reconnect it in Settings")
        if up:
            try:
                home = ha.HomeAssistant(store)
                home.check(settings)
                devices = model.build(home.states(), home.registry(), store.get("devices"))
                say(True, "Signed in to Home Assistant %s" % home.registry()["config"].get("version"))
                counts = {}
                for item in devices:
                    counts[item["domain"]] = counts.get(item["domain"], 0) + 1
                say(bool(devices), "%d devices: %s" % (len(devices), ", ".join("%d %s" % (n, d) for d, n in sorted(counts.items()))),
                    "Open Add devices in Outpost")
                lines.append("note  %d not answering, %d without a room, %d power meters" % (
                    sum(not d["online"] for d in devices), sum(not d["room"] for d in devices), sum(d["kind"] == "power" for d in devices)))
                say(True, "%d devices waiting to be added" % len(home.discovered()))
            except ha.HaError as error:
                say(False, "Reading Home Assistant failed: %s" % error, "Reconnect it in Settings")
    print("\n".join(lines))
    print("\nAll good." if not bad else "\n%d thing%s to fix." % (bad, "" if bad == 1 else "s"))
    return 1 if bad else 0


def cmd_scan(_):
    print("Looking around your network. This takes about 10 seconds...", file=sys.stderr)
    result = scan.scan()
    for item in result["found"]:
        print("%-16s %-32s %-28s add as: %s" % (item["ip"], item["label"], item["name"] or item["model"], item["handler"]))
    print("%d found." % len(result["found"]))
    for problem in result["problems"]:
        print("Skipped " + problem, file=sys.stderr)


def cmd_find(_):
    found = scan.find_home_assistant()
    print("\n".join(found) if found else "No Home Assistant found on this network.")
    return 0 if found else 1


def cmd_devices(args):
    store = Store()
    home = ha.HomeAssistant(store)
    devices = model.build(home.states(), home.registry(), store.get("devices"))
    if args.json:
        print(json.dumps(devices, indent=2))
        return
    for d in devices:
        print("%-22s %-34s %-12s %s" % (d["room"] or "(no room)", d["name"], d["state"] if d["online"] else "offline", d["id"]))


def cmd_open(_):
    store = Store()
    code = store.get("setup_code") if not store.get("password") else None
    webbrowser.open("http://localhost:%d/%s" % (store.get("port"), "#setup=" + code if code else ""))


def cmd_code(_):
    store = Store()
    if store.get("password"):
        show_address(store, store.get("port"))
        print("  A password is already set. Forgotten it? Run: python3 -m outpost reset-password\n")
    else:
        show_address(store, store.get("port"))


def cmd_reset(_):
    store = Store()
    store.set(password=None, setup_code=auth.new_setup_code())
    print("Password cleared and everyone signed out. Your devices and settings are untouched.")
    show_address(store, store.get("port"))


def cmd_connect(args):
    """For headless setups. The token is read from standard input so it never lands in shell history."""
    url = ha.clean_url(args.url)
    if sys.stdin.isatty():
        import getpass
        token = getpass.getpass("Paste the Home Assistant token (it won't show): ").strip()
    else:
        token = sys.stdin.readline().strip()
    ha.HomeAssistant.check({"url": url, "token": token})
    Store().set(ha={"url": url, "token": token})
    print("Connected to Home Assistant.")


def main():
    parser = argparse.ArgumentParser(prog="outpost", description="A small, private dashboard for your smart home.")
    parser.add_argument("--version", action="version", version=__version__)
    shared = argparse.ArgumentParser(add_help=False)
    for where, unset in ((parser, None), (shared, argparse.SUPPRESS)):  # so options work before or after the command
        where.add_argument("--port", type=int, default=unset, help="port to use (normally 8686)")
        where.add_argument("--bind", default=unset, help="address to listen on; 127.0.0.1 keeps it to this computer")
        where.add_argument("--open", action="store_true", default=unset or False, help="open the page in a browser")
    sub = parser.add_subparsers(dest="command", metavar="command")
    for name, text in (("serve", "run Outpost (this is the default)"), ("demo", "try it with a pretend house"),
                       ("doctor", "check everything; the output is safe to share"), ("scan", "list smart devices on your network"),
                       ("find-ha", "look for Home Assistant on your network"), ("setup-code", "show the first-time setup code"),
                       ("open", "open Outpost in a browser"), ("reset-password", "forgot the password? start that step again")):
        sub.add_parser(name, help=text, parents=[shared] if name in ("serve", "demo") else [])
    sub.add_parser("devices", help="list your devices").add_argument("--json", action="store_true")
    sub.add_parser("running", help="exit code 0 if Outpost is running (for scripts)")
    sub.add_parser("port", help="change the port").add_argument("number", type=int)
    sub.add_parser("connect", help="link Home Assistant with a token, without a browser").add_argument("url")
    args = parser.parse_args()
    commands = {"doctor": doctor, "scan": cmd_scan, "find-ha": cmd_find, "devices": cmd_devices,
                "setup-code": cmd_code, "open": cmd_open, "running": cmd_running, "port": cmd_port, "reset-password": cmd_reset, "connect": cmd_connect}
    for stream in (sys.stdout, sys.stderr):  # Windows consoles otherwise trip over names in other scripts
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")
    try:
        if args.command in commands:
            return commands[args.command](args)
        return serve(args, demo=args.command == "demo")
    except (ha.HaError, SettingsError) as error:
        sys.exit(str(error))
    except KeyboardInterrupt:
        return 130


if __name__ == "__main__":
    sys.exit(main())
