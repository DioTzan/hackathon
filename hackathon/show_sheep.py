import csv
import tkinter as tk
from tkinter import messagebox
from datetime import datetime
from collections import defaultdict
import threading
import time
import random

# optional audio deps
try:
    import sounddevice as sd
    import numpy as np
    SOUND_AVAILABLE = True
except Exception:
    SOUND_AVAILABLE = False

# Paths - αν χρειαστεί άλλαξε τους
FARMS_CSV = r"c:\Users\user\Downloads\farms.csv"
ANIMALS_CSV = r"c:\Users\user\Downloads\animals.csv"
DEVICES_CSV = r"c:\Users\user\Downloads\devices.csv"
METEO_CSV = r"c:\Users\user\Downloads\meteo_data.csv"

def load_csv_dicts(path, encoding="utf-8"):
    with open(path, newline='', encoding=encoding) as f:
        return list(csv.DictReader(f))

def build_indexes(farms, animals, devices, meteo):
    farms_by_api = {row.get("id_api") or row.get("id"): row for row in farms}
    animals_by_name = {row["name"].strip(): row for row in animals}
    devices_by_animal = defaultdict(list)
    for d in devices:
        key = d.get("id_animal") or d.get("id_animal")
        if key:
            devices_by_animal[key].append(d)
    # group meteo by farm_id_api and keep last by time (if present)
    meteo_by_farm = defaultdict(list)
    for m in meteo:
        k = m.get("farm_id_api") or m.get("farm_id")
        if k:
            meteo_by_farm[k].append(m)
    # try to sort each meteo list by a time field if exists
    for k, lst in meteo_by_farm.items():
        try:
            lst.sort(key=lambda r: datetime.fromisoformat(r.get("station_timedata")), reverse=True)
        except Exception:
            pass
    return farms_by_api, animals_by_name, devices_by_animal, meteo_by_farm

def format_animal_info_dict(name, animals_by_name, farms_by_api, devices_by_animal, meteo_by_farm):
    """ Επιστρέφει dict με πεδία για το επιλεγμένο ζώο (για χρήση στο detail window). """
    a = animals_by_name.get(name)
    if not a:
        return None
    info = {}
    info['name'] = a.get('name')
    info['id_api'] = a.get('id_api')
    info['id'] = a.get('id')
    info['birth'] = a.get('birth')
    info['type'] = a.get('type')
    info['sex'] = a.get('sex')
    info['breed'] = f"{a.get('breed')} ({a.get('breed_short')})"
    farm_api = a.get("farm_id_api") or a.get("farm_id")
    farm = farms_by_api.get(farm_api)
    if farm:
        info['farm_name'] = farm.get('name')
        info['farm_coords'] = farm.get('coordinates')
    else:
        info['farm_name'] = f"(δεν βρέθηκε) id_api={farm_api}"
        info['farm_coords'] = ""
    devs = devices_by_animal.get(a.get("id_api")) or devices_by_animal.get(a.get("id"))
    if devs:
        info['devices'] = ", ".join([d.get('id') or d.get('id_api') for d in devs])
    else:
        info['devices'] = "(καμία)"
    meteo_list = meteo_by_farm.get(farm_api)
    if meteo_list:
        m = meteo_list[0]
        info['meteo'] = {
            'source': m.get('station_source'),
            'time': m.get('station_timedata'),
            'temperature': m.get('temperature'),
            'humidity': m.get('humidity'),
        }
    else:
        info['meteo'] = None
    return info

def start_hr_simulation(stop_event, update_callback):
    """Simulated heart-rate monitor loop. Καλείται σε thread."""
    while not stop_event.is_set():
        # Σύντομη προσομοίωση: τυχαίος παλμός 60-120
        bpm = random.randint(60, 110)
        update_callback(bpm)
        for _ in range(5):
            if stop_event.is_set():
                break
            time.sleep(0.5)

def play_sheep_sound():
    if not SOUND_AVAILABLE:
        messagebox.showwarning("Ήχος", "Πακέτο sounddevice/numpy δεν είναι διαθέσιμο. Εκτέλεσε: pip install sounddevice numpy")
        return
    fs = 44100
    duration = 1.2
    t = np.linspace(0, duration, int(fs*duration), False)
    # συνδυασμός συχνοτήτων για "φωνή" προβάτου (βασικό + μορφο)
    freqs = [220, 330, 440]
    sig = sum(np.sin(2*np.pi*f*t) for f in freqs)
    # envelope
    env = np.exp(-3*t)
    audio = 0.2 * sig * env
    sd.play(audio, samplerate=fs)
    sd.wait()

def start_microphone_capture(level_callback, stop_event):
    if not SOUND_AVAILABLE:
        level_callback("no_sound_lib")
        return
    try:
        def callback(indata, frames, time_info, status):
            if stop_event.is_set():
                raise sd.CallbackStop()
            # compute RMS level
            rms = (indata.astype(np.float32)**2).mean()**0.5
            level_callback(rms)
        with sd.InputStream(callback=callback, channels=1):
            while not stop_event.is_set():
                time.sleep(0.1)
    except Exception as e:
        level_callback(f"err:{e}")

def show_more_field(title, value):
    if isinstance(value, dict):
        txt = "\n".join([f"{k}: {v}" for k,v in value.items()])
    else:
        txt = str(value)
    messagebox.showinfo(title, txt)

def open_animal_window(name, indexes):
    farms_by_api, animals_by_name, devices_by_animal, meteo_by_farm = indexes
    info = format_animal_info_dict(name, animals_by_name, farms_by_api, devices_by_animal, meteo_by_farm)
    if not info:
        messagebox.showerror("Σφάλμα", f"Δεν βρέθηκε πρόβατο: {name}")
        return

    win = tk.Toplevel()
    win.title(f"Πληροφορίες: {name}")

    # Πρώτα πεδία (στατικά)
    static_fields = ['name','id_api','id','birth','type','sex']
    row = 0
    for k in static_fields:
        lbl = tk.Label(win, text=f"{k}: {info.get(k)}", anchor="w")
        lbl.grid(row=row, column=0, sticky="w", padx=6, pady=2)
        row += 1

    # Υπόλοιπα πεδία ως κλικαριστά
    clickable = [
        ('Breed', info.get('breed')),
        ('Φάρμα', info.get('farm_name')),
        ('Συντεταγμένες φάρμας', info.get('farm_coords')),
        ('Συσκευές', info.get('devices')),
        ('Μετεωρολογικά (πρόσφατο)', info.get('meteo'))
    ]
    for title, val in clickable:
        btn = tk.Button(win, text=title, width=30, anchor="w",
                        command=lambda t=title, v=val: show_more_field(t, v))
        btn.grid(row=row, column=0, sticky="w", padx=6, pady=2)
        row += 1

    # Heart-rate monitor per animal
    hr_label = tk.Label(win, text="HR: - bpm")
    hr_label.grid(row=row, column=0, sticky="w", padx=6, pady=6)
    row += 1

    hr_stop = threading.Event()
    hr_thread = None

    def toggle_hr():
        nonlocal hr_thread, hr_stop
        if hr_thread and hr_thread.is_alive():
            hr_stop.set()
            hr_thread.join(timeout=1.0)
            hr_thread = None
            hr_stop.clear()
            hr_label.config(text="HR: - bpm")
            hr_btn.config(text="Start HR monitor")
        else:
            hr_stop.clear()
            hr_thread = threading.Thread(target=start_hr_simulation, args=(hr_stop, lambda bpm: hr_label.after(0, lambda: hr_label.config(text=f"HR: {bpm} bpm"))), daemon=True)
            hr_thread.start()
            hr_btn.config(text="Stop HR monitor")

    hr_btn = tk.Button(win, text="Start HR monitor", command=toggle_hr)
    hr_btn.grid(row=row, column=0, sticky="w", padx=6, pady=2)
    row += 1

    # Microphone controls
    mic_label = tk.Label(win, text="Mic level: -")
    mic_label.grid(row=row, column=0, sticky="w", padx=6, pady=2)
    row += 1

    mic_stop = threading.Event()
    mic_thread = None

    def mic_level_cb(val):
        if val == "no_sound_lib":
            mic_label.after(0, lambda: mic_label.config(text="Mic: sound lib missing"))
            return
        if isinstance(val, str) and val.startswith("err:"):
            mic_label.after(0, lambda: mic_label.config(text=f"Mic err"))
            return
        lvl = float(val)
        mic_label.after(0, lambda: mic_label.config(text=f"Mic level: {lvl:.4f}"))

    def toggle_mic():
        nonlocal mic_thread, mic_stop
        if mic_thread and mic_thread.is_alive():
            mic_stop.set()
            mic_thread.join(timeout=1.0)
            mic_thread = None
            mic_stop.clear()
            mic_label.config(text="Mic level: -")
            mic_btn.config(text="Start Microphone")
        else:
            mic_stop.clear()
            mic_thread = threading.Thread(target=start_microphone_capture, args=(mic_level_cb, mic_stop), daemon=True)
            mic_thread.start()
            mic_btn.config(text="Stop Microphone")

    mic_btn = tk.Button(win, text="Start Microphone", command=toggle_mic)
    mic_btn.grid(row=row, column=0, sticky="w", padx=6, pady=2)
    row += 1

    # Play synthetic sheep sound
    def on_play_sound():
        if not SOUND_AVAILABLE:
            messagebox.showwarning("Ήχος", "Πακέτο sounddevice/numpy δεν είναι διαθέσιμο. Εκτέλεσε: pip install sounddevice numpy")
            return
        t = threading.Thread(target=play_sheep_sound, daemon=True)
        t.start()

    play_btn = tk.Button(win, text="Play sheep sound", command=on_play_sound)
    play_btn.grid(row=row, column=0, sticky="w", padx=6, pady=6)
    row += 1

    # Ensure threads are stopped when window closes
    def on_close():
        try:
            if hr_thread and hr_thread.is_alive():
                hr_stop.set()
                hr_thread.join(timeout=0.5)
        except Exception:
            pass
        try:
            if mic_thread and mic_thread.is_alive():
                mic_stop.set()
                mic_thread.join(timeout=0.5)
        except Exception:
            pass
        win.destroy()

    win.protocol("WM_DELETE_WINDOW", on_close)

def print_animal_info(name, indexes):
    # εξακολουθεί να τυπώνει summary στο console
    farms_by_api, animals_by_name, devices_by_animal, meteo_by_farm = indexes
    info = format_animal_info_dict(name, animals_by_name, farms_by_api, devices_by_animal, meteo_by_farm)
    if not info:
        print(f"Δεν βρέθηκε πρόβατο με όνομα: {name}")
        return
    lines = []
    lines.append(f"Όνομα: {info.get('name')}")
    lines.append(f"ID API (animal): {info.get('id_api')}")
    lines.append(f"Αριθμός (local id): {info.get('id')}")
    lines.append(f"Ημερομηνία γέννησης: {info.get('birth')}")
    lines.append(f"Είδος: {info.get('type')}")
    lines.append(f"Φύλο: {info.get('sex')}")
    summary = "\n".join(lines)
    print(summary)
    return summary

def create_gui(indexes):
    root = tk.Tk()
    root.title("Επιλογή προβάτου")
    farms_by_api, animals_by_name, devices_by_animal, meteo_by_farm = indexes

    lbl = tk.Label(root, text="Διπλό κλικ σε όνομα για λεπτομέρειες")
    lbl.pack(padx=8, pady=4)

    lb = tk.Listbox(root, width=50, height=20)
    names = sorted(animals_by_name.keys())
    for n in names:
        lb.insert(tk.END, n)
    lb.pack(padx=8, pady=4, fill=tk.BOTH, expand=True)

    def on_double_click(evt):
        sel = lb.curselection()
        if not sel:
            return
        name = lb.get(sel[0])
        # print πρώτα βασικά πεδία
        print_animal_info(name, indexes)
        # ανοίγουμε λεπτομερείς επιλογές (clickable πεδία, HR, audio)
        open_animal_window(name, indexes)

    lb.bind("<Double-Button-1>", on_double_click)

    root.mainloop()

def main():
    farms = load_csv_dicts(FARMS_CSV)
    animals = load_csv_dicts(ANIMALS_CSV)
    devices = load_csv_dicts(DEVICES_CSV)
    meteo = load_csv_dicts(METEO_CSV)
    indexes = build_indexes(farms, animals, devices, meteo)
    create_gui(indexes)

if __name__ == "__main__":
    main()