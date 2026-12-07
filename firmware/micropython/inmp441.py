
from machine import I2S, Pin
import array
import math


class INMP441:

    def __init__(
        self,
        sck=26,
        ws=25,
        sd=33,
        rate=16000,
        samples=512
    ):

        self.rate = rate
        self.samples = samples

        self.buffer = array.array('i', [0] * samples)

        self.audio = I2S(
            0,
            sck=Pin(sck),
            ws=Pin(ws),
            sd=Pin(sd),
            mode=I2S.RX,
            bits=32,
            format=I2S.MONO,
            rate=rate,
            ibuf=16384
        )

    # ---------------------------------
    # SOFTWARE FFT
    # ---------------------------------

    def calculate_fft(self, signal):

        n = len(signal)

        real = signal[:]
        imag = [0.0] * n

        # Bit reversal
        j = 0

        for i in range(1, n):

            bit = n >> 1

            while j & bit:
                j ^= bit
                bit >>= 1

            j ^= bit

            if i < j:
                real[i], real[j] = real[j], real[i]

        # FFT calculation
        size = 2

        while size <= n:

            half = size // 2
            angle = -2.0 * math.pi / size

            for start in range(0, n, size):

                for k in range(half):

                    wr = math.cos(angle * k)
                    wi = math.sin(angle * k)

                    even = start + k
                    odd = even + half

                    tr = wr * real[odd] - wi * imag[odd]
                    ti = wr * imag[odd] + wi * real[odd]

                    real[odd] = real[even] - tr
                    imag[odd] = imag[even] - ti

                    real[even] += tr
                    imag[even] += ti

            size *= 2

        # Find dominant frequency
        max_magnitude = 0
        dominant_frequency = 0

        for i in range(1, n // 2):

            magnitude = math.sqrt(
                real[i] * real[i] +
                imag[i] * imag[i]
            )

            if magnitude > max_magnitude:

                max_magnitude = magnitude

                dominant_frequency = (
                    i * self.rate / n
                )

        return dominant_frequency, max_magnitude

    # ---------------------------------
    # AUDIO FEATURE EXTRACTION
    # ---------------------------------

    def read_audio(self):

        self.audio.readinto(self.buffer)

        # Convert 32-bit I2S samples.
        # Assumes 24-bit microphone data is
        # left-aligned in the 32-bit slot.

        values = [sample >> 8 for sample in self.buffer]

        mean = sum(values) / self.samples

        signal = [
            sample - mean for sample in values
        ]

        # RMS and peak
        total = 0
        peak = 0

        for sample in signal:

            total += sample * sample

            amplitude = abs(sample)

            if amplitude > peak:
                peak = amplitude

        rms = math.sqrt(total / self.samples)

        # Zero Crossing Rate
        crossings = 0

        for i in range(1, self.samples):

            if (
                (signal[i] >= 0 and signal[i - 1] < 0) or
                (signal[i] < 0 and signal[i - 1] >= 0)
            ):
                crossings += 1

        zcr = crossings / (self.samples - 1)

        zcr_per_second = (
            crossings * self.rate / (self.samples - 1)
        )

        # Hann window before FFT
        windowed_signal = []

        for i in range(self.samples):

            window = (
                0.5 -
                0.5 * math.cos(
                    2 * math.pi * i / (self.samples - 1)
                )
            )

            windowed_signal.append(signal[i] * window)

        dominant_frequency, fft_peak = self.calculate_fft(
            windowed_signal
        )

        return {
            "rms": rms,
            "peak": peak,
            "dc": mean,
            "zcr": zcr,
            "zcr_per_second": zcr_per_second,
            "dominant_frequency": dominant_frequency,
            "fft_peak": fft_peak
        }

    def deinit(self):
        self.audio.deinit()
