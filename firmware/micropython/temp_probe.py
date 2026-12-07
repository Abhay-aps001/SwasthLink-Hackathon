# temp_probe.py - DS18B20 contact temperature probe on GPIO4 (1-Wire)
import onewire, ds18x20, time
from machine import Pin

class TempProbe:
    def __init__(self, pin=4):
        self.ds = ds18x20.DS18X20(onewire.OneWire(Pin(pin)))
        self.roms = self.ds.scan()

    def present(self):
        return len(self.roms) > 0

    def read_c(self):
        """One reading in C, or None if the sensor is missing or the reading is invalid."""
        if not self.roms:
            self.roms = self.ds.scan()
            if not self.roms:
                return None
        try:
            self.ds.convert_temp()
            time.sleep_ms(750)
            t = self.ds.read_temp(self.roms[0])
        except Exception:
            return None
        if t is None or t == 85.0 or t < -50 or t > 60:
            return None          # 85.0 = power-on default, not a real reading
        return round(t, 2)

    def read_stable(self, timeout_s=180, window=5, tol=0.1):
        """For armpit use: wait until the temperature stops rising.
        Returns the settled value, or the last reading if it times out."""
        hist = []
        t0 = time.time()
        while time.time() - t0 < timeout_s:
            t = self.read_c()
            if t is not None:
                hist = (hist + [t])[-window:]
                if len(hist) == window and max(hist) - min(hist) <= tol and t > 30:
                    return t
        return hist[-1] if hist else None


# ---- Test: runs only when you press F5 on this file, not when the firmware imports it ----
if __name__ == "__main__":
    p = TempProbe()
    print("sensor found:", p.present())
    try:
        while True:
            print("Temp:", p.read_c(), "C")
            time.sleep(1)
    except KeyboardInterrupt:
        print("stopped")