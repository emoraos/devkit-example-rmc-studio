"""Loopback HTTP server for the RMC Studio browser assets.

File version: 0.3.2
"""

from __future__ import annotations

from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

WEB_ROOT = Path(__file__).resolve().parent / "web"
ASSETS = {
    "/": ("index.html", "text/html; charset=utf-8"),
    "/style.css": ("style.css", "text/css; charset=utf-8"),
    "/app.mjs": ("ui.mjs", "application/javascript; charset=utf-8"),
    "/point-cloud.mjs": ("point-cloud.mjs", "application/javascript; charset=utf-8"),
    "/mic-polar.mjs": ("mic-polar.mjs", "application/javascript; charset=utf-8"),
    "/vitals-view.mjs": ("vitals-view.mjs", "application/javascript; charset=utf-8"),
    "/stereo-direction.mjs": (
        "stereo-direction.mjs",
        "application/javascript; charset=utf-8",
    ),
    "/stereo/direction.mjs": (
        "../stereo/direction.mjs",
        "application/javascript; charset=utf-8",
    ),
    "/stereo-worklet.mjs": (
        "stereo-worklet.mjs",
        "application/javascript; charset=utf-8",
    ),
}


def listener(mode: str, language: str, stream: Any) -> ThreadingHTTPServer:
    """Create a server bound to loopback with a per-example permission policy."""

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self) -> None:
            if self.headers.get("Host") != f"127.0.0.1:{self.server.server_port}":
                self.send_error(403)
                return
            path = urlsplit(self.path).path
            if path == "/data.json":
                content: dict[str, Any] = {"mode": mode, "language": language}
                if stream is not None:
                    content.update(stream.snapshot())
                data = json.dumps(content, allow_nan=False).encode()
                content_type = "application/json"
            elif path in ASSETS:
                name, content_type = ASSETS[path]
                data = (WEB_ROOT / name).read_bytes()
            else:
                self.send_error(404)
                return
            self.send_response(200)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(data)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header(
                "Content-Security-Policy",
                "default-src 'self'; frame-ancestors 'none'",
            )
            self.send_header(
                "Permissions-Policy",
                "microphone=(self)"
                if mode in {"mic", "studio"}
                else "microphone=()",
            )
            self.end_headers()
            try:
                self.wfile.write(data)
            except (BrokenPipeError, ConnectionResetError):
                pass

        def log_message(self, *_: Any) -> None:
            pass

    return ThreadingHTTPServer(("127.0.0.1", 0), Handler)
