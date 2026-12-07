
from max30102 import MAX30102
from max30102.circular_buffer import CircularBuffer
import math

class PulseOximeter:

    def __init__(self, i2c):

        self.sensor = MAX30102(i2c=i2c)

        # The driver's default queue holds only 4 samples (80 ms at 50 Hz). Any slower loop
        # (an OLED redraw takes ~100 ms) silently drops samples and BPM reads ~2x too high.
        # 32 = the chip's own FIFO depth (0.64 s), so nothing is lost if we poll at least that often.
        self.sensor.sense.red = CircularBuffer(32)
        self.sensor.sense.IR = CircularBuffer(32)

        self.sensor.setup_sensor(
            led_mode=2,
            adc_range=16384,
            sample_rate=400,
            sample_avg=8,
            pulse_width=411
        )

        self.sample_rate = self.sensor.get_acquisition_frequency()

        self.window_seconds = 4
        self.window_size = int(
            self.sample_rate * self.window_seconds
        )

        self.update_interval = 25
        self.min_ir_value = 10000

        self.red_buffer = []
        self.ir_buffer = []

        self.sample_count = 0

        self.last_bpm = None
        self.last_spo2 = None
        self.finger = False
        self.updated = False   # True right after read_values() computed a fresh pair

    def calculate_bpm(self, ir_data):

        if len(ir_data) < self.window_size:
            return None

        mean_value = sum(ir_data) / len(ir_data)

        signal = [
            value - mean_value
            for value in ir_data
        ]

        signal_max = max(signal)
        signal_min = min(signal)

        amplitude = signal_max - signal_min

        if amplitude < 100:
            return None

        threshold = signal_min + (0.65 * amplitude)

        peaks = []

        for i in range(1, len(signal) - 1):

            if (
                signal[i] > signal[i - 1]
                and signal[i] > signal[i + 1]
                and signal[i] > threshold
            ):

                if not peaks:
                    peaks.append(i)

                elif i - peaks[-1] >= int(
                    self.sample_rate * 0.35
                ):
                    peaks.append(i)

        if len(peaks) < 2:
            return None

        intervals = []

        for i in range(1, len(peaks)):
            intervals.append(
                peaks[i] - peaks[i - 1]
            )

        intervals.sort()

        median_interval = intervals[
            len(intervals) // 2
        ]

        if median_interval <= 0:
            return None

        bpm = (
            60 * self.sample_rate
        ) / median_interval

        if bpm < 40 or bpm > 200:
            return None

        return round(bpm, 1)

    def calculate_spo2(self, red_data, ir_data):

        if len(red_data) < self.window_size:
            return None

        red_dc = sum(red_data) / len(red_data)
        ir_dc = sum(ir_data) / len(ir_data)

        if red_dc <= 0 or ir_dc <= 0:
            return None

        red_ac = math.sqrt(
            sum((x - red_dc) ** 2 for x in red_data)
            / len(red_data)
        )

        ir_ac = math.sqrt(
            sum((x - ir_dc) ** 2 for x in ir_data)
            / len(ir_data)
        )

        if red_ac <= 0 or ir_ac <= 0:
            return None

        ratio = (
            (red_ac / red_dc) /
            (ir_ac / ir_dc)
        )

        spo2 = (
            -45.060 * ratio * ratio
            + 30.354 * ratio
            + 94.845
        )

        if spo2 < 70 or spo2 > 100:
            return None

        return round(spo2, 1)

    def read_values(self):

        self.sensor.check()

        while self.sensor.available():

            red_value = self.sensor.pop_red_from_storage()
            ir_value = self.sensor.pop_ir_from_storage()

            self.red_buffer.append(red_value)
            self.ir_buffer.append(ir_value)

            if len(self.red_buffer) > self.window_size:
                self.red_buffer.pop(0)
                self.ir_buffer.pop(0)

            self.sample_count += 1

        if (
            len(self.ir_buffer) == self.window_size
            and self.sample_count >= self.update_interval
        ):

            self.sample_count = 0
            self.updated = True

            average_ir = (
                sum(self.ir_buffer) /
                len(self.ir_buffer)
            )

            self.finger = average_ir >= self.min_ir_value

            if not self.finger:

                self.last_bpm = None
                self.last_spo2 = None

            else:

                bpm = self.calculate_bpm(
                    self.ir_buffer
                )

                spo2 = self.calculate_spo2(
                    self.red_buffer,
                    self.ir_buffer
                )

                if bpm is not None:
                    self.last_bpm = bpm

                if spo2 is not None:
                    self.last_spo2 = spo2

        return self.last_bpm, self.last_spo2
