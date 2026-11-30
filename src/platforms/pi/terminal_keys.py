"""Keys typed somewhere other than the app's window -- so it can be
controlled over SSH, with no keyboard plugged into the Pi:

- TerminalKeys: the terminal the app was started from (e.g. an SSH
  session running main.py).
- PipeKeys: a named pipe (KEYS_PIPE) that keys.py writes to, for when the
  app is already running (e.g. started at boot).

Both feed raw terminal bytes through KeyParser, which uses the same keys
as the app's window (see keyboard_input.py). A terminal reports a key
press, not how long it's held, so each arrow press pans for PAN_HOLD
seconds; holding the key down repeats it, so the camera keeps moving.
"""

import os
import select
import time

KEYS_PIPE = "/tmp/predator_prey_keys"
PAN_HOLD = 0.35     # seconds an arrow press keeps panning (key repeat refreshes it)

CHAR_ACTIONS = {
    "+": "zoom_in", "=": "zoom_in", "-": "zoom_out", "_": "zoom_out",
    "[": "species_prev", ",": "species_prev", "]": "species_next", ".": "species_next",
    "f": "follow_toggle", "n": "next_member", "o": "overlay_toggle", "d": "debug_toggle",
    "a": "aquarium", "s": "shake", "q": "quit",
}
ARROWS = {"A": (0, -1), "B": (0, 1), "C": (1, 0), "D": (-1, 0)}   # up, down, right, left


class KeyParser:
    """Bytes from a terminal -> actions: intent names from CHAR_ACTIONS
    ("shake" and "quit" included) and ("pan", dx, dy) for arrow keys."""

    def __init__(self):
        self._buf = ""

    def feed(self, data):
        s = self._buf + data.decode("latin-1")
        self._buf = ""
        out = []
        i = 0
        while i < len(s):
            ch = s[i]
            if ch == "\x1b":
                # Arrow keys: ESC [ A..D (or ESC O A..D). Keep an unfinished
                # sequence for the next read; drop a lone Esc.
                if i + 1 >= len(s) or (s[i + 1] in "[O" and i + 2 >= len(s)):
                    self._buf = s[i:]
                    break
                if s[i + 1] in "[O":
                    d = ARROWS.get(s[i + 2])
                    if d:
                        out.append(("pan",) + d)
                    i += 3
                else:
                    i += 1
                continue
            action = CHAR_ACTIONS.get(ch.lower())
            if action:
                out.append(action)
            i += 1
        return out


class _Source:
    def __init__(self):
        self.parser = KeyParser()
        self.fd = None

    def read(self):
        """Actions typed since the last call (never waits)."""
        if self.fd is None:
            return []
        data = b""
        try:
            while select.select([self.fd], [], [], 0)[0]:
                chunk = os.read(self.fd, 256)
                if not chunk:
                    break
                data += chunk
        except OSError:
            return []
        return self.parser.feed(data) if data else []


class TerminalKeys(_Source):
    """Keys typed in the terminal the app runs in. The terminal is put in
    character-at-a-time mode with no echo while the app runs, and restored
    by close() (Ctrl-C still works)."""

    def __init__(self, fd=0):
        _Source.__init__(self)
        self._saved = None
        try:
            import termios
            import tty
            if not os.isatty(fd):
                return
            self._saved = termios.tcgetattr(fd)
            tty.setcbreak(fd)
            new = termios.tcgetattr(fd)
            new[3] &= ~termios.ECHO
            termios.tcsetattr(fd, termios.TCSANOW, new)
            self.fd = fd
        except Exception:
            self.fd = None

    def close(self):
        if self.fd is not None and self._saved is not None:
            try:
                import termios
                termios.tcsetattr(self.fd, termios.TCSADRAIN, self._saved)
            except Exception:
                pass
        self.fd = None


class PipeKeys(_Source):
    """Keys written to the named pipe KEYS_PIPE (by keys.py, or e.g.
    `echo o > /tmp/predator_prey_keys`). Only the same user can write."""

    def __init__(self, path=KEYS_PIPE):
        _Source.__init__(self)
        self.path = path
        self._keep = None
        try:
            if os.path.exists(path) and not _is_fifo(path):
                return
            if not os.path.exists(path):
                os.mkfifo(path, 0o600)
            self.fd = os.open(path, os.O_RDONLY | os.O_NONBLOCK)
            # Hold a writer open too, so the pipe never reads as closed
            # between keys.py sessions.
            self._keep = os.open(path, os.O_WRONLY | os.O_NONBLOCK)
        except (OSError, AttributeError):
            self.close()

    def close(self):
        for fd in (self.fd, self._keep):
            if fd is not None:
                try:
                    os.close(fd)
                except OSError:
                    pass
        if self.fd is not None:
            try:
                os.unlink(self.path)
            except OSError:
                pass
        self.fd = self._keep = None


def _is_fifo(path):
    import stat
    return stat.S_ISFIFO(os.stat(path).st_mode)


class Pan:
    """Turns arrow presses into a steady pan direction."""

    def __init__(self):
        self.until = [0.0, 0.0, 0.0, 0.0]   # left, right, up, down

    def press(self, dx, dy):
        t = time.monotonic() + PAN_HOLD
        if dx < 0:
            self.until[0] = t
        elif dx > 0:
            self.until[1] = t
        if dy < 0:
            self.until[2] = t
        elif dy > 0:
            self.until[3] = t

    def vector(self):
        now = time.monotonic()
        left, right, up, down = [u > now for u in self.until]
        return float(right) - float(left), float(down) - float(up)
