import threading
from pynput.keyboard import Controller, Key


ALLOWED_KEYS: dict[str, Key] = {
    "enter": Key.enter,
    "backspace": Key.backspace,
    "tab": Key.tab,
    "left": Key.left,
    "right": Key.right,
    "up": Key.up,
    "down": Key.down,
}


class KeyboardTyper:
    """Thread-safe Windows keyboard injector using pynput."""

    def __init__(self) -> None:
        self._controller = Controller()
        self._lock = threading.Lock()

    def apply_type(self, back: int, text: str) -> None:
        """Press Backspace `back` times, then type `text` (converting newlines to Enter)."""
        normalized = text.replace("\r\n", "\n").replace("\r", "\n")
        segments = normalized.split("\n")

        with self._lock:
            for _ in range(back):
                self._controller.tap(Key.backspace)

            for idx, segment in enumerate(segments):
                if segment:
                    self._controller.type(segment)
                if idx < len(segments) - 1:
                    self._controller.tap(Key.enter)

    def apply_key(self, key_name: str) -> None:
        """Press a single allowed special key."""
        key = ALLOWED_KEYS.get(key_name)
        if key is None:
            raise ValueError(f"Unsupported key: {key_name}")
        with self._lock:
            self._controller.tap(key)
