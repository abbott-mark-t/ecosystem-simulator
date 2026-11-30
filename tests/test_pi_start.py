"""usage: test_pi_start.py PI_APP_DIR
The starting view options (--start-zoom, --follow, --species, --overlays)
put the app where they say, a few frames after start. Each case runs in
its own process (the app scales species settings once per process)."""
import json, os, subprocess, sys
APP = os.path.abspath(sys.argv[1])
PROBE = """import json, sys
import main as m, species as sp
a = m.main(["--windowed", "--frames", "3", "--no-terminal-keys"] + sys.argv[1:])
c = a.camera
print("STATE " + json.dumps({"zoom": c.zoom_label(), "following": c.following,
    "species_mode": c.species_mode(), "everyone": c.everyone_mode(),
    "individual": c.follow_id >= 0, "species": sp.NAMES[c.follow_species],
    "overlays": a.show_overlays}))
"""
def run(*args):
    env = dict(os.environ, SDL_VIDEODRIVER="dummy")
    r = subprocess.run([sys.executable, "-c", PROBE] + list(args), cwd=APP, env=env,
                       capture_output=True, text=True)
    for line in r.stdout.splitlines():
        if line.startswith("STATE "):
            return json.loads(line[6:])
    return None   # refused (or crashed: r.stderr)
problems = []
def check(args, **want):
    got = run(*args)
    if got is None:
        problems.append("%s: no start" % " ".join(args)); return
    for k, v in want.items():
        if got[k] != v:
            problems.append("%s: %s %r, wanted %r" % (" ".join(args) or "(defaults)", k, got[k], v))
check([], zoom="all", following=False, overlays=False)
check(["--start-zoom", "x4", "--follow", "--species", "voles", "--overlays"],
      zoom="x4", species_mode=True, species="vole", overlays=True)
check(["--start-zoom", "6", "--follow", "--species", "hawk"],
      zoom="x6", individual=True, species="hawk", overlays=False)
check(["--start-zoom", "x2", "--follow"], zoom="x2", everyone=True)
check(["--start-zoom", "x6", "--species", "bear"], zoom="x6", following=False, species="bear")
for bad in (["--start-zoom", "x5"], ["--species", "wombat"]):
    if run(*bad) is not None:
        problems.append("%s accepted" % " ".join(bad))
print("\n".join(problems) or "start view: OK")
sys.exit(1 if problems else 0)
