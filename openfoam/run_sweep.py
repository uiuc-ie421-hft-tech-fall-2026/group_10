#!/usr/bin/env python3
"""
Tile-upgrade study: runs 8 OpenFOAM cases back to back and collects one table.

    layouts : current tile mix (params_2026.py)  vs  all 55 pct tiles (params_2026_all55.py)
    airflow : total supply = 1.15, 1.0, 0.9, 0.8 x total rack airflow

Run from this folder in the Ubuntu terminal (takes a few hours; leave it running):
    python3 run_sweep.py                     # all 8 cases
    python3 run_sweep.py --flows 1.0 0.9     # a subset
    python3 run_sweep.py --collect-only      # just rebuild the table from finished cases

Output: sweep_results.csv + sweep_results.txt (also printed), one row per case:
    hottest rack inlet, racks over 27 C / 32 C, RCI_HI, RTI, mean return T, energy balance.
Metric definitions (ASHRAE TC 9.9 / Herrlin):
    RCI_HI = [1 - sum(max(0, T_in - 27)) / ((32 - 27) * n)] * 100 %   (100 % = no rack over 27 C)
    RTI    = (T_return - T_supply) / dT_racks * 100 %   (<100 % bypass, >100 % recirculation)
"""
import argparse
import csv
import glob
import importlib.util
import json
import os
import re
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
LAYOUTS = {"current": "params_2026.py", "all55": "params_2026_all55.py"}
FLOWS = [1.15, 1.0, 0.9, 0.8]
T_REC, T_ALLOW = 27.0, 32.0
K = 273.15
OPENFOAM_BASHRC = "/opt/openfoam14/etc/bashrc"


def make_params(layout, flow):
    src = open(os.path.join(HERE, LAYOUTS[layout])).read()
    tag = f"{layout}_q{int(round(flow * 100)):03d}"
    src, n1 = re.subn(r"^SUPPLY_TO_RACK_FLOW = [0-9.]+", f"SUPPLY_TO_RACK_FLOW = {flow}", src, flags=re.M)
    src, n2 = re.subn(r'^CASE_DIR = "[^"]*"', f'CASE_DIR = "sweep_{tag}"', src, flags=re.M)
    if n1 != 1 or n2 != 1:
        sys.exit(f"could not set SUPPLY_TO_RACK_FLOW / CASE_DIR in {LAYOUTS[layout]}")
    path = os.path.join(HERE, f"params_sweep_{tag}.py")
    open(path, "w").write(src)
    return tag, path, os.path.join(HERE, f"sweep_{tag}")


def last(case, name):
    d = os.path.join(case, "postProcessing", name)
    best = None
    for f in glob.glob(os.path.join(d, "*", "*.dat")):
        rows = [l.split() for l in open(f) if l.strip() and not l.startswith("#")]
        if rows and (best is None or float(rows[-1][0]) >= best[0]):
            best = (float(rows[-1][0]), float(rows[-1][1]))
    return None if best is None else best[1]


def metrics(case, params_path):
    spec = importlib.util.spec_from_file_location("p", params_path)
    P = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(P)
    meta = json.load(open(os.path.join(case, "report_meta.json")))
    tsup = meta["Tsup"] - K
    inlets_mean, inlets_max = [], []
    for r in meta["racks"]:
        m = last(case, f"{r['name']}_intake_meanT")
        x = last(case, f"{r['name']}_intake_maxT")
        if m is not None:
            inlets_mean.append(m - K)
        if x is not None:
            inlets_max.append((x - K, r["name"]))
    if not inlets_mean:
        return None
    q_out, m_out, phiT_out = 0.0, 0.0, 0.0
    for v in meta["vents"]:
        if v["kind"] != "return":
            continue
        m = last(case, f"{v['name']}_massFlow")
        pt = last(case, f"{v['name']}_phiT")
        if m is None or pt is None:
            continue
        m_out += m
        phiT_out += pt
        q_out += meta["cp"] * (pt - meta["Tsup"] * m)
    t_ret = phiT_out / m_out - K if m_out > 0 else float("nan")
    q_racks = sum(r["power"] for r in meta["racks"])
    dt_racks = P.RACK_DESIGN_DT
    n = len(inlets_mean)
    rci = (1 - sum(max(0.0, t - T_REC) for t in inlets_mean) / ((T_ALLOW - T_REC) * n)) * 100
    hottest = max(inlets_max) if inlets_max else (float("nan"), "")
    rack_flow = q_racks / (P.AIR["rho"] * P.AIR["cp"] * dt_racks)
    supply = P.TOTAL_SUPPLY_FLOW_SET or P.SUPPLY_TO_RACK_FLOW * rack_flow
    return dict(
        supply_x_rack=round(supply / rack_flow, 3),
        supply_m3s=round(supply, 2),
        supply_CFM=round(supply / P.CFM),
        hottest_inlet_C=round(hottest[0], 1), hottest_rack=hottest[1],
        mean_inlet_C=round(sum(inlets_mean) / n, 2),
        racks_over_27C=sum(1 for t, _ in inlets_max if t > T_REC),
        racks_over_32C=sum(1 for t, _ in inlets_max if t > T_ALLOW),
        RCI_HI_pct=round(rci, 1),
        RTI_pct=round((t_ret - tsup) / dt_racks * 100, 1),
        return_T_C=round(t_ret, 2),
        energy_balance_pct=round(100 * q_out / q_racks, 1) if q_racks else float("nan"),
    )


def run_case(case):
    cmd = f"source {OPENFOAM_BASHRC} && cd '{case}' && ./Allrun"
    with open(os.path.join(case, "log.sweep"), "w") as log:
        return subprocess.call(["bash", "-c", cmd], stdout=log, stderr=subprocess.STDOUT)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--layouts", nargs="+", default=list(LAYOUTS), choices=list(LAYOUTS))
    ap.add_argument("--flows", nargs="+", type=float, default=FLOWS)
    ap.add_argument("--collect-only", action="store_true")
    a = ap.parse_args()

    rows = []
    for flow in a.flows:
        for layout in a.layouts:
            tag, ppath, case = make_params(layout, flow)
            if not a.collect_only:
                print(f"[{time.strftime('%H:%M')}] {tag}: generating case", flush=True)
                r = subprocess.call([sys.executable, os.path.join(HERE, "generate_case.py"), "-p", ppath,
                                     "--force"], stdout=subprocess.DEVNULL)
                if r:
                    print(f"  generate_case failed for {tag}"); continue
                print(f"[{time.strftime('%H:%M')}] {tag}: running (blockMesh + solver)...", flush=True)
                t0 = time.time()
                rc = run_case(case)
                print(f"  done in {(time.time() - t0) / 60:.0f} min (exit {rc}); log: {case}/log.*", flush=True)
            if not os.path.isdir(case):
                continue
            m = metrics(case, ppath)
            if m is None:
                print(f"  {tag}: no results found"); continue
            rows.append(dict(case=tag, layout=layout, **m))
            print(f"  {tag}: hottest inlet {m['hottest_inlet_C']} C ({m['hottest_rack']}), "
                  f"RCI_HI {m['RCI_HI_pct']} %, RTI {m['RTI_pct']} %, energy {m['energy_balance_pct']} %", flush=True)

    if not rows:
        sys.exit("no finished cases to tabulate")
    with open(os.path.join(HERE, "sweep_results.csv"), "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        w.writeheader()
        w.writerows(rows)
    cols = ["case", "supply_x_rack", "supply_CFM", "hottest_inlet_C", "hottest_rack", "racks_over_27C",
            "racks_over_32C", "RCI_HI_pct", "RTI_pct", "return_T_C", "energy_balance_pct"]
    lines = ["  ".join(f"{c:>15}" for c in cols)]
    for r in sorted(rows, key=lambda r: (r["layout"], -r["supply_x_rack"])):
        lines.append("  ".join(f"{str(r[c]):>15}" for c in cols))
    lines.append("")
    for layout in a.layouts:
        ok = [r for r in rows if r["layout"] == layout and r["racks_over_27C"] == 0]
        if ok:
            best = min(ok, key=lambda r: r["supply_x_rack"])
            lines.append(f"{layout}: lowest airflow with every rack inlet <= 27 C = "
                         f"{best['supply_x_rack']} x rack airflow ({best['supply_CFM']:,} CFM)")
        else:
            lines.append(f"{layout}: no tested airflow kept every rack inlet <= 27 C")
    text = "\n".join(lines) + "\n"
    open(os.path.join(HERE, "sweep_results.txt"), "w").write(text)
    print("\n" + text)


if __name__ == "__main__":
    main()
