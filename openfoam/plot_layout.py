#!/usr/bin/env python3
"""Top-view plot of the model built from a params file -> layout_check.png.
Compare it with the floor plan before running the CFD.   python3 plot_layout.py [params_2026.py]
Racks are coloured by power only when the private per-rack loads are present; otherwise they are grey."""
import importlib.util, os, sys
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import Rectangle
from matplotlib import cm, colors

HERE = os.path.dirname(os.path.abspath(__file__))
args = [a for a in sys.argv[1:] if not a.startswith("--")]
GREY = "--grey" in sys.argv            # never colour racks by power
NO_VENT_LABELS = "--no-vent-labels" in sys.argv
path = args[0] if args else os.path.join(HERE, "params_2026.py")
spec = importlib.util.spec_from_file_location("params", path)
P = importlib.util.module_from_spec(spec); spec.loader.exec_module(P)

Lx, Ly = P.ROOM["Lx"], P.ROOM["Ly"]
fig, ax = plt.subplots(figsize=(14, 11.5))
ax.add_patch(Rectangle((0, 0), Lx, Ly, fill=False, lw=2))

def box(x, y, **kw):
    ax.add_patch(Rectangle((x[0], y[0]), x[1] - x[0], y[1] - y[0], **kw))

for v in P.VENTS:
    if v["face"] in ("floor", "ceiling"):
        sup = v["kind"] == "supply"
        box(v["a"], v["b"], fc="#9ecae1" if sup else "none", ec="#08519c" if sup else "#cb181d",
            lw=1 if sup else 1.5, ls="-" if sup else "--", alpha=0.8, zorder=1)
        if not NO_VENT_LABELS:
            ax.text(sum(v["a"]) / 2, v["b"][1] - 0.15, v["name"], ha="center", va="top", fontsize=7,
                    color="#08519c" if sup else "#cb181d", zorder=5)
for o in P.OBSTACLES:
    if o["name"].endswith("_top") or o["name"].endswith("_roof"):
        continue
    box(o["x"], o["y"], fc="#525252", ec="none", alpha=0.9 if o["z"][0] == 0 else 0.3, zorder=2)
powers = [r["power"] for r in P.RACKS]
per_rack = (max(powers) - min(powers) > 1.0) and not GREY   # equal loads or --grey -> no colour scale
pmax = max(powers)
norm = colors.Normalize(0, pmax / 1000)
cmap = matplotlib.colormaps["YlOrRd"]
arrow = {"-y": (0, -1), "+y": (0, 1), "-x": (-1, 0), "+x": (1, 0)}
labelled = set()
for r in P.RACKS:
    fc = cmap(norm(r["power"] / 1000)) if per_rack else "#AEB6C0"
    box(r["x"], r["y"], fc=fc, ec="k", lw=0.4, zorder=3)
    cx, cy = sum(r["x"]) / 2, sum(r["y"]) / 2
    dx, dy = arrow[r["intake"]]
    # arrow shows the airflow direction through the rack (intake -> exhaust)
    ax.annotate("", xy=(cx - 0.35 * dx, cy - 0.35 * dy), xytext=(cx + 0.35 * dx, cy + 0.35 * dy),
                arrowprops=dict(arrowstyle="->", lw=0.6), zorder=4)
    pod = r["name"].split("_")[0]
    if pod not in labelled:
        labelled.add(pod)
        ax.text(r["x"][0], r["y"][1] + 0.08, pod, fontsize=7, ha="left", va="bottom", zorder=6)
if per_rack:
    sm = cm.ScalarMappable(norm=norm, cmap=cmap)
    fig.colorbar(sm, ax=ax, shrink=0.6, label="rack power [kW]")
ax.set_xlim(-0.5, Lx + 0.5); ax.set_ylim(-0.5, Ly + 0.5); ax.set_aspect("equal")
ax.set_xlabel("x [m]  (plan columns, west -> east)"); ax.set_ylabel("y [m]  (plan rows, south -> north)")
tot = sum(r["power"] for r in P.RACKS) / 1000
ax.set_title(f"Model layout: {len(P.RACKS)} powered racks, {tot:.0f} kW total  |  blue = supply floor tiles "
             f"(contained aisles), red dashed = ceiling returns, dark grey = solid/blanked/panels,\n"
             f"arrows = airflow through rack (intake -> exhaust)", fontsize=10)
out = os.path.join(os.path.dirname(os.path.abspath(path)), "layout_check.png")
fig.tight_layout(); fig.savefig(out, dpi=130)
print("wrote", out)
