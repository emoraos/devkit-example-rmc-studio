"""Public package for the RMC Studio reference application.

File version: 0.2.1
"""

from .access import AccessFile, CaptureSelection, load_access

__all__ = ["AccessFile", "CaptureSelection", "__version__", "load_access"]
__version__ = "0.2.1"
