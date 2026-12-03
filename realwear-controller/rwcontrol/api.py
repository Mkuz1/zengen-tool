"""Backend exposed to the web interface as `window.pywebview.api`.

pywebview runs every call on its own thread and hands the return value (or the
exception message) back to JavaScript as a Promise. Attribute names starting
with an underscore are not exposed.
"""

from __future__ import annotations

import base64
import concurrent.futures as cf
import datetime as dt
import ipaddress
import os
import shutil
import socket
import subprocess
import sys
import time
from pathlib import Path

from . import __version__, i18n, settings
from .adb import KEYCODES, Adb, AdbError, app_data_dir, download_platform_tools, find_adb
from .i18n import t

NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)


class AppError(Exception):
    pass


class Api:
    def __init__(self):
        self._cfg = settings.load()
        i18n.set_lang(self._cfg.get("language", "en"))
        self._adb: Adb | None = None
        self._window = None  # set by app.py once the window exists
        self._progress = None
        self._last_png = None
        path = find_adb(self._cfg.get("adb_path") or None)
        if path:
            self._adb = Adb(path)

    # ------------------------------------------------------------ helpers
    def _dev(self) -> Adb:
        if not self._adb:
            raise AppError(t("adb_missing"))
        if not self._adb.serial:
            raise AppError(t("no_device"))
        return self._adb

    def _need_adb(self) -> Adb:
        if not self._adb:
            raise AppError(t("adb_missing"))
        return self._adb

    def _save(self, **kw):
        self._cfg.update(kw)
        settings.save(self._cfg)

    def _dialog(self, kind, **kw):
        if not self._window:
            raise AppError(t("only_windows"))
        import webview  # only available in the desktop app

        kinds = {"open": webview.FileDialog.OPEN, "folder": webview.FileDialog.FOLDER,
                 "save": webview.FileDialog.SAVE}
        return self._window.create_file_dialog(kinds[kind], **kw)

    @staticmethod
    def _port(value, default=5555) -> int:
        try:
            port = int(value or default)
        except (TypeError, ValueError):
            raise AppError(t("bad_port")) from None
        if not 0 < port < 65536:
            raise AppError(t("bad_port"))
        return port

    # ------------------------------------------------------------ app state
    def init(self):
        quick = self._cfg.get("quick_messages")
        return {
            "version": __version__,
            "lang": i18n.get_lang(),
            "adb": self._adb.adb_path if self._adb else None,
            "adbVersion": self._safe(lambda: self._adb.version()) if self._adb else "",
            "host": self._cfg.get("last_host", ""),
            "port": self._cfg.get("last_port", 5555),
            "sender": self._cfg.get("sender_name", ""),
            "wake": self._cfg.get("wake_on_message", True),
            "stayConnected": self._cfg.get("stay_connected", True),
            "quick": quick,  # None means "use the defaults for the current language"
            "installed": self._is_installed(),
            "frozen": bool(getattr(sys, "frozen", False)),
        }

    @staticmethod
    def _safe(fn):
        try:
            return fn()
        except Exception:  # noqa: BLE001
            return ""

    def set_language(self, lang):
        i18n.set_lang(lang)
        self._save(language=i18n.get_lang())
        return i18n.get_lang()

    def save_settings(self, values: dict):
        allowed = {"sender": "sender_name", "wake": "wake_on_message",
                   "stayConnected": "stay_connected", "quick": "quick_messages"}
        self._save(**{allowed[k]: v for k, v in values.items() if k in allowed})
        return True

    def default_quick(self):
        return t("quick")

    # ------------------------------------------------------------ adb setup
    def download_adb(self):
        self._progress = 0

        def progress(pct):
            self._progress = pct

        try:
            path = download_platform_tools(progress)
        finally:
            self._progress = None
        self._adb = Adb(path)
        self._save(adb_path=path)
        return {"adb": path, "adbVersion": self._adb.version()}

    def progress(self):
        return self._progress

    def browse_adb(self):
        res = self._dialog("open", file_types=("adb (adb.exe;adb)", "All files (*.*)"))
        if not res:
            return None
        self._adb = Adb(res[0])
        self._save(adb_path=res[0])
        return {"adb": res[0], "adbVersion": self._adb.version()}

    # ------------------------------------------------------------ devices
    def devices(self):
        adb = self._need_adb()
        result = []
        for d in adb.devices():
            result.append({"serial": d.serial, "state": d.state, "model": d.model,
                           "wifi": d.is_wifi})
        return {"devices": result, "selected": adb.serial}

    def select(self, serial):
        self._need_adb().serial = serial or None
        return serial

    def info(self):
        return self._dev().info()

    # ------------------------------------------------------------ wireless
    def connect(self, host, port=5555):
        adb = self._need_adb()
        host = (host or "").strip()
        if ":" in host and not port:
            host, port = host.rsplit(":", 1)
        if not host:
            raise AppError(t("need_ip"))
        port = self._port(port)
        try:
            adb.connect(host, port)
        except AdbError as e:
            raise AppError(t("connect_failed", out=e)) from None
        adb.serial = f"{host}:{port}"
        self._save(last_host=host, last_port=port)
        return adb.serial

    def disconnect(self):
        adb = self._need_adb()
        target = adb.serial if adb.serial and ":" in adb.serial else None
        out = adb.disconnect(target)
        adb.serial = None
        return out

    def pair(self, host, port, code):
        adb = self._need_adb()
        host = (host or "").strip()
        if not host:
            raise AppError(t("need_ip"))
        try:
            return adb.pair(host, self._port(port), (code or "").strip())
        except AdbError as e:
            raise AppError(t("pair_failed", out=e)) from None

    def usb_to_wifi(self, port=5555):
        adb = self._dev()
        port = self._port(port)
        ip = adb.enable_wifi_adb(port)
        if not ip:
            raise AppError(t("not_on_wifi"))
        time.sleep(2)  # adbd restarts in TCP mode
        adb.serial = None
        adb.connect(ip, port)
        adb.serial = f"{ip}:{port}"
        self._save(last_host=ip, last_port=port)
        return {"host": ip, "port": port, "serial": adb.serial}

    def discover(self):
        """Find headsets on the local network: mDNS (Wireless debugging) + port 5555."""
        adb = self._need_adb()
        found = {}
        for name, service, addr in adb.mdns_services():
            host, port = addr.rsplit(":", 1)
            kind = "pairing" if "pairing" in service else "debug"
            found[addr] = {"host": host, "port": int(port), "name": name, "kind": kind}
        for host in self._scan_subnet(5555):
            found.setdefault(f"{host}:5555", {"host": host, "port": 5555, "name": "", "kind": "tcp"})
        return {"subnet": self._subnet_label(), "found": list(found.values())}

    @staticmethod
    def _local_ip():
        try:
            with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
                s.connect(("10.255.255.255", 1))  # no packet is sent for UDP connect
                return s.getsockname()[0]
        except OSError:
            return None

    def _subnet_label(self):
        ip = self._local_ip()
        return str(ipaddress.ip_network(f"{ip}/24", strict=False)) if ip else ""

    def _scan_subnet(self, port):
        ip = self._local_ip()
        if not ip or ip.startswith("127."):
            return []
        net = ipaddress.ip_network(f"{ip}/24", strict=False)

        def probe(addr):
            try:
                with socket.create_connection((str(addr), port), timeout=0.35):
                    return str(addr)
            except OSError:
                return None

        with cf.ThreadPoolExecutor(max_workers=64) as pool:
            hits = pool.map(probe, [a for a in net.hosts() if str(a) != ip])
            return [h for h in hits if h]

    # ------------------------------------------------------------ messaging
    def send_message(self, title, text, wake=True):
        text = (text or "").strip()
        if not text:
            raise AppError(t("empty_message"))
        adb = self._dev()
        sender = (title or "").strip()
        title = sender or t("default_title")
        (adb.show_popup if wake else adb.notify)(title, text)
        self._save(sender_name=sender, wake_on_message=bool(wake))
        return {"time": dt.datetime.now().strftime("%H:%M"), "title": title, "text": text}

    def type_text(self, text):
        if not (text or "").strip():
            raise AppError(t("empty_message"))
        self._dev().type_text(text)
        return True

    # ------------------------------------------------------------ control
    def key(self, name):
        self._dev().key(KEYCODES[name])
        return name

    def screenshot(self):
        png = self._dev().screenshot()
        self._last_png = png
        return "data:image/png;base64," + base64.b64encode(png).decode()

    def tap(self, fx, fy, width, height):
        """Tap at a fraction (0–1) of the screen, then return a new screenshot."""
        adb = self._dev()
        adb.tap(float(fx) * int(width), float(fy) * int(height))
        time.sleep(0.5)
        return self.screenshot()

    def save_screenshot(self):
        if not self._last_png:
            return None
        name = dt.datetime.now().strftime("realwear_%Y%m%d_%H%M%S.png")
        res = self._dialog("save", save_filename=name, file_types=("PNG (*.png)",))
        if not res:
            return None
        path = res if isinstance(res, str) else res[0]
        Path(path).write_bytes(self._last_png)
        return path

    def scrcpy(self):
        adb = self._dev()
        exe = shutil.which("scrcpy")
        if not exe:
            raise AppError(t("no_scrcpy"))
        env = dict(os.environ, ADB=adb.adb_path)
        subprocess.Popen([exe, "-s", adb.serial, "--window-title", "RealWear Navigator"],
                         env=env, creationflags=NO_WINDOW)
        return True

    def reboot(self):
        self._dev().reboot()
        return True

    # ------------------------------------------------------------ apps & files
    def packages(self, include_system=False):
        return self._dev().packages(not include_system)

    def launch(self, pkg):
        return self._dev().launch(pkg)

    def force_stop(self, pkg):
        return self._dev().force_stop(pkg)

    def uninstall(self, pkg):
        return self._dev().uninstall(pkg)

    def install_apk(self):
        adb = self._dev()
        res = self._dialog("open", file_types=("Android app (*.apk)",))
        if not res:
            return None
        return {"file": Path(res[0]).name, "out": adb.install(res[0])}

    def push_files(self, remote_dir):
        adb = self._dev()
        res = self._dialog("open", allow_multiple=True)
        if not res:
            return None
        remote = (remote_dir or "/sdcard/Download").rstrip("/") + "/"
        for f in res:
            adb.push(f, remote)
        return {"count": len(res), "dir": remote}

    def pull(self, remote):
        adb = self._dev()
        res = self._dialog("folder")
        if not res:
            return None
        folder = res if isinstance(res, str) else res[0]
        adb.pull(remote, folder)
        return folder

    def open_url(self, url):
        return self._dev().open_url(url)

    def shell(self, cmd):
        return self._dev().run("shell", cmd, check=False, timeout=60)

    # ------------------------------------------------------------ install (no admin)
    @staticmethod
    def _install_dir() -> Path:
        base = os.environ.get("LOCALAPPDATA") or str(app_data_dir().parent)
        return Path(base) / "Programs" / "RealWear Controller"

    def _is_installed(self):
        return (self._install_dir() / "RealWearController.exe").is_file()

    def install_for_me(self):
        """Copy the .exe into the user's profile and add Start menu + desktop shortcuts.

        Everything is written under the current user's folders, so Windows never
        asks for administrator rights.
        """
        if os.name != "nt" or not getattr(sys, "frozen", False):
            raise AppError(t("only_windows"))
        dest_dir = self._install_dir()
        dest_dir.mkdir(parents=True, exist_ok=True)
        dest = dest_dir / "RealWearController.exe"
        if Path(sys.executable).resolve() != dest.resolve():
            shutil.copy2(sys.executable, dest)
        start_menu = Path(os.environ["APPDATA"]) / "Microsoft/Windows/Start Menu/Programs"
        script = (
            "$w = New-Object -ComObject WScript.Shell;"
            "foreach ($p in @($args[1], [Environment]::GetFolderPath('Desktop'))) {"
            " $s = $w.CreateShortcut((Join-Path $p 'RealWear Controller.lnk'));"
            " $s.TargetPath = $args[0]; $s.WorkingDirectory = (Split-Path $args[0]); $s.Save() }"
        )
        subprocess.run(
            ["powershell", "-NoProfile", "-NonInteractive", "-Command",
             f"& {{{script}}}", str(dest), str(start_menu)],
            check=True, capture_output=True, creationflags=NO_WINDOW, timeout=60,
        )
        return str(dest)
