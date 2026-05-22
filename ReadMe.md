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
  - Blinking red: no message for > 60s  
  - Red: no message received yet  
- Built‑in MQTT ping test (sent every 2 seconds)  
- Ping success rate and failure count  
- Clean Tkinter UI with periodic refresh  

---

## Requirements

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

---

## Configuration

Edit the broker address and topics at the top of the script:

<pre>
BROKER = "192.168.0.254"
PORT = 1883

TOPICS = [
    ("devices/ModuleX/request", "192.168.0.254"),
    ("devices/ModuleX/result",  "192.168.0.254"),
    ("devices/ModuleX/Report/12",  "192.168.0.254"),
    ("devices/ModuleX/Report/221", "192.168.0.254"),
    ("devices/ModuleX/Info", "192.168.0.254"),
    ("monitor/ping", "LOCAL"),
]
</pre>

---

## How to Run

From the folder containing the script (for example mqtt_monitor.py):

python mqtt_monitor.py

If using a virtual environment, make sure it is activated first.

The tool will:

1. Open the Tkinter UI
2. Connect to the MQTT broker
3. Subscribe to all configured topics
4. Start sending pings to monitor/ping
5. Refresh the UI every 500 ms
