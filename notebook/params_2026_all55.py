# SCENARIO "all 55 pct tiles": same as params_2026.py, but every tile is a 55 pct high-output tile.
# Total supply airflow is unchanged (SUPPLY_TO_RACK_FLOW); only its distribution changes.
# =============================================================================
#  ACB DATA CENTER - ROOM 200 - 2026 LAYOUT  (plan "REVISED 12/01/2026")
#  Run:  python3 generate_case.py -p params_2026.py --force   (writes ./acbRoom200_2026/)
#
#  Geometry was read straight from the vector PDF (rack outlines, tile hatches),
#  in drawing points, and converted with the 2 ft floor tile = 20.25 pt.
#  Model axes: x = west->east, y = south->north (plan "N" arrow up), z = up.
#
#  Sources
#   [PLAN26]  017-2nd floor Data2 ... revised 12-01-26: pods, cabinets, 253 perforated
#             tiles (28 "universal high output" 55 pct, 225 "standard perforated" 26 pct)
#   [PLAN21]  2021 floor plan with rack kW (midterm Fig. 1)
#   [MIDTERM] 729 kW current IT load, 10 ft cold-aisle containment, 62-70 F
#  Lines marked ASSUMED are not in any file.
# =============================================================================

CFM = 0.000471947
FT = 0.3048
PT = 2 * FT / 20.25            # metres per drawing point (2 ft tile = 20.25 pt)
X0_PT, Y_SOUTH_PT, Y_NORTH_PT, X1_PT = 183.0, 1048.0, 232.0, 1142.0   # inner walls [pt]


def X(a, b):
    return ((a - X0_PT) * PT, (b - X0_PT) * PT)


def Y(top, bottom):
    """drawing y grows southwards; model y grows northwards"""
    return ((Y_SOUTH_PT - bottom) * PT, (Y_SOUTH_PT - top) * PT)


ROOM = dict(Lx=(X1_PT - X0_PT) * PT, Ly=(Y_SOUTH_PT - Y_NORTH_PT) * PT, Lz=14 * FT)  # height ASSUMED
CONTAINMENT_HEIGHT = 10 * FT      # [MIDTERM]
DOOR_HEIGHT = 7 * FT              # ASSUMED (gap above = containment leakage)
RACK_HEIGHT = 2.0                 # ASSUMED
PANEL = 0.2
CELL_SIZE = 0.20

SUPPLY_TEMP_C = (62 - 32) / 1.8   # ASSUMED (low end of 62-70 F)
SUPPLY_TO_RACK_FLOW = 1.15        # ASSUMED - replace with AHU airflow if you get it
TOTAL_SUPPLY_FLOW_SET = None      # e.g. 120000*CFM to override SUPPLY_TO_RACK_FLOW
WALL_TEMP_C = None
RACK_DESIGN_DT = 12.0             # ASSUMED

# airflow per tile ~ open area at the same plenum pressure -> a 55 pct tile passes 55/26 x a 26 pct tile
TILE_OPEN = {"STD": 0.55, "HO": 0.55}   # SCENARIO: every perforated tile replaced by a 55 pct high-output tile

TOTAL_IT_KW = 729.0               # [MIDTERM]; new pods share what the 2021 data doesn't cover

# -----------------------------------------------------------------------------
# Per-rack loads [kW] from the 2021 floor plan   [PLAN21]
# These are not published. To reproduce the reported results, put rack_loads_private.json
# (available from the authors on request) next to this file or in ../openfoam. Without it,
# every rack carries an equal share of TOTAL_IT_KW and results will differ from the report.
# -----------------------------------------------------------------------------
import json as _json, os as _os
_HERE = _os.path.dirname(_os.path.abspath(__file__))
_PRIV = [p for p in (_os.path.join(_HERE, "rack_loads_private.json"),
                     _os.path.join(_HERE, "..", "openfoam", "rack_loads_private.json")) if _os.path.exists(p)]
KW2021 = _json.load(open(_PRIV[0]))["KW2021"] if _PRIV else {}
RACK_LOADS = "per-rack (private file)" if _PRIV else "equal share (private rack loads not found)"

# -----------------------------------------------------------------------------
# 2026 rack rows [PLAN26]: pod, x-range [pt], y-band (top, bottom) [pt], cabinets, intake side,
#   kW source: a KW2021 key (same count -> per rack; different count -> pod total split evenly)
#   or "NEW" (shares the rest of TOTAL_IT_KW equally per cabinet)          ASSUMED
# -----------------------------------------------------------------------------
A, B, C, D = (290.5, 330.5), (371.0, 411.5), (451.5, 492.0), (533.0, 574.0)
E, F, G, H = (673.0, 713.5), (755.0, 796.0), (835.0, 876.0), (914.0, 954.5)
ROWS = [
    ("POD29", 255.0, 537.0, A, 13, "-y", "POD29"),
    ("POD30", 562.0, 737.0, A, 7, "-y", "POD31_2021"),
    ("POD25", 255.0, 455.0, B, 8, "+y", "POD25"),
    ("POD26", 481.0, 659.5, B, 7, "+y", "NEW"),
    ("POD27", 659.5, 787.0, B, 5, "+y", "NEW"),
    ("POD31", 806.0, 872.0, B, 2, "+y", "NEW"),
    ("POD20a", 912.0, 963.0, B, 2, "+y", "NEW"),
    ("POD32", 963.0, 1141.0, B, 7, "+y", "NEW"),
    ("POD21", 260.0, 436.0, C, 7, "-y", "POD21"),
    ("POD22", 461.0, 637.0, C, 7, "-y", "POD22"),
    ("POD23", 637.0, 790.0, C, 6, "-y", "POD23"),
    ("POD20b", 886.0, 963.0, C, 3, "-y", "NEW"),
    ("POD28", 963.0, 1141.0, C, 7, "-y", "NEW"),
    ("POD17", 260.0, 437.0, D, 7, "+y", "POD17"),
    ("POD18", 462.0, 637.0, D, 7, "+y", "POD18"),
    ("POD19", 637.0, 816.0, D, 7, "+y", "POD19"),
    ("POD20c", 912.0, 963.0, D, 2, "+y", "NEW"),
    ("POD24", 963.0, 1141.0, D, 7, "+y", "NEW"),
    ("POD13", 417.0, 589.0, E, 7, "-y", "POD13"),
    ("POD14", 624.0, 802.0, E, 7, "-y", "POD14"),
    ("POD15", 802.0, 980.0, E, 7, "-y", "POD15"),
    ("POD16", 1037.0, 1112.0, E, 3, "-y", "POD16"),
    ("POD09", 424.0, 598.0, F, 7, "+y", "POD09"),
    ("POD10", 634.0, 812.0, F, 7, "+y", "POD10"),
    ("POD11", 812.0, 991.0, F, 7, "+y", "POD11"),
    ("POD12", 1037.0, 1112.0, F, 3, "+y", "POD12"),
    ("POD05", 420.0, 599.0, G, 7, "-y", "POD05"),
    ("POD06", 625.0, 804.0, G, 7, "-y", "POD06"),
    ("POD07", 804.0, 983.0, G, 7, "-y", "POD07"),
    ("POD08", 1037.0, 1112.0, G, 3, "-y", "POD08"),
    ("POD01", 419.0, 598.0, H, 7, "+y", "POD01"),
    ("POD02", 673.0, 800.0, H, 6, "+y", "POD02"),
    ("POD03", 800.0, 927.0, H, 6, "+y", "POD03"),
    ("POD04", 927.0, 1097.0, H, 7, "+y", "NEW"),
]

# contained cold aisles: name, x-range, y-range [pt], ends that get doors   [PLAN26 + MIDTERM]
AISLES = [
    ("aisleTop",   255.0, 787.0, A[1], B[0], ("w", "e")),
    ("aisleMid",   256.8, 816.0, C[1], D[0], ("w", "e")),
    ("aisleCage",  883.3, 1141.0, C[1], D[0], ("w",)),      # east end is the wall
    ("aisleUpper", 417.0, 1112.0, E[1], F[0], ("w", "e")),
    ("aisleLower", 418.5, 1097.0, G[1], H[0], ("w", "e")),
]
# the tile row in front of POD31/20/32 (y 351-371 pt) has racks on one side only -> left open

# perforated tiles [PLAN26]: type, x0, x1, y_top, y_bottom [pt] (adjacent same-type tiles merged)
TILES = [
    ("STD", 256.76, 277.04, 329.04, 349.32),
    ("HO", 277.04, 297.2, 329.04, 349.32),
    ("STD", 297.2, 357.92, 329.04, 349.32),
    ("HO", 357.92, 378.08, 329.04, 349.32),
    ("STD", 378.08, 418.52, 329.04, 349.32),
    ("HO", 418.52, 438.68, 329.04, 349.32),
    ("STD", 438.68, 539.84, 329.04, 349.32),
    ("HO", 560.0, 580.28, 329.04, 349.32),
    ("STD", 580.28, 600.44, 329.04, 349.32),
    ("HO", 600.44, 620.6, 329.04, 349.32),
    ("STD", 620.6, 661.04, 329.04, 349.32),
    ("HO", 661.04, 681.32, 329.04, 349.32),
    ("STD", 681.32, 701.48, 329.04, 349.32),
    ("HO", 701.48, 721.76, 329.04, 349.32),
    ("STD", 721.76, 741.92, 329.04, 349.32),
    ("STD", 256.76, 378.08, 349.32, 369.48),
    ("HO", 378.08, 418.52, 349.32, 369.48),
    ("STD", 418.52, 458.96, 349.32, 369.48),
    ("HO", 479.12, 499.4, 349.32, 369.48),
    ("STD", 499.4, 519.56, 349.32, 369.48),
    ("HO", 519.56, 539.84, 349.32, 369.48),
    ("STD", 539.84, 560.0, 349.32, 369.48),
    ("HO", 560.0, 580.28, 349.32, 369.48),
    ("STD", 580.28, 600.44, 349.32, 369.48),
    ("HO", 600.44, 620.6, 349.32, 369.48),
    ("STD", 620.6, 661.04, 349.32, 369.48),
    ("HO", 661.04, 681.32, 349.32, 369.48),
    ("STD", 681.32, 701.48, 349.32, 369.48),
    ("HO", 701.48, 721.76, 349.32, 369.48),
    ("STD", 721.76, 741.92, 349.32, 369.48),
    ("HO", 741.92, 762.2, 349.32, 369.48),
    ("STD", 762.2, 782.36, 349.32, 369.48),
    ("STD", 802.4, 883.28, 350.88, 371.04),
    ("STD", 903.44, 1125.8, 350.88, 371.04),
    ("STD", 256.76, 277.04, 490.8, 510.96),
    ("HO", 277.04, 297.2, 490.8, 510.96),
    ("STD", 297.2, 317.48, 490.8, 510.96),
    ("HO", 317.48, 337.64, 490.8, 510.96),
    ("STD", 337.64, 357.92, 490.8, 510.96),
    ("HO", 357.92, 378.08, 490.8, 510.96),
    ("STD", 378.08, 398.36, 490.8, 510.96),
    ("HO", 398.36, 418.52, 490.8, 510.96),
    ("STD", 418.52, 438.68, 490.8, 510.96),
    ("STD", 458.96, 479.12, 490.8, 510.96),
    ("HO", 479.12, 499.4, 490.8, 510.96),
    ("STD", 499.4, 519.56, 490.8, 510.96),
    ("HO", 519.56, 539.84, 490.8, 510.96),
    ("STD", 539.84, 560.0, 490.8, 510.96),
    ("HO", 560.0, 580.28, 490.8, 510.96),
    ("STD", 580.28, 600.44, 490.8, 510.96),
    ("HO", 600.44, 620.6, 490.8, 510.96),
    ("STD", 620.6, 661.04, 490.8, 510.96),
    ("HO", 661.04, 681.32, 490.8, 510.96),
    ("STD", 681.32, 701.48, 490.8, 510.96),
    ("HO", 701.48, 721.76, 490.8, 510.96),
    ("STD", 721.76, 741.92, 490.8, 510.96),
    ("HO", 741.92, 762.2, 490.8, 510.96),
    ("STD", 762.2, 782.36, 490.8, 510.96),
    ("HO", 782.36, 802.64, 490.8, 510.96),
    ("STD", 883.28, 1125.8, 492.36, 512.52),
    ("STD", 256.76, 438.68, 510.96, 531.24),
    ("STD", 458.96, 802.64, 510.96, 531.24),
    ("STD", 903.44, 1125.8, 512.52, 532.8),
    ("STD", 418.52, 600.44, 713.16, 733.32),
    ("STD", 620.6, 984.56, 713.16, 733.32),
    ("STD", 1045.16, 1105.76, 713.16, 733.32),
    ("STD", 418.52, 600.44, 733.32, 753.6),
    ("STD", 620.6, 681.32, 733.32, 753.6),
    ("STD", 701.48, 984.56, 733.32, 753.6),
    ("STD", 1045.16, 1065.32, 733.32, 753.6),
    ("STD", 681.32, 701.48, 734.16, 754.32),
    ("STD", 418.52, 600.44, 874.8, 895.08),
    ("STD", 620.6, 984.56, 874.8, 895.08),
    ("STD", 1025.0, 1085.6, 874.8, 895.08),
    ("STD", 418.52, 600.44, 895.08, 915.24),
    ("STD", 681.32, 964.28, 895.08, 915.24),
    ("STD", 1025.0, 1085.6, 895.08, 915.24),
    ("STD", 964.28, 984.56, 895.68, 915.84),
]

# ceiling return grilles over hot aisles / hot areas                     ASSUMED locations
RETURNS = [
    ("retNorth",  255.0, 787.0, 245.0, 288.0),
    ("retBC",     255.0, 1141.0, 413.0, 450.0),
    ("retMiddle", 260.0, 1141.0, 590.0, 655.0),
    ("retFG",     420.0, 1112.0, 798.0, 833.0),
    ("retSouth",  419.0, 1097.0, 957.0, 992.0),
]

# solids [PLAN26]
FIXED_OBSTACLES_PT = [
    ("neStair",     920.0, 1142.0, 232.0, 252.0),
    ("mechChase",   183.0, 230.0, 668.0, 822.0),
    ("westWall",    183.0, 197.0, 822.0, 940.0),
    ("elevator",    183.0, 323.0, 940.0, 1048.0),
    ("southAlcove", 418.0, 935.0, 994.0, 1048.0),
    ("pod33",       230.0, 280.0, 786.0, 827.0),   # 2 hub/monitor racks (~0.1 kW): solid
]

AIR = dict(rho=1.2, cp=1006.0, mu=1.8e-5, Pr=0.71)
ITERATIONS = 2000
WRITE_EVERY = 500
N_PROCS = 4
HIGH_ACCURACY = False
SAMPLE_DEPTH = 0.20
CASE_DIR = "acbRoom200_2026_all55"


# =============================================================================
#  build RACKS / VENTS / OBSTACLES (no need to edit)
# =============================================================================
def _kw_table():
    loads, new_cab = {}, 0
    for pod, x0, x1, band, n, intake, src in ROWS:
        if src == "NEW" or src not in KW2021:
            new_cab += n
            continue
        old = KW2021[src]
        loads[pod] = list(old) if len(old) == n else [sum(old) / n] * n
    known = sum(sum(v) for v in loads.values())
    share = max(0.0, TOTAL_IT_KW - known) / new_cab if new_cab else 0.0
    for pod, x0, x1, band, n, intake, src in ROWS:
        if src == "NEW" or src not in KW2021:
            loads[pod] = [share] * n
    return loads, known, share


def _gaps(lo, hi, intervals):
    out, cur = [], lo
    for a, b in sorted(intervals):
        if b <= cur + 1e-9 or a >= hi - 1e-9:
            continue
        if a > cur + 1e-9:
            out.append((cur, a))
        cur = max(cur, b)
    if cur < hi - 1e-9:
        out.append((cur, hi))
    return out


def _overlap(r1, r2):
    return min(r1[1], r2[1]) - max(r1[0], r2[0]) > 1e-6


def _build():
    Lx, Ly, Lz = ROOM["Lx"], ROOM["Ly"], ROOM["Lz"]
    racks, obst, vents = [], [], []
    loads, known, share = _kw_table()
    rowboxes = []
    for pod, x0, x1, band, n, intake, src in ROWS:
        xr, yr = X(x0, x1), Y(*band)
        rowboxes.append((xr, yr))
        w = (xr[1] - xr[0]) / n
        for i, kw in enumerate(loads[pod]):
            rx = (xr[0] + i * w, xr[0] + (i + 1) * w)
            name = f"{pod}_R{i + 1:02d}"
            if kw > 0:
                racks.append(dict(name=name, x=rx, y=yr, height=RACK_HEIGHT, power=kw * 1000.0,
                                  intake=intake, flow=None))
            else:
                obst.append(dict(name=name, x=rx, y=yr, z=(0.0, RACK_HEIGHT)))
    # containment: roof, panels above racks, panels across gaps in the rack rows, doors
    for nm, a, b, t, bt, ends in AISLES:
        ax, ay = X(a, b), Y(t, bt)
        obst.append(dict(name=nm + "_roof", x=ax, y=ay,
                         z=(CONTAINMENT_HEIGHT, CONTAINMENT_HEIGHT + PANEL)))
        for side in ("n", "s"):
            sy = (ay[1], ay[1] + PANEL) if side == "n" else (ay[0] - PANEL, ay[0])
            touching = [(rx, ry) for rx, ry in rowboxes if _overlap(ry, sy) and _overlap(rx, ax)]
            for g0, g1 in _gaps(ax[0], ax[1], [rx for rx, _ in touching]):
                obst.append(dict(name=f"{nm}_wall_{side}_{len(obst)}", x=(g0, g1), y=sy,
                                 z=(0.0, CONTAINMENT_HEIGHT)))
            for rx, ry in touching:
                obst.append(dict(name=f"{nm}_top_{len(obst)}", x=(max(rx[0], ax[0]), min(rx[1], ax[1])),
                                 y=ry, z=(RACK_HEIGHT, CONTAINMENT_HEIGHT)))
        for side in ends:
            sx = (ax[0] - PANEL, ax[0]) if side == "w" else (ax[1], ax[1] + PANEL)
            obst.append(dict(name=f"{nm}_door_{side}", x=sx, y=ay, z=(0.0, DOOR_HEIGHT)))
    # tiles -> supply vents, flow split by open area
    rack_flow = sum(r["power"] for r in racks) / (AIR["rho"] * AIR["cp"] * RACK_DESIGN_DT)
    total = TOTAL_SUPPLY_FLOW_SET if TOTAL_SUPPLY_FLOW_SET else SUPPLY_TO_RACK_FLOW * rack_flow
    weights = []
    for ty, a, b, t, bt in TILES:
        xr, yr = X(a, b), Y(t, bt)
        weights.append((xr[1] - xr[0]) * (yr[1] - yr[0]) * TILE_OPEN[ty])
    for i, (ty, a, b, t, bt) in enumerate(TILES):
        vents.append(dict(name=f"tile{ty}{i:02d}", kind="supply", face="floor", a=X(a, b), b=Y(t, bt),
                          flow=total * weights[i] / sum(weights)))
    for nm, a, b, t, bt in RETURNS:
        vents.append(dict(name=nm, kind="return", face="ceiling", a=X(a, b), b=Y(t, bt)))
    for nm, a, b, t, bt in FIXED_OBSTACLES_PT:
        obst.append(dict(name=nm, x=X(a, b), y=Y(t, bt), z=(0.0, Lz)))
    for o in obst:
        o["x"] = (max(0.0, o["x"][0]), min(Lx, o["x"][1]))
        o["y"] = (max(0.0, o["y"][0]), min(Ly, o["y"][1]))
        o["z"] = (max(0.0, o["z"][0]), min(Lz, o["z"][1]))
    obst = [o for o in obst if o["x"][1] - o["x"][0] > 1e-6 and o["y"][1] - o["y"][0] > 1e-6]
    return racks, vents, obst, total, known, share


RACKS, VENTS, OBSTACLES, TOTAL_SUPPLY_FLOW, KNOWN_KW, NEW_KW_PER_CABINET = _build()
