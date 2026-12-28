"""Validated local flat-rate scenarios, not a household billing engine."""
from dataclasses import dataclass, fields, asdict
from datetime import date
from importlib.resources import files
from pathlib import Path
from urllib.parse import urlsplit
import json

from .energy import valid


@dataclass(frozen=True)
class Tariff:
    id: str
    city: str
    region: str
    scope: str
    category: str
    tier: str
    zone: str
    start: str
    end: str
    price: float
    document: str
    url: str
    verified: str

    def status(self, today=None):
        today = today or date.today()
        if today < date.fromisoformat(self.start):
            return "FUTURE"
        if today > date.fromisoformat(self.end):
            return "EXPIRED"
        return "ACTIVE"

    @property
    def label(self):
        return f"{self.city} | {self.category} | {self.tier} | {self.zone} | {self.price:.2f} RUB"


def decode(raw):
    doc = json.loads(raw)
    if not isinstance(doc, dict) or doc.get("schema_version") != 1 or not isinstance(doc.get("records"), list):
        raise ValueError("Expected schema_version=1 and records array")
    if len(doc["records"]) > 5000:
        raise ValueError("Too many records")
    seen = set()
    result = []
    for record in doc["records"]:
        if not isinstance(record, dict) or set(record) != {f.name for f in fields(Tariff)}:
            raise ValueError("Invalid tariff fields")
        tariff = Tariff(**record)
        for f in fields(Tariff):
            if f.name != "price":
                v = getattr(tariff, f.name)
                if not isinstance(v, str) or not v.strip() or len(v) > 1000 or any(ord(c) < 32 for c in v):
                    raise ValueError("Invalid text: " + f.name)
        url = urlsplit(tariff.url)
        if url.scheme != "https" or not url.hostname or url.username or url.password:
            raise ValueError("Source must be an HTTPS address without credentials")
        if not valid(tariff.price, 1000):
            raise ValueError("Invalid price")
        if date.fromisoformat(tariff.start) > date.fromisoformat(tariff.end):
            raise ValueError("Reversed date interval")
        date.fromisoformat(tariff.verified)
        if tariff.id in seen:
            raise ValueError("Duplicate tariff ID")
        seen.add(tariff.id)
        result.append(tariff)
    return result


def bundled():
    return decode(files("wattwatch").joinpath("tariffs.json").read_text(encoding="utf-8"))


def imported(path):
    with open(path, "r", encoding="utf-8") as f:
        raw = f.read(2_000_001)
    if len(raw) > 2_000_000:
        raise ValueError("Tariff file exceeds size limit")
    return decode(raw)


def dump(records):
    return json.dumps({"schema_version": 1, "records": [asdict(r) for r in records]},
                      ensure_ascii=False, indent=2) + "\n"
