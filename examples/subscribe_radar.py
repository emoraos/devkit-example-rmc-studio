"""Read one radar capture from EmoraOS Dev Kit Manager by hardware UID.

File version: 0.4.2
"""

import argparse
import json

from rmc_studio.discovery import select_capture
from rmc_studio.mqtt import open_client, radar_subscription


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("access_file", help="MQTT viewer access file exported by EmoraOS Dev Kit Manager")
    parser.add_argument("hardware_uid", help="Full RMC Module hardware UID shown in EmoraOS Dev Kit Manager")
    parser.add_argument("--mode", choices=("cloud", "vitals"), default="cloud")
    args = parser.parse_args()
    # One SDK connection serves the catalog read and the radar streams.
    with open_client(args.access_file) as client:
        selection = select_capture(client, args.hardware_uid, client.connection.gateway_id)
        with radar_subscription(client, selection, mode=args.mode) as stream:
            print(json.dumps({"device_id": selection.device_id,
                              "capture_id": selection.capture_id,
                              "state": stream.snapshot()["state"]}))


if __name__ == "__main__":
    main()
