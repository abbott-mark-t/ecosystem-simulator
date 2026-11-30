"""Do grazing voles form a grid? Pairs of grazing voles by offset, relative
to chance: a grid shows as pairs exactly one square apart (across, down,
diagonal) far more often than half a square apart; plus how many sit in
the middle of their square. usage: vole_grid.py pi|badge [CORE_DIR] [LABEL]
(v55: Pi 5.4x across/down, 36% mid-square; v56: 1.5x, 6%.)"""
import os, sys, types, random, math
sys.modules["micropython"] = types.SimpleNamespace(native=lambda f: f, viper=lambda f: f)
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import ecosystem_goals as EG
kind = sys.argv[1]
if len(sys.argv) > 2: EG.CORE = sys.argv[2]
label = sys.argv[3] if len(sys.argv) > 3 else ""
EG.PLATFORM_KIND = kind; EG.use_platform(kind)
sys.path.insert(0, EG.CORE); sp = EG.load_species({}); import world as W
ww, wh = EG.WORLDS[kind]; scale = ww * wh / EG.BADGE_AREA
if scale != 1.0: sp.scale_populations(scale)
V = sp.IDS["vole"]
H = [[0] * 10 for _ in range(10)]    # |dx|, |dy| in 4-unit bins, 0-40
pos = [[0] * 6 for _ in range(6)]   # position within square, 4-unit bins
for seed in (4, 5, 6):
    random.seed(seed)
    w = W.World(ww, wh, int(140 * scale) + 10); w.populate(); pool = w.pool; cs = w.food.cell_size
    for k in range(12 * 60 * 10):
        w.step(1 / 12.0)
        if k < 12 * 120 or k % 24: continue
        pts = [(pool.x[i], pool.y[i]) for i in range(pool.capacity)
               if pool.alive[i] and pool.species[i] == V and pool.state[i] == W.ST_GRAZE]
        for x, y in pts:
            pos[min(5, int((y % cs) // 4))][min(5, int((x % cs) // 4))] += 1
        for a in range(len(pts)):
            for b in range(a + 1, len(pts)):
                dx = abs(pts[a][0] - pts[b][0]); dy = abs(pts[a][1] - pts[b][1])
                if dx < 40 and dy < 40: H[int(dy // 4)][int(dx // 4)] += 1
far = sum(H[j][i] for j in range(10) for i in range(10) if 28 <= max(4 * i, 4 * j)) / float(
      sum(1 for j in range(10) for i in range(10) if 28 <= max(4 * i, 4 * j)))
r = lambda j, i: H[j][i] / far
axis = (r(0, 5) + r(0, 6) + r(5, 0) + r(6, 0)) / 4.0
diag = (r(5, 5) + r(5, 6) + r(6, 5) + r(6, 6)) / 4.0
half = (r(3, 3) + r(3, 4) + r(4, 3) + r(4, 4)) / 4.0
tot = float(sum(map(sum, pos)))
centre = (pos[2][2] + pos[2][3] + pos[3][2] + pos[3][3]) / tot
print("%-7s %-6s one square across/down %.1fx  diagonal %.1fx  half a square %.1fx  | within 4 of the middle %.0f%% (even: 11%%)"
      % (kind, label, axis, diag, half, 100 * centre))
