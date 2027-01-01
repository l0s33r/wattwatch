"""Local SQLite interval history; all costs calculated on read."""
from datetime import datetime, timezone, timedelta
import csv
import json
import os
from pathlib import Path
import sqlite3
import tempfile


def local_dir():
    if os.name == "nt":
        return Path(os.environ.get("LOCALAPPDATA", Path.home() / "AppData/Local")) / "WattWatch"
    return Path(os.environ.get("XDG_DATA_HOME", Path.home() / ".local/share")) / "wattwatch"


def prepare(path):
    path.mkdir(parents=True, mode=0o700, exist_ok=True)


def atomic_text(path, text):
    prepare(path.parent)
    fd, name = tempfile.mkstemp(dir=path.parent, prefix=".wattwatch-")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write(text)
            f.flush()
            os.fsync(f.fileno())
        os.replace(name, path)
    finally:
        if os.path.exists(name):
            os.unlink(name)


class History:
    def __init__(self, path=None):
        if path:
            prepare(path.parent)
        self.db = sqlite3.connect(str(path) if path else ":memory:", timeout=1)
        self.db.execute("PRAGMA busy_timeout=1000")
        self.db.execute("PRAGMA secure_delete=ON")
        self.db.executescript("""
            CREATE TABLE IF NOT EXISTS intervals (
                end_utc TEXT NOT NULL, stream TEXT NOT NULL, label TEXT NOT NULL,
                kind TEXT NOT NULL, seconds REAL NOT NULL CHECK(seconds > 0),
                joules REAL NOT NULL CHECK(joules >= 0));
            CREATE INDEX IF NOT EXISTS by_time ON intervals(end_utc);
            CREATE INDEX IF NOT EXISTS by_stream ON intervals(stream);
        """)
        self.db.commit()
        # Replace legacy hardware UUIDs stored before 0.3.0 without removing measurements.
        with self.db:
            legacy = self.db.execute("SELECT DISTINCT stream FROM intervals WHERE stream LIKE 'nv:GPU-%' OR stream LIKE 'nv:MIG-%' ORDER BY stream").fetchall()
            used = {key for (key,) in self.db.execute("SELECT DISTINCT stream FROM intervals WHERE stream LIKE 'nv:legacy-%'")}
            next_id = 1
            for (key,) in legacy:
                while f"nv:legacy-{next_id}" in used:
                    next_id += 1
                replacement = f"nv:legacy-{next_id}"
                self.db.execute("UPDATE intervals SET stream=? WHERE stream=?", (replacement, key))
                used.add(replacement)
                next_id += 1

    def record(self, intervals, end=None):
        end = (end or datetime.now(timezone.utc)).astimezone(timezone.utc).isoformat()
        with self.db:
            self.db.executemany("INSERT INTO intervals VALUES (?,?,?,?,?,?)",
                                [(end, i.key, i.label, i.kind, i.seconds, i.joules) for i in intervals])
    def totals(self, days=30):
        since = (datetime.now(timezone.utc) - timedelta(days=days)).isoformat()
        return self.db.execute("""SELECT stream, MAX(label), kind, SUM(seconds), SUM(joules)/3600000.
            FROM intervals WHERE end_utc>=? GROUP BY stream,kind ORDER BY kind,stream""", (since,)).fetchall()

    def days(self, days=30):
        since = (datetime.now(timezone.utc) - timedelta(days=days)).isoformat()
        return self.db.execute("""SELECT substr(end_utc,1,10), MAX(label),kind,SUM(seconds),SUM(joules)/3600000.
            FROM intervals WHERE end_utc>=? GROUP BY substr(end_utc,1,10),stream,kind
            ORDER BY 1 DESC,2""", (since,)).fetchall()

    def prune(self, days=90):
        since = (datetime.now(timezone.utc) - timedelta(days=days)).isoformat()
        with self.db:
            self.db.execute("DELETE FROM intervals WHERE end_utc<?", (since,))

    def export(self, path, price):
        with open(path, "w", encoding="utf-8", newline="") as f:
            w = csv.writer(f)
            w.writerow(["end_utc", "stream", "label", "kind", "seconds", "kWh", "scenario_RUB_per_kWh", "scenario_RUB"])
            for end, key, label, kind, sec, joules in self.db.execute("SELECT * FROM intervals ORDER BY end_utc"):
                # Avoid formula execution in spreadsheets for external hardware labels.
                safe = lambda x: "'" + x if x.startswith(("=", "+", "-", "@", "\t", "\r")) else x
                kwh = joules / 3600000
                w.writerow([end,safe(key),safe(label),kind,sec,kwh,price,kwh*price])

    def clear(self):
        with self.db:
            self.db.execute("DELETE FROM intervals")

    def close(self):
        self.db.close()


class InstanceLock:
    """OS advisory lock, released on exit or crash; no PID-file races."""
    def __init__(self, path):
        prepare(path.parent)
        self.file = open(path, "a+b")
        try:
            if os.name == "nt":
                import msvcrt
                self.file.seek(0, 2)
                if self.file.tell() == 0:
                    self.file.write(b"0")
                    self.file.flush()
                self.file.seek(0)
                msvcrt.locking(self.file.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl
                fcntl.flock(self.file.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            self.file.close()
            raise RuntimeError("Another WattWatch instance is active, or the data directory is not writable")

    def close(self):
        self.file.close()
