"""Independent energy streams; unavailable and estimated values stay distinct."""
from dataclasses import dataclass, replace
from math import isfinite

MAX_GAP = 12.0


@dataclass(frozen=True)
class Reading:
    key: str
    label: str
    group: str
    source: str
    time: float
    watts: float | None
    kind: str = "sensor"
    counter_j: float | None = None
    counter_range_j: float | None = None


@dataclass(frozen=True)
class Interval:
    key: str
    label: str
    kind: str
    seconds: float
    joules: float


def valid(value, maximum=10000):
    return type(value) in (int, float) and isfinite(value) and 0 <= value <= maximum


def counter_delta(before, after, maximum, dt):
    """Reject resets and implausible wraps; at most one detectable wrap."""
    if not (valid(dt, MAX_GAP) and dt > 0
            and valid(maximum, 1e10) and maximum > 0
            and valid(before, maximum) and valid(after, maximum)):
        return None
    delta = after - before
    if delta < 0:
        if before < maximum * .8 or after > maximum * .2:
            return None
        delta += maximum
    if delta > 2500 * dt or maximum <= 2500 * dt:
        return None
    return delta


class Integrator:
    def __init__(self):
        self.prev = {}

    def reset(self):
        self.prev.clear()

    def update(self, readings):
        shown, intervals = [], []
        fresh = {}
        for r in readings:
            old = self.prev.get(r.key)
            fresh[r.key] = r
            if r.counter_j is not None:
                r = replace(r, watts=None)
            if old and (old.source, old.kind, old.group) == (r.source, r.kind, r.group):
                dt = r.time - old.time
                if 0 < dt <= MAX_GAP:
                    joules = None
                    if r.counter_j is not None and old.counter_range_j == r.counter_range_j:
                        joules = counter_delta(old.counter_j, r.counter_j, r.counter_range_j, dt)
                        if joules is not None:
                            r = replace(r, watts=joules / dt)
                    elif old.counter_j is None and valid(r.watts) and valid(old.watts):
                        joules = (r.watts + old.watts) * dt / 2
                    if joules is not None:
                        intervals.append(Interval(r.key, r.label, r.kind, dt, joules))
            shown.append(r)
        self.prev = fresh
        return shown, intervals


@dataclass(frozen=True)
class Model:
    # Explicit assumptions, not automatic TDP/load guesses.
    cpu: float | None = None
    gpu: float | None = None
    ram: float | None = None
    drives: float | None = None
    other: float | None = None
    efficiency: float | None = None
    wall: float | None = None
    sensor_gpu: bool = False

    def components(self, readings):
        def group(name):
            vals = [r.watts for r in readings if r.group == name]
            return sum(vals) if vals and all(valid(v) for v in vals) else None
        cpu = self.cpu if self.cpu is not None else group("CPU")
        gpu = self.gpu if self.gpu is not None else group("GPU") if self.sensor_gpu else None
        return cpu, gpu, self.ram, self.drives, self.other

    def power(self, readings):
        if self.wall is not None:
            return self.wall if valid(self.wall) else None
        parts = self.components(readings)
        if not all(valid(v) for v in parts) or not valid(self.efficiency, 100) or self.efficiency < 50:
            return None
        return sum(parts) / (self.efficiency / 100)

    def energy(self, intervals, readings, seconds):
        """Use domain integrals, not a second trapezoid over RAPL averages."""
        if not 0 < seconds <= MAX_GAP:
            return None
        if valid(self.wall):
            return self.wall * seconds
        if self.power(readings) is None:
            return None
        by_key = {i.key: i for i in intervals}
        total = (self.ram + self.drives + self.other) * seconds
        for group, manual in (("CPU", self.cpu), ("GPU", self.gpu)):
            if manual is not None:
                total += manual * seconds
                continue
            domains = [r for r in readings if r.group == group]
            if not domains:
                return None
            for domain in domains:
                i = by_key.get(domain.key)
                if not i or abs(i.seconds - seconds) > 0.25:
                    return None
                total += i.joules * seconds / i.seconds
        return total / (self.efficiency / 100)


@dataclass(frozen=True)
class DailyPlan:
    """A repeatable, explicit load schedule, not a usage prediction."""

    active_watts: float
    active_hours: float
    idle_watts: float
    idle_hours: float
    off_watts: float = 0
    days: int = 30

    def __post_init__(self):
        for watts in (self.active_watts, self.idle_watts, self.off_watts):
            if not valid(watts):
                raise ValueError("Watts must be finite and between 0 and 10,000")
        if not valid(self.active_hours, 24) or not valid(self.idle_hours, 24):
            raise ValueError("Hours must be finite and between 0 and 24")
        if self.active_hours + self.idle_hours > 24:
            raise ValueError("Active + idle hours cannot exceed 24")
        if type(self.days) is not int or not 1 <= self.days <= 366:
            raise ValueError("Days must be a whole number from 1 to 366")

    @property
    def off_hours(self):
        return 24 - self.active_hours - self.idle_hours

    @property
    def daily_kwh(self):
        return (self.active_watts * self.active_hours +
                self.idle_watts * self.idle_hours +
                self.off_watts * self.off_hours) / 1000

    def project(self, rate=None):
        if rate is not None and not valid(rate, 1000):
            raise ValueError("Rate must be finite and between 0 and 1,000 RUB/kWh")
        total = self.daily_kwh * self.days
        return {"daily_kwh": self.daily_kwh, "period_kwh": total,
                "daily_rub": self.daily_kwh * rate if rate is not None else None,
                "period_rub": total * rate if rate is not None else None,
                "off_hours": self.off_hours, "days": self.days}
