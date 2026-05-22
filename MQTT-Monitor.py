import tkinter as tk
import time
import paho.mqtt.client as mqtt
from paho.mqtt.client import CallbackAPIVersion

BROKER = "192.168.0.254"
PORT = 1883

TOPICS = [
    ("devices/ModuleX/request", "192.168.0.254"),
    ("devices/ModuleX/result",  "192.168.0.254"),
    ("devices/ModuleX/Report/12",  "192.168.0.254"),
    ("devices/ModuleX/Report/221", "192.168.0.254"),
    ("devices/ModuleX/Info", "192.168.0.254"),

    # Special topic to test the broker
    ("monitor/ping", "LOCAL"),
]

# Counters
counters = {t[0]: 0 for t in TOPICS}
last_timestamp = {t[0]: None for t in TOPICS}
last_full_delta = {t[0]: "no msg" for t in TOPICS}

# PING counters
ping_sent = 0
ping_received = 0

root = tk.Tk()
root.title("MQTT Monitor")
root.configure(bg="black")

FONT = ("Courier New", 12)

# ---Special line PING (multicolor) ---
ping_text = tk.Text(
    root,
    height=1,
    width=80,
    bg="black",
    fg="white",
    font=("Courier New", 14),
    bd=0,
    highlightthickness=0
)
ping_text.pack(pady=(10, 5))
ping_text.configure(state="disabled")

# Colors tags
ping_text.tag_config("green", foreground="#00FF66")
ping_text.tag_config("red", foreground="#FF4444")
ping_text.tag_config("white", foreground="white")

# --- Main Table ---
frame = tk.Frame(root, bg="black")
frame.pack(fill="both", expand=True, padx=20, pady=20)

labels_count = {}
labels_age = {}
labels_full = {}
blink_state = {}

# --- header ---
hdr_topic   = tk.Label(frame, text="Topic",        fg="yellow", bg="black", font=FONT)
hdr_addr    = tk.Label(frame, text="Address",      fg="yellow", bg="black", font=FONT)
hdr_cnt     = tk.Label(frame, text="Count",        fg="yellow", bg="black", font=FONT)
hdr_age     = tk.Label(frame, text="Last Msg",     fg="yellow", bg="black", font=FONT)
hdr_full    = tk.Label(frame, text="Last Refresh", fg="yellow", bg="black", font=FONT)

hdr_topic.grid(  row=0, column=0, sticky="w", padx=(0, 40))
hdr_addr.grid(   row=0, column=1, sticky="w", padx=(0, 40))
hdr_cnt.grid(    row=0, column=2, sticky="w", padx=(0, 40))
hdr_age.grid(    row=0, column=3, sticky="w", padx=(0, 40))
hdr_full.grid(   row=0, column=4, sticky="w")

# --- Static lines ---
for idx, (topic, addr) in enumerate(TOPICS, start=1):
    lbl_topic = tk.Label(frame, text=topic, fg="white", bg="black", font=FONT)
    lbl_addr  = tk.Label(frame, text=addr,  fg="white", bg="black", font=FONT)
    lbl_cnt   = tk.Label(frame, text="0", fg="red", bg="black", font=FONT)
    lbl_age   = tk.Label(frame, text="no msg", fg="red", bg="black", font=FONT)
    lbl_full  = tk.Label(frame, text="no msg", fg="red", bg="black", font=FONT)

    lbl_topic.grid(row=idx, column=0, sticky="w", padx=(0, 40), pady=5)
    lbl_addr.grid( row=idx, column=1, sticky="w", padx=(0, 40), pady=5)
    lbl_cnt.grid(  row=idx, column=2, sticky="w", padx=(0, 40), pady=5)
    lbl_age.grid(  row=idx, column=3, sticky="w", padx=(0, 40), pady=5)
    lbl_full.grid( row=idx, column=4, sticky="w", pady=5)

    labels_count[topic] = lbl_cnt
    labels_age[topic] = lbl_age
    labels_full[topic] = lbl_full
    blink_state[topic] = False

# --- Update UI ---
def update_ui():
    now = time.time()

    # Update table
    for topic, addr in TOPICS:
        cnt = counters[topic]
        ts = last_timestamp[topic]

        if ts is None:
            age_txt = "no msg"
            delta = 9999
        else:
            delta = now - ts
            age_txt = f"{delta:4.1f}s"

        # Color logic
        if ts is None or delta >= 60:
            blink_state[topic] = not blink_state[topic]
            color = "red" if blink_state[topic] else "black"
        elif delta < 5:
            color = "#00FF66"
        else:
            color = "yellow"

        labels_count[topic].config(text=str(cnt), fg=color)
        labels_age[topic].config(text=age_txt, fg=color)
        labels_full[topic].config(text=last_full_delta[topic], fg=color)

    # Update line PING
    fails = ping_sent - ping_received
    rate = (ping_received / ping_sent * 100) if ping_sent > 0 else 0.0

    ping_text.configure(state="normal")
    ping_text.delete("1.0", tk.END)

    ping_text.insert(tk.END, f"Ping sent: {ping_sent}   ", "white")
    ping_text.insert(tk.END, f"Received: {ping_received}   ", "green")
    ping_text.insert(tk.END, f"Fail: {fails}   ", "red")
    ping_text.insert(tk.END, f"Rate: {rate:.2f}%", "white")

    ping_text.configure(state="disabled")

    root.after(500, update_ui)

# --- MQTT ---
def on_connect(client, userdata, flags, rc, properties=None):
    for topic, addr in TOPICS:
        client.subscribe(topic)

    root.after(1000, send_ping)

def on_message(client, userdata, msg):
    global ping_received
    now = time.time()

    # PING Detect
    if msg.topic == "monitor/ping":
        ping_received += 1

    # lokking for the corresponding key
    topic = None
    for base, addr in TOPICS:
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
    blink_state[topic] = False

client = mqtt.Client(CallbackAPIVersion.VERSION2)
client.on_connect = on_connect
client.on_message = on_message

client.connect(BROKER, PORT, 60)

# --- PING loop ---
def send_ping():
    global ping_sent
    client.publish("monitor/ping", "ping")
    ping_sent += 1
    root.after(2000, send_ping)

def mqtt_loop():
    client.loop(timeout=1.0)
    root.after(10, mqtt_loop)

mqtt_loop()
update_ui()

root.mainloop()
