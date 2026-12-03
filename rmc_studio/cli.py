"""Command-line lifecycle for one RMC Studio example.

File version: 0.5.6
"""

from __future__ import annotations

import argparse
from contextlib import contextmanager, nullcontext
from pathlib import Path
import signal
import sys
import threading
import webbrowser

from . import __version__
from .access import CaptureSelection
from .mqtt import open_client, radar_subscription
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
    command.add_argument("--version", action="version", version=f"RMC Studio {__version__}")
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


def _radar_connection(args: argparse.Namespace):
    if not all((args.access, args.device, args.instance, args.capture)):
        raise ValueError(
            "Radar modes require --access, --device, --instance and --capture"
        )
    return _radar_stream(args)


@contextmanager
def _radar_stream(args: argparse.Namespace):
    # One SDK connection; it reconnects by itself and is closed on every exit path.
    client = open_client(args.access)
    try:
        selection = CaptureSelection(
            client.connection.gateway_id, args.device, args.instance, args.capture
        )
        with radar_subscription(client, selection, mode=args.mode) as stream:
            yield stream
    finally:
        client.close()


def _interrupt(_signum: int, _frame: object) -> None:
    # Handle SIGTERM from EmoraOS Dev Kit Manager like Ctrl+C so the SDK
    # client disconnects and its threads stop.
    raise KeyboardInterrupt


def main(argv: list[str] | None = None) -> None:
    command = parser()
    args = command.parse_args(argv)
    previous = None
    if threading.current_thread() is threading.main_thread():
        previous = signal.signal(signal.SIGTERM, _interrupt)
    try:
        connection = _radar_connection(args) if args.mode in RADAR_MODES else nullcontext()
        with connection as stream, listener(args.mode, args.language, stream) as server:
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
        if previous is not None:
            signal.signal(signal.SIGTERM, previous)


if __name__ == "__main__":
    main(sys.argv[1:])
