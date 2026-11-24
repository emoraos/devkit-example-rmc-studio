"""Command-line lifecycle for one RMC Studio example.

File version: 0.2.0
"""

from __future__ import annotations

import argparse
from pathlib import Path
import sys
import webbrowser

from .access import AccessFile, CaptureSelection, load_access
from .mqtt import connect
from .server import listener

RADAR_MODES = {"cloud", "vitals", "studio"}


def parser() -> argparse.ArgumentParser:
    command = argparse.ArgumentParser(
        description="Run integrated RMC Studio or one standalone example"
    )
    command.add_argument(
        "--mode",
        choices=("studio", "cloud", "vitals", "mic"),
        default="studio",
        help="Run the integrated RMC Studio or one standalone example",
    )
    command.add_argument("--language", choices=("zh", "en"), default="en")
    command.add_argument("--access", type=Path)
    command.add_argument("--device")
    command.add_argument("--instance")
    command.add_argument("--capture")
    command.add_argument("--open-browser", action="store_true")
    command.add_argument(
        "--print-url",
        action="store_true",
        help="print the loopback URL without launching the desktop browser",
    )
    return command


def _radar_connection(args: argparse.Namespace) -> tuple[object, object]:
    from .radar import RadarStreams

    if not all((args.access, args.device, args.instance, args.capture)):
        raise ValueError(
            "Radar modes require --access, --device, --instance and --capture"
        )
    access: AccessFile = load_access(args.access)
    selection = CaptureSelection(
        access.gateway_id, args.device, args.instance, args.capture
    )
    streams = RadarStreams(
        selection.gateway_id,
        args.device,
        args.instance,
        args.capture,
        args.mode,
    )
    client = connect(access, streams)
    return streams, client


def main(argv: list[str] | None = None) -> None:
    command = parser()
    args = command.parse_args(argv)
    streams = client = None
    try:
        if args.mode in RADAR_MODES:
            streams, client = _radar_connection(args)
            if not streams.ready.wait(8):
                raise TimeoutError(
                    "MQTT subscription was not ready after 8 s "
                    f"(state: {streams.network})"
                )
        with listener(args.mode, args.language, streams) as server:
            url = f"http://127.0.0.1:{server.server_port}"
            print(f"RMC Studio: {url}", flush=True)
            if args.open_browser:
                webbrowser.open(url)
            if args.print_url:
                return
            server.serve_forever()
    except KeyboardInterrupt:
        pass
    except (OSError, RuntimeError, TimeoutError, ValueError) as error:
        command.exit(1, f"Cannot start RMC Studio: {error}\n")
    finally:
        if client is not None:
            client.disconnect()
            client.loop_stop()


if __name__ == "__main__":
    main(sys.argv[1:])
