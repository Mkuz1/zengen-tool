# RealWear Controller

A Windows desktop app to control and message a **RealWear Navigator 520** (or other RealWear / Android headsets) from your PC over USB or Wi-Fi.

You don't install anything on the headset. The app uses Android's standard debugging bridge (ADB), and it can download ADB for you.

## Features

| Tab | What you can do |
|---|---|
| **Connect** | Find headsets on USB, connect over Wi-Fi by IP, switch a USB headset to Wi-Fi in one click, pair with wireless debugging (Android 11+), and see model, Android version, battery, temperature, IP and free storage |
| **Message** | Send a message that pops up as a notification on the headset and wakes the screen, use editable one-click quick messages (e.g. "Safety alert: stop work now"), see a history of sent messages, or type text into whatever field is focused on the headset |
| **Remote control** | D-pad, Home, Back, Recent apps, volume, mute, wake/sleep, camera, power; screenshot and a 2-second live view, where clicking the image taps the headset; full mirroring through [scrcpy](https://github.com/Genymobile/scrcpy) if you have it installed; reboot |
| **Apps & files** | List, launch, force-stop and uninstall apps, install APKs, send files to the headset, copy files and photos/videos back, open a URL on the headset |
| **ADB shell** | Run any `adb shell` command and see its output |

## Getting the app

**Option A: download the .exe.** Every push to this folder builds `RealWearController.exe` on GitHub Actions. Open the repo's **Actions** tab → *Build RealWear Controller (Windows)* → the latest run → download **RealWearController-windows**.

**Option B: build it yourself.** Install Python 3.10+ from python.org, then in this folder run:

```bat
build.bat
```

The result is `dist\RealWearController.exe`, a single file with no installer.

**Option C: run from source.** `python main.py`

## One-time headset setup

1. On the Navigator 520, say **"My Programs" → "Settings" → "About device"**, then say **"Tap build number"** (or select it) **7 times** to unlock Developer options.
2. Open **Settings → System → Developer options** and turn on **USB debugging**.
3. Connect the headset to the PC with the USB-C cable. Accept **"Allow USB debugging"** on the headset (tick *Always allow from this computer*).
4. In the app, press **Download ADB** if asked, then **Refresh**. The headset appears at the top.
5. Optional, to go wireless: with the headset on the same Wi-Fi as the PC, press **USB → Wi-Fi** and unplug the cable. Next time, type the IP and press **Connect**.

> Wi-Fi ADB that was set up through USB stops when the headset reboots, so plug it in and press **USB → Wi-Fi** again after a reboot. Alternatively, use **Wireless debugging** in Developer options together with the **Pair** button.

## How messaging works

Messages are posted as Android notifications with `cmd notification post` (Android 10+). The Navigator 520 shows them on the display and in the notification shade, and the wearer can say *"Show notifications"* to read them again. With **Wake the screen** ticked, the app also sends a wake key first so the display turns on.

## Notes

- Your settings (ADB path, last IP, quick messages) are saved in `%LOCALAPPDATA%\RealWearController\settings.json`.
- Some company-managed headsets (RealWear Cloud / MDM) block Developer options. If so, your IT admin has to allow USB debugging.
- Run the tests with `python -m unittest discover -s tests -t .`
