import base64
import ctypes
from ctypes import wintypes
import json
import os
import sys
import tempfile
import tkinter as tk
from tkinter import messagebox
import time
from datetime import datetime
import paho.mqtt.client as mqtt
from paho.mqtt.client import CallbackAPIVersion

# Everything is resolved next to the executable (or the script when not frozen).
APP_DIR = os.path.dirname(os.path.abspath(sys.executable if getattr(sys, "frozen", False) else __file__))
CONFIG_FILE = os.path.join(APP_DIR, "mqtt_monitor.json")
LOG_FILE = os.path.join(APP_DIR, "mqtt_monitor.log")
DIAG_FILE = os.path.join(APP_DIR, "mqtt_monitor_diag.log")
DEFAULT_LOG_MAX_SIZE = 500 * 1024
WINDOW_TITLE = "MQTT Monitor"
SINGLE_INSTANCE_MUTEX = "Global\\MQTT-Monitor-SingleInstance"
ERROR_ALREADY_EXISTS = 183
SW_RESTORE = 9


def load_config():
    with open(CONFIG_FILE, "r", encoding="utf-8-sig") as config_file:
        config = json.load(config_file)

    # Invisible characters pasted into the host name make getaddrinfo fail even on a literal IP.
    broker = "".join(ch for ch in str(config["broker"]).strip() if ch.isprintable() and not ch.isspace())
    if not broker:
        raise ValueError("broker is empty")
    port = int(config["port"])
    topics = []
    auto_log_topic = None
    for entry in config["topics"]:
        if isinstance(entry, dict):
            topic = entry["topic"]
            # Only one topic can be logged at a time, so the first "on" wins.
            if auto_log_topic is None and str(entry.get("auto_log", "off")).strip().lower() == "on":
                auto_log_topic = topic
        else:
            topic = entry
        topics.append(topic)
    if not topics:
        raise ValueError("the topics list is empty")
    log_max_size = int(config.get("log_max_size", DEFAULT_LOG_MAX_SIZE))
    if log_max_size <= 0:
        raise ValueError("log_max_size must be greater than 0")
    username = config.get("username") or None
    password = config.get("password") or None
    use_tls = bool(config.get("tls", False))
    restart_enabled = str(config.get("restart", "off")).strip().lower() == "on"
    show_warning = str(config.get("show_warning", "on")).strip().lower() == "on"
    return (broker, port, topics, log_max_size, username, password, use_tls,
            auto_log_topic, restart_enabled, show_warning)


def abort(message):
    error_root = tk.Tk()
    error_root.withdraw()
    messagebox.showerror("MQTT Monitor", message)
    error_root.destroy()
    sys.exit(1)


def log_diagnostic(message):
    # The exe is built without a console, so connection errors must go to a file.
    try:
        if os.path.exists(DIAG_FILE) and os.path.getsize(DIAG_FILE) > 256 * 1024:
            os.remove(DIAG_FILE)
        with open(DIAG_FILE, "a", encoding="utf-8") as diag_file:
            diag_file.write(f"{datetime.now():%Y-%m-%d %H:%M:%S} {message}\n")
    except OSError:
        pass


def enforce_single_instance():
    # The watchdog task relaunches the exe, so a second copy must never start.
    if sys.platform != "win32":
        return
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    if not kernel32.CreateMutexW(None, False, SINGLE_INSTANCE_MUTEX):
        return
    if ctypes.get_last_error() != ERROR_ALREADY_EXISTS:
        return
    existing = ctypes.windll.user32.FindWindowW(None, WINDOW_TITLE)
    if existing:
        ctypes.windll.user32.ShowWindow(existing, SW_RESTORE)
        ctypes.windll.user32.SetForegroundWindow(existing)
    log_diagnostic("Another instance is already running, exiting.")
    sys.exit(0)


enforce_single_instance()

if not os.path.isfile(CONFIG_FILE):
    abort(f"Configuration file not found:\n{CONFIG_FILE}")

try:
    (BROKER, PORT, TOPICS, LOG_MAX_SIZE,
     USERNAME, PASSWORD, USE_TLS, AUTO_LOG_TOPIC, RESTART_ENABLED,
     SHOW_WARNING) = load_config()
except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError) as error:
    abort(f"Invalid configuration file:\n{CONFIG_FILE}\n\n{error}")

# Counters
counters = {t: 0 for t in TOPICS}
last_timestamp = {t: None for t in TOPICS}
last_full_delta = {t: "no msg" for t in TOPICS}
last_message = {t: "no msg" for t in TOPICS}

# PING counters
ping_sent = 0
ping_received = 0
ping_loop_started = False
mqtt_connected = False

# Last connection failure reason, displayed in the status line (the exe has no console).
connection_status = "connecting..."
connect_attempt_time = None
CONNACK_TIMEOUT = 10.0

# Without an explicit AppUserModelID, Windows groups the app with python.exe and shows the Python icon.
if sys.platform == "win32":
    try:
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("mqttmonitor.v1")
    except (AttributeError, OSError):
        pass

root = tk.Tk()

# --- Embedded ICO icon (base64) ---
ico_data = b"""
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
"""

tmp_ico = tempfile.NamedTemporaryFile(delete=False, suffix=".ico")
tmp_ico.write(base64.b64decode(ico_data))
tmp_ico.close()
root.iconbitmap(tmp_ico.name)

root.title(WINDOW_TITLE)
root.resizable(True, True)
BACKGROUND = "#F2F2F2"
PANEL = "#FFFFFF"
TEXT = "#333333"
ACCENT = "#3583B5"
BUTTON = "#E5E5E5"
GREEN = "#16743C"
AMBER = "#956100"
RED = "#B52B38"
FONT = ("Segoe UI", 10)

root.configure(bg=BACKGROUND)
root.geometry("1300x600")
root.minsize(800, 450)
if sys.platform == "win32":
    GA_ROOT = 2
    GWL_STYLE = -16
    WS_MAXIMIZEBOX = 0x00010000
    WS_THICKFRAME = 0x00040000
    SWP_FRAMECHANGED = 0x0020
    SWP_NOZORDER = 0x0004
    SWP_NOMOVE = 0x0002
    SWP_NOSIZE = 0x0001
    root.update_idletasks()
    hwnd = root.winfo_id()
    user32 = ctypes.WinDLL("user32", use_last_error=True)
    get_ancestor = user32.GetAncestor
    get_ancestor.argtypes = [wintypes.HWND, wintypes.UINT]
    get_ancestor.restype = wintypes.HWND
    get_window_long = user32.GetWindowLongW
    get_window_long.argtypes = [wintypes.HWND, ctypes.c_int]
    get_window_long.restype = ctypes.c_long
    set_window_long = user32.SetWindowLongW
    set_window_long.argtypes = [wintypes.HWND, ctypes.c_int, ctypes.c_long]
    set_window_long.restype = ctypes.c_long
    set_window_pos = user32.SetWindowPos
    set_window_pos.argtypes = [
        wintypes.HWND, wintypes.HWND, ctypes.c_int, ctypes.c_int,
        ctypes.c_int, ctypes.c_int, wintypes.UINT
    ]
    set_window_pos.restype = wintypes.BOOL

    resize_hwnd = get_ancestor(hwnd, GA_ROOT)
    if not resize_hwnd:
        raise ctypes.WinError(ctypes.get_last_error())
    style = get_window_long(resize_hwnd, GWL_STYLE)
    if not style:
        raise ctypes.WinError(ctypes.get_last_error())
    if not set_window_long(resize_hwnd, GWL_STYLE, style | WS_THICKFRAME | WS_MAXIMIZEBOX):
        raise ctypes.WinError(ctypes.get_last_error())
    frame_flags = SWP_FRAMECHANGED | SWP_NOZORDER | SWP_NOMOVE | SWP_NOSIZE
    if not set_window_pos(resize_hwnd, None, 0, 0, 0, 0, frame_flags):
        raise ctypes.WinError(ctypes.get_last_error())

heading = tk.Frame(root, bg=BACKGROUND)
heading.pack(fill="x", padx=18, pady=(14, 8))
tk.Label(heading, text=WINDOW_TITLE, bg=BACKGROUND, fg=TEXT,
         font=("Segoe UI", 17, "bold")).pack(side="left")

top_frame = tk.Frame(heading, bg=BACKGROUND)
top_frame.pack(side="right")

status_frame = tk.LabelFrame(root, text=" CONNECTION ", bg=BACKGROUND, fg=ACCENT,
                             font=("Segoe UI", 10, "bold"), padx=10, pady=8)
status_frame.pack(fill="x", padx=18, pady=(0, 10))

ping_text = tk.Text(
    status_frame,
    height=2,
    width=1,
    bg=BACKGROUND,
    fg=TEXT,
    font=FONT,
    bd=0,
    highlightthickness=0,
    wrap="word"
)
ping_text.pack(fill="x", expand=True)
ping_text.configure(state="disabled")


def make_top_button(text, command, width=8, textvariable=None):
    return tk.Button(
        top_frame,
        text=text,
        textvariable=textvariable,
        width=width,
        command=command,
        bg=BUTTON,
        activebackground="#D9EAF3",
        fg=TEXT,
        activeforeground=TEXT,
        font=FONT,
        relief="raised",
        overrelief="groove",
        bd=1,
        padx=5,
        pady=3,
        highlightthickness=0
    )


edit_button = make_top_button("Edit", lambda: edit_config())
edit_button.pack(side="left", anchor="n", padx=(10, 0))

reload_button = make_top_button("Reload", lambda: reload_config())
reload_button.pack(side="left", anchor="n", padx=(5, 0))

restart_button_text = tk.StringVar()
restart_button = make_top_button("", lambda: toggle_restart(), width=13,
                                 textvariable=restart_button_text)
restart_button.pack(side="left", anchor="n", padx=(5, 0))


def update_restart_button():
    restart_button_text.set("Restart [ON]" if RESTART_ENABLED else "Restart [OFF]")
    color = GREEN if RESTART_ENABLED else TEXT
    restart_button.config(fg=color, activeforeground=color)


def toggle_restart():
    # The flag is read by watchdog.ps1, so it must be written back to the JSON file.
    global RESTART_ENABLED

    new_value = "off" if RESTART_ENABLED else "on"
    try:
        with open(CONFIG_FILE, "r", encoding="utf-8-sig") as config_file:
            config = json.load(config_file)
        config["restart"] = new_value
        with open(CONFIG_FILE, "w", encoding="utf-8") as config_file:
            json.dump(config, config_file, indent=2)
            config_file.write("\n")
    except (OSError, ValueError, json.JSONDecodeError) as error:
        messagebox.showerror("MQTT Monitor",
                             f"Unable to update the configuration file:\n{CONFIG_FILE}\n\n{error}")
        return

    RESTART_ENABLED = new_value == "on"
    update_restart_button()


update_restart_button()

# Colors tags
ping_text.tag_config("green", foreground=GREEN)
ping_text.tag_config("red", foreground=RED)
ping_text.tag_config("white", foreground=TEXT)
ping_text.tag_config("yellow", foreground=AMBER)

# --- Main Table ---
table_panel = tk.LabelFrame(root, text=" TOPIC ACTIVITY ", bg=BACKGROUND, fg=ACCENT,
                            font=("Segoe UI", 10, "bold"), padx=8, pady=8)
table_panel.pack(fill="both", expand=True, padx=18, pady=(0, 10))
table_panel.grid_rowconfigure(0, weight=1)
table_panel.grid_columnconfigure(0, weight=1)
canvas = tk.Canvas(table_panel, bg=PANEL, highlightthickness=0)
canvas.grid(row=0, column=0, sticky="nsew")
vertical_scroll = tk.Scrollbar(table_panel, orient="vertical", command=canvas.yview)
vertical_scroll.grid(row=0, column=1, sticky="ns")
horizontal_scroll = tk.Scrollbar(table_panel, orient="horizontal", command=canvas.xview)
horizontal_scroll.grid(row=1, column=0, sticky="ew")
canvas.configure(yscrollcommand=vertical_scroll.set, xscrollcommand=horizontal_scroll.set)
frame = tk.Frame(canvas, bg=PANEL)
table_window = canvas.create_window((0, 0), window=frame, anchor="nw")

def resize_table(event=None):
    canvas.itemconfigure(table_window, width=max(canvas.winfo_width(), frame.winfo_reqwidth()))
    canvas.configure(scrollregion=canvas.bbox("all"))

frame.bind("<Configure>", resize_table)
canvas.bind("<Configure>", resize_table)
frame.grid_columnconfigure(6, weight=1)

labels_count = {}
labels_age = {}
labels_full = {}
labels_timestamp = {}
labels_message = {}
labels_topic = {}
log_enabled = {}
log_button_text = {}
log_buttons = {}
log_full = {}
active_log_topic = None

# --- header ---
for column, title in enumerate(("Log", "Timestamp", "Topic", "Count", "Last Msg",
                                "Last Refresh", "Last Message")):
    tk.Label(frame, text=title, fg=ACCENT, bg=PANEL,
             font=("Segoe UI", 10, "bold")).grid(
                 row=0, column=column, sticky="w", padx=(10, 16), pady=(8, 6))

# --- Static lines ---
def build_topic_rows():
    global active_log_topic

    active_log_topic = None
    for widgets in (labels_timestamp, labels_count, labels_age, labels_full,
                    labels_message, labels_topic, log_buttons):
        for widget in widgets.values():
            widget.destroy()
        widgets.clear()
    log_enabled.clear()
    log_button_text.clear()
    log_full.clear()

    for idx, topic in enumerate(TOPICS, start=1):
        log_enabled[topic] = tk.BooleanVar(value=False)
        log_button_text[topic] = tk.StringVar(value="OFF")
        log_full[topic] = False
        chk_log = tk.Checkbutton(
            frame,
            variable=log_enabled[topic],
            textvariable=log_button_text[topic],
            indicatoron=False,
            width=3,
            command=lambda selected_topic=topic: select_log_topic(selected_topic),
            bg=BUTTON,
            activebackground="#D9EAF3",
            fg=TEXT,
            activeforeground=TEXT,
            selectcolor="#D9EAF3",
            font=FONT,
            relief="raised",
            overrelief="groove",
            bd=1,
            highlightthickness=0
        )
        lbl_timestamp = tk.Label(frame, text="no msg", width=19, anchor="w", fg=RED, bg=PANEL, font=FONT)
        lbl_topic = tk.Label(frame, text=topic, anchor="w", fg=TEXT, bg=PANEL, font=FONT)
        lbl_cnt = tk.Label(frame, text="0", width=5, anchor="w", fg=RED, bg=PANEL, font=FONT)
        lbl_age = tk.Label(frame, text="no msg", width=8, anchor="w", fg=RED, bg=PANEL, font=FONT)
        lbl_full = tk.Label(frame, text="no msg", width=10, anchor="w", fg=RED, bg=PANEL, font=FONT)
        lbl_message = tk.Label(frame, text="no msg", width=40, anchor="w", fg=RED, bg=PANEL, font=FONT)

        for column, widget in enumerate((chk_log, lbl_timestamp, lbl_topic, lbl_cnt,
                                         lbl_age, lbl_full, lbl_message)):
            sticky = "ew" if column == 6 else "w"
            widget.grid(row=idx, column=column, sticky=sticky, padx=(10, 16), pady=4)

        labels_timestamp[topic] = lbl_timestamp
        labels_count[topic] = lbl_cnt
        labels_age[topic] = lbl_age
        labels_full[topic] = lbl_full
        labels_message[topic] = lbl_message
        labels_topic[topic] = lbl_topic
        log_buttons[topic] = chk_log


build_topic_rows()

warning_label = tk.Label(
    root,
    text="DO NOT CLOSE THIS APPLICATION",
    fg=AMBER,
    bg=BACKGROUND,
    font=("Segoe UI", 10, "bold")
)


def update_warning_label():
    if SHOW_WARNING:
        if not warning_label.winfo_manager():
            warning_label.pack(pady=(0, 12))
    else:
        warning_label.pack_forget()


update_warning_label()

# --- Update UI ---
def update_ui():
    now = time.time()

    # Update table
    for topic in TOPICS:
        cnt = counters[topic]
        ts = last_timestamp[topic]

        if ts is None:
            timestamp_txt = "no msg"
            age_txt = "no msg"
            delta = 9999
        else:
            timestamp_txt = datetime.fromtimestamp(ts).strftime("%Y-%m-%d %H:%M:%S")
            delta = now - ts
            age_txt = f"{delta:4.1f}s"

        # Color logic
        if ts is None or delta >= 60:
            color = RED
        elif delta < 5:
            color = GREEN
        else:
            color = AMBER

        labels_timestamp[topic].config(text=timestamp_txt, fg=color)
        labels_count[topic].config(text=str(cnt), fg=color)
        labels_age[topic].config(text=age_txt, fg=color)
        labels_full[topic].config(text=last_full_delta[topic], fg=color)
        labels_message[topic].config(text=last_message[topic], fg=color)

    # Update line PING
    ping_text.configure(state="normal")
    ping_text.delete("1.0", tk.END)

    ping_text.insert(tk.END, f"Broker: {BROKER}:{PORT}   ", "white")
    ping_text.insert(tk.END, "CONNECTED   " if mqtt_connected else "DISCONNECTED   ",
                     "green" if mqtt_connected else "red")
    ping_text.insert(tk.END, f"Ping sent: {ping_sent}   ", "white")
    ping_text.insert(tk.END, f"Received: {ping_received}", "green")
    if not mqtt_connected:
        ping_text.insert(tk.END, f"\n{connection_status}", "yellow")

    ping_text.configure(state="disabled")

    root.after(500, update_ui)

# --- MQTT ---
def archive_log_file():
    if not os.path.exists(LOG_FILE):
        return

    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    archived_file = os.path.join(APP_DIR, f"mqtt_monitor_{timestamp}.log")
    suffix = 1
    while os.path.exists(archived_file):
        archived_file = os.path.join(APP_DIR, f"mqtt_monitor_{timestamp}_{suffix}.log")
        suffix += 1
    os.replace(LOG_FILE, archived_file)

def select_log_topic(topic):
    global active_log_topic

    if not log_enabled[topic].get():
        if active_log_topic == topic:
            active_log_topic = None
            log_button_text[topic].set("OFF")
            archive_log_file()
        return

    if active_log_topic is not None and active_log_topic != topic:
        log_enabled[active_log_topic].set(False)
        log_button_text[active_log_topic].set("OFF")
        archive_log_file()

    active_log_topic = topic
    log_full[topic] = False
    log_buttons[topic].config(
        bg=BUTTON,
        activebackground="#D9EAF3",
        selectcolor="#D9EAF3",
        fg=TEXT,
        activeforeground=TEXT
    )
    log_button_text[topic].set("ON")
    try:
        with open(LOG_FILE, "w", encoding="utf-8") as log_file:
            log_file.write(f"Topic: {topic}\n\n")
    except OSError as error:
        print(f"Unable to create log file: {error}")

def apply_auto_log():
    # A topic flagged "auto_log": "on" in the JSON starts logging without clicking its button.
    if AUTO_LOG_TOPIC is None or AUTO_LOG_TOPIC not in log_enabled:
        return
    if active_log_topic == AUTO_LOG_TOPIC:
        return
    log_enabled[AUTO_LOG_TOPIC].set(True)
    select_log_topic(AUTO_LOG_TOPIC)

apply_auto_log()

def on_connect(client, userdata, flags, rc, properties=None):
    global mqtt_connected, ping_loop_started, connection_status

    if rc.is_failure:
        mqtt_connected = False
        connection_status = f"Broker refused the connection: {rc} (code {getattr(rc, 'value', rc)})"
        log_diagnostic(connection_status)
        return

    mqtt_connected = True
    connection_status = "connected"
    for topic in TOPICS:
        client.subscribe(topic)

    if not ping_loop_started:
        ping_loop_started = True
        root.after(1000, send_ping)

def write_log(topic, timestamp, message):
    if active_log_topic != topic or log_full[topic]:
        return

    try:
        clean_message = message.replace("\r", " ").replace("\n", " ")
        log_line = f"{timestamp} {clean_message}\n"
        log_line_size = len(log_line.encode("utf-8"))
        current_size = os.path.getsize(LOG_FILE) if os.path.exists(LOG_FILE) else 0

        if current_size + log_line_size > LOG_MAX_SIZE:
            log_full[topic] = True
            log_buttons[topic].config(
                bg=RED,
                activebackground=RED,
                selectcolor=RED,
                fg=PANEL,
                activeforeground=PANEL
            )
            return

        with open(LOG_FILE, "a", encoding="utf-8") as log_file:
            log_file.write(log_line)

        if current_size + log_line_size >= LOG_MAX_SIZE:
            log_full[topic] = True
            log_buttons[topic].config(
                bg=RED,
                activebackground=RED,
                selectcolor=RED,
                fg=PANEL,
                activeforeground=PANEL
            )
    except OSError as error:
        print(f"Unable to write log file: {error}")

def on_message(client, userdata, msg):
    global ping_received
    now = time.time()

    # PING Detect
    if msg.topic == "monitor/ping":
        ping_received += 1

    # lokking for the corresponding key
    topic = None
    for base in TOPICS:
        if mqtt.topic_matches_sub(base, msg.topic):
            topic = base
            break

    if topic is None:
        return

    # Delta calculation
    if last_timestamp[topic] is None:
        last_full_delta[topic] = "no msg"
    else:
        full_delta = now - last_timestamp[topic]
        last_full_delta[topic] = f"{full_delta:4.1f}s"

    counters[topic] += 1
    last_timestamp[topic] = now
    last_message[topic] = msg.payload.decode("utf-8", errors="replace")
    write_log(topic, datetime.fromtimestamp(now).strftime("%Y-%m-%d %H:%M:%S"), last_message[topic])

reconnect_scheduled = False

def schedule_reconnect():
    global reconnect_scheduled
    if reconnect_scheduled:
        return
    reconnect_scheduled = True
    root.after(5000, connect_broker)

def on_disconnect(client, userdata, flags, rc, properties=None):
    global mqtt_connected, connection_status
    mqtt_connected = False
    if not connection_status.startswith("Broker refused"):
        connection_status = f"Disconnected by the broker: {rc}"
        log_diagnostic(connection_status)
    schedule_reconnect()

def create_client():
    # TLS and credentials cannot be changed on a live client, so a reload builds a new one.
    new_client = mqtt.Client(CallbackAPIVersion.VERSION2)
    if USERNAME is not None:
        new_client.username_pw_set(USERNAME, PASSWORD)
    if USE_TLS:
        new_client.tls_set()
    new_client.on_connect = on_connect
    new_client.on_message = on_message
    new_client.on_disconnect = on_disconnect
    return new_client

client = create_client()

def connect_broker():
    global reconnect_scheduled, connection_status, connect_attempt_time
    reconnect_scheduled = False
    if mqtt_connected:
        return
    if connect_attempt_time is not None and time.time() - connect_attempt_time < CONNACK_TIMEOUT:
        return
    try:
        client.connect(BROKER, PORT, 60)
        connect_attempt_time = time.time()
        connection_status = f"TCP connected to {BROKER}:{PORT}, waiting for CONNACK..."
    except OSError as error:
        connect_attempt_time = None
        connection_status = f"Unable to reach {BROKER!r}:{PORT}: {error}"
        log_diagnostic(connection_status)
        schedule_reconnect()

def edit_config():
    # Opens the JSON with whatever editor is associated with .json (Notepad by default).
    try:
        os.startfile(CONFIG_FILE)
    except OSError as error:
        messagebox.showerror("MQTT Monitor", f"Unable to open the configuration file:\n{CONFIG_FILE}\n\n{error}")


def reload_config():
    global BROKER, PORT, TOPICS, LOG_MAX_SIZE, USERNAME, PASSWORD, USE_TLS, AUTO_LOG_TOPIC
    global client, mqtt_connected, connection_status, connect_attempt_time, SHOW_WARNING
    global ping_sent, ping_received, RESTART_ENABLED

    try:
        (BROKER, PORT, new_topics, LOG_MAX_SIZE,
         USERNAME, PASSWORD, USE_TLS, AUTO_LOG_TOPIC, RESTART_ENABLED,
         SHOW_WARNING) = load_config()
    except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError) as error:
        connection_status = f"Invalid configuration file: {error}"
        log_diagnostic(connection_status)
        messagebox.showerror("MQTT Monitor", f"Invalid configuration file:\n{CONFIG_FILE}\n\n{error}")
        return

    if new_topics != TOPICS:
        TOPICS = new_topics
        counters.clear()
        last_timestamp.clear()
        last_full_delta.clear()
        last_message.clear()
        for topic in TOPICS:
            counters[topic] = 0
            last_timestamp[topic] = None
            last_full_delta[topic] = "no msg"
            last_message[topic] = "no msg"
        build_topic_rows()

    apply_auto_log()
    update_restart_button()
    update_warning_label()

    try:
        if client.socket() is not None:
            client.disconnect()
            client.loop(timeout=0.1)
    except OSError:
        pass

    mqtt_connected = False
    connect_attempt_time = None
    ping_sent = 0
    ping_received = 0
    client = create_client()
    connection_status = "reloading configuration..."
    log_diagnostic(f"Configuration reloaded, connecting to {BROKER}:{PORT}")
    connect_broker()

# --- PING loop ---
def send_ping():
    global ping_sent
    if mqtt_connected:
        client.publish("monitor/ping", "ping")
        ping_sent += 1
    root.after(2000, send_ping)

def mqtt_loop():
    global mqtt_connected, connection_status, connect_attempt_time

    # The network loop must keep running while unconnected so CONNACK can be processed.
    if client.socket() is not None:
        try:
            client.loop(timeout=1.0)
        except OSError as error:
            connection_status = f"Connection lost: {error}"
            log_diagnostic(connection_status)
            mqtt_connected = False
            connect_attempt_time = None
            schedule_reconnect()

    # A silent broker (TLS expected, filtered port) accepts the TCP socket but never sends CONNACK.
    if (not mqtt_connected and connect_attempt_time is not None
            and time.time() - connect_attempt_time > CONNACK_TIMEOUT):
        connect_attempt_time = None
        connection_status = (f"No CONNACK from {BROKER}:{PORT} after {CONNACK_TIMEOUT:.0f}s "
                             f"(TLS required? firewall? wrong port?)")
        log_diagnostic(connection_status)
        try:
            client.disconnect()
        except OSError:
            pass
        schedule_reconnect()

    root.after(10, mqtt_loop)

connect_broker()
mqtt_loop()
update_ui()

root.mainloop()
