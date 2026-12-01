"""Generated IQ shared by the offline radar examples.

File version: 0.2.1
"""

import numpy as np


def synthetic_iq(phase=0.0):
    """Generate a single broadside echo at FFT bin 19."""
    tone = 1200 * np.exp(1j * (2 * np.pi * 19 * np.arange(256) / 256 + phase))
    tone = np.broadcast_to(tone, (2, 2, 256))
    return np.stack((tone.real, tone.imag), axis=-1).astype("<i2").tobytes()
