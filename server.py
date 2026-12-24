import argparse
import json
import secrets
import socket
import sys
import threading
from collections import defaultdict
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit

import qrcode

from typer import ALLOWED_KEYS, KeyboardTyper

DEFAULT_PORT = 8765
MAX_BODY_BYTES = 16 * 1024
MAX_BACK = 2000

BASE_DIR = Path(__file__).resolve().parent
STATIC_FILES = {
    "/": (BASE_DIR / "static" / "index.html", "text/html; charset=utf-8"),
    "/index.html": (BASE_DIR / "static" / "index.html", "text/html; charset=utf-8"),
    "/app.js": (BASE_DIR / "static" / "app.js", "application/javascript; charset=utf-8"),
    "/style.css": (BASE_DIR / "static" / "style.css", "text/css; charset=utf-8"),
}


def get_lan_ip() -> str:
    """Return the PC's primary LAN IPv4 address, falling back to 127.0.0.1."""
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
            sock.connect(("8.8.8.8", 80))
            return sock.getsockname()[0]
    except OSError:
        return "127.0.0.1"


class SeqTracker:
    """Thread-safe tracker to deduplicate retried (client, seq) requests."""

    def __init__(self) -> None:
        self._seen: dict[str, set[int]] = defaultdict(set)
        self._lock = threading.Lock()

    def claim(self, client: str, seq: int) -> bool:
        """Return True if (client, seq) is new and mark it seen; False if already handled."""
        with self._lock:
            seqs = self._seen[client]
            if seq in seqs:
                return False
            seqs.add(seq)
            return True


class PhoneKeyboardHandler(BaseHTTPRequestHandler):
    """HTTP request handler for static UI and keyboard API."""

    def do_GET(self) -> None:
        path = urlsplit(self.path).path
        entry = STATIC_FILES.get(path)
        if entry is None:
            self.send_error(HTTPStatus.NOT_FOUND)
            return

        file_path, content_type = entry
        try:
            data = file_path.read_bytes()
        except OSError:
            self.send_error(HTTPStatus.NOT_FOUND)
            return

        self.send_response(HTTPStatus.OK)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(data)

    def do_POST(self) -> None:
        path = urlsplit(self.path).path
        if path not in ("/api/type", "/api/key"):
            self.send_error(HTTPStatus.NOT_FOUND)
            return

        provided_token = self.headers.get("X-Token", "")
        if not secrets.compare_digest(provided_token, self.server.token):
            self.send_error(HTTPStatus.FORBIDDEN)
            return

        content_length_raw = self.headers.get("Content-Length")
        if content_length_raw is None:
            self.send_error(HTTPStatus.BAD_REQUEST)
            return

        try:
            content_length = int(content_length_raw)
        except ValueError:
            self.send_error(HTTPStatus.BAD_REQUEST)
            return

        if content_length < 0:
            self.send_error(HTTPStatus.BAD_REQUEST)
            return

        if content_length > MAX_BODY_BYTES:
            self.send_error(HTTPStatus.REQUEST_ENTITY_TOO_LARGE)
            return

        raw_body = self.rfile.read(content_length)
        try:
            payload = json.loads(raw_body.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError):
            self.send_error(HTTPStatus.BAD_REQUEST)
            return

        if not isinstance(payload, dict):
            self.send_error(HTTPStatus.BAD_REQUEST)
            return

        client = payload.get("client")
        seq = payload.get("seq")
        if not isinstance(client, str) or not client:
            self.send_error(HTTPStatus.BAD_REQUEST)
            return
        if isinstance(seq, bool) or not isinstance(seq, int):
            self.send_error(HTTPStatus.BAD_REQUEST)
            return

        if path == "/api/type":
            back = payload.get("back")
            text = payload.get("text")
            if isinstance(back, bool) or not isinstance(back, int) or not (0 <= back <= MAX_BACK):
                self.send_error(HTTPStatus.BAD_REQUEST)
                return
            if not isinstance(text, str):
                self.send_error(HTTPStatus.BAD_REQUEST)
                return
            if self.server.seq_tracker.claim(client, seq):
                self.server.typer.apply_type(back, text)
        else:
            key_name = payload.get("key")
            if not isinstance(key_name, str) or key_name not in ALLOWED_KEYS:
                self.send_error(HTTPStatus.BAD_REQUEST)
                return
            if self.server.seq_tracker.claim(client, seq):
                self.server.typer.apply_key(key_name)

        self.send_response(HTTPStatus.NO_CONTENT)
        self.end_headers()


class PhoneKeyboardServer(ThreadingHTTPServer):
    """Threaded HTTP server holding the session token, typer, and seq tracker."""

    def __init__(self, server_address: tuple[str, int], token: str, typer: KeyboardTyper) -> None:
        self.token = token
        self.typer = typer
        self.seq_tracker = SeqTracker()
        super().__init__(server_address, PhoneKeyboardHandler)


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    """Parse CLI arguments for port and host IP override."""
    parser = argparse.ArgumentParser(description="Phone Keyboard server")
    parser.add_argument(
        "--port",
        type=int,
        default=DEFAULT_PORT,
        help=f"Port to listen on (default: {DEFAULT_PORT})",
    )
    parser.add_argument(
        "--host-ip",
        type=str,
        default=None,
        help="Override detected LAN IP address",
    )
    args = parser.parse_args(argv)
    if not (1 <= args.port <= 65535):
        parser.error("--port must be between 1 and 65535")
    return args


def configure_stdout_utf8() -> None:
    """Ensure stdout uses UTF-8 so terminal QR blocks can render."""
    if hasattr(sys.stdout, "reconfigure"):
        try:
            sys.stdout.reconfigure(encoding="utf-8")
        except OSError:
            pass


def show_qr_code(url: str) -> None:
    """Print the QR code in the terminal, falling back to opening an image."""
    qr = qrcode.QRCode(border=1)
    qr.add_data(url)
    qr.make(fit=True)
    try:
        qr.print_ascii(out=sys.stdout, invert=True)
    except (UnicodeEncodeError, OSError):
        img = qr.make_image(fill_color="black", back_color="white")
        img.show()


def main() -> None:
    configure_stdout_utf8()
    args = parse_args()
    token = secrets.token_urlsafe(16)
    ip = args.host_ip or get_lan_ip()
    port = args.port
    typer = KeyboardTyper()
    server = PhoneKeyboardServer(("0.0.0.0", port), token, typer)

    url = f"http://{ip}:{port}/?token={token}"
    print(f"Phone Keyboard running at: {url}")
    show_qr_code(url)
    print(f"Local test URL: http://127.0.0.1:{port}/?token={token}")
    print("Press Ctrl+C to stop.")

    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nStopping server.")
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
