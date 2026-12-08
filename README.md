# SwasthLink

**A portable vitals and triage kit for ASHA workers.** A small ESP32 kit measures SpO2, pulse, temperature, cough events and location at the patient's doorstep. The ASHA's app turns the readings and danger signs into a clear triage result. Urgent cases reach the PHC doctor at once, and the patient gets a plain-language summary on WhatsApp.

Vishwakarma Awards 2026-27 · Health Tech (Emergency Response & Remote Monitoring) · Application ID **VK26-IITI-HT-0235**

> SwasthLink is a **screening aid, not a diagnostic device**. It helps a health worker decide *how urgently* a patient needs a doctor. It does not diagnose. See [Limits](#roadmap-and-limits).

---

## Contents
1. [What was built during the hackathon](#what-was-built-during-the-hackathon-7-8-dec-2026)
2. [Prior work](#prior-work)
3. [Problem](#the-problem)
4. [Features](#key-features)
5. [How it works](#how-it-works)
6. [Technology stack](#technology-stack)
7. [Hardware](#hardware)
8. [Setup and installation](#setup-and-installation)
9. [Usage](#usage)
10. [Project structure](#project-structure)
11. [Testing](#testing)
12. [Roadmap and limits](#roadmap-and-limits)
13. [Credits](#credits)

---

## What was built during the hackathon (7-8 Dec 2026)

Everything below was done on 7-8 Dec. The goal: link the real kit and the software live on one laptop.

**Kit firmware (MicroPython, `firmware/micropython/`)**
- Brought the sensor drivers from our 5 Dec bench test into the repo, then reworked them:
  - GPS reader with its own line buffer and a larger UART buffer, so sentences are no longer cut off. It also reports satellite count.
  - Microphone settle time, with FFT made optional.
  - OLED helper for multi-line prompts.
- New `main.py`:
  - Takes commands over USB (`ping`, `spo2`, `temp`, `cough`, `gps`, `reading`, `stop`) and answers each with one JSON line. The OLED shows every step.
  - **SpO2:** found and fixed lost sensor samples, because the driver's 4-sample queue dropped about half the data and pulse read 125-158 BPM. Readings are only sent once stable: the last 5 readings within ±5 BPM and ±2 %. Pulse now matches a manual count.
  - **Temperature:** answers within 60 s. It is *settled* when the rise is under 0.1 °C over the last 15 s (after at least 20 s). If it is still rising at 60 s, the final value is *estimated* by 3-point exponential extrapolation (readings 10 s apart) and labelled "estimated (still rising)"; the estimate is used only if it is at most 2 °C above the last reading and within 30-42 °C, otherwise the last reading is used. Below 34 °C the kit reports "probe not placed" and asks for a retake (straight away once the reading is steady after 20 s; if it is still climbing, as when the probe was just placed, it keeps waiting up to 60 s), so a misplaced probe never becomes a reading; a hand-typed value below 34 °C needs the ASHA to confirm the probe was placed correctly.
  - **Cough count:** an event starts above 3.5× the room-noise level and ends after 250 ms below 1.5×. Bursts shorter than 60 ms are ignored, and a 700 ms pause is needed before the next event. This fixed overcounting (9 events for 3 coughs).
  - All thresholds are named constants at the top of `main.py`.
- `tools/kit_serial.py`: command-line tool to test the kit over USB.

**App and server**
- USB kit link in the browser (Web Serial) in `js/core.js`.
- New **Kit console** (`/kit.html`) with live tiles for SpO2, pulse, temp, cough and location, plus a raw log.
- ASHA visit flow:
  - Buttons: Connect kit, Measure SpO2, Measure temp, Cough check, Get location.
  - Cough and location tiles. The location records its source: kit GPS, phone or typed in.
- WhatsApp opt-in at patient registration.
- **Send summary on WhatsApp** opens a pre-filled `wa.me` message: date, patient code, vitals, plain-language result, advice, 108/102. It never includes the patient's name.
- The server stores and checks the new fields: cough count, listen time, location source, opt-in. Values outside the allowed ranges are dropped.
- The doctor dashboard shows temperature, cough count and a map link with the location source.

**Docs and repo**
- This README.
- Import of the prior prototype into a clean hackathon repo; removed the unused CAD files (enclosure models stay in the original repo).

**Tested on real hardware (7-8 Dec):** all five sensors work live in the Kit console: SpO2/pulse, temperature, cough, and GPS (fix outdoors).

**Tested on 8 Dec:**
- New ASHA registration -> doctor approval -> ASHA sign-in
- Patient registration with WhatsApp opt-in
- Full visit with the real kit over USB: SpO2/pulse, temperature, cough count, location (laptop fallback indoors)
- Case reached the doctor dashboard live; doctor advice shown in the ASHA app
- Temperature: 60 s limit, early "probe not placed" below 34 C
- Automatic WhatsApp via Twilio: integrated, sandbox setup in progress (not yet confirmed end to end)

---

## Prior work

The first commit of this repository imports the prototype as it stood on 3 Dec 2026:

- **Original platform:** server, web app, triage rules, tests, docs and the first Arduino firmware, built 20 Oct - 1 Dec 2026 by **Ananya K N**. Full history: **[github.com/ananya-kn/Swasth-Link](https://github.com/ananya-kn/Swasth-Link)**.
- **Security fixes by Abhay (3 Dec):**
  - LF line endings and portable tests.
  - `npm audit fix`.
  - Demo backdoor keys off by default.
  - The server refuses to start without a real `JWT_SECRET`.

---

## The problem

India's first contact with rural health care is often an **ASHA** (Accredited Social Health Activist): about 10 lakh community health workers, each serving roughly 1,000 people. Doctors are not on that doorstep. Government Rural Health Statistics report a shortfall of about **80% of the specialists needed at rural Community Health Centres**, and many Primary Health Centres serve large areas with one medical officer.

This leads to two failures:

- **Serious cases are spotted late.** Low oxygen, high pulse and fever with breathlessness can look like "just a cold". By the time the patient reaches a facility, a treatable case has become an emergency.
- **Mild cases travel unnecessarily.** Families lose a day's wages, and crowded PHCs get busier.

**Why triage at the doorstep matters:** an ASHA with a few objective numbers and a simple, explainable rule can decide in minutes whether a patient is *routine*, needs *monitoring*, or is *urgent*. For an urgent case the right people are alerted while the patient is still at home. The ASHA does not have to interpret the numbers herself. The app does that and shows *why*.

---

## Key features

### The kit (ESP32 + MicroPython)
- **SpO2 and pulse** (MAX30102): discards the first ~5 s, then reports only when 5 readings in a row agree (±5 bpm, ±2 %). Otherwise it asks for a retake instead of guessing.
- **Body temperature** (DS18B20 waterproof contact probe, used in the armpit): settled when it rises less than 0.1 °C over 15 s; otherwise, at 60 s, an extrapolated estimate that the app labels "estimated (still rising)".
- **Cough counting** (INMP441 I2S microphone): measures a 2 s quiet baseline, then counts cough events for 10 s, with hysteresis so one cough is not counted twice.
- **Location** (NEO-6M GPS): kit fix when there is sky view. Otherwise the app uses the phone's or laptop's location and records which source was used.
- **OLED prompts** (SH1106 1.3"): "Place finger", "Put probe in the armpit", live values and results, so the ASHA can follow along on the kit itself.
- **Simple protocol:** one text command in, one JSON line out (`spo2`, `temp`, `cough`, `gps`, `reading`, `stop`). The same JSON goes over USB now and Bluetooth later.

### ASHA app (installable web app / PWA)
- **Guided 4-step visit:** patient → vitals → danger signs → result.
- **Kit buttons in the visit:** *Connect kit*, *Measure SpO2*, *Measure temp*, *Cough check*, *Get location*, with live progress. Readings can also be typed by hand.
- **8 danger-sign pictograms:** breathless, chest pain, fits, unconscious, bleeding in pregnancy, severe headache with blurred vision, severe belly pain, cannot drink or feed.
- **NEWS2-style triage** (adapted from the UK National Early Warning Score):
  - **URGENT:** any danger sign, any single severely abnormal vital, or a total score ≥ 5.
  - **MONITOR:** a total score of 3–4.
  - **ROUTINE:** a total score of 0–2.
  - **RETAKE:** a vital is missing or unreliable.
  - Children are handled conservatively. The result always lists the reasons.
- **Works offline:** cases are queued on the device and sent when the network returns. Every case has a unique ID, so a retry never creates a duplicate.
- **English, Hindi and Kannada** interface.
- **Kit console** (`/kit.html`): all sensors live on one screen with a raw message log, for bench testing and as a stage backup.
- **WhatsApp visit summary:** sent only with the patient's opt-in. It opens WhatsApp with the summary filled in (date, patient code, vitals, coughs, result in plain words, doctor advice, 108/102). The ASHA checks it and presses send. No patient name is included.

### PHC doctor dashboard
- **Live case queue** (server-sent events), sorted by urgency, with a "waiting" timer for unacknowledged urgent cases.
- **Escalation chain for URGENT cases:**
  - at once: the PHC doctor and the ANM;
  - after 5 min: the medical officer;
  - after 10 min: the ASHA is prompted to call 108.
  - The chain stops as soon as the doctor acknowledges. Alerts never contain the patient's name.
- **Acknowledge, send advice, arrange ambulance.** The ASHA's app shows the doctor's reply.
- **Per-patient trends** (SpO2, pulse, temperature), cough count, and a **map link** labelled with its source (kit GPS or phone).
- **Team management:** the doctor approves the ASHAs at their PHC.

### Patient portal
- With an activation code from their ASHA, the patient can see their own readings and the doctor's advice, and nothing else.

### Security and privacy
- **Accounts:** real accounts per role (admin, doctor, ASHA, patient), bcrypt-hashed passwords, JWT sessions, and a 15-minute lockout after 5 wrong passwords.
- **Data boundaries:** each PHC's data is isolated, and an audit log records sensitive actions.
- **No patient names are stored**: patients are identified by a code. Doctors never see patient phone numbers.
- **Consent:** consent is recorded at registration, and WhatsApp is strictly opt-in.
- **Safe defaults:** the server refuses to start without a `JWT_SECRET`, the old demo API keys are off by default, and incoming case data is validated.

---

## How it works

```
 ┌───────────── Kit (ESP32) ─────────────┐   USB (Web Serial)    ┌──────── ASHA app (Chrome) ────────┐
 │ MAX30102 · DS18B20 · INMP441 · NEO-6M │ ───── JSON lines ───▶ │ visit flow · triage · offline queue│
 │ OLED prompts · command loop           │ ◀──── commands ────── │ Kit console · WhatsApp summary     │
 └───────────────────────────────────────┘   (BLE next)          └────────────────┬───────────────────┘
                                                                                  │ HTTPS / JSON API
                                                    ┌─────────────────────────────▼──────────────────────┐
                                                    │ Server (Node.js + Express)                         │
                                                    │ accounts · re-runs triage · escalation timers      │
                                                    │ live stream (SSE) · audit log · JSON DB / MongoDB  │
                                                    └───────────────┬───────────────────────┬────────────┘
                                                                    │                       │
                                                       PHC doctor dashboard          Patient portal
```

The server **re-runs triage** on every case, so a modified client cannot downgrade an urgent case.

---

## Technology stack

| Layer | Technology |
|---|---|
| Kit firmware | ESP32 DevKit V1, **MicroPython 1.29** (`machine.I2C`, `I2S`, `UART`, `onewire`) |
| Kit ↔ app link | **Web Serial** over USB (now); **Web Bluetooth** with the same JSON (next) |
| Front end | Vanilla HTML/CSS/JavaScript, installable **PWA** with a service worker; no build step |
| Back end | **Node.js 22 + Express**, JWT auth (`jsonwebtoken`), `bcryptjs`, server-sent events |
| Database | JSON file by default; **MongoDB** adapter included (Atlas planned) |
| Triage | One rule set in Python, JavaScript and C++, checked against the same test vectors |
| Tests | Server smoke test (Node), cross-language triage vectors (Python / JS / C++) |
| Deploy (planned) | Docker + Render (HTTPS), Android app as a Trusted Web Activity |

---

## Hardware

### Parts
| Part | Role | Notes |
|---|---|---|
| ESP32 DevKit V1 | Main board | USB to the laptop (CP210x) |
| MAX30102 | SpO2 + pulse | I2C address `0x57` |
| SH1106 1.3" OLED (128×64) | Prompts and results | I2C address `0x3C` |
| DS18B20 waterproof probe | Body temperature (armpit) | 1-Wire; add a 4.7 kΩ pull-up for the final build |
| INMP441 | I2S microphone for cough counting | **3.3 V only**; L/R pin tied to GND |
| NEO-6M (u-blox, GY-GPS6MV2 board) | GPS | 9600 baud; powered from VIN (5 V); a cold fix can take minutes and needs sky view |

### Pin map
| ESP32 pin | Connects to | Bus |
|---|---|---|
| GPIO 21 | SDA: MAX30102 + OLED | I2C, 100 kHz |
| GPIO 22 | SCL: MAX30102 + OLED | I2C, 100 kHz |
| GPIO 26 | INMP441 SCK | I2S |
| GPIO 25 | INMP441 WS | I2S |
| GPIO 33 | INMP441 SD | I2S |
| GPIO 16 (RX2) | NEO-6M TX | UART2 |
| GPIO 17 (TX2) | NEO-6M RX | UART2 |
| GPIO 4 | DS18B20 DATA (yellow) | 1-Wire |
| 3V3 | VCC of all modules except the GPS | power (3.3 V) |
| VIN | NEO-6M VCC (GPS only) | power (5 V from USB) |
| GND | GND of all modules | ground |

### Wiring table
| Module | VCC | GND | Signal pins |
|---|---|---|---|
| MAX30102 | 3V3 | GND | SDA → GPIO21, SCL → GPIO22 |
| SH1106 OLED | 3V3 | GND | SDA → GPIO21, SCL → GPIO22 |
| DS18B20 (red / green / yellow) | red → 3V3 | green → GND | yellow → GPIO4 (+ 4.7 kΩ to 3V3) |
| INMP441 | 3V3 (never 5 V) | GND | SCK → GPIO26, WS → GPIO25, SD → GPIO33, L/R → GND |
| NEO-6M | **VIN** (5 V) | GND | TX → GPIO16, RX → GPIO17 |

**Bench tips:**
- Always unplug USB before moving wires.
- I2C errors (`ENODEV`, timeouts) on a breadboard usually mean a strained row or a loose jumper, so check continuity first.
- A loose GPS wire can cause a reboot loop.

**GPS power:** the NEO-6M is powered from **VIN (5 V)**. On 3V3 it fell into a reboot loop (repeated `$GPTXT` start-up messages); on VIN it is stable and gets a fix outdoors. The GY-GPS6MV2 board has its own 3.3 V regulator, so its TX line stays at 3.3 V logic and is safe for the ESP32's GPIO16. **Only the GPS goes on VIN**; every other module stays on 3V3 (the INMP441 must never get 5 V).

`hardware/pinout.md`, `hardware/BOM.csv` and `firmware/swasthlink_device/` describe the **original Arduino design** (MLX90614 + SIM800L). They are kept for reference. The current kit is the MicroPython one above.

---

## Setup and installation

### 1. Server and web app
Requirements: **Node.js 22** and Git. Use Chrome or Edge on a laptop (Web Serial needs Chrome/Edge and `localhost` or HTTPS).

```powershell
git clone https://github.com/Abhay-aps001/SwasthLink-Hackathon.git
cd SwasthLink-Hackathon/server
npm install
Copy-Item .env.example .env        # macOS/Linux: cp .env.example .env
```

Put a long random secret in `server/.env`. The server will not start without one:
```powershell
node -e "console.log(require('crypto').randomBytes(32).toString('hex'))"
```
```
JWT_SECRET=<paste the value here>
```

Create local accounts and start the server:
```powershell
npm run seed:demo     # accounts + clearly labelled DEMO cases (use `npm run seed` for accounts only)
npm start             # http://localhost:8080/login.html
```
Local test accounts are listed in [`docs/accounts.md`](docs/accounts.md). They are for local use only: never seed them on a deployed server.

Other optional settings (in `.env`): `MONGODB_URI` (use MongoDB instead of the JSON file), `PUBLIC_URL`, `DEMO_MODE=1` (shows demo buttons and a DEMO ribbon), `ESC_SCALE=0.05` (faster escalation for rehearsals), `ALERT_WEBHOOK` (POST each alert as JSON).

### 2. Kit firmware (MicroPython)
1. Flash **MicroPython 1.29** for ESP32 onto the board (see micropython.org/download/ESP32_GENERIC).
2. Copy everything in `firmware/micropython/` to the board, keeping the `lib/` folder:
   - **Thonny:** View → Files, select all files in `firmware/micropython/`, right-click → *Upload to /*.
   - **mpremote:**
     ```powershell
     pip install mpremote
     cd firmware/micropython
     mpremote connect COM5 fs cp -r boot.py main.py oled.py pulse_oximeter.py temp_probe.py gps.py inmp441.py test_mic.py lib :
     mpremote connect COM5 reset
     ```
3. On boot the kit waits 3 s (press Ctrl+C in Thonny to get the REPL), then shows **Ready** on the OLED.
4. Quick check from the laptop, without the web app:
   ```powershell
   python tools/kit_serial.py COM5 status gps spo2
   ```

**Only one program can use the kit's COM port at a time.** Close Thonny before using `kit_serial.py` or the web app, and use only one browser tab with the kit at a time.

### 3. Automatic WhatsApp (optional, Twilio sandbox)

Without these keys nothing is sent automatically. The ASHA app still has the one-tap **Send summary on WhatsApp** button, which opens WhatsApp with the summary filled in.

1. Create a Twilio account and open the WhatsApp Sandbox (Console -> Messaging -> Try it out -> Send a WhatsApp message). On a trial account, also verify the recipient's number if Twilio asks for it.
2. The recipient (the patient's phone) sends the sandbox's `join <code>` message to the sandbox number from WhatsApp.
3. Add the keys to `server/.env` (never commit it; see `server/.env.example`):
   ```
   TWILIO_ACCOUNT_SID=ACxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxx
   TWILIO_AUTH_TOKEN=your-auth-token
   TWILIO_WHATSAPP_FROM=whatsapp:+14155238886
   ```
4. Restart the server.

The server then sends the summary when the doctor sends advice, and at case creation if the ASHA ticks "send now", only for patients who opted in. Each case shows whether it was sent, or why not. Note the 24 h window: the sandbox can only send free text if the recipient messaged the sandbox number in the last 24 hours. Otherwise the case shows error 63016, and the recipient should send any message first.

---

## Usage

### Kit console (`/kit.html`)
1. Plug the kit in by USB and open `http://localhost:8080/kit.html` in Chrome.
2. Press **Connect kit** and choose the CP210x / COM port. The kit restarts and connects in about 4 seconds.
3. Use **Measure SpO2**, **Measure temp**, **Cough check** and **Get location**. Tiles update live, and the log shows every raw JSON message. **Stop** cancels a measurement.

### ASHA visit
1. Sign in as an ASHA at `/login.html`. Register a **New patient** (adult/child, sex, village, optional mobile number). Tick consent, and tick the WhatsApp opt-in only if the patient agrees.
2. **Start a visit** → choose the patient.
3. **Vitals:** press **Connect kit**, then **Measure SpO2** (finger on the sensor, keep still), **Measure temp** (probe in the armpit, 20 to 60 s), **Cough check** (quiet for 2 s, then 10 s listening) and **Get location**. Any reading can be typed by hand instead.
4. **Danger signs:** tap any that apply → **Check**.
5. **Result:** URGENT / MONITOR / ROUTINE / RETAKE with reasons → **Send**. If offline, the case waits on the device and is sent automatically later.
6. **Send summary on WhatsApp** (only for opted-in patients) opens WhatsApp Web or the app with the summary filled in. Review it and press send.

### Doctor
1. Sign in as a doctor. The dashboard shows the live queue, sorted by urgency.
2. Open a case to see vitals, coughs, reasons, trend and the map link. **Acknowledge** stops escalation. Send **advice** or arrange an **ambulance**. The ASHA sees the reply in her app.
3. Approve new ASHAs under *Team*.

### Patient
The patient activates their account with their mobile number and the activation code from their ASHA, then sees their own readings and the doctor's advice.

---

## Project structure

```
firmware/micropython/      Kit firmware (current): main.py command loop + sensor drivers + lib/
firmware/swasthlink_device/ Original Arduino firmware (reference; its triage header is used in tests)
server/
  server.js                API: accounts, patients, cases, escalation, live stream, stats, audit
  auth.js, db.js           Passwords/JWT/rate limit; JSON-file and MongoDB storage
  scripts/seed.js          Local test accounts and demo data
  public/                  Web app (PWA)
    worker.html            ASHA app        doctor.html   PHC dashboard
    kit.html               Kit console     patient.html  Patient portal
    admin.html, login.html
    js/core.js             API client, USB kit (Web Serial), Bluetooth, offline queue
    js/i18n.js             English / Hindi / Kannada
    triage.js              Triage rules (shared by browser and server)
triage/triage.py           Reference triage in Python
tests/                     Server smoke test + cross-language triage vectors
tools/kit_serial.py        Talk to the kit from the command line
docs/                      Triage rules, accounts, privacy, known limits, validation protocol
hardware/                  Original BOM/pinout (Arduino design, reference)
```

---

## Testing

Run both suites before every commit and demo:

```powershell
cd server; npm test; cd ..     # server smoke test: auth, roles, PHC isolation, idempotent retries, escalation
sh tests/run_all.sh            # the same 20 triage vectors through Python, JavaScript and C++
```

The triage suite needs Python 3, Node and g++ (on Windows, run it from Git Bash). Sensor checks on real hardware use `tools/kit_serial.py` (see [Kit firmware](#2-kit-firmware-micropython)). The accuracy plan against a reference pulse oximeter is in [`docs/validation_protocol.md`](docs/validation_protocol.md).

---

## Roadmap and limits

**Next:**
- Bluetooth link (same JSON).
- MongoDB Atlas, and HTTPS deployment on Render.
- Android app (Trusted Web Activity).
- SOS SMS to saved emergency contacts.
- Prescriptions and follow-up dates.
- Nearest suitable facility (oxygen / FRU / paediatrics).
- Doctor case map.
- Further hardening: helmet/CSP, encrypted offline queue, password reset, consent and delete-on-request (DPDP Rules 2025).

**Later:** server-sent SMS (needs DLT registration), WhatsApp Business API templates, ABHA/ABDM integration, AI cough analysis, a 4G module.

**Limits (please read):**
- SwasthLink is a **screening aid**. It does not diagnose, and its triage rules have not been clinically validated or certified. When in doubt, call the doctor or 108.
- The MAX30102 is a wellness-grade sensor. Motion, cold fingers, ambient light and skin tone affect SpO2. The kit refuses unstable readings, but accuracy must be checked against a certified oximeter ([`docs/validation_protocol.md`](docs/validation_protocol.md)).
- Armpit temperature reads lower than core temperature and needs time to settle. The 60 s estimate is a prediction; with the probe's 0.0625 °C steps it can be off by a few tenths of a degree.
- Cough counting detects loud sound bursts. It does not tell a cough from other noises, and it does not analyse the cough.
- The GPS needs open sky; indoors the phone's location is used.
- Hindi and Kannada strings need review by native speakers, ideally ASHAs.
- See [`docs/known_limits.md`](docs/known_limits.md) and [`docs/triage_rules.md`](docs/triage_rules.md).

Status: a working, secure **prototype / pilot**, not a certified medical device.

---

## Credits

- **Original platform:** server, web app, triage rules, tests, docs, CAD and the first Arduino firmware by **Ananya K N**, in the original repository: [github.com/ananya-kn/Swasth-Link](https://github.com/ananya-kn/Swasth-Link).
- **Team SwasthLink:** MicroPython kit firmware, sensor bring-up, USB kit integration, Kit console, WhatsApp summary and security hardening by **[Abhay-aps001](https://github.com/Abhay-aps001)** and the team.
- Triage scoring adapted from the Royal College of Physicians' **NEWS2**, with conservative rules for children.
- Parts of the code were written with AI assistance (Claude), then reviewed, tested and extended by the team on real hardware.
