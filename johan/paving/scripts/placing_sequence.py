"""Corner-first placing sequence for the reachable open plan slots, drawn on the plan."""
import csv, json, math, sys
sys.path.insert(0, "/home/johankim/ctrl-team-ssh/src")
import numpy as np
import matplotlib; matplotlib.use("Agg"); import matplotlib.pyplot as plt
from paving import learn_place as lp, stack
ROOT = "/home/johankim/ctrl-team-ssh"
store = json.load(open(f"{ROOT}/data/site/positions.json"))
rows = lp.taught_slots(store); fit = lp.fit_bed(rows)
plan = list(csv.DictReader(open(sys.argv[1])))
FRESH = "--fresh" in sys.argv     # Johan 29 Nov: the robot-placed (green) slots are laid again too, with the slide
ROBOT = set() if FRESH else {143, 144, 145, 147, 148, 156, 158}
S = {}
for r in plan:
    o = int(r["laying_order"]); a = int(float(r["angle_deg"])) % 180
    L, W = float(r["length_mm"]), float(r["width_mm"])
    w, h = (L, W) if a == 0 else (W, L)
    x, y = float(r["x_mm"]), float(r["y_mm"])
    p = lp.predict(fit, rows, x, y, a)
    S[o] = dict(o=o, x=x, y=y, w=w, h=h, a=a, laid=(r["already_laid"] == "True") or o in ROBOT, robot=o in ROBOT,
                bx=p.x, by=p.y, q=p.q, reach=math.hypot(p.x, p.y), skip=r["ellipse_status"] != "lay")
def sides(s, occ):
    """which sides (-x,+x,-y,+y) touch an occupied stone; frame counts as occupied"""
    t = {}
    for k, (dx, dy) in {"-x": (-1, 0), "+x": (1, 0), "-y": (0, -1), "+y": (0, 1)}.items():
        edge = (s["x"] + dx * s["w"] / 2, s["y"] + dy * s["h"] / 2)
        hit = (dx and not 3 < edge[0] < 2432) or (dy and not 3 < edge[1] < 2432)
        for o in occ:
            u = S[o]
            if dx and abs(edge[0] - (u["x"] - dx * u["w"] / 2)) < 4 and min(s["y"] + s["h"]/2, u["y"] + u["h"]/2) - max(s["y"] - s["h"]/2, u["y"] - u["h"]/2) > 20: hit = True
            if dy and abs(edge[1] - (u["y"] - dy * u["h"] / 2)) < 4 and min(s["x"] + s["w"]/2, u["x"] + u["w"]/2) - max(s["x"] - s["w"]/2, u["x"] - u["w"]/2) > 20: hit = True
        t[k] = hit
    return t
reach = [o for o, s in S.items() if not s["laid"] and not s["skip"] and 380 < s["reach"] < 1000 and s["bx"] > -520]
occ = {o for o, s in S.items() if s["laid"]}
seq = []
while True:
    cand = []
    for o in reach:
        if o in occ: continue
        t = sides(S[o], occ); n = sum(t.values())
        if n == 0 or n == 4: continue
        corner = (t["-x"] or t["+x"]) and (t["-y"] or t["+y"]) and not (t["-x"] and t["+x"]) and not (t["-y"] and t["+y"])
        cand.append((S[o]["y"] - S[o]["h"] / 2, 0 if corner else 1, -S[o]["x"], o, t, corner))   # front row first (lowest bottom edge), corner first within it
    if not cand: break
    c = min(cand); o, t = c[3], c[4]
    free = [k for k, v in t.items() if not v]
    U = {"-x": (-1, 0), "+x": (1, 0), "-y": (0, -1), "+y": (0, 1)}
    d = np.sum([U[k] for k in free], axis=0).astype(float)
    if fit["mirror"]: d[1] = -d[1]
    d = fit["R"] @ d                                   # come-in direction in robot base x y
    Rq = stack.quat_to_R(S[o]["q"]); la = Rq[:2, 0] / np.linalg.norm(Rq[:2, 0]); ca = np.array([-la[1], la[0]])
    xa = la if abs(la[0]) >= abs(ca[0]) else ca; xa = xa * np.sign(xa[0]); ya = np.array([-xa[1], xa[0]])
    d = d / max(np.linalg.norm(d), 1e-9); sx, sy = [int(np.sign(v)) if abs(v) > 0.3 else 0 for v in (float(d @ xa), float(d @ ya))]
    seq.append(dict(o=o, corner=c[5], free=free, sides=(sx, sy), base=(round(S[o]["bx"]), round(S[o]["by"])), taught=f"plan_{o}" in store))
    occ.add(o)
left = [o for o in reach if o not in occ]
for o in left: print("closed:", o, sides(S[o], occ))
for i, s in enumerate(seq, 1):
    u = S[s['o']]; shape = 'long along x' if u['w'] > u['h'] else 'long along y'
    how = f"diagonal (run5 --open-sides {s['o']}:{s['sides'][0]},{s['sides'][1]})" if s['corner'] else "straight down (no slide)"
    print(f"{i:2d}. plan_{s['o']:<4d} {shape:13s} {how:42s} base {s['base']}  {'taught' if s['taught'] else 'predicted'}")
print("not placeable (closed or squeezed):", left)
fig, ax = plt.subplots(figsize=(11, 8))
xs = [S[o]["x"] for o in reach + list(ROBOT)]; ys = [S[o]["y"] for o in reach + list(ROBOT)]
for o, s in S.items():
    if not (min(xs) - 300 < s["x"] < max(xs) + 300 and min(ys) - 300 < s["y"] < max(ys) + 300): continue
    col = "#9aa5b1" if s["laid"] and not s["robot"] else "#4c9a6a" if s["robot"] else "#ffffff"
    ax.add_patch(plt.Rectangle((s["x"] - s["w"]/2, s["y"] - s["h"]/2), s["w"], s["h"], fc=col, ec="#333", lw=0.8))
    ax.text(s["x"], s["y"] + 22, str(o), ha="center", va="center", fontsize=6, color="#555")
for i, s in enumerate(seq, 1):
    u = S[s["o"]]
    ax.add_patch(plt.Rectangle((u["x"] - u["w"]/2, u["y"] - u["h"]/2), u["w"], u["h"], fc="#f4c542" if s["corner"] else "#f6e3a1", ec="#333", lw=1))
    ax.text(u["x"], u["y"] - 12, f"#{i}", ha="center", va="center", fontsize=11, weight="bold")
    if not s["corner"]:
        ax.text(u["x"], u["y"] + 14, "straight down", ha="center", va="center", fontsize=6, color="#c0392b")
        continue
    for k in s["free"]:
        dx, dy = {"-x": (-1, 0), "+x": (1, 0), "-y": (0, -1), "+y": (0, 1)}[k]
        ax.annotate("", xy=(u["x"] + dx * u["w"] / 4, u["y"] + dy * u["h"] / 4), xytext=(u["x"] + dx * (u["w"]/2 + 45), u["y"] + dy * (u["h"]/2 + 45)),
                    arrowprops=dict(arrowstyle="->", color="#c0392b", lw=1.2))
ax.set_aspect("equal"); ax.autoscale_view(); ax.set_xlabel("plan x (mm)"); ax.set_ylabel("plan y (mm)")
ax.set_title(("All reachable slots laid fresh with run5 slide-in" if FRESH else "Placing sequence") + " (#1..): grey = laid before, gold = corner: diagonal run5 slide (red arrows = come in from), pale = one free side: straight down")
ax.title.set_fontsize(9)
plt.tight_layout(); plt.savefig("/tmp/sequence.png", dpi=130)
