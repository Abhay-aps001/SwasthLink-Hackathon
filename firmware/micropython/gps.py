from machine import UART
import time

# ---------- GPS (NEO-6M on UART2: RX=GPIO16, TX=GPIO17) ----------
class GPS:
    def __init__(self, uart_id=2, rx=16, tx=17):
        self.uart = UART(uart_id, baudrate=9600, rx=rx, tx=tx)
        self.lat = None
        self.lon = None
        self.fix = False

    @staticmethod
    def _dec(raw, hemi):
        if not raw:
            return None
        d = raw.index('.')
        v = int(raw[:d - 2]) + float(raw[d - 2:]) / 60
        return -v if hemi in ('S', 'W') else v

    def update(self):
        """Call often. Drains the buffer and updates the latest fix."""
        while self.uart.any():
            line = self.uart.readline()
            if not line:
                continue
            try:
                s = line.decode('ascii').strip()
            except:
                continue
            if s[3:6] != 'GGA':
                continue
            f = s.split(',')
            if len(f) < 7 or f[6] in ('', '0'):
                self.fix = False
                continue
            try:
                self.lat = self._dec(f[2], f[3])
                self.lon = self._dec(f[4], f[5])
                self.fix = True
            except:
                self.fix = False


# ---------- Main ----------
gps = GPS()
last_print = time.ticks_ms()

while True:
    gps.update()

    # print once per second
    if time.ticks_diff(time.ticks_ms(), last_print) >= 1000:
        last_print = time.ticks_ms()
        if gps.fix:
            print("Lat: %.6f  Lon: %.6f" % (gps.lat, gps.lon))
        else:
            print("Waiting for fix...")

    time.sleep_ms(50)