"""Range and nominal array coordinates from device-order FMCW IQ."""
from dataclasses import dataclass
import math

import numpy as np

C = 299_792_458.0
TX_X_MM = 2.3400
RX_Y_MM = 2.3400
SAMPLES = 256
WINDOW = np.hanning(SAMPLES)


@dataclass(frozen=True)
class Profile:
    digest: str
    sample_hz: float
    start_hz: float
    bandwidth_hz: float
    slope_hz_s: float
    frame_hz: float

    @classmethod
    def from_frame(cls, frame):
        from re import fullmatch

        rf = frame["rf_profile"]
        version = frame["radar_config_version"]
        if rf["source"] != "active_readback" or version != "acf1-sha256:" + rf["sha256"]:
            raise ValueError("RF configuration is unverified")
        if not fullmatch(r"[0-9a-f]{64}", rf["sha256"]):
            raise ValueError("Invalid configuration digest")
        keys = ("sample_hz", "start_hz", "bandwidth_hz", "slope_hz_s", "frame_hz")
        limits = ((1e4, 20e6), (50e9, 70e9), (1e6, 20e9), (1e10, 1e15), (1, 200))
        values = [rf[key] for key in keys]
        if any(type(v) not in (int, float) or not low <= v <= high
               for v, (low, high) in zip(values, limits)):
            raise ValueError("Unsupported RF configuration")
        if (rf["rx_mask"], rf["tx_mask"], rf["mimo"], rf["first_tx"]) != (3, 3, 1, 0):
            raise ValueError("Unsupported antenna mapping")
        return cls(rf["sha256"], *values)

    @property
    def range_bin_m(self):
        return C * self.sample_hz / (2 * self.slope_hz_s * SAMPLES)

    @property
    def centre_hz(self):
        return self.start_hz + self.bandwidth_hz / 2


def spectrum(raw):
    if len(raw) != 4096:
        raise ValueError("Expected 4096 bytes of [rx, chirp, sample, iq] int16 LE")
    pair = np.frombuffer(raw, dtype="<i2").reshape(2, 2, SAMPLES, 2)
    signal = pair[..., 0] + 1j * pair[..., 1]
    signal -= signal.mean(axis=-1, keepdims=True)
    bins = np.fft.fft(signal * WINDOW)[..., :SAMPLES // 2] / WINDOW.sum()
    return bins, np.mean(np.abs(bins) ** 2, axis=(0, 1))


def peaks(power):
    threshold = max(1.0, float(np.median(power[3:]))) * 8
    return sorted((k for k in range(3, len(power) - 1) if
                   power[k] > max(threshold, power[k - 1]) and power[k] >= power[k + 1]),
                  key=lambda k: power[k], reverse=True)[:8]


def estimate(bins, power, profile):
    wave_m = C / profile.centre_hz
    points = []
    for k in peaks(power):
        sample = bins[:, :, k]
        # Drawing coordinates use TX0 − TX1 on X and RX1 − RX0 on Y.
        differences = (sample[:, 1].conj() * sample[:, 0], sample[0, :].conj() * sample[1, :])
        magnitudes = [float(abs(pair).sum()) for pair in differences]
        coherent = all(m > 0 and abs(pair.sum()) / m >= .8
                       for pair, m in zip(differences, magnitudes))
        dx, dy = (float(np.angle(pair.sum())) * wave_m / (2 * math.pi * distance / 1000)
                  for pair, distance in zip(differences, (TX_X_MM, RX_Y_MM)))
        # Reject ambiguous baselines and directions outside the unit disk.
        xyz = None
        radius = profile.range_bin_m * k
        if coherent and 2 * max(TX_X_MM, RX_Y_MM) / 1000 <= wave_m and dx*dx + dy*dy <= 1:
            xyz = [radius * dx, radius * dy, radius * math.sqrt(1 - dx*dx - dy*dy)]
        points.append({"range_m": radius, "xyz_m": xyz, "level_db": float(10*np.log10(power[k]))})
    return points


class PhaseTrace:
    """Unwrap a single RX0/TX0 range bin in each continuous IQ segment."""
    def __init__(self):
        self.reset()

    def reset(self):
        self.bin = self.angle = self.origin_us = self.previous_us = None
        self.phase = 0.0

    def update(self, bins, power, timestamp_us, frame_hz):
        if self.previous_us is not None and not 0 < timestamp_us - self.previous_us <= 1.8e6 / frame_hz:
            self.reset()
        if self.bin is None:
            candidates = peaks(power)
            if not candidates:
                return None
            self.bin = candidates[0]
            self.origin_us = timestamp_us
        channel = bins[0, 0]
        if abs(channel[self.bin]) ** 2 <= max(1.0, float(np.median(abs(channel[3:]) ** 2))) * 8:
            self.reset()
            return None
        angle = float(np.angle(channel[self.bin]))
        if self.angle is not None:
            self.phase += math.remainder(angle - self.angle, 2*math.pi)
        self.angle, self.previous_us = angle, timestamp_us
        return [(timestamp_us - self.origin_us) / 1e6, self.phase]
