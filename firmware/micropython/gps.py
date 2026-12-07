# gps.py - NEO-6M on UART2 (RX=GPIO16, TX=GPIO17, 9600 baud).
# readline() returns broken half-lines on this board, so we read raw bytes with any()/read()
# and split lines ourselves.
from machine import UART
import time


class GPS:
    def __init__(self, uart_id=2, rx=16, tx=17):
        self.uart = UART(uart_id, baudrate=9600, rx=rx, tx=tx, rxbuf=1024)
        self.buf = b''
        self.lat = None
        self.lon = None
        self.fix = False
        self.sats = 0
        self.last_fix_ms = None

    @staticmethod
    def _dec(raw, hemi):
        if not raw:
            return None
        d = raw.index('.')
        v = int(raw[:d - 2]) + float(raw[d - 2:]) / 60
        return -v if hemi in ('S', 'W') else v

    def _parse(self, s):
        # $GPGGA / $GNGGA: time,lat,N,lon,E,quality,sats,...
        if s[3:6] != 'GGA':
            return
        f = s.split(',')
        if len(f) < 8:
            return
        try:
            self.sats = int(f[7]) if f[7] else 0
        except ValueError:
            self.sats = 0
        if f[6] in ('', '0'):
            self.fix = False
            return
        try:
            self.lat = self._dec(f[2], f[3])
            self.lon = self._dec(f[4], f[5])
            self.fix = self.lat is not None and self.lon is not None
            if self.fix:
                self.last_fix_ms = time.ticks_ms()
        except (ValueError, IndexError):
            self.fix = False

    def update(self):
        """Call often. Drains the UART and updates the latest fix. Returns (fix, lat, lon, sats)."""
        n = self.uart.any()
        if n:
            data = self.uart.read(n)
            if data:
                self.buf += data
                if len(self.buf) > 2048:          # garbage with no newlines: drop it
                    self.buf = self.buf[-512:]
                while b'\n' in self.buf:
                    line, self.buf = self.buf.split(b'\n', 1)
                    try:
                        s = line.decode('ascii').strip()
                    except Exception:
                        continue
                    if s.startswith('$'):
                        self._parse(s)
        return self.fix, self.lat, self.lon, self.sats


# ---- Test: runs only when you press F5 on this file, not when the firmware imports it ----
if __name__ == "__main__":
    gps = GPS()
    last = time.ticks_ms()
    try:
        while True:
            gps.update()
            if time.ticks_diff(time.ticks_ms(), last) >= 1000:
                last = time.ticks_ms()
                if gps.fix:
                    print("Lat: %.6f  Lon: %.6f  sats: %d" % (gps.lat, gps.lon, gps.sats))
                else:
                    print("Waiting for fix... sats:", gps.sats)
            time.sleep_ms(50)
    except KeyboardInterrupt:
        print("stopped")
