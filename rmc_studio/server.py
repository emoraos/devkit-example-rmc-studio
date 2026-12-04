"""Loopback HTTP server for the RMC Studio browser assets.

File version: 0.5.8
"""

from __future__ import annotations

from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

from . import __version__

PACKAGE_ROOT = Path(__file__).resolve().parent
WEB_ROOT = PACKAGE_ROOT / "web"
# Windows extended paths do not normalize "..". Resolve each allowed URL
# directly within the installed resource tree.
ASSETS = {
    "/": (WEB_ROOT / "index.html", "text/html; charset=utf-8"),
    "/style.css": (WEB_ROOT / "style.css", "text/css; charset=utf-8"),
    "/app.mjs": (WEB_ROOT / "ui.mjs", "application/javascript; charset=utf-8"),
    "/point-cloud.mjs": (WEB_ROOT / "point-cloud.mjs", "application/javascript; charset=utf-8"),
    "/mic-polar.mjs": (WEB_ROOT / "mic-polar.mjs", "application/javascript; charset=utf-8"),
    "/link-health.mjs": (WEB_ROOT / "link-health.mjs", "application/javascript; charset=utf-8"),
    "/vitals-view.mjs": (WEB_ROOT / "vitals-view.mjs", "application/javascript; charset=utf-8"),
    "/stereo-direction.mjs": (WEB_ROOT / "stereo-direction.mjs", "application/javascript; charset=utf-8"),
    "/stereo/direction.mjs": (PACKAGE_ROOT / "stereo" / "direction.mjs", "application/javascript; charset=utf-8"),
    "/stereo-worklet.mjs": (WEB_ROOT / "stereo-worklet.mjs", "application/javascript; charset=utf-8"),
}
DISPLAY_FIELDS = (
    "state",
    "states",
    "points",
    "link_health", "wave_time",
    "inference_waves", "comparison",
    "phase", "phase_diagnostics",
    "phase_bin",
    "metrics", "inference_rate_trends",
    "rates",
)


def listener(mode: str, language: str, stream: Any) -> ThreadingHTTPServer:
    """Create a server bound to loopback with a per-example permission policy."""

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self) -> None:
            if self.headers.get("Host") != f"127.0.0.1:{self.server.server_port}":
                self.send_error(403)
                return
            path = urlsplit(self.path).path
            if path == "/data.json":
                content: dict[str, Any] = {
                    "mode": mode, "language": language, "studio_version": __version__,
                }
                if stream is not None:
                    snapshot = stream.snapshot()
                    content.update({key: snapshot[key] for key in DISPLAY_FIELDS if key in snapshot})
                data = json.dumps(content, allow_nan=False).encode()
                content_type = "application/json"
            elif path in ASSETS:
                asset, content_type = ASSETS[path]
                data = asset.read_bytes()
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
