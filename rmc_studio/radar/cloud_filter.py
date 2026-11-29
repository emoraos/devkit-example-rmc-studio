"""Associate nearby body-frame echoes, smooth motion, and bridge short dropouts.

File version: 0.4.0
"""

from dataclasses import dataclass
import math

TIME_CONSTANT_S = 0.24
HOLD_S = 0.24
DROP_AFTER_S = 0.42


@dataclass
class CloudTrack:
    point: dict
    last_seen: float
    last_observation: dict
    id: int
    confirmed: bool = False


class CloudFilter:
    def __init__(self) -> None:
        self.tracks: list[CloudTrack] = []
        self.next_id = 0
        self.hold_s, self.drop_after_s = HOLD_S, DROP_AFTER_S

    def update(self, points: list[dict], now: float, range_bin_m: float, frame_hz: float) -> None:
        # Low-rate ACTIVE profiles need enough time for two observations.
        period_s = 1 / frame_hz
        self.hold_s = max(HOLD_S, 1.25 * period_s)
        self.drop_after_s = max(DROP_AFTER_S, 1.8 * period_s)
        self.tracks = [track for track in self.tracks if now - track.last_seen < self.drop_after_s]
        located = [point for point in points if point["xyz_m"] is not None]
        candidates = []
        for i, track in enumerate(self.tracks):
            for j, point in enumerate(located):
                distance = math.dist(track.last_observation["xyz_m"], point["xyz_m"])
                spatial_gate = max(0.25, min(0.7, 0.16 * point["range_m"]))
                range_gap = abs(track.last_observation["range_m"] - point["range_m"])
                if distance <= spatial_gate and range_gap <= max(0.16, 2.5 * range_bin_m):
                    candidates.append((distance, i, j))
        # Form one-to-one pairs before changing any tracks. Use the closest
        # pairs first so a stronger neighbouring echo cannot steal a track.
        used_tracks, used_points = set(), set()
        for _, i, j in sorted(candidates):
            if i in used_tracks or j in used_points:
                continue
            used_tracks.add(i)
            used_points.add(j)
            track, point = self.tracks[i], located[j]
            alpha = -math.expm1(-(now - track.last_seen) / TIME_CONSTANT_S)
            xyz = [old + alpha * (new - old)
                   for old, new in zip(track.point["xyz_m"], point["xyz_m"])]
            level = track.point["level_db"] + alpha * (point["level_db"] - track.point["level_db"])
            track.point = {"xyz_m": xyz, "range_m": math.hypot(*xyz), "level_db": level}
            track.last_observation = point
            track.last_seen = now
            track.confirmed = True
        # Single-frame peaks can be confirmed only by the next usable update.
        self.tracks = [track for i, track in enumerate(self.tracks) if track.confirmed or i in used_tracks]
        for j, point in enumerate(located):
            if j not in used_points:
                self.next_id += 1
                self.tracks.append(CloudTrack(point, now, point, self.next_id))

    def snapshot(self, now: float) -> list[dict]:
        fade_s = self.drop_after_s - self.hold_s
        return [
            track.point | {
                "track_id": track.id,
                "opacity": 1 - max(0.0, now - track.last_seen - self.hold_s) / fade_s,
            }
            for track in self.tracks
            if track.confirmed and now - track.last_seen < self.drop_after_s
        ]
