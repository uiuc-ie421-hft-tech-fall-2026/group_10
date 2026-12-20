#!/usr/bin/env python3
"""Summarise a finished server-room run: rack inlet/exhaust temperatures,
vent temperatures and flows, and an energy-balance check.
Run from inside the case folder:  python3 report.py   (Allrun does this)."""
import glob
import json
import os
import sys

CASE = os.path.dirname(os.path.abspath(__file__))
PP = os.path.join(CASE, "postProcessing")
K = 273.15


def last_value(name):
    """Last value written by function object <name> (latest restart folder)."""
    d = os.path.join(PP, name)
    if not os.path.isdir(d):
        return None
    times = sorted(os.listdir(d), key=lambda t: float(t) if t.replace(".", "", 1).isdigit() else -1)
    for t in reversed(times):
        for f in glob.glob(os.path.join(d, t, "*.dat")):
            rows = [l.split() for l in open(f) if l.strip() and not l.startswith("#")]
            if rows:
                return float(rows[-1][1]), float(rows[-1][0])
    return None


def main():
    meta_path = os.path.join(CASE, "report_meta.json")
    if not os.path.exists(meta_path):
        sys.exit("report_meta.json missing - regenerate the case with generate_case.py")
    meta = json.load(open(meta_path))
    out = []
    it = last_value("roomMaxT")
    if it is None:
        sys.exit("No postProcessing data yet - has foamRun been run?")
    out.append(f"RESULTS at iteration {it[1]:.0f}")
    out.append("=" * 66)
    out.append(f"Room max T : {it[0]-K:6.1f} C      Room mean T : "
               f"{last_value('roomMeanT')[0]-K:6.1f} C")
    out.append("")
    out.append("Rack inlet temps vs ASHRAE recommended range 18-27 C")
    out.append(f"{'Rack':<10}{'inlet avg':>10}{'inlet max':>10}{'exhaust':>9}{'kW':>7}  status")
    worst = None
    for r in meta["racks"]:
        n = r["name"]
        ia, im, ea = (last_value(f"{n}_intake_meanT"), last_value(f"{n}_intake_maxT"),
                      last_value(f"{n}_exhaust_meanT"))
        f = lambda v: f"{v[0]-K:.1f}" if v else "n/a"
        status = ""
        if im:
            t = im[0] - K
            status = "OK" if t <= 27 else ("ABOVE RECOMMENDED" if t <= 32 else "ABOVE ALLOWABLE (A1 32 C)")
            if worst is None or t > worst[1]:
                worst = (n, t)
        out.append(f"{n:<10}{f(ia):>10}{f(im):>10}{f(ea):>9}{r['power']/1000:>7.2f}  {status}")
    if worst:
        out.append(f"Hottest rack inlet: {worst[0]} at {worst[1]:.1f} C")
    out.append("")
    out.append(f"{'Vent':<14}{'kind':<8}{'T avg C':>9}{'mass flow kg/s':>16}")
    q_out = 0.0
    exact = False
    for v in meta["vents"]:
        T = last_value(f"{v['name']}_T")
        m = last_value(f"{v['name']}_massFlow")
        out.append(f"{v['name']:<14}{v['kind']:<8}{(T[0]-K if T else float('nan')):>9.1f}"
                   f"{(m[0] if m else float('nan')):>16.4f}")
        phiT = last_value(f"{v['name']}_phiT")
        if phiT and m:
            # exact: sum(phi*T) - Tsup*sum(phi)   (phi > 0 leaves the domain)
            q_out += meta["cp"] * (phiT[0] - meta["Tsup"] * m[0])
            exact = True
        elif T and m:
            # approximate: area-averaged T (underestimates when hot air leaves unevenly)
            q_out += m[0] * meta["cp"] * (T[0] - meta["Tsup"])
            exact = False
    Q = sum(r["power"] for r in meta["racks"])
    out.append("")
    out.append(f"Energy balance: heat removed by air = {q_out/1000:.2f} kW vs rack heat "
               f"{Q/1000:.2f} kW  ({100*q_out/Q if Q else 0:.0f}%)")
    out.append("  (" + ("flux-weighted - should be within a few % when converged" if exact
               else "APPROXIMATE: area-averaged return T; regenerate the case for the exact check") + ")")
    text = "\n".join(out) + "\n"
    print(text)
    open(os.path.join(CASE, "report.txt"), "w").write(text)


if __name__ == "__main__":
    main()
