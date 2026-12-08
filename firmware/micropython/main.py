# main.py - SwasthLink kit firmware (USB demo build).
# Talks to the laptop over the USB cable: one command per line in, one JSON object per line out.
# Commands: ping | status | spo2 | temp | cough | gps | reading | stop   (BLE names start_spo2/start_cough/get_gps also work)
# Every message has "type". Long commands send {"type":"progress",...} lines, then one final line.
# Lines that are not JSON (boot messages, tracebacks) are ignored by the app.
import sys, time, json, select, gc
from machine import Pin, I2C

print("SwasthLink kit starting in 3 s - press Ctrl+C now to get the REPL")
time.sleep(3)

DEV_ID = "SL01"
FW = "usb-demo-5"

# ---------------- tuning knobs (change here, re-upload main.py) ----------------
I2C_FREQ = 100000          # 400000 is faster, but this breadboard had I2C errors before: keep 100 kHz

SPO2_TIMEOUT_MS = 30000    # give up after this
SPO2_DISCARD_MS = 5000     # ignore the first readings after the finger is detected
SPO2_STABLE_N = 5          # this many readings in a row ...
SPO2_PULSE_TOL = 5         # ... all within +-5 bpm of their mean
SPO2_SPO2_TOL = 2          # ... and +-2 % SpO2
SPO2_UI_MS = 1000          # OLED + progress at most once per second (slow redraws used to drop samples)

TEMP_MAX_S = 60            # hard limit: always answer by this time
TEMP_MIN_S = 20            # never call it settled before this
TEMP_WINDOW_S = 15         # settled = rose less than TEMP_RISE_C over the last 15 s
TEMP_RISE_C = 0.1
TEMP_GAP_S = 10            # at the limit: extrapolate from 3 readings this far apart (T1, T2, T3)
TEMP_EST_MAX_UP = 2.0      # the estimate may add at most this much to the last reading
TEMP_EST_LO = 30.0         # estimate must be within this range ...
TEMP_EST_HI = 42.0         # ... or the last reading is used instead
TEMP_MIN_C = 34.0          # below this the probe is not placed right (armpit): ask for a retake, never send the value

COUGH_BASELINE_MS = 2000   # quiet baseline before listening
COUGH_LISTEN_S = 10
COUGH_ON = 3.5             # a burst starts above 3.5 x baseline RMS ...
COUGH_OFF = 1.5            # ... and ends when it stays below 1.5 x ...
COUGH_QUIET_MS = 250       # ... for this long (then the next burst may start)
COUGH_MIN_BURST_MS = 60    # shorter bursts (clicks, taps) are not counted
COUGH_REFRACTORY_MS = 700  # no new event within this time of the last one
COUGH_UI_MS = 250          # progress line rate; OLED redraws at 2x this

# ---------------- sensors (each optional: a missing one must not stop the others) ----------------
i2c = I2C(0, scl=Pin(22), sda=Pin(21), freq=I2C_FREQ)
try:
    found = i2c.scan()
except Exception:
    found = []

oled = None
if 0x3C in found:
    try:
        from oled import OLEDDisplay
        oled = OLEDDisplay(i2c)
    except Exception as e:
        print("oled init failed:", e)

HAS_OXI = 0x57 in found

probe = None
try:
    from temp_probe import TempProbe
    probe = TempProbe()
except Exception as e:
    print("temp probe init failed:", e)

gps = None
try:
    from gps import GPS
    gps = GPS()
except Exception as e:
    print("gps init failed:", e)

# latest values, for the "reading" command (same shape as the BLE reading JSON)
last = {"spo2": None, "pulse": None, "temp_c": None, "sq": None, "cough_events": None, "listen_s": None}


# ---------------- I/O helpers ----------------
def send(obj):
    print(json.dumps(obj))


def screen(lines, title="SwasthLink"):
    if oled:
        try:
            oled.show_lines(lines, title)
        except Exception:
            pass


def ms():
    return time.ticks_ms()


def since(t):
    return time.ticks_diff(time.ticks_ms(), t)


def gps_tick():
    if gps:
        try:
            gps.update()
        except Exception:
            pass


_poll = select.poll()
_poll.register(sys.stdin, select.POLLIN)
_buf = ""


def read_line():
    """Non-blocking: returns one complete command line, or None."""
    global _buf
    while _poll.poll(0):
        c = sys.stdin.read(1)
        if not c:
            break
        if c in "\r\n":
            line, _buf = _buf.strip(), ""
            if line:
                return line
        elif len(_buf) < 64:
            _buf += c
    return None


def stop_requested(cmd):
    """Called inside long commands: 'stop' cancels, anything else gets a busy reply."""
    line = read_line()
    if line is None:
        return False
    if line.lower() == "stop":
        send({"type": "stopped", "cmd": cmd})
        screen(["Stopped."])
        return True
    send({"type": "error", "cmd": line, "msg": "busy with " + cmd + " (send stop first)"})
    return False


def r(v, nd=0):
    if v is None:
        return None
    return int(round(v)) if nd == 0 else round(v, nd)


def sensors():
    return {"oled": oled is not None, "spo2": HAS_OXI, "temp": bool(probe and probe.present()),
            "gps": gps is not None, "mic": True}


# ---------------- commands ----------------
def cmd_spo2():
    if not HAS_OXI:
        send({"type": "spo2", "ok": False, "spo2": None, "pulse": None, "sq": None, "reason": "no_sensor"})
        screen(["SpO2 sensor", "not found"])
        return
    from pulse_oximeter import PulseOximeter
    oxi = PulseOximeter(i2c)
    screen(["Place finger", "on the sensor", "", "Keep still"])
    send({"type": "progress", "cmd": "spo2", "stage": "place_finger"})
    t0, finger_t, hist = ms(), None, []
    ui_t, ui_last = ms(), None
    bpm = spo2 = None
    # Tight loop: no GPS work here, and UI at most once per SPO2_UI_MS, so samples are never dropped.
    try:
        while since(t0) < SPO2_TIMEOUT_MS:
            if stop_requested("spo2"):
                return
            bpm, spo2 = oxi.read_values()
            if oxi.updated:
                oxi.updated = False
                if not oxi.finger:
                    finger_t, hist = None, []
                else:
                    if finger_t is None:
                        finger_t = ms()
                    if since(finger_t) >= SPO2_DISCARD_MS and bpm is not None and spo2 is not None:
                        hist = (hist + [(bpm, spo2)])[-SPO2_STABLE_N:]
                if len(hist) == SPO2_STABLE_N:
                    bs = [h[0] for h in hist]
                    ss = [h[1] for h in hist]
                    mb, msp = sum(bs) / len(bs), sum(ss) / len(ss)
                    if all(abs(x - mb) <= SPO2_PULSE_TOL for x in bs) and all(abs(x - msp) <= SPO2_SPO2_TOL for x in ss):
                        p, s2 = r(mb), r(msp)
                        last.update(spo2=s2, pulse=p, sq="good")
                        send({"type": "spo2", "ok": True, "spo2": s2, "pulse": p, "sq": "good"})
                        screen(["Done", "Pulse {} bpm".format(p), "SpO2  {} %".format(s2), "", "Remove finger"])
                        return
            if since(ui_t) >= SPO2_UI_MS:
                ui_t = ms()
                t = since(t0) // 1000
                if finger_t is None:
                    stage, lines = "no_finger", ["Place finger", "on the sensor"]
                elif since(finger_t) < SPO2_DISCARD_MS:
                    stage, lines = "settling", ["Finger found", "Hold still..."]
                else:
                    stage = "measuring"
                    lines = ["Measuring...", "Pulse {} bpm".format(r(bpm) if bpm else "--"),
                             "SpO2  {} %".format(r(spo2) if spo2 else "--")]
                send({"type": "progress", "cmd": "spo2", "stage": stage, "t": t,
                      "pulse": r(bpm) if stage == "measuring" else None, "spo2": r(spo2) if stage == "measuring" else None})
                if lines != ui_last:          # redraw only on change
                    ui_last = lines
                    screen(lines)
            time.sleep_ms(10)
        reason = "no_finger" if finger_t is None else "unstable"
        last.update(spo2=None, pulse=None, sq=None)
        send({"type": "spo2", "ok": False, "spo2": None, "pulse": None, "sq": None, "reason": reason})
        screen(["No stable", "reading.", "", "Please retake"])
    finally:
        try:
            oxi.sensor.shutdown()   # LEDs off between measurements
        except Exception:
            pass


def temp_estimate(t1, t2, t3):
    """Final temperature from 3 readings TEMP_GAP_S apart while still rising (exponential approach).
    Tf = (T1*T3 - T2^2) / (T1 + T3 - 2*T2). Returns (value, extrapolated?)."""
    d = t1 + t3 - 2 * t2
    if abs(d) > 1e-3:
        tf = (t1 * t3 - t2 * t2) / d
        if t3 <= tf <= t3 + TEMP_EST_MAX_UP and TEMP_EST_LO <= tf <= TEMP_EST_HI:
            return tf, True
    return t3, False


def cmd_temp():
    if not probe or not probe.present():
        if probe:
            probe.roms = probe.ds.scan()
        if not probe or not probe.present():
            send({"type": "temp", "ok": False, "temp_c": None, "reason": "no_probe"})
            screen(["Temp probe", "not found"])
            return
    screen(["Put probe in", "the armpit", "", "Wait..."])
    send({"type": "progress", "cmd": "temp", "stage": "place_probe", "left": TEMP_MAX_S})
    max_ms, min_ms, win_ms, gap_ms = TEMP_MAX_S * 1000, TEMP_MIN_S * 1000, TEMP_WINDOW_S * 1000, TEMP_GAP_S * 1000
    keep_ms = max(win_ms, 2 * gap_ms) + 3000
    t0, hist = ms(), []      # hist = [(ms since start, temp)]
    while since(t0) < max_ms:
        if stop_requested("temp"):
            return
        gps_tick()
        v = probe.read_c()      # takes ~750 ms
        gps_tick()
        el = since(t0)
        t = el // 1000
        left = max(0, TEMP_MAX_S - t)
        if v is None:
            send({"type": "progress", "cmd": "temp", "stage": "no_reading", "t": t, "left": left})
            continue
        hist.append((el, v))
        hist = [h for h in hist if el - h[0] <= keep_ms]
        old = [h for h in hist if el - h[0] >= win_ms]
        rise = (v - old[-1][1]) if old else None
        send({"type": "progress", "cmd": "temp", "stage": "settling", "t": t, "left": left, "temp_c": v,
              "rise_15s": round(rise, 2) if rise is not None else None})
        screen(["Temperature", "{:.1f} C".format(v), "", "Settling.. {} s".format(left)])
        if el >= min_ms and rise is not None and rise < TEMP_RISE_C:   # not rising any more
            if v >= TEMP_MIN_C:
                last.update(temp_c=round(v, 1))
                send({"type": "temp", "ok": True, "temp_c": round(v, 1), "settled": True, "estimated": False, "t": t})
                screen(["Temperature", "{:.1f} C".format(v), "", "Settled"])
            else:   # steady below 34 C = probe not in the armpit; fail now. (Below 34 but still rising = just placed: keep waiting.)
                last.update(temp_c=None)
                send({"type": "temp", "ok": False, "temp_c": round(v, 1), "settled": False, "reason": "too_low", "t": t})
                screen(["Temp below 34 C", "{:.1f} C".format(v), "Probe in armpit?", "Retake"])
            return
    # Time limit reached and still rising (or never settled): estimate the final value.
    if not hist:
        last.update(temp_c=None)
        send({"type": "temp", "ok": False, "temp_c": None, "settled": False, "reason": "no_reading"})
        screen(["Temp probe", "no reading", "", "Retake or type"])
        return
    el3, t3 = hist[-1]
    near = lambda target: min(hist, key=lambda h: abs(h[0] - target))
    h2, h1 = near(el3 - gap_ms), near(el3 - 2 * gap_ms)
    if abs(h2[0] - (el3 - gap_ms)) <= 2000 and abs(h1[0] - (el3 - 2 * gap_ms)) <= 2000:
        est, extrap = temp_estimate(h1[1], h2[1], t3)
    else:
        est, extrap = t3, False
    if est < TEMP_MIN_C:         # probe not on skin
        last.update(temp_c=None)
        send({"type": "temp", "ok": False, "temp_c": round(t3, 1), "settled": False, "reason": "too_low"})
        screen(["Temp below 34 C", "{:.1f} C".format(t3), "Probe in armpit?", "Retake"])
        return
    last.update(temp_c=round(est, 1))
    send({"type": "temp", "ok": True, "temp_c": round(est, 1), "settled": False, "estimated": True,
          "extrapolated": extrap, "last_c": round(t3, 2), "t": el3 // 1000})
    screen(["Temperature", "{:.1f} C".format(est), "estimated", "(still rising)"])


def cmd_cough():
    from inmp441 import INMP441
    screen(["Cough check", "Stay quiet...", "", "(baseline)"])
    send({"type": "progress", "cmd": "cough", "stage": "baseline"})
    mic = INMP441()       # skips the first ~1 s itself
    buf_ms = mic.samples * 1000 // mic.rate     # audio time per buffer (32 ms)
    try:
        vals, t0 = [], ms()
        while since(t0) < COUGH_BASELINE_MS:
            if stop_requested("cough"):
                return
            vals.append(mic.read_audio()["rms"])
            gps_tick()
        vals.sort()
        base = max(vals[len(vals) // 2] if vals else 1, 1)   # median: one bump does not spoil it
        send({"type": "progress", "cmd": "cough", "stage": "listen", "baseline": int(base), "listen_s": COUGH_LISTEN_S})
        # Burst detector with hysteresis: starts above COUGH_ON, ends after COUGH_QUIET_MS below COUGH_OFF.
        events, last_ev = 0, None
        in_burst, counted, burst_ms, below_ms = False, False, 0, 0
        peak, send_t, draw_t = 0.0, ms(), ms()
        t0 = ms()
        while since(t0) < COUGH_LISTEN_S * 1000:
            if stop_requested("cough"):
                return
            level = mic.read_audio()["rms"] / base
            peak = max(peak, level)
            if in_burst:
                if level >= COUGH_OFF:
                    burst_ms += buf_ms
                    below_ms = 0
                else:
                    below_ms += buf_ms
                    if below_ms >= COUGH_QUIET_MS:
                        in_burst = False
                if in_burst and not counted and burst_ms >= COUGH_MIN_BURST_MS:
                    counted = True
                    events += 1
                    last_ev = ms()
            elif level > COUGH_ON and (last_ev is None or since(last_ev) >= COUGH_REFRACTORY_MS):
                in_burst, counted, burst_ms, below_ms = True, False, buf_ms, 0
            gps_tick()
            if since(send_t) >= COUGH_UI_MS:
                send_t = ms()
                t = since(t0) // 1000
                send({"type": "progress", "cmd": "cough", "stage": "listen", "t": t, "level": round(peak, 1), "events": events})
                if since(draw_t) >= 2 * COUGH_UI_MS:
                    draw_t = ms()
                    bar = min(16, int(peak * 16 / (COUGH_ON * 2)))
                    screen(["Cough now", "Events: {}".format(events), "#" * bar, "", "{} / {} s".format(t, COUGH_LISTEN_S)])
                peak = 0.0
        last.update(cough_events=events, listen_s=COUGH_LISTEN_S)
        send({"type": "cough", "ok": True, "events": events, "listen_s": COUGH_LISTEN_S})
        screen(["Cough check", "done", "", "Events: {}".format(events)])
    finally:
        mic.deinit()


def gps_msg():
    if not gps:
        return {"type": "gps", "fix": False, "lat": None, "lng": None, "sats": 0, "reason": "no_gps"}
    gps_tick()
    age = since(gps.last_fix_ms) // 1000 if gps.last_fix_ms is not None else None
    return {"type": "gps", "fix": gps.fix, "lat": r(gps.lat, 6) if gps.fix else None,
            "lng": r(gps.lon, 6) if gps.fix else None, "sats": gps.sats, "age_s": age}


def cmd_gps():
    m = gps_msg()
    send(m)
    if m["fix"]:
        screen(["Location", "{:.5f}".format(m["lat"]), "{:.5f}".format(m["lng"]), "Sats {}".format(m["sats"])])
    else:
        screen(["No GPS fix yet", "Sats {}".format(m["sats"]), "", "Needs sky view"])


def cmd_reading():
    g = gps_msg()
    d = {"type": "reading", "id": DEV_ID, "lat": g["lat"], "lng": g["lng"], "gps_fix": g["fix"]}
    d.update(last)
    send(d)


ALIASES = {"start_spo2": "spo2", "start_cough": "cough", "get_gps": "gps", "start_temp": "temp", "hello": "status"}
COMMANDS = {
    "ping": lambda: send({"type": "pong", "id": DEV_ID, "uptime_s": time.ticks_ms() // 1000}),
    "status": lambda: send({"type": "hello", "id": DEV_ID, "fw": FW, "sensors": sensors()}),
    "spo2": cmd_spo2, "temp": cmd_temp, "cough": cmd_cough, "gps": cmd_gps, "reading": cmd_reading,
    "stop": lambda: send({"type": "stopped", "cmd": None}),
}


def handle(line):
    cmd = line.strip().lower()
    cmd = ALIASES.get(cmd, cmd)
    fn = COMMANDS.get(cmd)
    if not fn:
        send({"type": "error", "cmd": cmd, "msg": "unknown command"})
        return
    try:
        fn()
    except Exception as e:
        send({"type": "error", "cmd": cmd, "msg": str(e)})
        screen(["Error:", cmd, str(e)[:16]])
    gc.collect()


# ---------------- main loop ----------------
send({"type": "hello", "id": DEV_ID, "fw": FW, "sensors": sensors()})
screen(["Ready", "Connect app", "via USB"])
idle_t, idle_shown = ms(), None
while True:
    gps_tick()
    line = read_line()
    if line:
        handle(line)
        idle_t, idle_shown = ms(), None
    elif since(idle_t) > 8000:           # back to the idle screen after a result has been read
        state = (gps.fix, gps.sats) if gps else None
        if state != idle_shown:
            idle_shown = state
            screen(["Ready", "", "GPS: " + ("fix" if gps and gps.fix else "searching"),
                    "Sats: {}".format(gps.sats if gps else 0)])
    time.sleep_ms(20)
