"""Thin wrapper around the Android Debug Bridge (adb) for RealWear devices.

The RealWear Navigator 520 is an Android device, so everything here goes
through the standard `adb` binary from Google's platform-tools. No code has to
be installed on the headset.
"""

from __future__ import annotations

import os
import re
import shutil
import subprocess
import sys
import urllib.request
import zipfile
from dataclasses import dataclass, field
from pathlib import Path

from .i18n import t

PLATFORM_TOOLS_URL = (
    "https://dl.google.com/android/repository/platform-tools-latest-windows.zip"
)

# Android key codes used by the remote control buttons.
KEYCODES = {
    "Home": 3,
    "Back": 4,
    "Up": 19,
    "Down": 20,
    "Left": 21,
    "Right": 22,
    "Select": 23,
    "Volume +": 24,
    "Volume -": 25,
    "Power": 26,
    "Camera": 27,
    "Enter": 66,
    "Menu": 82,
    "Mute": 164,
    "Recent apps": 187,
    "Wake": 224,
    "Sleep": 223,
}

_NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)  # hide consoles on Windows


class AdbError(RuntimeError):
    pass


def app_data_dir() -> Path:
    base = os.environ.get("LOCALAPPDATA") or os.environ.get("XDG_DATA_HOME")
    if not base:
        base = str(Path.home() / ".local" / "share")
    path = Path(base) / "RealWearController"
    path.mkdir(parents=True, exist_ok=True)
    return path


def find_adb(configured: str | None = None) -> str | None:
    """Locate adb: configured path, next to the exe, our download dir, then PATH."""
    exe = "adb.exe" if os.name == "nt" else "adb"
    candidates: list[Path] = []
    if configured:
        candidates.append(Path(configured))
    here = Path(sys.executable if getattr(sys, "frozen", False) else __file__).parent
    candidates += [
        here / exe,
        here / "platform-tools" / exe,
        app_data_dir() / "platform-tools" / exe,
    ]
    local = os.environ.get("LOCALAPPDATA")
    if local:
        candidates.append(Path(local) / "Android" / "Sdk" / "platform-tools" / exe)
    for c in candidates:
        if c.is_file():
            return str(c)
    return shutil.which("adb")


def download_platform_tools(progress=None) -> str:
    """Download Google's platform-tools for Windows and return the adb path."""
    dest = app_data_dir()
    zip_path = dest / "platform-tools.zip"

    def hook(blocks, block_size, total):
        if progress and total > 0:
            progress(min(100, blocks * block_size * 100 // total))

    urllib.request.urlretrieve(PLATFORM_TOOLS_URL, zip_path, hook)
    with zipfile.ZipFile(zip_path) as zf:
        for member in zf.namelist():  # refuse path traversal
            target = (dest / member).resolve()
            if not str(target).startswith(str(dest.resolve())):
                raise AdbError(t("unsafe_zip", name=member))
        zf.extractall(dest)
    zip_path.unlink(missing_ok=True)
    adb = dest / "platform-tools" / ("adb.exe" if os.name == "nt" else "adb")
    if not adb.is_file():
        raise AdbError(t("zip_no_adb"))
    return str(adb)


def shell_quote(arg: str) -> str:
    """Quote one argument for the device's /system/bin/sh."""
    return "'" + str(arg).replace("'", "'\\''") + "'"


def encode_input_text(text: str) -> str:
    """Encode text for `input text`, which reads a space as an argument break.

    The result is passed single-quoted, so shell characters need no escaping;
    only spaces must become the `%s` placeholder that `input` understands.
    """
    return text.replace(" ", "%s")


@dataclass
class Device:
    serial: str
    state: str
    props: dict = field(default_factory=dict)

    @property
    def model(self) -> str:
        return self.props.get("model", "").replace("_", " ")

    @property
    def is_wifi(self) -> bool:
        return ":" in self.serial

    def label(self) -> str:
        kind = "Wi-Fi" if self.is_wifi else "USB"
        model = f"{self.model} " if self.model else ""
        return f"{model}[{self.serial}] ({kind}, {self.state})"


class Adb:
    def __init__(self, adb_path: str, runner=subprocess.run):
        self.adb_path = adb_path
        self._run = runner
        self.serial: str | None = None

    # ---- low level -------------------------------------------------------
    def run(self, *args, timeout=30, binary=False, device=True, check=True):
        cmd = [self.adb_path]
        if device and self.serial:
            cmd += ["-s", self.serial]
        cmd += [str(a) for a in args]
        try:
            proc = self._run(
                cmd,
                capture_output=True,
                timeout=timeout,
                creationflags=_NO_WINDOW,
            )
        except FileNotFoundError as e:
            raise AdbError(t("adb_not_at", path=self.adb_path)) from e
        except subprocess.TimeoutExpired as e:
            raise AdbError(t("timeout", cmd=" ".join(cmd[1:4]))) from e
        out = proc.stdout if binary else proc.stdout.decode("utf-8", "replace")
        err = proc.stderr.decode("utf-8", "replace").strip()
        if check and proc.returncode != 0:
            text = err or (out.strip() if not binary else "")
            raise AdbError(text or t("exit_code", code=proc.returncode))
        return out if binary else (out + ("\n" + err if err else "")).strip()

    def shell(self, *args, timeout=30) -> str:
        return self.run("shell", *args, timeout=timeout)

    def shell_q(self, *args, timeout=30) -> str:
        """Run a shell command, quoting every argument for the remote shell."""
        return self.run("shell", " ".join(shell_quote(a) for a in args), timeout=timeout)

    # ---- connection ------------------------------------------------------
    def version(self) -> str:
        return self.run("version", device=False).splitlines()[0]

    def devices(self) -> list[Device]:
        out = self.run("devices", "-l", device=False)
        result = []
        for line in out.splitlines()[1:]:
            line = line.strip()
            if not line or line.startswith("*"):
                continue
            parts = line.split()
            if len(parts) < 2:
                continue
            props = dict(p.split(":", 1) for p in parts[2:] if ":" in p)
            result.append(Device(parts[0], parts[1], props))
        return result

    def connect(self, host: str, port: int = 5555) -> str:
        out = self.run("connect", f"{host}:{port}", device=False, timeout=20)
        if "connected" not in out or "cannot" in out or "failed" in out:
            raise AdbError(out)
        return out

    def pair(self, host: str, port: int, code: str) -> str:
        out = self.run("pair", f"{host}:{port}", code, device=False, timeout=30)
        if "Successfully" not in out:
            raise AdbError(out)
        return out

    def mdns_services(self) -> list[tuple[str, str, str]]:
        """Headsets advertising Wireless debugging: (name, service, host:port)."""
        try:
            out = self.run("mdns", "services", device=False, timeout=10, check=False)
        except AdbError:
            return []
        found = []
        for line in out.splitlines():
            m = re.match(r"(\S+)\s+(_adb[\w.-]*)\s+(\d+\.\d+\.\d+\.\d+:\d+)", line.strip())
            if m:
                found.append(m.groups())
        return found

    def disconnect(self, target: str | None = None) -> str:
        args = ["disconnect"] + ([target] if target else [])
        return self.run(*args, device=False)

    def enable_wifi_adb(self, port: int = 5555) -> str:
        """Switch a USB-connected device to listen on TCP; returns its IP."""
        ip = self.wifi_ip()
        self.run("tcpip", port)
        return ip

    # ---- information -----------------------------------------------------
    def getprop(self, name: str) -> str:
        return self.shell("getprop", name).strip()

    def wifi_ip(self) -> str:
        out = self.shell("ip", "-f", "inet", "addr", "show", "wlan0")
        m = re.search(r"inet (\d+\.\d+\.\d+\.\d+)", out)
        return m.group(1) if m else ""

    def battery(self) -> dict:
        out = self.shell("dumpsys", "battery")
        info = {}
        for line in out.splitlines():
            if ":" in line:
                k, v = line.split(":", 1)
                info[k.strip()] = v.strip()
        return info

    def info(self) -> dict:
        """Raw facts about the headset; the UI formats and translates them."""
        props = {
            "manufacturer": "ro.product.manufacturer",
            "model": "ro.product.model",
            "serial": "ro.serialno",
            "android": "ro.build.version.release",
            "build": "ro.build.display.id",
        }
        info = {k: self.getprop(v) for k, v in props.items()}
        bat = self.battery()
        info["battery_level"] = int(bat["level"]) if bat.get("level", "").isdigit() else None
        info["battery_status"] = {"2": "charging", "3": "discharging", "4": "not_charging",
                                  "5": "full"}.get(bat.get("status", ""), "unknown")
        temp = bat.get("temperature", "")
        info["battery_temp"] = int(temp) / 10 if temp.isdigit() else None
        info["wifi_ip"] = self.wifi_ip()
        info["storage_free"] = info["storage_total"] = ""
        try:
            df = self.shell("df", "-h", "/sdcard").splitlines()
            if len(df) > 1:
                cols = df[-1].split()
                info["storage_total"], info["storage_free"] = cols[1], cols[3]
        except AdbError:
            pass
        return info

    # ---- messaging -------------------------------------------------------
    def notify(self, title: str, text: str, tag: str = "pc-message") -> str:
        """Post a notification on the headset (Android 10+ `cmd notification`)."""
        return self.shell_q(
            "cmd", "notification", "post", "-S", "bigtext", "-t", title, tag, text
        )

    def show_popup(self, title: str, text: str) -> str:
        """Notification plus waking the screen so the wearer sees it."""
        self.key(KEYCODES["Wake"])
        return self.notify(title, text)

    def type_text(self, text: str) -> str:
        return self.shell("input", "text", shell_quote(encode_input_text(text)))

    def open_url(self, url: str) -> str:
        return self.shell_q(
            "am", "start", "-a", "android.intent.action.VIEW", "-d", url
        )

    # ---- control ---------------------------------------------------------
    def key(self, code: int) -> str:
        return self.shell("input", "keyevent", str(code))

    def tap(self, x: int, y: int) -> str:
        return self.shell("input", "tap", str(int(x)), str(int(y)))

    def swipe(self, x1, y1, x2, y2, ms=300) -> str:
        return self.shell("input", "swipe", *(str(int(v)) for v in (x1, y1, x2, y2, ms)))

    def screen_size(self) -> tuple[int, int]:
        out = self.shell("wm", "size")
        m = re.findall(r"(\d+)x(\d+)", out)
        if not m:
            raise AdbError(t("bad_size", out=out))
        w, h = m[-1]  # override size wins if present
        return int(w), int(h)

    def screenshot(self) -> bytes:
        data = self.run("exec-out", "screencap", "-p", binary=True, timeout=30)
        if not data.startswith(b"\x89PNG"):
            raise AdbError(t("no_png"))
        return data

    def packages(self, third_party_only=True) -> list[str]:
        args = ["pm", "list", "packages"] + (["-3"] if third_party_only else [])
        out = self.shell(*args)
        return sorted(l[8:].strip() for l in out.splitlines() if l.startswith("package:"))

    def launch(self, package: str) -> str:
        out = self.shell_q(
            "monkey", "-p", package, "-c", "android.intent.category.LAUNCHER", "1"
        )
        if "No activities found" in out or "aborted" in out.lower():
            raise AdbError(t("launch_failed", pkg=package, out=out))
        return out

    def force_stop(self, package: str) -> str:
        return self.shell_q("am", "force-stop", package)

    def install(self, apk: str) -> str:
        return self.run("install", "-r", apk, timeout=300)

    def uninstall(self, package: str) -> str:
        return self.run("uninstall", package, timeout=60)

    def push(self, local: str, remote: str) -> str:
        return self.run("push", local, remote, timeout=600)

    def pull(self, remote: str, local: str) -> str:
        return self.run("pull", remote, local, timeout=600)

    def reboot(self) -> str:
        return self.run("reboot", timeout=15, check=False)
