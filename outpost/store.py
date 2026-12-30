"""Settings on disk. Everything private lives in ~/.outpost, never in the repo."""
import hashlib
import json
import os
import tempfile
import threading

DEFAULTS = {
    "home_name": "Home",
    "port": 8686,
    "bind": "0.0.0.0",
    "price_per_kwh": 0,
    "currency": "",
    "password": None,      # {"salt", "hash", "rounds"}
    "setup_code": None,
    "ha": None,            # {"url", "client_id", "refresh_token"} or {"url", "token"}
    "devices": {},         # entity_id -> {"hidden", "confirm", "skip_energy"}
}


def data_dir():
    return os.path.abspath(os.path.expanduser(os.environ.get("OUTPOST_DATA") or "~/.outpost"))


class SettingsError(Exception):
    pass


class Store:
    def __init__(self, folder=None):
        self.folder = folder or data_dir()
        self.path = os.path.join(self.folder, "config.json")
        self.lock = threading.RLock()
        # Lets doctor tell this Outpost from another program on the same port.
        self.install_id = hashlib.sha256(self.folder.encode("utf-8")).hexdigest()[:12]
        os.makedirs(self.folder, mode=0o700, exist_ok=True)
        try:
            os.chmod(self.folder, 0o700)
        except OSError:
            pass
        self.data = {}
        self.seen = None
        self._refresh()

    def _refresh(self):
        """Picks up changes made by another Outpost command while the server is running."""
        try:
            info = os.stat(self.path)
            stamp = (info.st_mtime_ns, info.st_ino, info.st_size)
        except OSError:
            stamp = None
        if self.data and stamp == self.seen:
            return
        self.data = json.loads(json.dumps(DEFAULTS))
        if stamp:
            try:
                with open(self.path, encoding="utf-8") as f:
                    self.data.update(json.load(f))
                self.data["port"] = int(self.data["port"])
            except (ValueError, TypeError) as error:
                self.data = {}
                raise SettingsError("The settings file is damaged: %s\nFile: %s\nFix that spot, or delete the file to start setup again. "
                                    "Your devices are safe in Home Assistant." % (error, self.path))
        self.seen = stamp

    def get(self, key):
        with self.lock:
            self._refresh()
            return self.data.get(key)

    def set(self, **changes):
        with self.lock:
            self._refresh()
            self.data.update(changes)
            self._write()

    def set_device(self, entity_id, changes):
        with self.lock:
            self._refresh()
            prefs = dict(self.data["devices"].get(entity_id, {}))
            prefs.update(changes)
            prefs = {k: v for k, v in prefs.items() if v}
            if prefs:
                self.data["devices"][entity_id] = prefs
            else:
                self.data["devices"].pop(entity_id, None)
            self._write()

    def _write(self):
        # Write a new 0600 file and swap it in, so a power cut can't leave half a file.
        fd, tmp = tempfile.mkstemp(dir=self.folder, prefix=".config-")
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as f:
                json.dump(self.data, f, indent=2)
                f.flush()
                os.fsync(f.fileno())
            os.replace(tmp, self.path)
            info = os.stat(self.path)
            self.seen = (info.st_mtime_ns, info.st_ino, info.st_size)
        except BaseException:
            if os.path.exists(tmp):
                os.remove(tmp)
            raise
