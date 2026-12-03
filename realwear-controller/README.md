# RealWear Controller

A Windows app to control and message a **RealWear Navigator 520** from your PC **over Wi-Fi**. It has a liquid-glass interface and switches fully between **English and French**.

- **Wireless:** pair over Wi-Fi with no cable, find the headset on your network automatically, and reconnect by itself if the link drops.
- **No admin rights:** a single portable `.exe`. Everything it writes goes into your own user folder.
- **Nothing to install on the headset:** it uses Android's standard debugging bridge (ADB), which the app downloads for you.

![Connected over Wi-Fi](docs/screenshots/02-connected.jpg)

| Message the headset | Remote control and live screen |
|---|---|
| ![Message](docs/screenshots/03-message.jpg) | ![Remote](docs/screenshots/04-remote-control.jpg) |
| **Apps & files** | **Français** |
| ![Apps](docs/screenshots/05-apps-files.jpg) | ![French](docs/screenshots/09-fr-message.jpg) |

*Screenshots were taken with a simulated headset.*

## What it does

| Page | Features |
|---|---|
| **Connect** | Connect by IP, **Find on my Wi-Fi** (Wireless-debugging discovery plus a scan for port 5555), pairing code for cable-free setup, a one-click USB → Wi-Fi switch, **Stay connected** auto-reconnect, and live battery, model, Android version, IP, storage and serial |
| **Message** | Send a message that pops up on the wearer's display and wakes the screen; a live preview of how it will look; editable one-click quick messages (safety alerts are shown in red); a history of sent messages; type text into the headset |
| **Remote control** | D-pad, Home, Back, Recent, volume, mute, wake/sleep, camera, reboot; screen capture and live view where **clicking the image taps the headset**; full mirroring through scrcpy if it is installed |
| **Apps & files** | Search, open, stop and uninstall apps; install APKs; send files to the headset; copy files and photos/videos back; open links on the headset |
| **ADB shell** | Run any Android shell command |
| **Settings** | English / Français, download ADB, **Install for me** (Start menu and desktop shortcuts, no admin) |

The **EN | FR** switch at the top right translates the whole app instantly, including dialogs, error messages and the default quick messages. Your choice is remembered.

## Get the app

Download **RealWearController.exe** from the repo's **Actions** tab → *Build RealWear Controller (Windows)* → latest run → **RealWearController-windows**. Double-click it. There's no installer and no admin prompt.

If you want it in the Start menu, open **Settings → Install for this user**. This copies the app to `%LOCALAPPDATA%\Programs\RealWear Controller` and adds shortcuts, still without admin rights.

Requires Windows 10 or 11. The app uses Microsoft Edge WebView2, which is already part of Windows 11 and up-to-date Windows 10.

## Connect wirelessly

**Option 1: no cable at all (recommended)**
1. On the headset, unlock Developer options: **Settings → About device → tap Build number 7 times**.
2. Go to **Settings → System → Developer options** and turn on **Wireless debugging**.
3. Choose **Pair device with pairing code**. In the app, on the **Connect** page, type the IP, pairing port and code, then press **Pair**.
4. Press **Find on my Wi-Fi**, then **Connect**. Next time the app reconnects on its own.

**Option 2: one-time USB**
Plug in the headset, enable **USB debugging**, accept the prompt on the headset, and press **Switch USB headset to Wi-Fi**. Then unplug it.

The headset and PC must be on the same Wi-Fi network. Some company networks isolate devices from each other, and some managed (MDM) headsets block Developer options. In those cases, ask IT.

## How messages work

Messages are posted as Android notifications (`cmd notification post`). On the headset they appear on screen and in the notification list, and the wearer can say *"Show notifications"* to read them again. **Wake the screen** turns the display on first.

## Build it yourself

```bat
build.bat
```

This needs Python 3.10+ and works without admin rights (`pip install --user`). The output is `dist\RealWearController.exe`. To run from source: `pip install pywebview` then `python main.py`.

Tests: `python -m unittest discover -s tests -t .`

## Where things are stored (all per-user)

- Settings: `%LOCALAPPDATA%\RealWearController\settings.json`
- ADB (if downloaded): `%LOCALAPPDATA%\RealWearController\platform-tools\`
- "Install for me": `%LOCALAPPDATA%\Programs\RealWear Controller\`
