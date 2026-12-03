"""Local OpenRadar FMCW range FFT and VMD comparison on verified IQ.

File version: 0.5.5
"""

from collections import deque
from dataclasses import dataclass
from threading import Event, Lock, Thread

import numpy as np

from .vendor import openradar_range
from .vendor.vmd import VMD

ALGORITHM = "OpenRadar FMCW + VMD"
WINDOW_SECONDS = 24.0
ANALYSIS_STEP_US = 400_000
SETTLE_SECONDS = .45
CHANNELS = {"respiration": (.12, .55), "heartbeat": (.8, 2.3)}
LIGHT_SPEED_M_S = 299_792_458.0


@dataclass(frozen=True)
class Calibration:
    identity: tuple[str, str]
    sample_count: int
    sample_hz: float
    slope_hz_s: float
    centre_hz: float
    frame_hz: float

    @classmethod
    def from_manager(cls, raw):
        if not isinstance(raw, dict) or raw.get("source") != "active_readback":
            return None
        calibration_id = raw.get("acf1_sha256")
        revision = raw.get("active_revision")
        count = raw.get("adc_samples_per_chirp")
        values = [raw.get(name) for name in (
            "adc_sample_rate_hz", "chirp_slope_hz_s", "center_frequency_hz", "frame_rate_hz"
        )]
        if (
            not isinstance(calibration_id, str)
            or type(revision) not in (int, str)
            or len(calibration_id) != 64
            or any(ch not in "0123456789abcdef" for ch in calibration_id)
            or type(count) is not int or not 1 <= count <= 4096
            or any(type(v) not in (int, float) or not 0 < v < 1e17 for v in values)
            or not 5 <= values[-1] <= 100
        ):
            return None
        return cls((calibration_id, str(revision)), count, *values)


@dataclass(frozen=True)
class CalibrationWindow:
    profile: Calibration
    start_us: int
    through_us: int
    through_packet: int

    @classmethod
    def from_manager(cls, response):
        profile = Calibration.from_manager(response | {"source": "active_readback"})
        start, through, packet = (response.get(key) for key in (
            "valid_from_device_time_us", "through_device_time_us", "through_packet_index"
        ))
        if (
            profile is None
            or not all(isinstance(v, str) and v.isascii() and v.isdecimal() and len(v) <= 20
                       for v in (start, through))
            or type(packet) is not int
            or not 0 <= packet < 2**32
            or not 0 <= int(start) <= int(through) < 2**53
        ):
            return None
        return cls(profile, int(start), int(through), packet)



def estimate_rate(band, sample_period, limits, respiratory_hz=None):
    """Locate a supported period in the locally reconstructed displacement."""

    values = band - np.mean(band)
    nfft = 1 << (len(values) * 8 - 1).bit_length()
    hz = np.fft.rfftfreq(nfft, sample_period)
    powers = np.abs(np.fft.rfft(values * np.hanning(len(values)), nfft)) ** 2
    low, high = limits
    selected = np.flatnonzero((hz >= low) & (hz <= high))
    if not selected.size or powers[selected].max() <= 1e-12:
        return None, "weak_periodicity"

    maximum = float(powers[selected].max())
    floor = float(np.median(powers[selected]))
    # The slower respiratory band has fewer independent spectral bins in a
    # 24-second window. Require periodicity for both bands and a higher
    # peak-to-background ratio in the broader cardiac band.
    prominence = 3.5 if high < .6 else 5
    threshold = max(prominence * floor, .25 * maximum)
    peaks = selected[(powers[selected] >= powers[selected - 1])
                     & (powers[selected] >= powers[selected + 1])
                     & (powers[selected] >= threshold)]
    if not peaks.size:
        return None, "weak_periodicity"

    harmonic = False
    resolution = max(.025, 1 / (len(values) * sample_period))
    for index in sorted(peaks, key=lambda i: powers[i], reverse=True):
        frequency = float(hz[index])
        period_samples = round(1 / (frequency * sample_period))
        if not 0 < period_samples < len(values) // 2:
            continue
        leading, trailing = values[:-period_samples], values[period_samples:]
        energy = np.linalg.norm(leading) * np.linalg.norm(trailing)
        if not energy or np.dot(leading, trailing) / energy < .34:
            continue
        if respiratory_hz is not None:
            multiple = round(frequency / respiratory_hz)
            if multiple >= 2 and abs(frequency - multiple * respiratory_hz) <= resolution:
                harmonic = True
                continue
        return 60 * frequency, "estimated"
    return None, "respiration_overlap" if harmonic else "weak_periodicity"


@dataclass(frozen=True)
class EchoTarget:
    bin_index: int
    receiver_indices: tuple[int, ...]
    distance_m: float


def select_echo(adc, relative_s, profile):
    """Rank periodic chest-motion echoes in the calibrated range gate."""

    adc = adc - adc.mean(axis=-1, keepdims=True)
    cube = openradar_range.range_processing(adc * np.hanning(profile.sample_count))
    step = openradar_range.range_resolution(
        profile.sample_count, profile.sample_hz / 1000, profile.slope_hz_s / 1e12
    )
    distance = np.arange(profile.sample_count // 2) * step
    bins = np.flatnonzero((distance >= .35) & (distance <= 2.5))
    if not bins.size:
        raise ValueError("empty calibrated range gate")
    selected = cube[:, :, bins]
    power = np.median(np.abs(selected)**2, axis=0)
    top = float(power.max())
    if top <= 0:
        raise ValueError("no echo in calibrated range gate")
    floor = np.median(np.abs(cube[:, :, :profile.sample_count // 2])**2, axis=(0, 2))
    usable = power >= np.maximum(floor[:, None] * 4, .015 * top)

    phase = np.unwrap(np.angle(selected), axis=0)
    phase -= phase.mean(axis=0)
    t = relative_s - relative_s.mean()
    trend = np.tensordot(t, phase, axes=(0, 0)) / float(t @ t)
    de_trended = phase - t[:, None, None] * trend
    spectrum = np.abs(np.fft.rfft(de_trended * np.hanning(len(t))[:, None, None], axis=0))**2
    hz = np.fft.rfftfreq(len(t), d=float(np.median(np.diff(relative_s))))
    vital_bins = (
        ((hz >= CHANNELS["respiration"][0]) & (hz <= CHANNELS["respiration"][1]))
        | ((hz >= CHANNELS["heartbeat"][0]) & (hz <= CHANNELS["heartbeat"][1]))
    )
    vital_energy = spectrum[vital_bins].sum(axis=0)
    total = spectrum.sum(axis=0)
    # Static reflectors can be very strong. Require actual periodic phase
    # energy and use echo power only as a weight among usable channels.
    quality = np.divide(vital_energy, total, out=np.zeros_like(total), where=total > 0)
    score = np.where(usable, np.sqrt(power / top) * np.sqrt(vital_energy) * quality, 0)
    best_rx, offset = np.unravel_index(np.argmax(score), score.shape)
    if not score[best_rx, offset] > 0:
        raise ValueError("no periodic echo inside the calibrated gate")
    peak = int(bins[offset])
    receivers = [int(best_rx)]
    best = de_trended[:, best_rx, offset]
    for other in range(adc.shape[1]):
        if other == best_rx or score[other, offset] < .25 * score[best_rx, offset]:
            continue
        candidate = de_trended[:, other, offset]
        power_pair = np.linalg.norm(best) * np.linalg.norm(candidate)
        if power_pair and float(best @ candidate) / power_pair >= .65:
            receivers.append(other)
    # Compare and combine simultaneous RX phases within the same chirp slot
    # after removing per-RX offsets. Never mix different TX chirps.
    weights = score[receivers, offset]
    motion_phase = np.average(phase[:, receivers, offset], axis=1, weights=weights)
    return motion_phase, EchoTarget(peak, tuple(sorted(receivers)), float(distance[peak]))

def vital_bands(rows, profile):
    """Estimate local displacement bands from one gap-free device-time window."""

    timestamp = np.fromiter((row[0] for row in rows), dtype=np.int64)
    # Wire IQ v1 is [rx, chirp, sample, iq]. Read simultaneous receivers
    # for the first payload chirp without assigning a TX or time offset.
    pairs = np.stack([
        np.frombuffer(row[1], dtype="<i2").reshape(2, 2, profile.sample_count, 2)[:, 0]
        for row in rows
    ])
    adc = pairs[..., 0] + 1j * pairs[..., 1]
    relative = (timestamp - timestamp[0]) / 1e6
    phase, target = select_echo(adc, relative, profile)
    displacement_mm = phase * 1000 * LIGHT_SPEED_M_S / (4 * np.pi * profile.centre_hz)
    sample_period = float(np.median(np.diff(relative)))
    ticks = np.arange(0., relative[-1], sample_period)
    ticks = ticks[:len(ticks) - len(ticks) % 2]
    signal = np.interp(ticks, relative, displacement_mm)
    if not np.std(signal) > 1e-8:
        raise ValueError("no measurable motion")
    modes, _, omega = VMD(signal, 14000, 0, 4, False, 1, 1e-7)
    centres = omega[-1] / sample_period

    # Determine respiratory harmonic locations independently of VMD's
    # near-edge bias in the reconstructed low-frequency waveform.
    respiration_reference, _ = estimate_rate(signal, sample_period, CHANNELS["respiration"])
    output = {}
    frequencies = np.fft.rfftfreq(len(signal), sample_period)
    usable = (relative >= SETTLE_SECONDS) & (relative <= ticks[-1] - SETTLE_SECONDS)
    for name, limits in CHANNELS.items():
        low, high = limits
        slots = np.flatnonzero((centres >= low) & (centres <= high))
        if slots.size:
            index = int(slots[np.argmax(np.std(modes[slots], axis=1))])
            candidate = modes[index]
        else:
            candidate = np.sum(modes, axis=0)
        spectrum = np.fft.rfft(candidate)
        spectrum[(frequencies < low) | (frequencies > high)] = 0
        band = np.fft.irfft(spectrum, n=len(signal))
        if np.isfinite(band).all() and np.std(band) > 1e-6:
            harmonic_reference = (
                respiration_reference / 60 if name == "heartbeat" and respiration_reference else None
            )
            rate, status = estimate_rate(band, sample_period, limits, harmonic_reference)
            # VMD uses a uniform grid internally. Publish estimates only at
            # original, observed frame times, excluding the unstable edges.
            output[name] = rate, status, np.interp(relative[usable], ticks, band).tolist()
    return timestamp[usable], output, target


class LocalComparison:
    """Keep a contiguous calibrated window and run VMD off the MQTT thread."""

    def __init__(self):
        self.lock = Lock()
        self.wake = Event()
        self.closed = False
        self.calibration = None
        self.rows = deque(maxlen=2464)
        self.history = {name: deque(maxlen=2464) for name in CHANNELS}
        self.rates = {}
        self.rate_history = {name: deque(maxlen=3) for name in CHANNELS}
        self.target = None
        self.last_analysis = None
        self.latest_arrival = None
        self.generation = 0
        self.status = "waiting_calibration"
        self.thread = Thread(target=self._run, name="rmc-local-comparison", daemon=True)
        self.thread.start()

    def _invalidate_result(self):
        self.generation += 1
        self.last_analysis = self.target = None
        self.rates.clear()
        for channel in (*self.history.values(), *self.rate_history.values()):
            channel.clear()
        self.status = "collecting" if self.calibration else "waiting_calibration"

    def calibrate(self, proof, unavailable="waiting_calibration"):
        with self.lock:
            key = lambda item: (item.profile, item.start_us) if item else None
            previous = key(self.calibration)
            self.calibration = proof
            if previous != key(proof):
                self._invalidate_result()
            if proof:
                self.wake.set()
            else:
                self.status = unavailable

    def reset(self):
        with self.lock:
            self.calibration = None
            self.rows.clear()
            self.latest_arrival = None
            self._invalidate_result()

    def receive(self, raw, time_us, packet, now):
        with self.lock:
            if self.rows and (
                time_us <= self.rows[-1][0]
                or packet != (self.rows[-1][2] + 1) % 2**32
            ):
                self.rows.clear()
                self._invalidate_result()
            self.rows.append((time_us, raw, packet))
            self.latest_arrival = now
            cutoff = time_us - int((WINDOW_SECONDS + 4) * 1e6)
            while len(self.rows) > 1 and self.rows[1][0] <= cutoff:
                self.rows.popleft()

    def _window(self, proof):
        rows = [row for row in self.rows if proof.start_us <= row[0] <= proof.through_us]
        if not rows:
            return []
        end = rows[-1][0]
        if end == proof.through_us and rows[-1][2] != proof.through_packet:
            return []
        rows = [row for row in rows if end - row[0] <= (WINDOW_SECONDS + .03) * 1e6]
        if rows[-1][0] - rows[0][0] < (WINDOW_SECONDS - .25) * 1e6:
            return []
        if any(b[0] - a[0] > 1.8e6 / proof.profile.frame_hz for a, b in zip(rows, rows[1:])):
            return []
        return rows

    def _run(self):
        while True:
            self.wake.wait()
            self.wake.clear()
            with self.lock:
                if self.closed:
                    return
                proof = self.calibration
                if proof is None:
                    continue
                rows = self._window(proof)
                if not rows or (
                    self.last_analysis is not None
                    and rows[-1][0] - self.last_analysis < ANALYSIS_STEP_US
                ):
                    continue
                generation = self.generation
                self.last_analysis = rows[-1][0]
            try:
                result = vital_bands(rows, proof.profile)
            except (ValueError, FloatingPointError, IndexError):
                result = None
            with self.lock:
                if generation == self.generation and not self.closed:
                    self._commit(result, proof.profile.frame_hz)

    def _commit(self, result, frame_hz):
        if not result or not result[1]:
            self.rates.clear()
            self.status = "no_echo"
            return
        ticks, channels, target = result
        changed_bin = self.target is not None and target != self.target
        self.target = target
        self.rates.clear()
        for name, (rate, status, values) in channels.items():
            points = self.history[name]
            repeated_rates = self.rate_history[name]
            if changed_bin or rate is None:
                repeated_rates.clear()
            if rate is not None:
                repeated_rates.append(rate)
                rate = float(np.median(repeated_rates))
            self.rates[name] = rate, status
            last = points[-1][0] if points else -1
            if len(ticks) and points:
                next_index = np.searchsorted(ticks, last, side="right")
                if next_index < len(ticks):
                    first = int(ticks[next_index])
                    if changed_bin or first - last > 1.8e6 / frame_hz:
                        points.append(((last + first) // 2, None))
            points.extend((int(t), value) for t, value in zip(ticks, values) if t > last)
        self.status = "available"

    def snapshot(self, now, anchor):
        with self.lock:
            status = self.status
            in_range = [r[0] for r in self.rows
                        if self.calibration and self.calibration.start_us <= r[0] <= self.calibration.through_us]
            elapsed = (in_range[-1] - in_range[0]) / 1e6 if in_range else 0
            recent = self.latest_arrival is not None and now - self.latest_arrival < 2
            if not recent and status not in ("waiting_calibration", "collecting", "manager_unsupported"):
                status = "stale"
            output = {"algorithm": ALGORITHM, "status": status, "calibrated": self.calibration is not None,
                      "window_seconds": WINDOW_SECONDS, "collected_seconds": min(elapsed, WINDOW_SECONDS),
                      "channels": {}}
            if not anchor or not recent:
                return output
            if isinstance(self.target, EchoTarget):
                output["echo"] = {"range_m": self.target.distance_m,
                                  "receiver_count": len(self.target.receiver_indices)}
            origin_ns, display_origin = anchor
            cutoff = now - WINDOW_SECONDS
            for name, history in self.history.items():
                points = [
                    [at, value] for t, value in history
                    if (at := display_origin + (t * 1000 - origin_ns) / 1e9) >= cutoff
                ]
                if points:
                    rate, detail = self.rates.get(name, (None, "weak_periodicity"))
                    output["channels"][name] = {"rate": rate, "rate_status": detail, "points": points}

            return output

    def close(self):
        with self.lock:
            self.closed = True
            self.rows.clear()
            self._invalidate_result()
        self.wake.set()
        self.thread.join(timeout=5)
