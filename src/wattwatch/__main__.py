"""Desktop entry point."""
import argparse
import json
import sys
from dataclasses import asdict
from pathlib import Path

from . import __version__


def main():
    parser=argparse.ArgumentParser(description="WattWatch local desktop power monitor")
    parser.add_argument("--version", action="version",version=__version__)
    parser.add_argument("--demo",action="store_true",help="Simulate data without reading hardware or writing history")
    parser.add_argument("--snapshot",action="store_true",help="Print a read-only hardware sensor snapshot without GUI")
    parser.add_argument("--smoke",type=Path,metavar="RESULT_JSON",help="Exercise actual GUI using synthetic data, then exit")
    parser.add_argument("--plan", nargs=6, metavar=("ACTIVE_W", "ACTIVE_H", "IDLE_W", "IDLE_H", "OFF_W", "DAYS"),
                        help="Calculate an explicit daily wall-power scenario without GUI")
    parser.add_argument("--rate", type=float, help="Flat RUB/kWh for --plan (optional)")
    args=parser.parse_args()
    if args.rate is not None and not args.plan:
        parser.error("--rate requires --plan")
    if args.plan:
        from .energy import DailyPlan
        try:
            plan = DailyPlan(*(float(x) for x in args.plan[:5]), int(args.plan[5]))
            print(json.dumps({"basis": "manual what-if", **plan.project(args.rate)}, indent=2))
        except ValueError as error:
            parser.error(str(error))
        return 0
    if args.snapshot:
        from .sensors import Sensors,DemoSensors,inventory
        source=DemoSensors() if args.demo else Sensors()
        from .energy import Integrator
        from time import sleep
        engine = Integrator()
        _, readings = source.sample()
        engine.update(readings)
        # Counters expose energy, not instantaneous power. Take two observations.
        if any(r.counter_j is not None for r in readings):
            sleep(2)
            _, readings = source.sample()
        readings, _ = engine.update(readings)
        print(json.dumps({"simulation":args.demo,"readings":[asdict(r) for r in readings],
                          "hardware":source.inventory() if args.demo else inventory()},indent=2))
        return 0
    import tkinter as tk
    from .gui import Window
    try:
        root = tk.Tk()
    except tk.TclError as error:
        print(f"WattWatch needs a graphical session and Tk: {error}", file=sys.stderr)
        return 1
    try:
        window=Window(root,demo=args.demo or bool(args.smoke),smoke_output=args.smoke)
    except (OSError, RuntimeError) as e:
        from tkinter import messagebox
        root.withdraw()
        messagebox.showerror("WattWatch",str(e),parent=root)
        root.destroy()
        return 1
    root.mainloop()
    return window.exit_code


if __name__=="__main__":
    sys.exit(main())
