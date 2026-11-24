"""Receive only the Finnox topics selected by the current example and capture."""
import base64
from collections import deque
from dataclasses import asdict
import json
import math
import re
import threading
import time

from radar import Profile, PhaseTrace, estimate, spectrum, TX_X_MM, RX_Y_MM

TOKEN = re.compile(r"[A-Za-z0-9_-]{1,256}")


class RadarStreams:
    def __init__(self, gateway, device, instance, capture, mode, clock=time.monotonic):
        if not all(TOKEN.fullmatch(v) for v in (gateway, device, instance, capture)):
            raise ValueError("Invalid Finnox topic or capture identity")
        self.instance, self.device, self.capture, self.mode = instance, device, capture, mode
        prefix = f"finnox/v1/{gateway}/dev/{device}/radar/"
        self.iq_topic = f"{prefix}radar.iq/stream/{capture}/json"
        self.result_root = f"{prefix}radar.vitals/stream/"
        self.topics = [(self.iq_topic, 0)]
        if mode == "vitals":
            self.topics.append((self.result_root + "+/json", 0))
        self.clock = clock
        self.lock = threading.Lock()
        self.ready = threading.Event()
        self.network = "connecting"
        self.reset()

    def reset(self):
        self.last_iq = self.last_result = self.last_cloud = None
        self.profile = self.packet = self.stream = self.result_sequence = None
        self.rf_error = False
        self.points = []
        self.trace = PhaseTrace()
        self.phase_samples = deque(maxlen=1200)
        self.rate_samples = deque(maxlen=360)
        self.metrics = {}
        self.result_state = None
        self.last_generation = 0

    def disconnected(self, *_):
        with self.lock:
            self.network = "reconnecting"
            self.ready.clear()
            self.reset()

    def connect_ack(self, client, _, _flags, reason, _properties):
        if reason.is_failure:
            with self.lock:
                self.network = "access"
        else:
            client.subscribe(self.topics)

    def subscribe_ack(self, _client, _, _mid, codes, _properties):
        with self.lock:
            if len(codes) == len(self.topics) and not any(code.is_failure for code in codes):
                self.network = "connected"
                self.ready.set()
            else:
                self.network = "access"

    def on_message(self, _client, _, message):
        if message.retain or len(message.payload) > 8192:
            return
        try:
            frame = json.loads(message.payload)
            if not isinstance(frame, dict) or frame.get("device_id") != self.device or (
                    frame.get("instance_id") != self.instance or frame.get("fixture") is not False):
                return
            with self.lock:
                if self.network != "connected":
                    return
                now = self.clock()
                if (message.topic == self.iq_topic and frame["stream_id"] == self.capture
                        and frame["schema"] == "finnox.cap.radar.iq.sample/1"):
                    self.iq(frame, now)
                elif self.mode == "vitals" and frame["schema"] == "finnox.cap.radar.vitals.sample/1":
                    self.result(message.topic, frame, now)
        except (KeyError, TypeError, ValueError, AttributeError, OverflowError):
            return

    def iq(self, frame, now):
        data = frame["data"]
        if (data["shape"] != [2, 2, 256, 2] or data["axes"] != ["rx", "chirp", "sample", "iq"]
                or data["dtype"] != "int16_le" or data["encoding"] != "base64"
                or frame["quality"]["valid"] is not True):
            return
        raw = base64.b64decode(data["values"], validate=True)
        if len(raw) != 4096:
            return
        packet = int(frame["sequence"])
        timestamp = int(frame["device_time"]["value"])
        if not 0 <= packet < 2**32 or timestamp < 0 or frame["device_time"]["clock_domain"] != "radar_boot_us":
            return
        try:
            profile = Profile.from_frame(frame)
        except (ValueError, KeyError, TypeError):
            self.rf_error = True
            self.points = []
            self.trace.reset()
            self.phase_samples.clear()
            self.last_iq, self.profile = now, None
            return
        if self.profile != profile or self.packet is None:
            self.points = []
            self.trace.reset()
            self.phase_samples.clear()
        elif packet != (self.packet + 1) % 2**32:
            if packet == self.packet:
                return
            self.trace.reset()
            self.phase_samples.clear()
        self.profile, self.packet, self.last_iq, self.rf_error = profile, packet, now, False
        if self.mode == "cloud":
            if self.last_cloud is None or now - self.last_cloud >= .09:
                bins, power = spectrum(raw)
                self.points = estimate(bins, power, profile)
                self.last_cloud = now
        else:
            bins, power = spectrum(raw)
            sample = self.trace.update(bins, power, timestamp, profile.frame_hz)
            if sample is None or sample[0] == 0:
                self.phase_samples.clear()
            if sample is not None:
                self.phase_samples.append(sample)
                while len(self.phase_samples) > 1 and sample[0]-self.phase_samples[0][0] > 20:
                    self.phase_samples.popleft()

    def result(self, topic, frame, now):
        stream, sequence = frame["stream_id"], int(frame["result_sequence"])
        if (not TOKEN.fullmatch(stream) or topic != f"{self.result_root}{stream}/json"
                or frame["capture_session"] != self.capture or sequence < 0):
            return
        generation = re.fullmatch(re.escape(self.capture) + r"_ws([1-9][0-9]*)", stream)
        if generation is None or int(generation[1]) < self.last_generation:
            return
        last = self.last_result
        if stream != self.stream:
            self.rate_samples.clear()
            self.result_sequence = None
        elif self.result_sequence is not None and sequence <= self.result_sequence:
            return
        self.last_generation = int(generation[1])
        if self.result_sequence is not None and (sequence != self.result_sequence + 1 or
                                                 last is not None and now - last > 3):
            self.rate_samples.append([now-.001, None, None])
        self.stream, self.result_sequence, self.last_result = stream, sequence, now
        self.result_state = frame.get("status")
        metrics = {}
        for name in ("heart_rate", "respiratory_rate"):
            reading = frame.get("metrics", {}).get(name, {})
            number, confidence = reading.get("value"), reading.get("confidence")
            metrics[name] = {
                "value": number if reading.get("valid") is True and type(number) in (float, int)
                and math.isfinite(number) and number > 0 else None,
                "confidence": confidence if type(confidence) in (float, int) and 0 <= confidence <= 1 else None,
            }
        self.metrics = metrics
        self.rate_samples.append([now, *(m["value"] for m in metrics.values())])

    def snapshot(self):
        with self.lock:
            now = self.clock()
            iq = self.last_iq is not None and now - self.last_iq < 2
            fresh = self.last_result is not None and now - self.last_result < 5
            if self.network != "connected":
                state = self.network
            elif self.mode == "cloud":
                state = "rf" if iq and self.rf_error else "live" if iq else "wait_iq"
            else:
                state = ("live" if self.result_state == "valid" else "quality") if fresh else (
                    "stale" if self.last_result is not None else "wait_result")
            return {
                "state": state, "profile": asdict(self.profile) if iq and self.profile else None,
                "geometry": [TX_X_MM, RX_Y_MM],
                "points": self.points if iq else [], "phase": list(self.phase_samples) if iq else [],
                "phase_range": self.trace.bin*self.profile.range_bin_m if (
                    iq and self.profile and self.trace.bin is not None) else None,
                "metrics": self.metrics if fresh else {},
                "rates": [[t-now, hr, rr] for t, hr, rr in self.rate_samples if now-t <= 60] if fresh else [],
            }
