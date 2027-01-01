"""Generate a screenshot of the real demo GUI in CI (development only)."""
import tkinter as tk
from PIL import ImageGrab
from wattwatch.gui import Window

root = tk.Tk()
root.geometry("1060x720+10+10")
app = Window(root, demo=True)
root.geometry("1060x720+10+10")
success = False


def capture():
    global success
    try:
        root.update_idletasks()
        assert app.session_kwh > 0 and app.readings
        x, y = root.winfo_rootx(), root.winfo_rooty()
        ImageGrab.grab(bbox=(x, y, x + root.winfo_width(), y + root.winfo_height())).save("demo-linux.png")
        app.tabs.select(app.planpage)
        root.update()
        assert app.budget_result.get()
        ImageGrab.grab(bbox=(x, y, x + root.winfo_width(), y + root.winfo_height())).save("demo-budget-linux.png")
        success = True
    finally:
        app.close()


root.after(4200, capture)
root.mainloop()
raise SystemExit(0 if success else 1)
