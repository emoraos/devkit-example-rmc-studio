"""Compatibility imports for the 0.1 public radar API.

File version: 0.2.0
"""

from rmc_studio.radar import (
    C,
    PhaseTrace,
    Profile,
    RX_Y_MM,
    RadarProfile,
    TX_X_MM,
    estimate,
    estimate_points,
    peaks,
    spectrum,
)
from rmc_studio.radar.point_cloud import WINDOW
from rmc_studio.radar.profile import SAMPLES

__all__ = [
    "C",
    "PhaseTrace",
    "Profile",
    "RX_Y_MM",
    "RadarProfile",
    "SAMPLES",
    "TX_X_MM",
    "WINDOW",
    "estimate",
    "estimate_points",
    "peaks",
    "spectrum",
]
