"""Read one running Finnox radar capture by hardware UID.

File version: 0.2.1
"""

import argparse
import json

from finnox import Client
from rmc_studio import load_access
from rmc_studio.discovery import select_capture
from rmc_studio.mqtt import radar_subscription


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("access_file", help="Finnox MQTT viewer access file")
    parser.add_argument("hardware_uid", help="Full hardware UID from Finnox")
    parser.add_argument("--mode", choices=("cloud", "vitals"), default="cloud")
    args = parser.parse_args()
    access = load_access(args.access_file)
    with Client(args.access_file) as client:
        selection = select_capture(client, args.hardware_uid, access.gateway_id)
    with radar_subscription(access, selection, mode=args.mode) as stream:
        print(json.dumps({"device_id": selection.device_id,
                          "capture_id": selection.capture_id,
                          "state": stream.snapshot()["state"]}))


if __name__ == "__main__":
    main()
