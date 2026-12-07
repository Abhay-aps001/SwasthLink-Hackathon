
from inmp441 import INMP441
import time

# Manual test only (was main.py). Run with F5 in Thonny.
mic = INMP441(fft=True)

print("----------------------------------------")
print("       INMP441 AUDIO ANALYSIS")
print("----------------------------------------")
print("Sampling Rate:", mic.rate, "Hz")
print("Samples:", mic.samples)
print("FFT Resolution:", mic.rate / mic.samples, "Hz")
print("----------------------------------------")

try:

    # Discard initial audio buffers
    for i in range(3):
        mic.read_audio()

    while True:

        data = mic.read_audio()

        print("----------------------------------------")

        print("RMS:", int(data["rms"]))

        print("Peak:", int(data["peak"]))

        print("ZCR:", round(data["zcr"], 4))

        print(
            "ZCR per second:",
            int(data["zcr_per_second"])
        )

        print(
            "Dominant Frequency:",
            round(data["dominant_frequency"], 2),
            "Hz"
        )

        print("----------------------------------------")

        time.sleep_ms(100)

except KeyboardInterrupt:

    print("Audio monitoring stopped")

finally:

    mic.deinit()
