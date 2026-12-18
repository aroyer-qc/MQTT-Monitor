# MQTT Monitor Tool

A lightweight real-time MQTT monitoring dashboard built with Python, Tkinter, and paho-mqtt.  
It displays message activity for predefined MQTT topics and includes a built-in ping monitor to verify broker responsiveness.

---

## Features

- Real-time monitoring of selected MQTT topics  
- Message counters per topic  
- Time since last message  
- Time between messages  
- Color‑coded status indicators:  
  - Green: recent message (< 5s)  
  - Yellow: moderate delay  
  - Red: no message for > 60s or no message received yet  
- Built‑in MQTT ping test (sent every 2 seconds)  
- Ping sent / received / failure counters  
- Per-topic logging to `mqtt_monitor.log` (ON/OFF button, one topic at a time)  
- Resizable light-themed Tkinter dashboard with a scrollable topic table and periodic refresh

---

## Running from Python

### 1. Install Python

You need Python 3.10 or newer.

Check your version:
python --version

If Python is not installed, download it from:
https://www.python.org/downloads/

On Windows, during installation, make sure to check:
“Add Python to PATH”

---

### 2. Install Tkinter (GUI toolkit)

Tkinter is included by default on Windows and macOS.
On Linux, install it manually:

Ubuntu / Debian:
sudo apt update
sudo apt install python3-tk

Fedora:
sudo dnf install python3-tkinter

Arch Linux:
sudo pacman -S tk

If you see:
ModuleNotFoundError: No module named 'tkinter'
install Tkinter using the commands above.

---

### 3. Install required Python packages

The tool requires the paho-mqtt library.

Install it:
pip install paho-mqtt

If multiple Python versions exist:
python3 -m pip install paho-mqtt

## Deploying to a PC without Python

The easiest solution for end users is to distribute a Windows executable. The
target PC does not need Python, Tkinter, or `paho-mqtt` installed.

Build the executable on a Windows PC that has Python installed:

```text
python -m pip install paho-mqtt pyinstaller
```

Then run the build script from the project folder (or double-click
`build.bat`):

```text
.\build.ps1
```

It runs PyInstaller with `MQTT-Monitor.spec` and copies the result next to the
sources:

```text
dist\MQTT-Monitor.exe   (PyInstaller output)
MQTT-Monitor.exe        (copy in the project root)
```

Give the user `MQTT-Monitor.exe` (optionally in a ZIP file). They can double-
click it to start the tool. No Python installation or command prompt is
required.

Also give the user `mqtt_monitor.json` in the same folder as the executable.
The user can edit this file with Notepad and restart the application to apply
changes. Editing the JSON file does not require rebuilding the executable.

### Important deployment notes

- Build the executable on Windows for Windows users.
- The user's PC must be able to reach the MQTT broker configured in `BROKER`
  and `PORT`.
- Windows Firewall or the network may block access to MQTT port `1883`.
- If the broker address or topics change, edit `mqtt_monitor.json` and restart
  the application.
- The application writes `mqtt_monitor.log` in its current working directory.

For a more polished installation experience, a tool such as Inno Setup can
create an installer from `dist\MQTT-Monitor.exe`, but it is not required.

---

## Configuration

Edit `mqtt_monitor.json` with Notepad. The file contains the broker address,
port, the topics displayed by the tool, and the log file size limit:

```json
{
  "broker": "127.0.0.1",
  "port": 1883,
  "log_max_size": 512000,
  "restart": "on",
  "show_warning": "on",
  "topics": [
    { "topic": "devices/ModuleX/request", "auto_log": "on" },
    "monitor/ping"
  ]
}
```

`log_max_size` is the maximum size of `mqtt_monitor.log` in bytes. It is
optional; when omitted, the tool uses 512000 bytes (500 KB).

A topic can be written either as a plain string or as an object with an
`auto_log` field set to `"on"` or `"off"` (default `"off"`). A topic with
`"auto_log": "on"` starts logging automatically at startup and after a
`Reload`, exactly as if its `Log` button had been clicked. Because only one
topic can be logged at a time, the first topic marked `"on"` is used.

`restart` is read by `watchdog.ps1` only (see below). Set it to `"on"` to have
the application started again after a reboot, `"off"` (or omit it) to disable
it. The `Restart ON` / `Restart OFF` button in the toolbar toggles this value
and saves it back to `mqtt_monitor.json`.

`show_warning` controls the `DO NOT CLOSE THIS APPLICATION` message at the
bottom of the window. Set it to `"on"` to show the message or `"off"` to hide
it. It defaults to `"on"` and takes effect on startup or after clicking
`Reload`.

---

## Automatic start after a reboot

The application shows a window, so it cannot run as a real Windows service
(services run in session 0 and cannot display a GUI). A scheduled task running
under the logged-on user is used instead.

Install it once, from the folder containing `MQTT-Monitor.exe`:

```text
.\install-watchdog.ps1
```

This creates the task `MQTT Monitor Watchdog`, which runs `watchdog.ps1` at
every user logon, so the tool comes back after a PC reboot. The task has no
other trigger: if the application is closed while Windows stays on, it is not
restarted.

`watchdog.ps1` starts `MQTT-Monitor.exe` only when `mqtt_monitor.json` contains
`"restart": "on"` and no `MQTT-Monitor` process is already running. Setting
`"restart": "off"` disables the automatic start without removing the task.

To remove the task:

```text
.\install-watchdog.ps1 -Remove
```

### Single instance

The application takes a named Windows mutex at startup. If a second copy is
started (by the watchdog, a double-click, or the logon trigger), it brings the
existing window to the front and exits immediately, so only one instance can
ever run.

To add a topic, copy one topic line, change its value, save the file, and
restart the tool. Keep the JSON commas and brackets valid. If the file is
missing or invalid, the application uses the default configuration built into
the script.

---

## How to Run

From the folder containing the script:

python MQTT-Monitor.py

If using a virtual environment, make sure it is activated first.

The tool will:

1. Open the Tkinter UI
2. Connect to the MQTT broker
3. Subscribe to all configured topics
4. Start sending pings to monitor/ping
5. Refresh the UI every 500 ms
