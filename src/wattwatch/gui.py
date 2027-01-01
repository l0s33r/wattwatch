"""Tk desktop interface: all sensor work on a background thread."""
import json
import queue
import threading
import time
import tkinter as tk
from tkinter import ttk, filedialog, messagebox
from pathlib import Path
import webbrowser
from collections import deque
from dataclasses import asdict

from . import __version__
from .energy import DailyPlan, Integrator, Model, Interval, valid
from .sensors import Sensors, DemoSensors, inventory
from .storage import History, InstanceLock, local_dir, atomic_text
from .tariffs import bundled, imported, dump

BG = "#101014"
PANEL = "#1c1c24"
TEXT = "#f1eff4"
MUTED = "#b1abbc"
ACCENT = "#d58b9c"
SUBTLE = "#42303b"


class Window:
    def __init__(self, root, demo=False, smoke_output=None, data_dir=None):
        self.root = root
        self.demo = demo
        self.smoke_output = smoke_output
        self.exit_code = 0
        self.data_dir = Path(data_dir) if data_dir else local_dir()
        self.root.title("WattWatch / " + ("SIMULATION" if demo else "local power monitor"))
        self.root.configure(bg=BG)
        self.root.geometry("1060x720")
        self.root.minsize(850, 590)
        self.errors = []
        self.root.report_callback_exception = self._callback_error
        self.stop = threading.Event()
        self.sampling = threading.Event()
        self.sampling.set()
        self.events = queue.Queue(maxsize=8)
        self.engine = Integrator()
        self.model = Model(cpu=None,gpu=None,ram=9,drives=5,other=30,efficiency=90,sensor_gpu=True) if demo else Model()
        self.instance_lock = None if demo else InstanceLock(self.data_dir / "app.lock")
        self.history = History(None if demo else self.data_dir / "history.db")
        self.history.prune()
        self.tariffs = bundled()
        self.selected_rate = None
        self.rate = 5.0
        self.rate_name = "Manual example — not an official tariff"
        self.animate = tk.BooleanVar(value=True)
        self.running = True
        self.last = None
        self.readings = []
        self.trace = deque(maxlen=80)
        self.session_kwh = 0.0
        self.session_seconds = 0.0
        self.plan = DailyPlan(180, 6, 65, 4, 0, 30)
        self.started = time.monotonic()
        self.phase = 0
        self._load_settings()
        self._style()
        self._layout()
        self._filter()
        self._refresh_rate()
        self.root.protocol("WM_DELETE_WINDOW", self.close)
        self.worker = threading.Thread(target=self._worker, daemon=True, name="wattwatch-sensor")
        self.worker.start()
        self.root.after(100,self._drain)
        self.root.after(150,self._draw)
        if smoke_output:
            self.root.after(4200,self._smoke)

    def _callback_error(self, typ, value, tb):
        self.errors.append(str(value))
        self.status.set("Interface error: " + str(value)[:100])

    def _load_settings(self):
        if self.demo:
            return
        try:
            path = self.data_dir / "settings.json"
            if path.stat().st_size > 20000:
                return
            settings = json.loads(path.read_text(encoding="utf-8"))
            if valid(settings.get("rate"), 1000):
                self.rate = settings["rate"]
                self.rate_name = "Saved manual scenario"
            self.animate.set(settings.get("animate") is not False)
            try:
                if isinstance(settings.get("plan"), dict):
                    self.plan = DailyPlan(**settings["plan"])
            except (ValueError, TypeError):
                pass
            raw = settings.get("model", {})
            if isinstance(raw, dict):
                values = {}
                for k in ("cpu","gpu","ram","drives","other","wall","efficiency"):
                    v = raw.get(k)
                    if v is None or valid(v,100 if k=="efficiency" else 10000):
                        values[k] = v
                values["sensor_gpu"] = raw.get("sensor_gpu") is True
                self.model = Model(**values)
            extra = self.data_dir / "tariffs-imported.json"
            if extra.exists():
                self._merge(imported(extra))
            tariff_id = settings.get("tariff_id")
            if tariff_id:
                self.selected_rate = next((t for t in self.tariffs if t.id == tariff_id),None)
                if self.selected_rate:
                    self.rate = self.selected_rate.price
                    self.rate_name = self.selected_rate.label
                else:
                    self.rate_name = "Previous tariff missing; reselect or enter manual rate"
                    self.rate = None
        except (OSError, ValueError, TypeError, AttributeError):
            pass

    def _save(self):
        if self.demo:
            return
        try:
            atomic_text(self.data_dir / "settings.json", json.dumps({"rate":self.rate,
                "tariff_id":self.selected_rate.id if self.selected_rate else None,
                "animate":self.animate.get(),"model":asdict(self.model),"plan":asdict(self.plan)},indent=2))
        except OSError as e:
            self.status.set("Could not save settings: " + str(e))

    def _style(self):
        style = ttk.Style()
        style.theme_use("clam")
        style.configure(".",background=BG,foreground=TEXT,fieldbackground=PANEL,
                        bordercolor=SUBTLE,lightcolor=SUBTLE,darkcolor=SUBTLE,
                        font=("TkDefaultFont",10))
        style.configure("TFrame",background=BG)
        style.configure("TLabel",background=BG,foreground=TEXT)
        style.configure("Muted.TLabel",foreground=MUTED)
        style.configure("Hero.TLabel",font=("TkFixedFont",30,"bold"),foreground=ACCENT)
        style.configure("TButton",padding=(10,7),background=PANEL)
        style.map("TButton",background=[("active",SUBTLE),("pressed",SUBTLE)])
        style.configure("TNotebook",background=BG,borderwidth=0)
        style.configure("TNotebook.Tab",background=PANEL,padding=(12,9))
        style.map("TNotebook.Tab",background=[("selected",SUBTLE)],foreground=[("selected",TEXT)])
        style.configure("Treeview",background=PANEL,fieldbackground=PANEL,rowheight=27,foreground=TEXT)
        style.configure("Treeview.Heading",background=SUBTLE, foreground=TEXT)
        style.map("Treeview",background=[("selected","#694357")],foreground=[("selected",TEXT)])
        style.configure("TCombobox",foreground=TEXT,fieldbackground=PANEL)
        style.map("TCombobox",fieldbackground=[("readonly",PANEL)],foreground=[("readonly",TEXT)])
        self.root.option_add("*TCombobox*Listbox.background",PANEL)
        self.root.option_add("*TCombobox*Listbox.foreground",TEXT)

    def _layout(self):
        outer=ttk.Frame(self.root,padding=18)
        outer.pack(fill="both",expand=True)
        header=ttk.Frame(outer)
        header.pack(fill="x",pady=(0,12))
        ttk.Label(header,text="[ WATT / WATCH ]",style="Hero.TLabel").pack(side="left")
        ttk.Label(header,text="SIMULATION  /  no real data" if self.demo else "LOCAL ONLY  /  no telemetry",
                  style="Muted.TLabel").pack(side="right",anchor="s")
        self.tabs=ttk.Notebook(outer)
        self.tabs.pack(fill="both",expand=True)
        self.tabs.enable_traversal()
        self.overview=ttk.Frame(self.tabs,padding=12)
        self.hardware=ttk.Frame(self.tabs,padding=12)
        self.modelpage=ttk.Frame(self.tabs,padding=12)
        self.pricing=ttk.Frame(self.tabs,padding=12)
        self.logpage=ttk.Frame(self.tabs,padding=12)
        self.planpage=ttk.Frame(self.tabs,padding=12)
        for page,label in ((self.overview,"01  Live"),(self.hardware,"02  Hardware"),(self.modelpage,"03  Wall model"),
                           (self.pricing,"04  Tariffs"),(self.logpage,"05  History"),(self.planpage,"06  Budget")):
            self.tabs.add(page,text=label,underline=0)
        self.status=tk.StringVar(value="Starting sensor discovery…")
        ttk.Label(outer,textvariable=self.status,style="Muted.TLabel").pack(fill="x",pady=(10,0))
        self._overview()
        self._hardware()
        self._model()
        self._pricing()
        self._history()
        self._budget()

    def _table(self, frame, cols, widths, height):
        wrap=ttk.Frame(frame)
        wrap.pack(fill="both",expand=True)
        tree=ttk.Treeview(wrap,columns=cols,show="headings",height=height)
        scroll=ttk.Scrollbar(wrap,orient="vertical",command=tree.yview)
        tree.configure(yscrollcommand=scroll.set)
        hscroll=ttk.Scrollbar(wrap,orient="horizontal",command=tree.xview)
        tree.configure(xscrollcommand=hscroll.set)
        wrap.columnconfigure(0,weight=1);wrap.rowconfigure(0,weight=1)
        tree.grid(row=0,column=0,sticky="nsew")
        scroll.grid(row=0,column=1,sticky="ns")
        hscroll.grid(row=1,column=0,sticky="ew")
        for c,w in zip(cols,widths):
            tree.heading(c,text=c)
            tree.column(c,width=w,minwidth=60)
        return tree

    def _overview(self):
        frame=self.overview
        top=ttk.Frame(frame);top.pack(fill="x")
        self.wall_label=tk.StringVar(value="— W")
        self.hero_caption=tk.StringVar(value="WHOLE PC  /  unavailable until configured")
        self.cost=tk.StringVar(value="—")
        ttk.Label(top,textvariable=self.wall_label,style="Hero.TLabel").pack(side="left",padx=(0,16))
        stack=ttk.Frame(top);stack.pack(side="left",fill="x")
        ttk.Label(stack,textvariable=self.hero_caption).pack(anchor="w")
        ttk.Label(stack,textvariable=self.cost,style="Muted.TLabel").pack(anchor="w")
        self.observed=tk.StringVar(value="Observed wall model: waiting for samples")
        ttk.Label(stack,textvariable=self.observed,style="Muted.TLabel").pack(anchor="w")
        self.pause_btn=ttk.Button(top,text="Pause",command=self.pause);self.pause_btn.pack(side="right")
        ttk.Checkbutton(top,text="Motion",variable=self.animate,command=self._save).pack(side="right",padx=8)
        self.canvas=tk.Canvas(frame,bg=PANEL,height=158,highlightthickness=1,highlightbackground=SUBTLE)
        self.canvas.pack(fill="x",pady=12)
        ttk.Label(frame,text="INDEPENDENT DOMAINS  /  never add overlapping readings automatically",style="Muted.TLabel").pack(anchor="w",pady=(0,6))
        self.sensors_table=self._table(frame,("Component","Power","Basis / source"),(220,115,520),5)

    def _hardware(self):
        ttk.Label(self.hardware,text="Hardware inventory  /  no serial numbers or machine identifiers stored",
                  style="Muted.TLabel").pack(anchor="w",pady=(0,8))
        self.hardware_table=self._table(self.hardware,("Part","Detected model / capacity"),(180,650),14)

    def _model(self):
        page=self.modelpage
        ttk.Label(page,text="Wall estimate  /  explicit assumptions, not an electrical meter",font=("TkDefaultFont",15,"bold")).pack(anchor="w")
        ttk.Label(page,text="Either provide a total wall-watt assumption, or fill all missing component values. Blank means unknown; 0 means explicitly absent.\nCPU package can use detected sensors. GPU auto-use requires a separate discrete GPU and your confirmation.",wraplength=780,justify="left",style="Muted.TLabel").pack(anchor="w",pady=8)
        form=ttk.Frame(page);form.pack(fill="x")
        self.model_vars={}
        for row,(key,label) in enumerate((("wall","Manual wall watts / overrides model"),("cpu","CPU watts / blank = package sensor"),("gpu","GPU watts / blank = sensor if confirmed"),("ram","RAM watts"),("drives","Storage watts"),("other","Motherboard + cooling + other DC watts"),("efficiency","PSU efficiency % (50–100)"))):
            ttk.Label(form,text=label).grid(row=row,column=0,sticky="w",padx=(0,20),pady=4)
            value=getattr(self.model,key)
            var=tk.StringVar(value="" if value is None else str(value))
            self.model_vars[key]=var
            ttk.Entry(form,textvariable=var,width=14).grid(row=row,column=1,sticky="w")
        self.sensor_gpu=tk.BooleanVar(value=self.model.sensor_gpu)
        ttk.Checkbutton(page,text="I confirm all detected GPU domains are separate from CPU and each other",variable=self.sensor_gpu).pack(anchor="w",pady=10)
        ttk.Button(page,text="Apply model",command=self.apply_model).pack(anchor="w")
        ttk.Label(page,text="Manual wall sample is a constant estimate, not live measurement. Estimates exclude monitor/UPS losses unless included manually.",wraplength=740,style="Muted.TLabel").pack(anchor="w",pady=8)

    def _pricing(self):
        page=self.pricing
        row=ttk.Frame(page);row.pack(fill="x")
        self.manual=tk.StringVar(value=str(self.rate) if self.rate is not None else "5.0")
        ttk.Label(row,text="Manual price (RUB/kWh)").pack(side="left")
        ttk.Entry(row,textvariable=self.manual,width=10).pack(side="left",padx=8)
        ttk.Button(row,text="Apply manual",command=self.apply_manual).pack(side="left")
        ttk.Button(row,text="Import JSON",command=self.import_rates).pack(side="right")
        ttk.Label(page,text="Pick a source-backed flat marginal rate. The PC alone cannot determine your household tier.\nDay/night rows are manual scenarios; time zones are NOT selected automatically.",
                  style="Muted.TLabel",wraplength=770,justify="left").pack(anchor="w",pady=8)
        filterrow=ttk.Frame(page);filterrow.pack(fill="x")
        self.city=tk.StringVar(value="Saratov")
        self.citybox=ttk.Combobox(filterrow,textvariable=self.city,state="readonly",width=23)
        self.citybox.pack(side="left")
        self.citybox.bind("<<ComboboxSelected>>",lambda e:self._filter())
        self.active_only=tk.BooleanVar(value=True)
        ttk.Checkbutton(filterrow,text="Active dates only",variable=self.active_only,command=self._filter).pack(side="left",padx=12)
        self.rate_table=self._table(page,("Category","Household tier","Zone","RUB/kWh","Valid until"),(200,230,145,85,105),5)
        self.rate_table.bind("<<TreeviewSelect>>",self._rate_detail)
        self.detail=tk.StringVar(value="Select a record to inspect official source and conditions.")
        ttk.Label(page,textvariable=self.detail,wraplength=790,justify="left",style="Muted.TLabel").pack(anchor="w",pady=8)
        row2=ttk.Frame(page);row2.pack(fill="x")
        ttk.Button(row2,text="Use selected active rate",command=self.apply_rate).pack(side="left")
        ttk.Button(row2,text="Open source",command=self.open_source).pack(side="left",padx=8)
        self.rate_summary=tk.StringVar()
        ttk.Label(page,textvariable=self.rate_summary,wraplength=780).pack(anchor="w",pady=8)

    def _history(self):
        page=self.logpage
        row=ttk.Frame(page);row.pack(fill="x")
        ttk.Label(row,text="Daily energy  /  last 30 days UTC  /  separate streams").pack(side="left")
        ttk.Button(row,text="Refresh",command=self.refresh_history).pack(side="right")
        ttk.Button(row,text="Export CSV",command=self.export).pack(side="right",padx=5)
        ttk.Button(row,text="Clear…",command=self.clear_history).pack(side="right")
        self.history_table=self._table(page,("UTC date","Domain","Basis","Observed h","kWh","Scenario RUB"),(95,210,115,105,100,110),12)
        ttk.Label(page,text="Each interval is stored independently. Never sum sensor rows with a wall-model row.\nCosts reprice recorded energy at the selected flat scenario; gaps are excluded. Raw history is retained 90 days.",style="Muted.TLabel",wraplength=760).pack(anchor="w",pady=8)
        self.tabs.bind("<<NotebookTabChanged>>",lambda e:self.refresh_history() if self.tabs.select()==str(self.logpage) else None)

    def _budget(self):
        page=self.planpage
        ttk.Label(page,text="Electricity budget  /  plan your usage",font=("TkDefaultFont",16,"bold")).pack(anchor="w")
        ttk.Label(page,text="Compare a daily schedule with your chosen flat rate. All powers below are independent manual wall-power assumptions, not hardware readings.",wraplength=770,style="Muted.TLabel").pack(anchor="w",pady=(5,12))
        form=ttk.Frame(page);form.pack(fill="x")
        self.plan_vars={}
        options=(("active_watts","Active / work or gaming (W)"),("active_hours","Active hours per day"),
                 ("idle_watts","Idle / light use (W)"),("idle_hours","Idle hours per day"),
                 ("off_watts","Sleep or powered-off (W)"),("days","Number of days (1–366)"))
        for row,(key,label) in enumerate(options):
            ttk.Label(form,text=label).grid(row=row,column=0,sticky="w",padx=(0,24),pady=4)
            self.plan_vars[key]=tk.StringVar(value=str(getattr(self.plan,key)))
            entry=ttk.Entry(form,textvariable=self.plan_vars[key],width=14)
            entry.grid(row=row,column=1,sticky="w")
            entry.bind("<Return>",lambda e:self.apply_plan())
        controls=ttk.Frame(page);controls.pack(fill="x",pady=10)
        ttk.Button(controls,text="Calculate & save",command=self.apply_plan).pack(side="left")
        ttk.Button(controls,text="Use observed wall-model average",command=self.use_observed).pack(side="left",padx=8)
        self.budget_result=tk.StringVar()
        ttk.Label(page,textvariable=self.budget_result,style="Hero.TLabel",wraplength=760,
                  font=("TkFixedFont",18,"bold")).pack(anchor="w",pady=(8,4))
        self.budget_summary=tk.StringVar()
        ttk.Label(page,textvariable=self.budget_summary,style="Muted.TLabel",wraplength=760,justify="left").pack(anchor="w")
        self.refresh_budget()

    def apply_plan(self):
        try:
            values={k: float(v.get().strip().replace(",", ".")) for k,v in self.plan_vars.items() if k!="days"}
            values["days"]=int(self.plan_vars["days"].get().strip())
            self.plan=DailyPlan(**values)
        except ValueError as error:
            messagebox.showerror("Budget",str(error),parent=self.root)
            return
        self.refresh_budget();self._save()

    def use_observed(self):
        if not self.session_seconds:
            messagebox.showinfo("Budget","Configure the wall model and collect samples first.",parent=self.root)
            return
        average=self.session_kwh*3600000/self.session_seconds
        self.plan_vars["active_watts"].set(f"{average:.2f}")
        self.status.set("Observed wall-model average copied to active watts; calculate to apply")

    def refresh_budget(self):
        if not hasattr(self,"budget_result"):
            return
        result=self.plan.project(self._price())
        self.budget_result.set(f"{result['period_kwh']:.2f} kWh  /  {result['days']} days"+
                               ("" if result["period_rub"] is None else f"  |  {result['period_rub']:.2f} RUB"))
        rate=self._price()
        self.budget_summary.set(f"{result['daily_kwh']:.3f} kWh/day  •  {result['off_hours']:.1f} h/day sleep/off  •  "+
                                ("No active cost scenario" if rate is None else
                                 f"{result['daily_rub']:.2f} RUB/day at {rate:.2f} RUB/kWh")+
                                "\nRepeat the entered schedule every day; not a prediction or household bill.")

    def _worker(self):
        sensor=DemoSensors() if self.demo else Sensors()
        try:
            self._put(("inventory",sensor.inventory() if self.demo else inventory()))
        except Exception as e:
            self._put(("error","Inventory unavailable: "+str(e)))
        while not self.stop.is_set():
            if not self.sampling.wait(0.2):
                continue
            if self.stop.is_set():
                break
            try:
                self._put(("sample",sensor.sample()))
            except Exception as e:
                self._put(("error","Sensor error: "+str(e)))
            self.stop.wait(2)

    def _put(self,item):
        try:
            self.events.put_nowait(item)
        except queue.Full:
            # Drop queued samples rather than building a stale backlog.
            pass

    def _drain(self):
        try:
            while True:
                kind,data=self.events.get_nowait()
                if kind=="inventory":
                    for row in data:
                        self.hardware_table.insert("","end",values=row)
                elif kind=="sample" and self.running:
                    self._sample(*data)
                elif kind=="error":
                    self.engine.reset();self.last=None
                    self.status.set(data)
        except queue.Empty:
            pass
        if not self.stop.is_set():
            self.root.after(100,self._drain)

    def _sample(self,stamp,readings):
        self.readings, intervals=self.engine.update(readings)
        estimate=self.model.power(self.readings)
        if self.last is not None:
            sec=stamp-self.last
            joules=self.model.energy(intervals,self.readings,sec)
            if joules is not None:
                self.session_kwh+=joules/3600000
                self.session_seconds+=sec
                intervals.append(Interval("wall:manual" if self.model.wall is not None else "wall:model",
                    "Wall assumption" if self.model.wall is not None else "Wall model",
                    "simulation" if self.demo else "estimate",sec,joules))
        self.last=stamp
        if intervals:
            try:
                self.history.record(intervals)
            except Exception as e:
                self.status.set("History write failed: "+str(e))
        self.trace.append(estimate)
        self.wall_label.set("— W" if estimate is None else f"{estimate:.1f} W")
        self.hero_caption.set("WHOLE PC / unavailable — configure model" if estimate is None else
                              "WHOLE PC / synthetic estimate" if self.demo else "WHOLE PC / estimated wall power")
        price=self._price()
        self.cost.set(f"Session wall energy: {self.session_kwh:.6f} kWh  |  "
                      + ("rate unavailable" if price is None else f"{self.session_kwh*price:.4f} RUB @ {price:.2f}/kWh")
                      + ("" if estimate is None or price is None else f"  |  {estimate*price/1000:.3f} RUB/h"))
        self.observed.set("Observed wall model: waiting for samples" if not self.session_seconds else
                          f"Observed: {self.session_seconds / 60:.1f} min  |  mean {self.session_kwh*3600000/self.session_seconds:.1f} W")
        self.sensors_table.delete(*self.sensors_table.get_children())
        for r in self.readings:
            self.sensors_table.insert("","end",values=(r.label,"—" if r.watts is None else f"{r.watts:.1f} W",
                ("Unavailable / " if r.watts is None else "Simulation / " if self.demo else "Reported sensor / ")+r.source))
        for label,key in (("CPU assumption","cpu"),("GPU assumption","gpu"),("RAM","ram"),("Storage","drives"),("Other DC","other")):
            v=getattr(self.model,key)
            if key in ("cpu","gpu") and v is None:
                continue
            self.sensors_table.insert("","end",values=(label,"—" if v is None else f"{v:.1f} W",
                "Unavailable / explicit assumption needed" if v is None else "Manual estimate / not a sensor"))
        self.status.set(f"{'SIMULATION' if self.demo else 'LOCAL'}  /  {len(self.readings)} domains  /  samples every ~2 sec  /  v{__version__}")
        self._refresh_rate()

    def _draw(self):
        w,h=max(300,self.canvas.winfo_width()),max(100,self.canvas.winfo_height())
        self.canvas.delete("all")
        self.canvas.create_text(20,18,anchor="w",text="WALL MODEL / recent observed samples",fill=MUTED,font=("TkFixedFont",10))
        if self.animate.get() and self.running:
            self.phase=(self.phase+1)%28
        self.canvas.create_text(w-20,18,anchor="e",text="["+"."*self.phase+"#"+"."*(27-self.phase)+"]",fill=ACCENT,font=("TkFixedFont",10))
        vals=list(self.trace)
        upper=max([v for v in vals if v is not None]+[100])
        cols=max(10,(w-80)//10)
        vals=vals[-cols:]
        rows=max(3,(h-50)//13)
        # Render one text item per row, not hundreds of individual glyphs.
        bars=[None if v is None else max(1,min(rows,int(v/upper*rows))) for v in vals]
        for y in range(rows):
            glyphs="".join("·" if n is None and y==0 else "#" if n is not None and n==y+1
                           else ":" if n is not None and n>y+1 else " " for n in bars)
            self.canvas.create_text(42,h-18-y*13,anchor="w",text=glyphs,font=("TkFixedFont",10),
                                    fill=ACCENT if "#" in glyphs else MUTED)
        self.canvas.create_text(14,37,anchor="nw",text=f"{upper:.0f} W",font=("TkFixedFont",8),fill=MUTED)
        self.root.after(250 if self.animate.get() else 1000,self._draw)

    def pause(self):
        self.running=not self.running
        if self.running:
            self.sampling.set()
        else:
            self.sampling.clear()
        self.engine.reset();self.last=None
        self.trace.append(None)
        self.pause_btn.configure(text="Pause" if self.running else "Resume")
        self.status.set("Monitoring resumed; warming up" if self.running else "Paused — no energy recorded")
        if not self.running:
            self.sensors_table.delete(*self.sensors_table.get_children())
        if not self.running:
            self.wall_label.set("— W")
            self.hero_caption.set("WHOLE PC / paused")

    def apply_model(self):
        try:
            values={}
            for key,var in self.model_vars.items():
                raw=var.get().strip()
                if raw:
                    value=float(raw.replace(",","."))
                    if not valid(value,100 if key=="efficiency" else 10000) or (key=="efficiency" and value<50):
                        raise ValueError("Invalid "+key)
                else:
                    value=None
                values[key]=value
            self.model=Model(**values,sensor_gpu=self.sensor_gpu.get())
        except ValueError as e:
            messagebox.showerror("Model",str(e),parent=self.root)
            return
        self.engine.reset();self.last=None
        self.trace.append(None)
        self.session_kwh=0
        self.session_seconds=0
        self.observed.set("Observed wall model: waiting for samples")
        self._save()
        self.status.set("Model applied — new session estimate; history retained")

    def _price(self):
        if self.selected_rate and self.selected_rate.status()!="ACTIVE":
            return None
        return self.rate

    def _refresh_rate(self):
        self.rate_summary.set("Current scenario: "+self.rate_name+
                              ("  /  no active rate — select or enter manually" if self._price() is None else f"  /  {self._price():.2f} RUB/kWh"))
        self.refresh_budget()

    def apply_manual(self):
        try:
            value=float(self.manual.get().replace(",","."))
            if not valid(value,1000):
                raise ValueError("Price must be finite, 0–1000 RUB/kWh")
        except ValueError as e:
            messagebox.showerror("Price",str(e),parent=self.root);return
        self.selected_rate=None
        self.rate=value
        self.rate_name="Manual scenario (not an official tariff)"
        self._refresh_rate();self._save();self.refresh_history()

    def _filter(self):
        cities=sorted({t.city for t in self.tariffs})
        self.citybox.configure(values=cities)
        if self.city.get() not in cities and cities:
            self.city.set(cities[0])
        self.rate_table.delete(*self.rate_table.get_children())
        for r in self.tariffs:
            if r.city==self.city.get() and (not self.active_only.get() or r.status()=="ACTIVE"):
                self.rate_table.insert("","end",iid=r.id,values=(r.category,r.tier,r.zone,f"{r.price:.2f}",r.end))
        self.detail.set("Select a record; if no active example exists, import or enter your latest bill rate.")

    def _selected_tariff(self):
        selected=self.rate_table.selection()
        return next((t for t in self.tariffs if selected and t.id==selected[0]),None)

    def _rate_detail(self,event=None):
        t=self._selected_tariff()
        if t:
            self.detail.set(f"{t.status()} | {t.start} → {t.end}\n{t.region} / {t.scope}\n{t.document} | verified {t.verified}\n{t.category}; {t.tier}; {t.zone}")

    def apply_rate(self):
        t=self._selected_tariff()
        if not t:
            return
        if t.status()!="ACTIVE":
            messagebox.showwarning("Rate","This record is not currently active. Use a manual what-if price instead.",parent=self.root);return
        self.selected_rate=t;self.rate=t.price;self.rate_name=t.label
        self._refresh_rate();self._save();self.refresh_history()

    def open_source(self):
        t=self._selected_tariff()
        if t and messagebox.askyesno("Open source?", "Open this HTTPS address in your browser?\n"+t.url,parent=self.root):
            webbrowser.open(t.url)

    def _merge(self,records):
        existing={t.id:t for t in self.tariffs}
        for t in records:
            if t.id in existing and existing[t.id]!=t:
                raise ValueError("ID conflicts with existing tariff: "+t.id)
            existing[t.id]=t
        self.tariffs=list(existing.values())

    def import_rates(self):
        path=filedialog.askopenfilename(filetypes=[("JSON","*.json")],parent=self.root)
        if not path:
            return
        try:
            records=imported(path)
            built_ids={t.id for t in bundled()}
            self._merge(records)
            if not self.demo:
                atomic_text(self.data_dir/"tariffs-imported.json",dump([t for t in self.tariffs if t.id not in built_ids]))
            self._filter()
        except (OSError,ValueError,TypeError) as e:
            messagebox.showerror("Import",str(e),parent=self.root)

    def refresh_history(self):
        self.history_table.delete(*self.history_table.get_children())
        price=self._price()
        for day,label,kind,seconds,kwh in self.history.days():
            self.history_table.insert("","end",values=(day,label,kind,f"{seconds/3600:.3f}",f"{kwh:.6f}",
                                                                   "—" if price is None else f"{kwh*price:.5f}"))

    def export(self):
        if self._price() is None:
            messagebox.showwarning("Rate","Select or enter an active scenario before exporting.",parent=self.root);return
        path=filedialog.asksaveasfilename(defaultextension=".csv",filetypes=[("CSV","*.csv")],parent=self.root)
        if path:
            try:self.history.export(path,self._price())
            except OSError as e:messagebox.showerror("Export",str(e),parent=self.root)

    def clear_history(self):
        if messagebox.askyesno("Clear history?","Delete all recorded local energy intervals?",parent=self.root):
            self.history.clear();self.refresh_history()

    def _smoke(self):
        try:
            assert self.demo and self.readings and self.session_kwh>0
            assert self.hardware_table.get_children()
            self.tabs.select(self.pricing)
            self.manual.set("7.25");self.apply_manual()
            assert self._price()==7.25
            self.active_only.set(False);self._filter()
            assert self.rate_table.get_children()
            self.tabs.select(self.modelpage)
            self.model_vars["wall"].set("150");self.apply_model()
            assert self.model.wall==150
            self.tabs.select(self.planpage)
            self.plan_vars["active_watts"].set("200");self.plan_vars["active_hours"].set("8")
            self.plan_vars["idle_watts"].set("40");self.plan_vars["idle_hours"].set("2")
            self.plan_vars["off_watts"].set("0");self.plan_vars["days"].set("30")
            self.apply_plan();assert abs(self.plan.project(self._price())["period_rub"]-365.4)<1e-6
            assert "50.40 kWh" in self.budget_result.get()
            self.tabs.select(self.logpage);self.refresh_history()
            assert self.history_table.get_children()
            self.pause();assert not self.running;self.pause();assert self.running
            assert not self.errors,self.errors
            data={"ok":True,"demo_data_only":True,"tabs":6,"history_rows":len(self.history_table.get_children()),"rate":self._price()}
        except Exception as e:
            self.exit_code=1;data={"ok":False,"error":repr(e),"callbacks":self.errors}
        Path(self.smoke_output).write_text(json.dumps(data,indent=2),encoding="utf-8")
        self.close()

    def close(self):
        self.stop.set()
        self._save()
        self.history.close()
        if self.instance_lock:
            self.instance_lock.close()
        self.root.destroy()
