"""Validated radar RF profiles tied to an ACTIVE readback.

File version: 0.2.0
"""

from dataclasses import dataclass
import re
from typing import Any

C = 299_792_458.0
TX_X_MM = 2.3400
RX_Y_MM = 2.3400
SAMPLES = 256


@dataclass(frozen=True)
class RadarProfile:
    """RF values in hertz that define range scale and freshness context."""

    digest: str
    sample_hz: float
    start_hz: float
    bandwidth_hz: float
    slope_hz_s: float
    frame_hz: float

    @classmethod
    def from_frame(cls, frame: dict[str, Any]) -> "RadarProfile":
        rf = frame["rf_profile"]
        version = frame["radar_config_version"]
        if rf["source"] != "active_readback" or version != "acf1-sha256:" + rf["sha256"]:
            raise ValueError("RF configuration is unverified")
        if re.fullmatch(r"[0-9a-f]{64}", rf["sha256"]) is None:
            raise ValueError("Invalid configuration digest")
        keys = ("sample_hz", "start_hz", "bandwidth_hz", "slope_hz_s", "frame_hz")
        limits = ((1e4, 20e6), (50e9, 70e9), (1e6, 20e9), (1e10, 1e15), (1, 200))
        values = [rf[key] for key in keys]
        if any(
            type(value) not in (int, float) or not low <= value <= high
            for value, (low, high) in zip(values, limits)
        ):
            raise ValueError("Unsupported RF configuration")
        if (rf["rx_mask"], rf["tx_mask"], rf["mimo"], rf["first_tx"]) != (3, 3, 1, 0):
            raise ValueError("Unsupported antenna mapping")
        return cls(rf["sha256"], *values)

    @property
    def range_bin_m(self) -> float:
        return C * self.sample_hz / (2 * self.slope_hz_s * SAMPLES)

    @property
    def centre_hz(self) -> float:
        return self.start_hz + self.bandwidth_hz / 2


Profile = RadarProfile
