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
    args=parser.parse_args()
    if args.snapshot:
        from .sensors import Sensors,DemoSensors,inventory
        source=DemoSensors() if args.demo else Sensors()
        _, readings=source.sample()
        print(json.dumps({"simulation":args.demo,"readings":[asdict(r) for r in readings],
                          "hardware":source.inventory() if args.demo else inventory()},indent=2))
        return 0
    import tkinter as tk
    from .gui import Window
    root=tk.Tk()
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
