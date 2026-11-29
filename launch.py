#!/usr/bin/env python3
"""RMC Studio entry point for EmoraOS Dev Kit Manager.

The Manager launcher provides its emoraos_manager.whl and paho_mqtt.whl
resources on PYTHONPATH. Standalone radar modes use the installed
emoraos-manager distribution.

File version: 0.4.3
"""

from rmc_studio.cli import main

if __name__ == "__main__":
    main()
