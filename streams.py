"""Compatibility imports for the 0.1 public radar stream API.

File version: 0.2.0
"""

from rmc_studio.access import TOKEN
from rmc_studio.radar.streams import MAX_MESSAGE_BYTES, RadarStreams

__all__ = ["MAX_MESSAGE_BYTES", "RadarStreams", "TOKEN"]
