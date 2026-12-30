"""Power history: one reading a minute per meter, in a small SQLite file."""
import datetime
import os
import sqlite3
import threading
import time

KEEP_DAYS = 14
MAX_GAP = 300  # seconds. Longer silences count as "not recorded", never guessed.


class History:
    def __init__(self, folder):
        self.lock = threading.Lock()
        path = os.path.join(folder, "history.db")
        self.db = sqlite3.connect(path, check_same_thread=False)
        if os.path.exists(path):
            os.chmod(path, 0o600)
        with self.lock, self.db:
            self.db.execute("CREATE TABLE IF NOT EXISTS power (time INTEGER, id TEXT, watts REAL, PRIMARY KEY (id, time)) WITHOUT ROWID")
        self.pruned = 0

    def add(self, readings, now=None):
        now = int(now or time.time())
        with self.lock, self.db:
            self.db.executemany("INSERT OR REPLACE INTO power VALUES (?, ?, ?)", [(now, k, v) for k, v in readings.items()])
            if now - self.pruned > 86400:
                self.db.execute("DELETE FROM power WHERE time < ?", (now - KEEP_DAYS * 86400,))
                self.pruned = now

    def rows(self, since, until=None):
        with self.lock:
            return self.db.execute("SELECT id, time, watts FROM power WHERE time >= ? AND time <= ? ORDER BY id, time",
                                   (int(since), int(until or time.time()))).fetchall()

    def close(self):
        with self.lock:
            self.db.close()


def usage(rows, include=None):
    """kWh per meter, joining neighbouring readings and skipping gaps."""
    out, last = {}, {}
    for key, when, value in rows:
        if include is not None and key not in include:
            continue
        out.setdefault(key, 0.0)
        before = last.get(key)
        if before and when - before[0] <= MAX_GAP:
            out[key] += (value + before[1]) / 2 * (when - before[0]) / 3600000.0
        last[key] = (when, value)
    return out


def hourly(rows, now, include=None):
    """The last 24 hours as 24 bars of kWh, each with the share of the hour that was recorded."""
    start = int(now) - 86400
    bars, covered, last = [0.0] * 24, [set() for _ in range(24)], {}
    for key, when, value in rows:
        if include is not None and key not in include:
            continue
        before = last.get(key)
        slot = min(23, max(0, (when - start) // 3600))
        if before and when - before[0] <= MAX_GAP:
            bars[slot] += (value + before[1]) / 2 * (when - before[0]) / 3600000.0
        covered[slot].add((when - start) // 300)
        last[key] = (when, value)
    return [{"start": start + i * 3600, "kwh": round(bars[i], 4), "recorded": min(1, len(covered[i]) / 12.0)}
            for i in range(24)]


def midnight(now=None):
    return datetime.datetime.fromtimestamp(now or time.time()).replace(hour=0, minute=0, second=0, microsecond=0).timestamp()
