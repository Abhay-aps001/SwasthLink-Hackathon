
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

        self.oled.text("SwasthLink", 24, 8)
        self.oled.hline(0, 22, 128, 1)
        self.oled.text("Initializing...", 12, 36)

        self.oled.show()

    def display_values(self, bpm, spo2, finger_present):

        current = (bpm, spo2, finger_present)

        if current == self.last_display:
            return

        self.last_display = current

        self.oled.fill(0)

        self.oled.text("SwasthLink", 24, 0)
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

    def show_lines(self, lines, title="SwasthLink"):
        """Generic prompt screen: title bar + up to 5 lines of 16 chars."""
        self.last_display = None
        self.oled.fill(0)
        self.oled.text(title[:16], max(0, (128 - 8 * len(title[:16])) // 2), 0)
        self.oled.hline(0, 11, 128, 1)
        for i, line in enumerate(lines[:5]):
            self.oled.text(str(line)[:16], 0, 15 + i * 10)
        self.oled.show()
