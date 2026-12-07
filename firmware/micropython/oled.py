
import sh1106

class OLEDDisplay:

    def __init__(self, i2c):

        self.oled = sh1106.SH1106_I2C(
            128, 64, i2c
        )

        self.last_display = None

        self.clear()
        self.show_startup()

    def clear(self):

        self.oled.fill(0)
        self.oled.show()

    def show_startup(self):

        self.oled.fill(0)

        self.oled.text("HEALTH MONITOR", 8, 8)
        self.oled.hline(0, 22, 128, 1)
        self.oled.text("Initializing...", 12, 36)

        self.oled.show()

    def display_values(self, bpm, spo2, finger_present):

        current = (bpm, spo2, finger_present)

        if current == self.last_display:
            return

        self.last_display = current

        self.oled.fill(0)

        self.oled.text("HEALTH MONITOR", 8, 0)
        self.oled.hline(0, 13, 128, 1)

        if not finger_present:

            self.oled.text("Place finger on", 8, 25)
            self.oled.text("MAX30102 sensor", 8, 39)

        else:

            self.oled.text("HEART", 5, 19)

            bpm_text = (
                "{} BPM".format(int(bpm))
                if bpm is not None
                else "-- BPM"
            )

            self.oled.text(bpm_text, 78, 19)

            self.oled.text("SpO2", 5, 43)

            spo2_text = (
                "{} %".format(int(spo2))
                if spo2 is not None
                else "-- %"
            )

            self.oled.text(spo2_text, 78, 43)

        self.oled.hline(0, 58, 128, 1)

        self.oled.show()
