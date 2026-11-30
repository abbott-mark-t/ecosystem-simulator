"""Assemble a device's app folder from the shared core and its platform.

    python3 build.py badge [OUT_DIR]   (default OUT_DIR: build/predator_prey)
    python3 build.py pi [OUT_DIR]      (default OUT_DIR: build/predator_prey_pi)

The badge loads an app from one flat folder, so the core modules and the
platform's own files are copied side by side; the core imports its
modules by bare name, which works the same there and on other devices.
Module names must not clash with anything the badge's menu app has
already imported in the same Python session (it uses `app`, `ui`, ...).
"""

import os
import shutil
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
CORE = ("species.py", "world.py", "camera.py", "filters.py", "render.py", "controller.py")
TAKEN = {"app", "ui", "easing", "icons", "opening", "achievements", "celebration",
         "gallery", "mona3d", "pico3d", "input"}


def build(platform, out):
    src_platform = os.path.join(HERE, "platforms", platform)
    if os.path.exists(out):
        shutil.rmtree(out)
    os.makedirs(out)
    names = [os.path.join(HERE, "core", n) for n in CORE]
    names += [os.path.join(src_platform, n) for n in sorted(os.listdir(src_platform))
              if not n.startswith(".") and n != "__pycache__"]
    seen = set()
    for path in names:
        name = os.path.basename(path)
        if name in seen:
            raise SystemExit("duplicate module " + name)
        seen.add(name)
        if name.endswith(".py") and name[:-3] in TAKEN:
            raise SystemExit("module name %s clashes with the badge menu" % name)
        shutil.copy(path, os.path.join(out, name))
    return sorted(seen)


if __name__ == "__main__":
    platform = sys.argv[1] if len(sys.argv) > 1 else "badge"
    default = "predator_prey" if platform == "badge" else "predator_prey_" + platform
    out = sys.argv[2] if len(sys.argv) > 2 else os.path.join(HERE, "build", default)
    files = build(platform, out)
    print("built %s -> %s (%s)" % (platform, out, ", ".join(files)))
