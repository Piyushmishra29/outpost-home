"""One household password, a first-run setup code, and browser sessions."""
import hashlib
import hmac
import json
import os
import secrets
import threading
import time

ROUNDS = 200000
SESSION_DAYS = 60
MAX_TRIES = 8
LOCK_SECONDS = 300


def hash_password(password, salt=None, rounds=ROUNDS):
    salt = salt or secrets.token_hex(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), bytes.fromhex(salt), rounds)
    return {"salt": salt, "hash": digest.hex(), "rounds": rounds}


def check_password(password, saved):
    if not saved:
        return False
    test = hash_password(password, saved["salt"], saved["rounds"])
    return hmac.compare_digest(test["hash"], saved["hash"])


def new_setup_code():
    alphabet = "ABCDEFGHJKMNPQRSTUVWXYZ23456789"  # no look-alike characters
    raw = "".join(secrets.choice(alphabet) for _ in range(8))
    return raw[:4] + "-" + raw[4:]


class Throttle:
    """Stops password guessing: too many misses from one address means a wait."""

    def __init__(self):
        self.misses = {}
        self.lock = threading.Lock()

    def try_once(self, address):
        """Counts this try before the password is checked, so a burst can't slip through.

        Returns 0 to go ahead, or the seconds left to wait."""
        with self.lock:
            now = time.time()
            count, last = self.misses.get(address, (0, 0))
            if now - last >= LOCK_SECONDS:
                count = 0
            if count >= MAX_TRIES:
                return int(LOCK_SECONDS - (now - last)) + 1
            self.misses[address] = (count + 1, now)
            return 0

    def clear(self, address):
        with self.lock:
            self.misses.pop(address, None)


class Sessions:
    """Only a hash of each session is stored, so the file alone can't sign anyone in."""

    def __init__(self, folder):
        self.path = os.path.join(folder, "sessions.json")
        self.lock = threading.Lock()
        try:
            with open(self.path, encoding="utf-8") as f:
                self.items = json.load(f)
        except (OSError, ValueError):
            self.items = {}

    @staticmethod
    def _key(token):
        return hashlib.sha256(token.encode("utf-8")).hexdigest()

    def create(self):
        token = secrets.token_urlsafe(32)
        with self.lock:
            now = time.time()
            self.items = {k: v for k, v in self.items.items() if v > now}
            self.items[self._key(token)] = now + SESSION_DAYS * 86400
            self._write()
        return token

    def valid(self, token):
        with self.lock:
            return bool(token) and self.items.get(self._key(token), 0) > time.time()

    def drop(self, token):
        with self.lock:
            self.items.pop(self._key(token or ""), None)
            self._write()

    def drop_all(self):
        with self.lock:
            self.items = {}
            self._write()

    def _write(self):
        tmp = self.path + ".tmp"
        fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(self.items, f)
        os.replace(tmp, self.path)
