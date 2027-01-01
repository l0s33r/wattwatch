<div align="center">

<pre>
              .     .       .
       .      :     :       :
   ___ :  _   #  _  #   _   #  ___
  /   || |_|| # |_||#  |_|| # /   |
      [ W A T T  /  W A T C H ]
             observe the invisible.
</pre>

# WattWatch

**English** · [Русский](README.ru.md)

**Offline PC energy monitor and electricity cost calculator for Windows and Linux.**

[![Desktop CI](https://github.com/l0s33r/wattwatch/actions/workflows/build.yml/badge.svg)](https://github.com/l0s33r/wattwatch/actions/workflows/build.yml)
[![Release](https://img.shields.io/github/v/release/l0s33r/wattwatch?color=825265)](https://github.com/l0s33r/wattwatch/releases/latest)
[![License: MIT](https://img.shields.io/badge/license-MIT-informational)](LICENSE)

[Download Python packages or portable builds](https://github.com/l0s33r/wattwatch/releases/latest) · [Tariff data](docs/tariffs.md) · [Measurement notes](docs/measurement.md)

</div>

WattWatch is a native desktop app, not a browser dashboard. Inspect your PC, see supported sensor-reported watts, build an explicit wall-power estimate, and track how much electricity your measured or modeled energy might cost in rubles. No telemetry, background cloud requests, driver installation or administrative access.

## 01 / Install (recommended)

To avoid an unsigned standalone executable, install the standard Python package from the GitHub release. No new trusted code-signing certificate is included or purchased. Do not disable SmartScreen or quarantine.

Install Python 3.11 or newer from [python.org](https://www.python.org/downloads/). On Linux install your distribution's Tk package (e.g. `python3-tk` on Debian/Ubuntu). **Already have [pipx](https://pipx.pypa.io/stable/installation/) on your PATH?** Install the published wheel into an isolated environment in one command (Windows or Linux):

```sh
pipx install https://github.com/l0s33r/wattwatch/releases/download/v0.3.0/wattwatch-0.3.0-py3-none-any.whl
wattwatch
```

Launch again with `wattwatch` (or `wattwatch-gui` to use the window-only launcher). Uninstall with `pipx uninstall wattwatch`; local data is retained. If pipx is not available, create a dedicated virtual environment:

**Windows (PowerShell or cmd):**
```powershell
py -3 -m venv wattwatch-env
.\wattwatch-env\Scripts\python.exe -m pip install https://github.com/l0s33r/wattwatch/releases/download/v0.3.0/wattwatch-0.3.0-py3-none-any.whl
.\wattwatch-env\Scripts\python.exe -m wattwatch
```

**Linux:**
```sh
python3 -m venv wattwatch-env
./wattwatch-env/bin/python -m pip install https://github.com/l0s33r/wattwatch/releases/download/v0.3.0/wattwatch-0.3.0-py3-none-any.whl
./wattwatch-env/bin/python -m wattwatch
```

Use the same final command for subsequent launches. Download `SHA256SUMS.txt` and compare against the wheel and source archive if you need integrity verification. Standard Python and its dependencies may require Internet access during installation; WattWatch itself is offline. This project is not published to PyPI. OS and security-product warnings cannot be universally guaranteed absent.

### Optional portable download

- **Windows x86-64**: extract the ZIP, open `WattWatch/WattWatch.exe`.
- **Linux x86-64**: extract the tar.gz, run `./WattWatch/WattWatch`. Built on Ubuntu 22.04; other desktop distributions with compatible glibc and X11/Tk support may work.
- Keep the whole portable directory, including `_internal`. Verify the matching SHA-256 file before running. These builds are not code-signed.
- To uninstall, close the app and delete the extracted directory. Optionally delete local application data: `%LOCALAPPDATA%\WattWatch` on Windows or `${XDG_DATA_HOME:-~/.local/share}/wattwatch` on Linux. This permanently deletes settings and energy history; export first.

If release assets are unavailable, builds can be retrieved from successful Actions runs or built from source.

## 02 / What you see

[Real Linux demo screenshot](https://github.com/l0s33r/wattwatch/releases/download/v0.3.0/demo-linux.png) · [Budget screen](https://github.com/l0s33r/wattwatch/releases/download/v0.3.0/demo-budget-linux.png) (synthetic data; screenshots captured by executing the application in CI).

| Screen | Function |
| --- | --- |
| Live | Sensor-reported independent domains, estimated wall watts, animated ASCII history trace, session energy, observed mean wall-model watts and scenario costs |
| Hardware | CPU, GPU, RAM, storage and board inventory when OS exposes fields |
| Wall model | Manual wall-watt assumption or CPU/GPU + manually supplied RAM/storage/other watts + estimated PSU efficiency |
| Tariffs | Source-backed Russian residential examples, effective dates, categories, consumption ranges and time zones; manual price or local JSON import |
| History | Daily UTC domain energy, observed hours and repriced costs; CSV export, 90-day retention |
| Budget | Explicit work/gaming, idle and off/sleep schedule; daily and period energy + cost, optional observed wall-model average |

The default **5.00 RUB/kWh** is intentionally a manual example, **not** a published tariff. The default whole-PC watts is unavailable until configured. Enter a wall-meter reading as a constant scenario or supply missing component assumptions explicitly.

```text
 detected sensors --------> separate domain integrals ----> SQLite interval history
           |                                                       |
  explicit component assumptions      local tariff catalog ---------+
           |                                         manual price   |
           +----------> estimated wall stream -----------------> scenario RUB
```

**Whole-PC readings are not measured wall watts.** RAPL can overlap with iGPU energy; no domain is silently added to another. Windows may expose GPU power through NVIDIA but not CPU power by default. See [measurement details](docs/measurement.md).

## 03 / Launch from source

Python 3.11+, Tk, and psutil. Install system Tk support if your Linux Python does not include it.

```sh
python -m venv .venv
# Linux: source .venv/bin/activate
# Windows PowerShell: .venv\Scripts\Activate.ps1
python -m pip install .
python -m wattwatch
```

Try the interface without accessing your hardware or writing history:

```sh
python -m wattwatch --demo
python -m wattwatch --snapshot --demo
```

`--snapshot` without `--demo` reads your available hardware once; RAPL counters receive two observations about two seconds apart; unsupported readings stay unavailable. No synthetic data enters real history.

Calculate a daily scenario without a display:

```sh
wattwatch --plan 200 8 40 2 0 30 --rate 7.25
```

This means 200 W for 8 h/day, 40 W for 2 h, 0 W for the other 14 h,
30 days at 7.25 RUB/kWh: 50.4 kWh and 365.40 RUB. These are explicit
inputs, not an estimate of your hardware.

## 04 / Verify

```sh
python -m unittest discover -s tests -v
python -m wattwatch --smoke source-smoke.json
```

On display-less Linux, use `xvfb-run -a` before GUI smoke. Smoke launches the real Tk window, waits for synthetic readings and recorded intervals, drives the tariff / model / history / pause controls, verifies the results and exits. CI exercises the source, pipx, installed wheel, sdist and extracted portable archive on Windows and Linux. Hardware-specific sensors have deterministic fixture tests, not fabricated hardware benchmarks.

## 05 / Privacy and limits

No account, no telemetry, no automatic online tariff refresh, no elevated privileges or drivers. Optional official source links open only after confirmation. Cost is a **flat what-if estimate**, not a household bill: tier boundaries apply to aggregate household consumption; tariff records expire; day/night rates do not switch automatically. Five cities and dated examples are a starting catalog, not exhaustive coverage of Russia.

[MIT License](LICENSE) · Built by [los33r](https://github.com/l0s33r).
