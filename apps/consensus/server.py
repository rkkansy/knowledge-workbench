"""Loopback HTTP adapter for one local debate workspace."""

import json
import secrets
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import Lock

ASSETS = Path(__file__).resolve().parent / "static"
FILES = {
    "/": ("debate.html", "text/html"),
    "/debate.js": ("debate.js", "text/javascript"),
    "/debate.css": ("debate.css", "text/css"),
    "/debate.svg": ("debate.svg", "image/svg+xml"),
}
MAX_EVENT_BYTES = 64 * 1024


def _unique_keys(pairs):
    obj = dict(pairs)
    if len(obj) != len(pairs):
        raise ValueError("duplicate key")
    return obj


def _encode(obj: dict) -> bytes:
    return json.dumps(obj, ensure_ascii=False, allow_nan=False).encode("utf-8")


def make_server(workspace, port: int = 0) -> ThreadingHTTPServer:
    token = secrets.token_urlsafe(32)
    lock = Lock()

    class Handler(BaseHTTPRequestHandler):
        timeout = 10

        def log_message(self, *_args):
            pass

        def _send(self, status, body, mime="application/json", *, download=False):
            self.send_response(status)
            self.send_header("Content-Type", f"{mime}; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Cross-Origin-Resource-Policy", "same-origin")
            self.send_header(
                "Content-Security-Policy",
                "default-src 'self'; object-src 'none'; base-uri 'none'; "
                "frame-ancestors 'none'; form-action 'self'",
            )
            if download:
                self.send_header(
                    "Content-Disposition", 'attachment; filename="debate.json"'
                )
            self.end_headers()
            self.wfile.write(body)

        def _error(self, status, message):
            self._send(status, _encode({"error": message}))

        def _header(self, name):
            values = self.headers.get_all(name, [])
            return values[0] if len(values) == 1 else ""

        def _valid_host(self):
            port = self.server.server_address[1]
            return self._header("Host") in (f"127.0.0.1:{port}", f"localhost:{port}")

        def do_GET(self):
            if not self._valid_host():
                return self._error(403, "Loopback host required")
            path = self.path.partition("?")[0]
            if path in FILES:
                name, mime = FILES[path]
                try:
                    body = (ASSETS / name).read_bytes()
                except OSError:
                    return self._error(500, "Workbench asset unavailable")
                if path == "/":
                    body = body.replace(b"{{TOKEN}}", token.encode("ascii"))
                return self._send(200, body, mime)
            if path not in ("/api/state", "/api/export"):
                return self._error(404, "Unknown route")
            download = path == "/api/export"
            try:
                with lock:
                    body = _encode(
                        workspace.export() if download else workspace.state()
                    )
            except Exception:
                return self._error(500, "Could not read the workspace")
            self._send(200, body, download=download)

        def _event(self):
            length = self._header("Content-Length")
            if (
                "Transfer-Encoding" in self.headers
                or not length.isascii()
                or not length.isdigit()
                or not 0 < (size := int(length)) <= MAX_EVENT_BYTES
            ):
                raise ValueError("invalid event length")
            raw = self.rfile.read(size)
            if len(raw) != size:
                raise ValueError("incomplete event")
            event = json.loads(raw.decode("utf-8"), object_pairs_hook=_unique_keys)
            if not isinstance(event, dict):
                raise ValueError("expected an event object")
            _encode(event)  # Reject non-finite numbers and lone Unicode surrogates.
            return event

        def do_POST(self):
            if not self._valid_host():
                return self._error(403, "Loopback host required")
            if self.path != "/api/event":
                return self._error(404, "Unknown route")
            if (
                self._header("Origin") != "http://" + self._header("Host")
                or self._header("X-Debate-Token") != token
            ):
                return self._error(403, "Reload the local workbench to submit events")
            mime = self._header("Content-Type").partition(";")[0].strip().lower()
            if mime != "application/json":
                return self._error(415, "Expected application/json")
            try:
                payload = self._event()
            except (ValueError, RecursionError, OSError):
                return self._error(400, "Expected a JSON object up to 64 KiB")
            try:
                with lock:
                    try:
                        result = workspace.submit(payload)
                    except ValueError as exc:
                        status, body = 400, _encode({"error": str(exc)})
                    except RuntimeError:
                        message = "Workspace changed. Refresh and retry."
                        status, body = 409, _encode({"error": message})
                    else:
                        status, body = 200, _encode(result)
            except Exception:
                return self._error(500, "Could not update the workspace")
            self._send(status, body)

    return ThreadingHTTPServer(("127.0.0.1", port), Handler)
