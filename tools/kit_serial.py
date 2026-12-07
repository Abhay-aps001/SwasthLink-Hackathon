"""Talk to the SwasthLink kit over USB the same way the browser does (Web Serial).

Usage:  python tools/kit_serial.py COM5 ping status gps spo2
Each command is sent as one line; JSON lines from the kit are printed until the command's final message.
Close Thonny first (only one program can hold the COM port).
"""
import json, sys, time
import serial

FINAL = {"ping": "pong", "status": "hello", "gps": "gps", "spo2": "spo2", "temp": "temp",
         "cough": "cough", "reading": "reading", "stop": "stopped"}
TIMEOUT = {"spo2": 40, "temp": 130, "cough": 25}


def main():
    port, cmds = sys.argv[1], sys.argv[2:] or ["ping"]
    s = serial.Serial(port, 115200, timeout=0.2)
    # Opening the port resets the ESP32 (CP210x on Windows), so wait for its "hello" first.
    end, buf = time.time() + 8, b""
    while time.time() < end and b'"hello"' not in buf:
        buf += s.read(256)
    print("   kit ready" if b'"hello"' in buf else "   (no hello seen; sending anyway)")
    for cmd in cmds:
        print(">>", cmd)
        s.write((cmd + "\n").encode())
        end = time.time() + TIMEOUT.get(cmd, 5)
        buf = b""
        done = False
        while time.time() < end and not done:
            buf += s.read(256)
            while b"\n" in buf:
                line, buf = buf.split(b"\n", 1)
                text = line.decode(errors="replace").strip()
                if not text:
                    continue
                try:
                    msg = json.loads(text)
                except ValueError:
                    print("   (non-JSON)", text)
                    continue
                print("  ", json.dumps(msg))
                if msg.get("type") in (FINAL.get(cmd), "error"):
                    done = True
        if not done:
            print("   !! no final message within", TIMEOUT.get(cmd, 5), "s")
    s.close()


if __name__ == "__main__":
    main()
