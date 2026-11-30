"""Control the running predator-prey app from any terminal, e.g. over SSH.

    python3 keys.py          then type keys; Ctrl-C to stop (the app
                             keeps running)
    python3 keys.py o        send keys and exit (here: overlays on/off)
    python3 keys.py q        quit the app

Keys (the same as on a keyboard plugged into the Pi):
    + / -   zoom in / out          [ / ]   previous / next species
    f       follow on / off        n       next member on screen
    o       overlays on / off      d       debug panel
    s       shake                  a       back to aquarium mode
    arrows  move the camera        q       quit the app

It writes to the app's key pipe (/tmp/predator_prey_keys), which the app
creates while it runs; run this as the same user as the app.
"""

import errno
import os
import sys

from terminal_keys import KEYS_PIPE


def _open_pipe():
    try:
        return os.open(KEYS_PIPE, os.O_WRONLY | os.O_NONBLOCK)
    except OSError as exc:
        if exc.errno in (errno.ENOENT, errno.ENXIO):
            raise SystemExit("The app isn't running (no %s)." % KEYS_PIPE)
        if exc.errno == errno.EACCES:
            raise SystemExit("No permission for %s: run this as the same user as the app." % KEYS_PIPE)
        raise


def main():
    fd = _open_pipe()
    if len(sys.argv) > 1:
        os.write(fd, " ".join(sys.argv[1:]).encode())
        return
    if not os.isatty(0):
        os.write(fd, sys.stdin.buffer.read())
        return
    import termios
    import tty
    print(__doc__.split("Keys (")[0].strip().splitlines()[0])
    print("Type keys (see `python3 keys.py --help`); Ctrl-C to stop.")
    saved = termios.tcgetattr(0)
    try:
        tty.setcbreak(0)
        new = termios.tcgetattr(0)
        new[3] &= ~termios.ECHO
        termios.tcsetattr(0, termios.TCSANOW, new)
        while True:
            data = os.read(0, 64)
            if not data:
                break
            try:
                os.write(fd, data)
            except OSError as exc:
                if exc.errno == errno.EPIPE:
                    print("\nThe app has stopped.")
                    break
                raise
            if b"q" in data.lower():
                print("\nSent quit.")
                break
    except KeyboardInterrupt:
        print()
    finally:
        termios.tcsetattr(0, termios.TCSADRAIN, saved)


if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] in ("-h", "--help"):
        print(__doc__)
    else:
        main()
