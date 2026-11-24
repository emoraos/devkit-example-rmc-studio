#!/usr/bin/env python3
"""Run one RMC Studio example in the system browser."""
import argparse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
from urllib.parse import urlsplit
import webbrowser

ASSETS = Path(__file__).resolve().parent
FILES = {"/": ("index.html", "text/html; charset=utf-8"),
         "/style.css": ("style.css", "text/css; charset=utf-8"),
         "/app.mjs": ("app.mjs", "application/javascript"),
         "/plot.mjs": ("plot.mjs", "application/javascript"),
         "/audio.mjs": ("audio.mjs", "application/javascript"),
         "/stereo-worklet.mjs": ("stereo-worklet.mjs", "application/javascript")}


def listener(mode, language, stream):
    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            if self.headers.get("Host") != f"127.0.0.1:{self.server.server_port}":
                self.send_error(403)
                return
            path = urlsplit(self.path).path
            if path == "/data.json":
                content = {"mode": mode, "language": language}
                if stream is not None:
                    content.update(stream.snapshot())
                data = json.dumps(content, allow_nan=False).encode()
                content_type = "application/json"
            elif path in FILES:
                name, content_type = FILES[path]
                data = (ASSETS / name).read_bytes()
            else:
                self.send_error(404)
                return
            self.send_response(200)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(data)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Content-Security-Policy", "default-src 'self'; frame-ancestors 'none'")
            self.send_header("Permissions-Policy", "microphone=(self)" if mode == "mic" else "microphone=()")
            self.end_headers()
            try:
                self.wfile.write(data)
            except (BrokenPipeError, ConnectionResetError):
                pass

        def log_message(self, *_):
            pass

    return ThreadingHTTPServer(("127.0.0.1", 0), Handler)


def start_mqtt(args):
    import paho.mqtt.client as mqtt
    from streams import RadarStreams

    if not all((args.access, args.device, args.instance, args.capture)):
        raise ValueError("Radar examples require --access, --device, --instance and --capture")
    with args.access.open("rb") as file:
        raw = file.read(16_385)
    if len(raw) > 16_384:
        raise ValueError("Finnox app access file is too large")
    access = json.loads(raw)
    if access["schema"] != "finnox.app.access/1":
        raise ValueError("Expected a Finnox app access file")
    streams = RadarStreams(access["gateway_id"], args.device, args.instance, args.capture, args.mode)
    client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, protocol=mqtt.MQTTv5)
    if access.get("username"):
        client.username_pw_set(access["username"], access.get("password", ""))
    if access.get("tls"):
        client.tls_set()
    client.on_connect = streams.connect_ack
    client.on_subscribe = streams.subscribe_ack
    client.on_disconnect = streams.disconnected
    client.on_message = streams.on_message
    client.connect_async(access["host"], access["port"], keepalive=10)
    client.loop_start()
    return streams, client


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--mode", choices=("cloud", "vitals", "mic"), required=True)
    parser.add_argument("--language", choices=("zh", "en"), default="en")
    parser.add_argument("--access", type=Path)
    parser.add_argument("--device")
    parser.add_argument("--instance")
    parser.add_argument("--capture")
    parser.add_argument("--open-browser", action="store_true")
    args = parser.parse_args()
    streams = client = None
    try:
        if args.mode != "mic":
            streams, client = start_mqtt(args)
            if not streams.ready.wait(8):
                raise ValueError("MQTT subscription did not become ready")
        with listener(args.mode, args.language, streams) as server:
            url = f"http://127.0.0.1:{server.server_port}"
            print(f"RMC Studio: {url}", flush=True)
            if args.open_browser:
                webbrowser.open(url)
            server.serve_forever()
    except KeyboardInterrupt:
        pass
    except (OSError, ValueError, KeyError, TypeError, ImportError) as error:
        parser.exit(1, f"Cannot start RMC Studio ({type(error).__name__}). Check dependencies and connection settings.\n")
    finally:
        if client is not None:
            client.disconnect()
            client.loop_stop()


if __name__ == "__main__":
    main()
