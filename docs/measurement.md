# Measurement and data integrity

| Signal | Platform | Meaning |
| --- | --- | --- |
| Linux sysfs powercap RAPL package energy | Linux, when readable | CPU package energy counter; can include integrated graphics / other package domains, vendor-reported rather than metrologically calibrated |
| NVIDIA power.draw via nvidia-smi | Windows/Linux with existing supported NVIDIA driver and CLI | Vendor-reported device power; N/A if unsupported |
| AMD amdgpu hwmon power1_average/input | Linux when exposed | Sensor-reported power, may overlap an integrated package domain |
| RAM, motherboard, storage | Windows/Linux | Inventory only; manual model inputs, no watts assumed |
| Wall | Windows/Linux | Constant manual assumption or explicit component/PSU model, never a wall-meter measurement |
| Demo | Windows/Linux | Synthetic samples, memory-only history |

Reading errors, missing counters, resets and nonfinite values are not zero.
GPU inventory alone does not imply a power sensor. NVIDIA CLI is executed
without a shell and has a timeout. Hardware data is collected without
elevation, without driver changes and without stress tests. Windows CIM
inventory asks for names/models only. Do not change file permissions or
run as admin solely to expose watts.

Each counter or gauge stream is independently integrated. Counter increments
are in joules; detectable plausible wrap is handled and suspicious resets
discarded. Power gauge estimates use the trapezoidal rule over adjacent
samples, with no extrapolation beyond a 12-second gap. Sampling uses
monotonic time, history UTC. Intervals spanning a midnight are assigned
to their end date. Pausing and model changes reset baselines. Device
domains may overlap; never sum them blindly. The wall estimate uses
explicit manual or available package values, manually confirmed discrete
GPU domains, and explicit RAM/storage/other DC watts divided by the
user's chosen PSU efficiency. It is approximate, not a calibration.
Wall estimates use integrated device joules where applicable. The
manual wall assumption overrides component-based modeling.

Cost is energy in kWh × selected flat RUB/kWh. It reprices observed intervals,
not historical invoices. No missing periods are inferred. The app retains
90 days of intervals (prunes at launch). Daily view shows last 30 days;
export includes all retained intervals. Active monitoring saves intervals;
closed/paused application records none. Local database omits serial
numbers and hostname. An OS advisory lock prevents parallel real-history app instances. Demo instances are isolated.
