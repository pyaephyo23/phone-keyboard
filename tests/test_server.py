import json
import sys
import threading
import unittest
import urllib.error
import urllib.request
from pathlib import Path
from unittest.mock import MagicMock, patch

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

import server  # noqa: E402
import typer  # noqa: E402


class TestKeyboardTyper(unittest.TestCase):
    def test_apply_type_backspaces_and_newlines(self) -> None:
        with patch("typer.Controller") as mock_ctrl_cls:
            ctrl = mock_ctrl_cls.return_value
            kt = typer.KeyboardTyper()
            kt.apply_type(3, "hello\nworld\r\n!")

            self.assertEqual(ctrl.tap.call_args_list, [
                ((typer.Key.backspace,),),
                ((typer.Key.backspace,),),
                ((typer.Key.backspace,),),
                ((typer.Key.enter,),),
                ((typer.Key.enter,),),
            ])
            self.assertEqual(ctrl.type.call_args_list, [
                (("hello",),),
                (("world",),),
                (("!",),),
            ])

    def test_apply_type_unicode(self) -> None:
        with patch("typer.Controller") as mock_ctrl_cls:
            ctrl = mock_ctrl_cls.return_value
            kt = typer.KeyboardTyper()
            kt.apply_type(0, "မင်္ဂလာပါ こんにちは 日本語")
            ctrl.type.assert_called_once_with("မင်္ဂလာပါ こんにちは 日本語")

    def test_apply_key_allowed_and_invalid(self) -> None:
        with patch("typer.Controller") as mock_ctrl_cls:
            ctrl = mock_ctrl_cls.return_value
            kt = typer.KeyboardTyper()
            for name in typer.ALLOWED_KEYS:
                kt.apply_key(name)
            self.assertEqual(ctrl.tap.call_count, len(typer.ALLOWED_KEYS))

            with self.assertRaises(ValueError):
                kt.apply_key("escape")


class TestServerCLIAndQR(unittest.TestCase):
    def test_parse_args_defaults_and_overrides(self) -> None:
        defaults = server.parse_args([])
        self.assertEqual(defaults.port, 8765)
        self.assertIsNone(defaults.host_ip)

        custom = server.parse_args(["--port", "9001", "--host-ip", "192.168.1.42"])
        self.assertEqual(custom.port, 9001)
        self.assertEqual(custom.host_ip, "192.168.1.42")

        with self.assertRaises(SystemExit):
            server.parse_args(["--port", "70000"])

    def test_show_qr_code_image_fallback(self) -> None:
        with patch("qrcode.QRCode.print_ascii", side_effect=UnicodeEncodeError("cp1252", "x", 0, 1, "bad")), \
             patch("qrcode.QRCode.make_image") as mock_make_image:
            server.show_qr_code("http://192.168.1.42:8765/?token=abc")
            mock_make_image.return_value.show.assert_called_once()


class TestPhoneKeyboardServer(unittest.TestCase):
    def setUp(self) -> None:
        self.mock_typer = MagicMock(spec=typer.KeyboardTyper)
        self.srv = server.PhoneKeyboardServer(("127.0.0.1", 0), "secret-token", self.mock_typer)
        self.port = self.srv.server_address[1]
        self.base_url = f"http://127.0.0.1:{self.port}"
        self.thread = threading.Thread(target=self.srv.serve_forever, daemon=True)
        self.thread.start()

    def tearDown(self) -> None:
        self.srv.shutdown()
        self.srv.server_close()
        self.thread.join(timeout=2)

    def _post(self, path: str, payload: object, token: str | None = "secret-token") -> int:
        data = json.dumps(payload).encode("utf-8")
        headers = {"Content-Type": "application/json"}
        if token is not None:
            headers["X-Token"] = token
        req = urllib.request.Request(self.base_url + path, data=data, headers=headers, method="POST")
        with urllib.request.urlopen(req) as resp:
            return resp.status

    def test_static_files_only(self) -> None:
        for path in ("/", "/?token=secret-token", "/index.html", "/app.js", "/style.css"):
            with urllib.request.urlopen(self.base_url + path) as resp:
                self.assertEqual(resp.status, 200)

        for bad_path in ("/server.py", "/../server.py", "/static/index.html", "/unknown"):
            with self.assertRaises(urllib.error.HTTPError) as ctx:
                urllib.request.urlopen(self.base_url + bad_path)
            self.assertEqual(ctx.exception.code, 404)

    def test_wrong_or_missing_token_returns_403_and_types_nothing(self) -> None:
        for bad_token in ("wrong", "", None):
            with self.assertRaises(urllib.error.HTTPError) as ctx:
                self._post("/api/type", {"client": "c1", "seq": 1, "back": 0, "text": "hi"}, token=bad_token)
            self.assertEqual(ctx.exception.code, 403)

            with self.assertRaises(urllib.error.HTTPError) as ctx:
                self._post("/api/key", {"client": "c1", "seq": 2, "key": "enter"}, token=bad_token)
            self.assertEqual(ctx.exception.code, 403)

        self.mock_typer.apply_type.assert_not_called()
        self.mock_typer.apply_key.assert_not_called()

    def test_type_unicode_and_validation(self) -> None:
        for seq, text in enumerate(["hello", "မင်္ဂလာပါ", "こんにちは", "日本語"], start=1):
            status = self._post("/api/type", {"client": "c1", "seq": seq, "back": 0, "text": text})
            self.assertEqual(status, 204)
        self.assertEqual(self.mock_typer.apply_type.call_count, 4)

        invalid_payloads = [
            {"client": "c1", "seq": 10, "back": -1, "text": "a"},
            {"client": "c1", "seq": 11, "back": 2001, "text": "a"},
            {"client": "c1", "seq": 12, "back": True, "text": "a"},
            {"client": "c1", "seq": 13, "back": 0, "text": 123},
            {"client": "", "seq": 14, "back": 0, "text": "a"},
            {"client": "c1", "seq": True, "back": 0, "text": "a"},
        ]
        for payload in invalid_payloads:
            with self.assertRaises(urllib.error.HTTPError) as ctx:
                self._post("/api/type", payload)
            self.assertEqual(ctx.exception.code, 400)

    def test_payload_over_16kb_returns_413(self) -> None:
        with self.assertRaises(urllib.error.HTTPError) as ctx:
            self._post("/api/type", {"client": "c1", "seq": 1, "back": 0, "text": "x" * 17000})
        self.assertEqual(ctx.exception.code, 413)

    def test_key_endpoint_and_seq_deduplication(self) -> None:
        status1 = self._post("/api/type", {"client": "c1", "seq": 1, "back": 0, "text": "abc"})
        status2 = self._post("/api/type", {"client": "c1", "seq": 1, "back": 0, "text": "abc"})
        self.assertEqual(status1, 204)
        self.assertEqual(status2, 204)
        self.mock_typer.apply_type.assert_called_once_with(0, "abc")

        status3 = self._post("/api/type", {"client": "c2", "seq": 1, "back": 0, "text": "xyz"})
        self.assertEqual(status3, 204)
        self.assertEqual(self.mock_typer.apply_type.call_count, 2)

        for seq, key in enumerate(["enter", "backspace", "tab", "left", "right", "up", "down"], start=10):
            self.assertEqual(self._post("/api/key", {"client": "c1", "seq": seq, "key": key}), 204)
            self.assertEqual(self._post("/api/key", {"client": "c1", "seq": seq, "key": key}), 204)
        self.assertEqual(self.mock_typer.apply_key.call_count, 7)

        with self.assertRaises(urllib.error.HTTPError) as ctx:
            self._post("/api/key", {"client": "c1", "seq": 99, "key": "space"})
        self.assertEqual(ctx.exception.code, 400)


if __name__ == "__main__":
    unittest.main()
