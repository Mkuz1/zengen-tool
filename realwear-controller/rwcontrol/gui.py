"""Tkinter user interface for RealWear Controller."""

from __future__ import annotations

import base64
import datetime as dt
import os
import queue
import shutil
import subprocess
import threading
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox, simpledialog, ttk

from . import __version__, settings
from .adb import KEYCODES, Adb, AdbError, download_platform_tools, find_adb

PAD = {"padx": 6, "pady": 4}


class App(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title(f"RealWear Controller {__version__}")
        self.geometry("1040x720")
        self.minsize(900, 600)
        self.cfg = settings.load()
        self.adb: Adb | None = None
        self.devices = []
        self._results: queue.Queue = queue.Queue()
        self._screen_img = None
        self._screen_scale = 1.0
        self._live_job = None

        self._style()
        self._build()
        self.after(50, self._drain)
        self._init_adb()
        self.protocol("WM_DELETE_WINDOW", self._on_close)

    # ------------------------------------------------------------ plumbing
    def _style(self):
        style = ttk.Style(self)
        if "vista" in style.theme_names():
            style.theme_use("vista")
        style.configure("Big.TButton", padding=(10, 8))
        style.configure("Status.TLabel", padding=(8, 3))
        style.configure("Head.TLabel", font=("Segoe UI", 11, "bold"))

    def bg(self, fn, on_ok=None, busy="Working…"):
        """Run fn() in a worker thread; deliver the result on the UI thread."""
        if busy:
            self.status(busy)

        def work():
            try:
                self._results.put((on_ok, fn(), None))
            except Exception as e:  # noqa: BLE001 - surface every failure
                self._results.put((on_ok, None, e))

        threading.Thread(target=work, daemon=True).start()

    def _drain(self):
        try:
            while True:
                on_ok, value, err = self._results.get_nowait()
                if err is not None:
                    self.log(f"Error: {err}")
                    self.status(f"Error: {err}")
                else:
                    if on_ok:
                        on_ok(value)
                    if self.status_var.get().endswith("…"):
                        self.status("Ready")
        except queue.Empty:
            pass
        self.after(50, self._drain)

    def status(self, text):
        self.status_var.set(str(text).splitlines()[0] if text else "")

    def log(self, text):
        stamp = dt.datetime.now().strftime("%H:%M:%S")
        self.log_box.configure(state="normal")
        self.log_box.insert("end", f"[{stamp}] {text}\n")
        self.log_box.see("end")
        self.log_box.configure(state="disabled")

    def need_device(self) -> bool:
        if not self.adb:
            messagebox.showwarning("ADB missing", "Set up ADB on the Connect tab first.")
            return False
        if not self.adb.serial:
            messagebox.showwarning("No device", "Select a connected headset on the Connect tab.")
            return False
        return True

    def save_cfg(self):
        settings.save(self.cfg)

    # ------------------------------------------------------------ layout
    def _build(self):
        top = ttk.Frame(self)
        top.pack(fill="x", **PAD)
        ttk.Label(top, text="Headset:", style="Head.TLabel").pack(side="left")
        self.device_var = tk.StringVar(value="(none)")
        self.device_combo = ttk.Combobox(top, textvariable=self.device_var, state="readonly", width=60)
        self.device_combo.pack(side="left", padx=6)
        self.device_combo.bind("<<ComboboxSelected>>", self._on_device_selected)
        ttk.Button(top, text="Refresh", command=self.refresh_devices).pack(side="left")

        paned = ttk.PanedWindow(self, orient="vertical")
        paned.pack(fill="both", expand=True, padx=6)
        self.nb = ttk.Notebook(paned)
        paned.add(self.nb, weight=5)

        self._tab_connect()
        self._tab_message()
        self._tab_control()
        self._tab_apps()
        self._tab_shell()

        logf = ttk.Labelframe(paned, text="Activity log")
        paned.add(logf, weight=1)
        self.log_box = tk.Text(logf, height=6, state="disabled", wrap="word")
        self.log_box.pack(fill="both", expand=True)

        self.status_var = tk.StringVar(value="Starting…")
        ttk.Label(self, textvariable=self.status_var, style="Status.TLabel",
                  relief="sunken", anchor="w").pack(fill="x", side="bottom")

    # ---- Connect tab
    def _tab_connect(self):
        f = ttk.Frame(self.nb)
        self.nb.add(f, text="  Connect  ")
        f.columnconfigure(0, weight=1)
        f.columnconfigure(1, weight=1)

        a = ttk.Labelframe(f, text="1. ADB (Android Debug Bridge)")
        a.grid(row=0, column=0, columnspan=2, sticky="ew", **PAD)
        a.columnconfigure(1, weight=1)
        ttk.Label(a, text="adb path:").grid(row=0, column=0, **PAD)
        self.adb_path_var = tk.StringVar(value=self.cfg.get("adb_path", ""))
        ttk.Entry(a, textvariable=self.adb_path_var).grid(row=0, column=1, sticky="ew", **PAD)
        ttk.Button(a, text="Browse…", command=self._browse_adb).grid(row=0, column=2, **PAD)
        ttk.Button(a, text="Download ADB", command=self._download_adb).grid(row=0, column=3, **PAD)
        self.adb_info_var = tk.StringVar(value="")
        ttk.Label(a, textvariable=self.adb_info_var, foreground="#555").grid(
            row=1, column=0, columnspan=4, sticky="w", **PAD)

        w = ttk.Labelframe(f, text="2. Connect over Wi-Fi")
        w.grid(row=1, column=0, sticky="nsew", **PAD)
        ttk.Label(w, text="Headset IP:").grid(row=0, column=0, sticky="w", **PAD)
        self.host_var = tk.StringVar(value=self.cfg.get("last_host", ""))
        ttk.Entry(w, textvariable=self.host_var, width=18).grid(row=0, column=1, **PAD)
        ttk.Label(w, text="Port:").grid(row=0, column=2, **PAD)
        self.port_var = tk.StringVar(value=str(self.cfg.get("last_port", 5555)))
        ttk.Entry(w, textvariable=self.port_var, width=7).grid(row=0, column=3, **PAD)
        ttk.Button(w, text="Connect", style="Big.TButton", command=self._connect_wifi).grid(
            row=1, column=0, columnspan=2, sticky="ew", **PAD)
        ttk.Button(w, text="Disconnect", command=self._disconnect).grid(
            row=1, column=2, columnspan=2, sticky="ew", **PAD)
        ttk.Separator(w).grid(row=2, column=0, columnspan=4, sticky="ew", pady=6)
        ttk.Label(w, text="Plugged in by USB? Switch it to Wi-Fi in one click\n"
                          "(headset and PC must be on the same network):",
                  foreground="#555").grid(row=3, column=0, columnspan=4, sticky="w", **PAD)
        ttk.Button(w, text="USB → Wi-Fi", command=self._usb_to_wifi).grid(
            row=4, column=0, columnspan=2, sticky="ew", **PAD)
        ttk.Separator(w).grid(row=5, column=0, columnspan=4, sticky="ew", pady=6)
        ttk.Label(w, text="Wireless debugging pairing (Android 11+):",
                  foreground="#555").grid(row=6, column=0, columnspan=4, sticky="w", **PAD)
        ttk.Label(w, text="Pair port:").grid(row=7, column=0, sticky="w", **PAD)
        self.pair_port_var = tk.StringVar()
        ttk.Entry(w, textvariable=self.pair_port_var, width=8).grid(row=7, column=1, sticky="w", **PAD)
        ttk.Label(w, text="Code:").grid(row=7, column=2, **PAD)
        self.pair_code_var = tk.StringVar()
        ttk.Entry(w, textvariable=self.pair_code_var, width=8).grid(row=7, column=3, **PAD)
        ttk.Button(w, text="Pair", command=self._pair).grid(
            row=8, column=0, columnspan=2, sticky="ew", **PAD)

        i = ttk.Labelframe(f, text="3. Headset information")
        i.grid(row=1, column=1, sticky="nsew", **PAD)
        i.columnconfigure(0, weight=1)
        self.info_tree = ttk.Treeview(i, columns=("value",), show="tree", height=10)
        self.info_tree.column("#0", width=130, stretch=False)
        self.info_tree.grid(row=0, column=0, sticky="nsew", **PAD)
        ttk.Button(i, text="Refresh info", command=self.refresh_info).grid(row=1, column=0, sticky="w", **PAD)

        h = ttk.Label(f, foreground="#555", justify="left", wraplength=980, text=(
            "First-time setup on the Navigator 520: open My Programs → Settings → About device and say "
            "“Tap build number” seven times to unlock Developer options, then enable USB debugging. "
            "Plug the headset into the PC, accept the “Allow USB debugging” prompt on the headset, "
            "and press Refresh."))
        h.grid(row=2, column=0, columnspan=2, sticky="w", **PAD)
        f.rowconfigure(1, weight=1)

    # ---- Message tab
    def _tab_message(self):
        f = ttk.Frame(self.nb)
        self.nb.add(f, text="  Message  ")
        f.columnconfigure(0, weight=3)
        f.columnconfigure(1, weight=2)
        f.rowconfigure(0, weight=1)

        left = ttk.Labelframe(f, text="Send a message to the headset")
        left.grid(row=0, column=0, sticky="nsew", **PAD)
        left.columnconfigure(1, weight=1)
        left.rowconfigure(1, weight=1)
        ttk.Label(left, text="From / title:").grid(row=0, column=0, sticky="w", **PAD)
        self.title_var = tk.StringVar(value=self.cfg.get("sender_name", "PC"))
        ttk.Entry(left, textvariable=self.title_var).grid(row=0, column=1, sticky="ew", **PAD)
        self.msg_text = tk.Text(left, height=6, wrap="word", font=("Segoe UI", 11))
        self.msg_text.grid(row=1, column=0, columnspan=2, sticky="nsew", **PAD)
        self.msg_text.bind("<Control-Return>", lambda e: (self._send_message(), "break")[1])
        opts = ttk.Frame(left)
        opts.grid(row=2, column=0, columnspan=2, sticky="ew")
        self.wake_var = tk.BooleanVar(value=self.cfg.get("wake_on_message", True))
        ttk.Checkbutton(opts, text="Wake the screen", variable=self.wake_var).pack(side="left", **PAD)
        ttk.Button(opts, text="Send  (Ctrl+Enter)", style="Big.TButton",
                   command=self._send_message).pack(side="right", **PAD)
        ttk.Button(opts, text="Type into headset", command=self._type_message).pack(side="right", **PAD)

        qf = ttk.Labelframe(left, text="Quick messages (click to send)")
        qf.grid(row=3, column=0, columnspan=2, sticky="ew", **PAD)
        self.quick_frame = ttk.Frame(qf)
        self.quick_frame.pack(fill="x")
        ttk.Button(qf, text="Edit quick messages…", command=self._edit_quick).pack(anchor="e", **PAD)
        self._render_quick()

        right = ttk.Labelframe(f, text="Sent messages")
        right.grid(row=0, column=1, sticky="nsew", **PAD)
        self.history = tk.Listbox(right, activestyle="none")
        self.history.pack(fill="both", expand=True, **PAD)
        self.history.bind("<Double-Button-1>", self._resend_from_history)
        ttk.Label(right, text="Double-click to load a message again.", foreground="#555").pack(anchor="w", **PAD)

    # ---- Control tab
    def _tab_control(self):
        f = ttk.Frame(self.nb)
        self.nb.add(f, text="  Remote control  ")
        f.columnconfigure(1, weight=1)
        f.rowconfigure(0, weight=1)

        keys = ttk.Labelframe(f, text="Buttons")
        keys.grid(row=0, column=0, sticky="ns", **PAD)
        pad = ttk.Frame(keys)
        pad.pack(**PAD)
        layout = [(None, "Up", None), ("Left", "Select", "Right"), (None, "Down", None)]
        for r, row in enumerate(layout):
            for c, name in enumerate(row):
                if name:
                    ttk.Button(pad, text=name, width=8,
                               command=lambda n=name: self._key(n)).grid(row=r, column=c, padx=2, pady=2)
        grid = ttk.Frame(keys)
        grid.pack(**PAD)
        names = ["Home", "Back", "Recent apps", "Menu", "Enter", "Volume +",
                 "Volume -", "Mute", "Wake", "Sleep", "Camera", "Power"]
        for idx, name in enumerate(names):
            ttk.Button(grid, text=name, width=12, command=lambda n=name: self._key(n)).grid(
                row=idx // 2, column=idx % 2, padx=2, pady=2)
        ttk.Separator(keys).pack(fill="x", pady=6)
        ttk.Button(keys, text="Mirror screen (scrcpy)", command=self._scrcpy).pack(fill="x", **PAD)
        ttk.Button(keys, text="Reboot headset", command=self._reboot).pack(fill="x", **PAD)

        scr = ttk.Labelframe(f, text="Screen  (click the image to tap the headset)")
        scr.grid(row=0, column=1, sticky="nsew", **PAD)
        bar = ttk.Frame(scr)
        bar.pack(fill="x")
        ttk.Button(bar, text="Capture", command=self.capture).pack(side="left", **PAD)
        ttk.Button(bar, text="Save screenshot…", command=self._save_screenshot).pack(side="left", **PAD)
        self.live_var = tk.BooleanVar(value=False)
        ttk.Checkbutton(bar, text="Live view (every 2 s)", variable=self.live_var,
                        command=self._toggle_live).pack(side="left", **PAD)
        self.screen_label = ttk.Label(scr, text="No screenshot yet.", anchor="center")
        self.screen_label.pack(fill="both", expand=True, **PAD)
        self.screen_label.bind("<Button-1>", self._screen_click)
        self._last_png = None

    # ---- Apps & files tab
    def _tab_apps(self):
        f = ttk.Frame(self.nb)
        self.nb.add(f, text="  Apps & files  ")
        f.columnconfigure(0, weight=1)
        f.columnconfigure(1, weight=1)
        f.rowconfigure(0, weight=1)

        a = ttk.Labelframe(f, text="Installed apps")
        a.grid(row=0, column=0, sticky="nsew", **PAD)
        bar = ttk.Frame(a)
        bar.pack(fill="x")
        self.app_filter = tk.StringVar()
        self.app_filter.trace_add("write", lambda *_: self._render_apps())
        ttk.Entry(bar, textvariable=self.app_filter).pack(side="left", fill="x", expand=True, **PAD)
        self.all_apps_var = tk.BooleanVar(value=False)
        ttk.Checkbutton(bar, text="Include system", variable=self.all_apps_var,
                        command=self.refresh_apps).pack(side="left")
        ttk.Button(bar, text="Load", command=self.refresh_apps).pack(side="left", **PAD)
        self.app_list = tk.Listbox(a, activestyle="none")
        self.app_list.pack(fill="both", expand=True, **PAD)
        self.app_list.bind("<Double-Button-1>", lambda e: self._app_action("launch"))
        self._apps = []
        btns = ttk.Frame(a)
        btns.pack(fill="x")
        for text, act in (("Launch", "launch"), ("Force stop", "stop"), ("Uninstall", "uninstall")):
            ttk.Button(btns, text=text, command=lambda x=act: self._app_action(x)).pack(side="left", **PAD)
        ttk.Button(btns, text="Install APK…", command=self._install_apk).pack(side="right", **PAD)

        r = ttk.Frame(f)
        r.grid(row=0, column=1, sticky="nsew")
        fl = ttk.Labelframe(r, text="Files")
        fl.pack(fill="x", **PAD)
        ttk.Label(fl, text="Headset folder:").grid(row=0, column=0, sticky="w", **PAD)
        self.remote_dir = tk.StringVar(value="/sdcard/Download")
        ttk.Entry(fl, textvariable=self.remote_dir, width=34).grid(row=0, column=1, sticky="ew", **PAD)
        ttk.Button(fl, text="Send file(s) to headset…", command=self._push).grid(
            row=1, column=0, columnspan=2, sticky="ew", **PAD)
        ttk.Button(fl, text="Get file from headset…", command=self._pull).grid(
            row=2, column=0, columnspan=2, sticky="ew", **PAD)
        ttk.Button(fl, text="Get latest photos/videos…", command=self._pull_camera).grid(
            row=3, column=0, columnspan=2, sticky="ew", **PAD)

        u = ttk.Labelframe(r, text="Open a web page / document on the headset")
        u.pack(fill="x", **PAD)
        self.url_var = tk.StringVar(value="https://")
        ttk.Entry(u, textvariable=self.url_var).pack(fill="x", **PAD)
        ttk.Button(u, text="Open on headset", command=self._open_url).pack(anchor="e", **PAD)

    # ---- Shell tab
    def _tab_shell(self):
        f = ttk.Frame(self.nb)
        self.nb.add(f, text="  ADB shell  ")
        bar = ttk.Frame(f)
        bar.pack(fill="x")
        ttk.Label(bar, text="adb shell").pack(side="left", **PAD)
        self.shell_var = tk.StringVar()
        e = ttk.Entry(bar, textvariable=self.shell_var, font=("Consolas", 10))
        e.pack(side="left", fill="x", expand=True, **PAD)
        e.bind("<Return>", lambda _e: self._run_shell())
        ttk.Button(bar, text="Run", command=self._run_shell).pack(side="left", **PAD)
        ttk.Button(bar, text="Clear", command=lambda: self.shell_out.delete("1.0", "end")).pack(side="left", **PAD)
        self.shell_out = tk.Text(f, font=("Consolas", 10), wrap="none", bg="#111", fg="#ddd",
                                 insertbackground="#ddd")
        self.shell_out.pack(fill="both", expand=True, **PAD)

    # ------------------------------------------------------------ ADB setup
    def _init_adb(self):
        path = find_adb(self.cfg.get("adb_path") or None)
        if path:
            self._set_adb(path)
        else:
            self.adb_info_var.set("adb was not found. Click “Download ADB” (about 7 MB from Google) "
                                  "or browse to adb.exe.")
            self.status("ADB not found")

    def _set_adb(self, path):
        self.adb = Adb(path)
        self.adb_path_var.set(path)
        self.cfg["adb_path"] = path
        self.save_cfg()
        self.bg(self.adb.version, lambda v: self.adb_info_var.set(v), busy="Checking adb…")
        self.refresh_devices()

    def _browse_adb(self):
        p = filedialog.askopenfilename(title="Select adb.exe",
                                       filetypes=[("adb", "adb.exe adb"), ("All files", "*.*")])
        if p:
            self._set_adb(p)

    def _download_adb(self):
        if not messagebox.askyesno("Download ADB",
                                   "Download Android platform-tools (adb) from dl.google.com?\n"
                                   "By downloading you accept the Android SDK terms."):
            return

        def progress(pct):  # called on the worker thread; hand off to the UI thread
            self._results.put((lambda _: self.status_var.set(f"Downloading platform-tools… {pct}%…"),
                               None, None))

        self.bg(lambda: download_platform_tools(progress), self._set_adb, busy="Downloading…")

    # ------------------------------------------------------------ devices
    def refresh_devices(self):
        if not self.adb:
            return
        self.bg(self.adb.devices, self._show_devices, busy="Looking for headsets…")

    def _show_devices(self, devices):
        self.devices = devices
        labels = [d.label() for d in devices]
        self.device_combo["values"] = labels
        current = self.adb.serial
        ready = [d for d in devices if d.state == "device"]
        pick = next((d for d in devices if d.serial == current), None) or (ready[0] if ready else None)
        if pick:
            self.device_var.set(pick.label())
            self._select(pick)
        else:
            self.device_var.set("(no headset connected)")
            self.adb.serial = None
        for d in devices:
            if d.state == "unauthorized":
                self.log(f"{d.serial}: accept the “Allow USB debugging” prompt on the headset.")
        self.log(f"Found {len(devices)} device(s).")

    def _on_device_selected(self, _e=None):
        idx = self.device_combo.current()
        if 0 <= idx < len(self.devices):
            self._select(self.devices[idx])

    def _select(self, device):
        changed = self.adb.serial != device.serial
        self.adb.serial = device.serial
        if device.state != "device":
            self.status(f"{device.serial} is {device.state}")
            return
        if changed:
            self.log(f"Selected {device.label()}")
            self.refresh_info()

    def refresh_info(self):
        if not self.adb or not self.adb.serial:
            return
        self.bg(self.adb.info, self._show_info, busy="Reading headset info…")

    def _show_info(self, info):
        self.info_tree.delete(*self.info_tree.get_children())
        for k, v in info.items():
            self.info_tree.insert("", "end", text=k, values=(v,))
        ip = info.get("Wi-Fi IP", "")
        if ip and ip[0].isdigit() and not self.host_var.get():
            self.host_var.set(ip)

    def _connect_wifi(self):
        if not self.adb:
            return self._init_adb()
        host = self.host_var.get().strip()
        try:
            port = int(self.port_var.get())
        except ValueError:
            return messagebox.showerror("Port", "Port must be a number.")
        if not host:
            return messagebox.showerror("IP address", "Enter the headset's IP address.")
        self.cfg.update(last_host=host, last_port=port)
        self.save_cfg()

        def done(out):
            self.log(out)
            self.adb.serial = f"{host}:{port}"
            self.refresh_devices()

        self.bg(lambda: self.adb.connect(host, port), done, busy=f"Connecting to {host}:{port}…")

    def _disconnect(self):
        if not self.adb:
            return
        target = self.adb.serial if self.adb.serial and ":" in self.adb.serial else None
        self.bg(lambda: self.adb.disconnect(target), lambda out: (self.log(out), self.refresh_devices()))

    def _usb_to_wifi(self):
        if not self.need_device():
            return
        try:
            port = int(self.port_var.get() or 5555)
        except ValueError:
            port = 5555
        serial = self.adb.serial

        def work():
            ip = self.adb.enable_wifi_adb(port)
            if not ip:
                raise AdbError("The headset is not on Wi-Fi. Connect it to a network first.")
            import time
            time.sleep(2)
            self.adb.serial = None
            out = self.adb.connect(ip, port)
            self.adb.serial = f"{ip}:{port}"
            return ip, out

        def done(res):
            ip, out = res
            self.host_var.set(ip)
            self.log(f"{serial} → Wi-Fi: {out}. You can unplug the USB cable now.")
            self.refresh_devices()

        self.bg(work, done, busy="Switching to Wi-Fi…")

    def _pair(self):
        if not self.adb:
            return
        host = self.host_var.get().strip()
        try:
            port = int(self.pair_port_var.get())
        except ValueError:
            return messagebox.showerror("Pair", "Enter the pairing port shown on the headset.")
        code = self.pair_code_var.get().strip()
        self.bg(lambda: self.adb.pair(host, port, code), self.log, busy="Pairing…")

    # ------------------------------------------------------------ messaging
    def _send(self, text):
        if not text.strip() or not self.need_device():
            return
        title = self.title_var.get().strip() or "PC"
        self.cfg.update(sender_name=title, wake_on_message=self.wake_var.get())
        self.save_cfg()
        fn = self.adb.show_popup if self.wake_var.get() else self.adb.notify

        def done(_):
            stamp = dt.datetime.now().strftime("%H:%M")
            self.history.insert(0, f"{stamp}  {text}")
            self.log(f"Message sent: {text}")
            self.status("Message delivered to headset")

        self.bg(lambda: fn(title, text), done, busy="Sending message…")

    def _send_message(self):
        text = self.msg_text.get("1.0", "end").strip()
        if text:
            self._send(text)
            self.msg_text.delete("1.0", "end")

    def _type_message(self):
        text = self.msg_text.get("1.0", "end").strip()
        if text and self.need_device():
            self.bg(lambda: self.adb.type_text(text),
                    lambda _: self.log(f"Typed into focused field: {text}"), busy="Typing…")

    def _render_quick(self):
        for w in self.quick_frame.winfo_children():
            w.destroy()
        for i, msg in enumerate(self.cfg.get("quick_messages", [])):
            ttk.Button(self.quick_frame, text=msg, command=lambda m=msg: self._send(m)).grid(
                row=i // 2, column=i % 2, sticky="ew", padx=3, pady=2)
        self.quick_frame.columnconfigure(0, weight=1)
        self.quick_frame.columnconfigure(1, weight=1)

    def _edit_quick(self):
        current = "\n".join(self.cfg.get("quick_messages", []))
        win = tk.Toplevel(self)
        win.title("Quick messages (one per line)")
        win.transient(self)
        txt = tk.Text(win, width=50, height=12)
        txt.insert("1.0", current)
        txt.pack(fill="both", expand=True, **PAD)

        def ok():
            lines = [l.strip() for l in txt.get("1.0", "end").splitlines() if l.strip()]
            self.cfg["quick_messages"] = lines
            self.save_cfg()
            self._render_quick()
            win.destroy()

        ttk.Button(win, text="Save", command=ok).pack(anchor="e", **PAD)

    def _resend_from_history(self, _e):
        sel = self.history.curselection()
        if sel:
            text = self.history.get(sel[0]).split("  ", 1)[-1]
            self.msg_text.delete("1.0", "end")
            self.msg_text.insert("1.0", text)

    # ------------------------------------------------------------ control
    def _key(self, name):
        if self.need_device():
            self.bg(lambda: self.adb.key(KEYCODES[name]), lambda _: self.log(f"Key: {name}"), busy=None)

    def capture(self, quiet=False):
        if not self.adb or not self.adb.serial:
            if not quiet:
                self.need_device()
            return
        self.bg(self.adb.screenshot, self._show_screen, busy=None if quiet else "Capturing screen…")

    def _show_screen(self, png):
        self._last_png = png
        img = tk.PhotoImage(data=base64.b64encode(png))
        avail_w = max(self.screen_label.winfo_width(), 320)
        avail_h = max(self.screen_label.winfo_height(), 240)
        factor = max(1, -(-img.width() // avail_w), -(-img.height() // avail_h))
        if factor > 1:
            img = img.subsample(factor)
        self._screen_scale = factor
        self._screen_img = img
        self.screen_label.configure(image=img, text="")

    def _screen_click(self, ev):
        if not self._screen_img or not self.adb or not self.adb.serial:
            return
        lw, lh = self.screen_label.winfo_width(), self.screen_label.winfo_height()
        iw, ih = self._screen_img.width(), self._screen_img.height()
        x = ev.x - (lw - iw) / 2
        y = ev.y - (lh - ih) / 2
        if not (0 <= x < iw and 0 <= y < ih):
            return
        dx, dy = x * self._screen_scale, y * self._screen_scale

        def work():
            self.adb.tap(dx, dy)
            import time
            time.sleep(0.6)
            return self.adb.screenshot()

        self.bg(work, self._show_screen, busy=None)
        self.log(f"Tap at {int(dx)}, {int(dy)}")

    def _toggle_live(self):
        if self.live_var.get():
            self._live_tick()
        elif self._live_job:
            self.after_cancel(self._live_job)
            self._live_job = None

    def _live_tick(self):
        if not self.live_var.get():
            return
        self.capture(quiet=True)
        self._live_job = self.after(2000, self._live_tick)

    def _save_screenshot(self):
        if not self._last_png:
            return messagebox.showinfo("Screenshot", "Capture a screenshot first.")
        name = dt.datetime.now().strftime("realwear_%Y%m%d_%H%M%S.png")
        p = filedialog.asksaveasfilename(defaultextension=".png", initialfile=name,
                                         filetypes=[("PNG image", "*.png")])
        if p:
            Path(p).write_bytes(self._last_png)
            self.log(f"Saved screenshot to {p}")

    def _scrcpy(self):
        if not self.need_device():
            return
        exe = shutil.which("scrcpy")
        if not exe:
            messagebox.showinfo(
                "scrcpy not found",
                "Live mirroring with mouse and keyboard uses the free tool scrcpy.\n\n"
                "Install it (e.g. `winget install Genymobile.scrcpy`) or put scrcpy.exe on your PATH, "
                "then click this button again.\n\nThe built-in Live view on this tab works without it.")
            return
        env = dict(os.environ, ADB=self.adb.adb_path)
        subprocess.Popen([exe, "-s", self.adb.serial, "--window-title", "RealWear Navigator"],
                         env=env, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        self.log("Started scrcpy mirroring.")

    def _reboot(self):
        if self.need_device() and messagebox.askyesno("Reboot", "Reboot the headset now?"):
            self.bg(self.adb.reboot, lambda _: self.log("Reboot command sent."))

    # ------------------------------------------------------------ apps & files
    def refresh_apps(self):
        if self.need_device():
            self.bg(lambda: self.adb.packages(not self.all_apps_var.get()),
                    self._set_apps, busy="Loading apps…")

    def _set_apps(self, apps):
        self._apps = apps
        self._render_apps()

    def _render_apps(self):
        q = self.app_filter.get().lower()
        self.app_list.delete(0, "end")
        for p in self._apps:
            if q in p.lower():
                self.app_list.insert("end", p)

    def _app_action(self, action):
        sel = self.app_list.curselection()
        if not sel or not self.need_device():
            return
        pkg = self.app_list.get(sel[0])
        if action == "launch":
            self.bg(lambda: self.adb.launch(pkg), lambda _: self.log(f"Launched {pkg}"))
        elif action == "stop":
            self.bg(lambda: self.adb.force_stop(pkg), lambda _: self.log(f"Stopped {pkg}"))
        elif action == "uninstall" and messagebox.askyesno("Uninstall", f"Uninstall {pkg}?"):
            self.bg(lambda: self.adb.uninstall(pkg), lambda out: (self.log(out), self.refresh_apps()))

    def _install_apk(self):
        if not self.need_device():
            return
        p = filedialog.askopenfilename(title="Choose APK", filetypes=[("Android app", "*.apk")])
        if p:
            self.bg(lambda: self.adb.install(p), lambda out: self.log(out),
                    busy=f"Installing {Path(p).name}…")

    def _push(self):
        if not self.need_device():
            return
        files = filedialog.askopenfilenames(title="Files to send to the headset")
        remote = self.remote_dir.get().rstrip("/") + "/"

        def work():
            return "\n".join(self.adb.push(f, remote) for f in files)

        if files:
            self.bg(work, self.log, busy=f"Sending {len(files)} file(s)…")

    def _pull(self):
        if not self.need_device():
            return
        remote = simpledialog.askstring("Get file", "Path on the headset:",
                                        initialvalue=self.remote_dir.get().rstrip("/") + "/")
        if not remote:
            return
        local = filedialog.askdirectory(title="Save into folder")
        if local:
            self.bg(lambda: self.adb.pull(remote, local), self.log, busy="Copying from headset…")

    def _pull_camera(self):
        if not self.need_device():
            return
        local = filedialog.askdirectory(title="Save photos and videos into folder")
        if local:
            self.bg(lambda: self.adb.pull("/sdcard/DCIM/", local), self.log,
                    busy="Copying photos and videos…")

    def _open_url(self):
        url = self.url_var.get().strip()
        if url and self.need_device():
            self.bg(lambda: self.adb.open_url(url), lambda _: self.log(f"Opened {url}"))

    # ------------------------------------------------------------ shell
    def _run_shell(self):
        cmd = self.shell_var.get().strip()
        if not cmd or not self.need_device():
            return

        def done(out):
            self.shell_out.insert("end", f"$ {cmd}\n{out}\n\n")
            self.shell_out.see("end")

        def work():
            return self.adb.run("shell", cmd, check=False, timeout=60)

        self.bg(work, done, busy=f"Running: {cmd}")

    def _on_close(self):
        self.cfg["wake_on_message"] = self.wake_var.get()
        self.save_cfg()
        self.destroy()


def main():
    App().mainloop()
