"""Read-only hardware interfaces. No driver or privilege changes."""
import csv
import io
import json
import math
import os
import platform
from pathlib import Path
import shutil
import subprocess
import time

import psutil

from .energy import Reading, valid


def read(path):
    try:
        return Path(path).read_text(encoding="utf-8", errors="replace").strip()
    except OSError:
        return ""


def number(path, scale=1):
    try:
        value = float(read(path)) / scale
        return value if math.isfinite(value) and value >= 0 else None
    except ValueError:
        return None


def run(command, timeout=3):
    # Use fixed arguments, no shell, no stderr popups on Windows.
    try:
        return subprocess.run(command, check=True, capture_output=True,
                              text=True, encoding="utf-8", errors="replace", timeout=timeout,
                              creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0)).stdout
    except (OSError, subprocess.SubprocessError):
        return ""


def nvidia_rows(raw, stamp):
    result = []
    for row in csv.reader(io.StringIO(raw)):
        if len(row) != 4:
            continue
        pci, uuid, name, value = [v.strip() for v in row]
        if not uuid or not name:
            continue
        try:
            watts = float(value)
        except ValueError:
            watts = None
        result.append(Reading("nv:" + uuid, name, "GPU", "NVIDIA nvidia-smi", stamp,
                              watts if valid(watts) else None))
    return result


def pci_tail(value):
    return value.strip().lower().split(":", 1)[-1]


class Sensors:
    def __init__(self, sysroot="/sys", runner=run, clock=time.monotonic, system=None):
        self.sysroot = Path(sysroot)
        self.runner = runner
        self.clock = clock
        self.system = system or platform.system()
        self.known = {}

    def sample(self):
        readings = []
        nv = shutil.which("nvidia-smi")
        if not nv and self.system == "Windows":
            fixed = Path(os.environ.get("ProgramFiles", "C:/Program Files")) / "NVIDIA Corporation/NVSMI/nvidia-smi.exe"
            nv = str(fixed) if fixed.is_file() else None
        raw = self.runner([nv, "--query-gpu=pci.bus_id,uuid,name,power.draw",
                           "--format=csv,noheader,nounits"]) if nv else ""
        stamp = self.clock()
        readings += nvidia_rows(raw, stamp)
        seen = {pci_tail(row[0]) for row in csv.reader(io.StringIO(raw)) if len(row) == 4}
        if self.system == "Linux":
            readings += self.rapl(stamp)
            readings += self.amd(stamp, seen)
        # Preserve known domains as unavailable when a sensor disappears.
        # Never silently shrink an aggregate from multiple known devices.
        from dataclasses import replace
        found = {r.key for r in readings}
        for key, prior in self.known.items():
            if key not in found:
                readings.append(replace(prior, time=stamp, watts=None,
                                        counter_j=None, counter_range_j=None))
        self.known.update({r.key:r for r in readings})
        if not any(r.group == "CPU" for r in readings):
            readings.append(Reading("unavailable:cpu", "CPU package", "CPU", "No supported energy counter", stamp, None))
        if not any(r.group == "GPU" for r in readings):
            readings.append(Reading("unavailable:gpu", "GPU", "GPU", "No supported power sensor", stamp, None))
        return stamp, readings

    def rapl(self, stamp):
        output = []
        roots = sorted((self.sysroot / "class/powercap").glob("*-rapl:*"))
        for path in roots:
            # Only package domains, not their overlapping core/uncore children.
            name = read(path / "name")
            if not name.startswith("package-"):
                continue
            energy = number(path / "energy_uj", 1e6)
            span = number(path / "max_energy_range_uj", 1e6)
            output.append(Reading("rapl:" + path.name, name, "CPU", "Linux powercap/RAPL package",
                                  stamp, None, counter_j=energy, counter_range_j=span))
        return output

    def amd(self, stamp, seen):
        result = []
        for card in sorted((self.sysroot / "class/drm").glob("card[0-9]*")):
            device = card / "device"
            if not device.exists():
                continue
            try:
                pci = device.resolve().name
            except OSError:
                pci = card.name
            if pci_tail(pci) in seen:
                continue
            for hw in sorted((device / "hwmon").glob("hwmon*")):
                if read(hw / "name") != "amdgpu":
                    continue
                power = number(hw / "power1_average", 1e6)
                if power is None:
                    power = number(hw / "power1_input", 1e6)
                result.append(Reading("amd:" + pci, "AMD GPU " + card.name, "GPU",
                                       "Linux amdgpu/hwmon", stamp, power if valid(power) else None))
                break
        return result


def windows_inventory(raw):
    try:
        data = json.loads(raw.lstrip("\ufeff"))
        if not isinstance(data, dict):
            return []
    except (ValueError, TypeError):
        return []
    result = []
    for label in ("CPU", "GPU", "Storage", "Motherboard"):
        vals = data.get(label) or []
        if isinstance(vals, str):
            vals = [vals]
        if isinstance(vals, list):
            result.extend((label, val.strip()) for val in vals if isinstance(val, str) and val.strip())
    return result


def inventory(system=None, runner=run, sysroot="/sys", proc="/proc"):
    system = system or platform.system()
    result = [("Operating system", system + " " + platform.release()),
              ("CPU threads", str(psutil.cpu_count() or "Unknown")),
              ("RAM", f"{psutil.virtual_memory().total / (1024**3):.1f} GiB")]
    if system == "Windows":
        ps = shutil.which("powershell.exe")
        if ps:
            script = """[Console]::OutputEncoding = [Text.Encoding]::UTF8;
@{CPU=@(Get-CimInstance Win32_Processor | ForEach-Object Name);
GPU=@(Get-CimInstance Win32_VideoController | ForEach-Object Name);
Storage=@(Get-CimInstance Win32_DiskDrive | ForEach-Object Model);
Motherboard=@(Get-CimInstance Win32_BaseBoard | ForEach-Object Product)}
| ConvertTo-Json -Compress"""
            result += windows_inventory(runner([ps, "-NoProfile", "-NonInteractive", "-Command", script], 8))
    elif system == "Linux":
        root = Path(sysroot)
        cpus = [line.split(":", 1)[1].strip() for line in read(Path(proc) / "cpuinfo").splitlines()
                if line.startswith("model name") and ":" in line]
        if cpus:
            result.append(("CPU", cpus[0]))
        result.append(("Motherboard", read(root / "class/dmi/id/board_name") or "Unavailable"))
        for device in sorted((root / "block").glob("*")):
            model = read(device / "device/model")
            if model:
                result.append(("Storage", model))
        for card in sorted((root / "class/drm").glob("card[0-9]*")):
            vendor, dev = read(card / "device/vendor"), read(card / "device/device")
            if vendor and dev:
                result.append(("GPU", f"{card.name}: PCI {vendor}:{dev}"))
    return result


class DemoSensors:
    """Synthetic, clearly marked demo data; never reads host hardware."""
    def sample(self):
        t = time.monotonic()
        return t, [Reading("demo:cpu", "Demo CPU package", "CPU", "Synthetic waveform", t,
                           45 + 15 * math.sin(t / 4), "simulation"),
                   Reading("demo:gpu", "Demo discrete GPU", "GPU", "Synthetic waveform", t,
                           96 + 25 * math.sin(t / 5 + 1), "simulation")]

    @staticmethod
    def inventory():
        return [("CPU", "Synthetic 8-core CPU"), ("GPU", "Synthetic discrete GPU"),
                ("RAM", "32 GiB (synthetic)"), ("Storage", "1 TB SSD (synthetic)")]
