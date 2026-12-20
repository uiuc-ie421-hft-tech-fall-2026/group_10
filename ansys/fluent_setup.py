"""
ACB Room 200 - complete Fluent setup with PyFluent.

What it does (after you have meshed ACB_Room200_full.step):
  * steady, pressure-based coupled solver, gravity -z, energy on
  * realizable k-epsilon + scalable wall functions
  * air: Boussinesq density (rho 1.2, beta 1/T_supply), cp 1006, k 0.0255, mu 1.8e-5
  * all 150 rack cell zones: fixed fan velocity + heat source [W/m3] from racks.csv
  * supply tiles: velocity inlet (vents.csv), 16.7 C, 5 % turbulence
  * ceiling returns: pressure outlet 0 Pa, backflow 27 C
  * walls: Fluent default = adiabatic no-slip
  * monitors: rack inlet temperature probes (2 points in front of every intake),
    heat-balance report; hybrid initialisation; iterate; writes case+data and
    fluent_rack_report.csv (same layout as the OpenFOAM report.txt)

Run on the laptop where Fluent is installed (Windows PowerShell / cmd):
    pip install ansys-fluent-core
    python fluent_setup.py --mesh ACB_Room200.msh.h5 --procs 4 --iters 1500
Options:  --no-run (set up only, leave Fluent open)   --case (input is a .cas.h5)
Keep racks.csv and vents.csv in the same folder as this script.

Fluent version: written for 2025 R1 or newer (2024 R2 handled where names differ).
Anything it cannot set is printed as  [SKIP] ...  - set that item by hand in the GUI.
"""
import argparse
import csv
import os
import re

HERE = os.path.dirname(os.path.abspath(__file__))
T_SUPPLY_C_DEFAULT = 16.6667
T_BACKFLOW_C = 27.0
RHO, CP, MU, K_AIR = 1.2, 1006.0, 1.8e-5, 0.0255
PROBE_OFFSET = 0.15          # m in front of the rack intake face
PROBE_HEIGHTS = (0.6, 1.6)   # m above the floor

skipped = []


def log(msg):
    print(msg, flush=True)


def skip(what, err):
    skipped.append(what)
    log(f"  [SKIP] {what}: {err}")


def norm(name):
    return re.sub(r"[^a-z0-9]", "", name.lower())


def match_zone(target, names):
    """Fluent lower-cases names and may add prefixes/suffixes; match loosely."""
    t = norm(target)
    exact = [n for n in names if norm(n) == t]
    if exact:
        return exact[0]
    part = [n for n in names if t in norm(n)]
    if len(part) == 1:
        return part[0]
    if part:  # prefer the shortest (e.g. 'rack_pod19_r01' over 'rack_pod19_r01:1')
        return sorted(part, key=len)[0]
    return None


_ALLOWED_CACHE = {}


def choose(obj, *keywords, label="", cache_key=None):
    """Set a string setting to the first allowed value containing all keywords."""
    if cache_key and cache_key in _ALLOWED_CACHE:
        obj.set_state(_ALLOWED_CACHE[cache_key])
        return _ALLOWED_CACHE[cache_key]
    try:
        allowed = obj.allowed_values()
    except Exception:
        allowed = None
    if allowed and cache_key:
        for a in allowed:
            if all(k.lower() in str(a).lower() for k in keywords):
                _ALLOWED_CACHE[cache_key] = a
                break
    if allowed:
        for a in allowed:
            if all(k.lower() in str(a).lower() for k in keywords):
                obj.set_state(a)
                return a
        skip(label or obj.path, f"no allowed value matching {keywords}; allowed = {allowed}")
        return None
    try:
        obj.set_state("-".join(keywords))
        return "-".join(keywords)
    except Exception as e:
        skip(label or str(obj), e)


def try_set(label, fn):
    try:
        fn()
        return True
    except Exception as e:
        skip(label, e)
        return False


def first_child(obj, *names):
    for n in names:
        if n in getattr(obj, "child_names", []):
            return getattr(obj, n)
    raise AttributeError(f"none of {names} in {getattr(obj, 'child_names', '?')}")


def read_csv(name):
    path = name if os.path.isabs(name) or os.path.exists(name) else os.path.join(HERE, name)
    with open(path, newline="") as f:
        return list(csv.DictReader(f))


# --------------------------------------------------------------------------- #
RACK_MODEL = "fan"   # "fan" (porous + momentum source, robust) or "fixed" (fixed velocities)
RACK_DP = 20.0       # Pa: fan pressure rise used by the "fan" rack model
FIRST_ORDER_ITERS = 200
SCHEME = "simple"    # "simple" (robust, default) or "coupled" (faster when it works)
C2_MAX = 2000.0      # 1/m: cap on the rack inertial resistance (keeps tiny-flow racks from being too stiff)


def set_order(s, order):
    """order = "first" or "second" for every equation except pressure (body-force weighted)."""
    m = s.solution.methods
    try:
        ds = (m.spatial_discretization if "spatial_discretization" in m.child_names else m).discretization_scheme
        for n in ds.get_object_names():
            if n.lower() == "pressure":
                choose(ds[n], "body", label="pressure scheme")
            else:
                choose(ds[n], order, label=f"{n} scheme")
    except Exception as e:
        skip(f"{order}-order schemes", e)


def init_flow(s, tk):
    """Standard initialisation: still air at supply temperature, low turbulence (viscosity ratio ~60)."""
    ini = s.solution.initialization
    try:
        d = ini.defaults
        for n in d.get_object_names():
            ln = n.lower()
            v = (tk if "temp" in ln else 1e-3 if ln in ("k", "turb-kinetic-energy") else
                 1e-4 if ln in ("epsilon", "turb-diss-rate") else 0.0 if ("vel" in ln or "pressure" in ln) else None)
            if v is not None:
                d[n] = v
        ini.standard_initialize()
        log("Standard initialisation (still air at supply T, low turbulence)")
    except Exception as e:
        skip("standard initialisation - falling back to hybrid", e)
        ini.hybrid_initialize()


def setup_case(s, racks, vents, t_supply_c, n_probes=40, save_first=None):
    TK = t_supply_c + 273.15
    st = s.setup

    log("General / models")
    vis = st.models.viscous if "viscous" in st.models.child_names else st.models.turbulence
    try_set("steady solver", lambda: choose(st.general.solver.time, "steady", label="solver time"))
    try_set("gravity", lambda: (setattr(st.general.operating_conditions.gravity, "enable", True),
                                setattr(st.general.operating_conditions.gravity, "components", [0.0, 0.0, -9.81])))
    try_set("energy", lambda: setattr(st.models.energy, "enabled", True))
    try_set("k-epsilon", lambda: choose(vis.model, "k", "epsilon", label="viscous model"))
    try_set("realizable", lambda: choose(vis.k_epsilon_model, "realizable", label="k-eps variant"))
    try_set("wall functions", lambda: choose(vis.near_wall_treatment.wall_treatment,
                                             "scalable", label="near-wall treatment"))

    log("Material: air (Boussinesq)")
    air = st.materials.fluid["air"]
    try_set("density boussinesq", lambda: choose(air.density.option, "boussinesq", label="density option"))
    try_set("density value", lambda: setattr(air.density, "value", RHO))
    try_set("cp", lambda: (choose(air.specific_heat.option, "constant", label="cp option"),
                           setattr(air.specific_heat, "value", CP)))
    try_set("thermal expansion", lambda: setattr(air.therm_exp_coeff, "value", 1.0 / TK))
    try_set("viscosity", lambda: setattr(air.viscosity, "value", MU))
    try_set("conductivity", lambda: setattr(air.thermal_conductivity, "value", K_AIR))
    try_set("operating temperature", lambda: setattr(st.general.operating_conditions,
                                                     "operating_temperature", TK))

    # ---------------- vents ----------------
    log("Boundary zones")
    bc = st.boundary_conditions
    all_bc = []
    for typ in bc.child_names:
        try:
            all_bc += list(getattr(bc, typ).get_object_names())
        except Exception:
            pass
    # Tile strips reach up to ~4 cm under some racks, so the mesh has interior faces between a rack
    # zone and a supply-box zone. Tile air pushed up into a fixed-velocity rack can't balance
    # continuity -> divergence. Make those faces walls (rack bottom = solid, as in reality).
    try:
        ints = list(bc.interior.get_object_names())
    except Exception:
        ints = [z for z in all_bc if z.lower().startswith("rack_") or "-rack_" in z.lower()]
    rv = [z for z in ints if "rack_" in z.lower() and "vent_" in z.lower()]
    log(f"  rack/tile-box interfaces found: {len(rv)} (set to wall)")
    if rv:
        try_set("rack/tile interfaces -> wall", lambda: bc.set_zone_type(zone_list=rv, new_type="wall"))
    for v in vents:
        zone = match_zone(v["face_body"], all_bc)
        if zone is None:
            skip(v["face_body"], "no boundary zone with this name - create the Named Selection in SpaceClaim")
            continue
        if v["kind"].startswith("velocity"):
            try_set(f"{zone} -> velocity-inlet",
                    lambda: bc.set_zone_type(zone_list=[zone], new_type="velocity-inlet"))
            vi = bc.velocity_inlet[zone]
            try_set(f"{zone} velocity", lambda: setattr(first_child(vi.momentum, "velocity_magnitude", "velocity"),
                                                        "value", float(v["velocity_ms"])))
            try_set(f"{zone} temperature", lambda: setattr(vi.thermal.temperature, "value", TK))
            try_set(f"{zone} turbulence", lambda: setattr(vi.turbulence, "turbulent_intensity", 0.05))
        else:
            try_set(f"{zone} -> pressure-outlet",
                    lambda: bc.set_zone_type(zone_list=[zone], new_type="pressure-outlet"))
            po = bc.pressure_outlet[zone]
            try_set(f"{zone} gauge pressure", lambda: setattr(po.momentum.gauge_pressure, "value", 0.0))
            try_set(f"{zone} prevent reverse flow", lambda: setattr(po.momentum, "prevent_reverse_flow", True))
            try_set(f"{zone} backflow T", lambda: setattr(po.thermal.backflow_total_temperature, "value",
                                                          T_BACKFLOW_C + 273.15))

    # ---------------- racks ----------------
    log("Rack zones (fans + heat)")
    fluids = list(st.cell_zone_conditions.fluid.get_object_names())
    vel_names = None
    mom_names = None
    src_name = None
    done = 0
    for r in racks:
        zone = match_zone(r["body"], fluids)
        if zone is None:
            skip(r["body"], f"no fluid cell zone with this name (zones: {fluids[:5]}...)")
            continue
        z = st.cell_zone_conditions.fluid[zone]
        vol = ((float(r["xmax_m"]) - float(r["xmin_m"])) * (float(r["ymax_m"]) - float(r["ymin_m"]))
               * (float(r["zmax_m"]) - float(r["zmin_m"])))
        q = float(r["power_W"]) / vol
        d = [float(c) for c in r["flow_direction"].strip("()").split(",")]
        u = [float(r["fan_velocity_ms"]) * c for c in d]
        ok = True
        try:
            z.sources.enable = True
            if src_name is None:
                names = list(z.sources.terms.get_object_names())
                src_name = next((n for n in names if "energy" in n.lower()), None)
                if src_name is None:
                    raise KeyError(f"no energy source term; available: {names}")
            z.sources.terms[src_name] = [{"option": "value", "value": q}]
        except Exception as e:
            ok = False
            skip(f"{zone} heat source", e)
        if RACK_MODEL == "fixed":
            try:
                z.fixed_values.enable = True
                if vel_names is None:
                    names = list(z.fixed_values.variables.get_object_names())

                    def pick(axis):
                        for n in names:
                            ln = n.lower()
                            if ("vel" in ln or "momentum" in ln) and (ln.startswith(axis) or f"{axis}-" in ln
                                                                      or f"{axis}_" in ln):
                                return n
                        raise KeyError(f"no {axis}-velocity fixed value; available: {names}")
                    vel_names = [pick(a) for a in "xyz"]
                for n, val in zip(vel_names, u):
                    z.fixed_values.variables[n] = {"option": "value", "value": val}
            except Exception as e:
                ok = False
                skip(f"{zone} fixed velocity", e)
        else:
            # "fan" model: the rack is a porous block (inertial resistance C2, all directions) with a
            # momentum source along its flow direction. At the design velocity the source exactly
            # balances the resistance, so with no room pressure difference the rack moves its design
            # airflow; a room pressure difference of a few Pa changes it by a few %. Unlike fixed
            # velocities this always satisfies continuity (no blow-up where a rack face is blocked).
            try:
                ut = max(abs(float(r["fan_velocity_ms"])), 0.02)
                k = [abs(c) > 0.5 for c in d].index(True)
                L = [float(r["xmax_m"]) - float(r["xmin_m"]), float(r["ymax_m"]) - float(r["ymin_m"]),
                     float(r["zmax_m"]) - float(r["zmin_m"])][k]
                c2 = min(2.0 * RACK_DP / (RHO * ut * ut * L), C2_MAX)   # 1/m (capped: very low-flow racks)
                smom = c2 * 0.5 * RHO * ut * ut                          # N/m3, balances c2 at u = ut
                z.porous_zone.porous = True
                try:
                    z.general.laminar = True   # no turbulence production inside the rack block
                except Exception as e:
                    skip(f"{zone} laminar zone", e)
                z.porous_zone.inertial_resistance = [{"option": "value", "value": c2}] * 3
                z.porous_zone.viscous_resistance = [{"option": "value", "value": 0.0}] * 3
                if mom_names is None:
                    names = list(z.sources.terms.get_object_names())

                    def pickm(axis):
                        for n in names:
                            ln = n.lower()
                            if "mom" in ln and (ln.startswith(axis) or f"{axis}-" in ln or f"{axis}_" in ln):
                                return n
                        raise KeyError(f"no {axis}-momentum source; available: {names}")
                    mom_names = [pickm(a) for a in "xyz"]
                z.sources.enable = True
                for n, c in zip(mom_names, d):
                    z.sources.terms[n] = [{"option": "value", "value": smom * c}]
            except Exception as e:
                ok = False
                skip(f"{zone} fan (porous + momentum source)", e)
        done += ok
    log(f"  {done}/{len(racks)} racks fully set")

    # ---------------- numerics ----------------
    log(f"Methods ({SCHEME})")
    m = s.solution.methods
    if SCHEME == "coupled":
        try_set("coupled", lambda: choose(m.p_v_coupling.flow_scheme, "coupled", label="p-v coupling"))
        try_set("pseudo transient", lambda: choose(m.pseudo_time_method.formulation.coupled_solver,
                                                   "global", label="pseudo-time"))
        set_order(s, "second")
    else:
        # SIMPLE + conservative under-relaxation + first order to start: slower per unit of progress,
        # but far more forgiving with buoyancy, porous fan racks and a few poor cells
        try_set("simple", lambda: choose(m.p_v_coupling.flow_scheme, "simple", label="p-v coupling"))
        set_order(s, "first")
        try:
            ur = s.solution.controls.under_relaxation
            for n in ur.get_object_names():
                ln = n.lower()
                v = (0.3 if ln.startswith("pressure") else 0.5 if "mom" in ln else 0.8 if "body" in ln
                     else 0.8 if "visc" in ln else 0.6 if ln in ("k", "epsilon", "omega") or "turb" in ln
                     else 0.9 if ("temp" in ln or "energy" in ln) else None)
                if v is not None:
                    ur[n] = v
        except Exception as e:
            skip("under-relaxation factors", e)

    if save_first:
        s.file.write_case(file_name=save_first)
        log(f"Case saved (before probes): {save_first}")

    # ---------------- monitors ----------------
    log("Rack inlet probes and reports")
    rd = s.solution.report_definitions
    surf = s.results.surfaces
    offs = {"-X face": (-1, 0), "+X face": (1, 0), "-Y face": (0, -1), "+Y face": (0, 1)}
    probe_defs = []
    probe_racks = sorted(racks, key=lambda r: -float(r["power_W"]))[:max(0, n_probes)]
    log(f"  creating inlet probes for the {len(probe_racks)} highest-power racks")
    for r in probe_racks:
        dx, dy = offs[r["intake_face"]]
        x0, x1, y0, y1 = (float(r[k]) for k in ("xmin_m", "xmax_m", "ymin_m", "ymax_m"))
        px = (x0 - PROBE_OFFSET if dx < 0 else x1 + PROBE_OFFSET) if dx else (x0 + x1) / 2
        py = (y0 - PROBE_OFFSET if dy < 0 else y1 + PROBE_OFFSET) if dy else (y0 + y1) / 2
        names = []
        for i, h in enumerate((1.2,)):
            pn = f"p_{r['body'].lower()}_{i}"
            if try_set(pn, lambda: surf.point_surface.__setitem__(pn, {"point": [px, py, h]})):
                names.append(pn)
        if not names:
            continue
        for kind, rt in (("max", ("vertex", "max")),):
            dn = f"tin_{kind}_{r['body'].lower()}"
            try:
                rd.surface[dn] = {"surface_names": names}
                choose(rd.surface[dn].report_type, *rt, label=f"{dn} type", cache_key="vmax")
                rd.surface[dn].field.set_state("temperature")
                probe_defs.append((r["body"], kind, dn))
            except Exception as e:
                skip(dn, e)
    vent_zones = [z for z in (match_zone(v["face_body"], all_bc) for v in vents) if z]
    try:
        rd.flux["heat_out_vents"] = {"boundaries": vent_zones, "locations": vent_zones}
        choose(rd.flux["heat_out_vents"].report_type, "heat", label="heat flux report type")
    except Exception as e:
        skip("heat balance report", e)
    try:
        rd.volume["room_max_t"] = {"cell_zones": [match_zone("AIR", fluids) or "air"]}
        choose(rd.volume["room_max_t"].report_type, "max", label="room max type")
        rd.volume["room_max_t"].field = "temperature"
    except Exception as e:
        skip("room max T report", e)
    try:
        s.solution.monitor.report_plots["heat_balance"] = {"report_defs": ["heat_out_vents"]}
    except Exception as e:
        skip("heat balance plot", e)
    return probe_defs


def compute(rd, name):
    out = rd.compute(report_defs=[name])
    # result format differs slightly between versions: [{name: [value, ...]}] or {name: [...]}
    if isinstance(out, list):
        out = out[0]
    v = out[name]
    return float(v[0] if isinstance(v, (list, tuple)) else v)


def write_report(s, racks, probe_defs, path):
    rd = s.solution.report_definitions
    rows = {}
    for body, kind, dn in probe_defs:
        try:
            rows.setdefault(body, {})[kind] = compute(rd, dn) - 273.15
        except Exception as e:
            skip(f"compute {dn}", e)
    with open(path, "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["rack", "power_kW", "inlet_T_at_1.2m_C", "status"])
        for r in racks:
            v = rows.get(r["body"], {})
            mx = v.get("max")
            status = "" if mx is None else ("OK" if mx <= 27 else "ABOVE RECOMMENDED" if mx <= 32
                                            else "ABOVE ALLOWABLE (32 C)")
            if mx is None:
                continue
            w.writerow([r["body"], round(float(r["power_W"]) / 1000, 2), round(mx, 1), status])
    log(f"Rack inlet report written: {path}")
    try:
        q = compute(rd, "heat_out_vents")
        tot = sum(float(r["power_W"]) for r in racks)
        log(f"Heat balance: vents carry {q/1000:.1f} kW net (should be about -{tot/1000:.1f} kW, "
            f"i.e. the rack heat leaving the room)")
    except Exception as e:
        skip("heat balance compute", e)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--mesh", required=True, help="mesh file (.msh/.msh.h5) or case with --case")
    ap.add_argument("--case", action="store_true", help="input is a case file")
    ap.add_argument("--procs", type=int, default=4)
    ap.add_argument("--iters", type=int, default=1000)
    ap.add_argument("--no-run", action="store_true")
    ap.add_argument("--supply-temp", type=float, default=T_SUPPLY_C_DEFAULT)
    ap.add_argument("--vents", default="vents.csv", help="vent table (e.g. vents_all55.csv for a scenario)")
    ap.add_argument("--racks", default=("racks_private.csv" if os.path.exists(os.path.join(os.path.dirname(os.path.abspath(__file__)), "racks_private.csv")) else "racks.csv"),
                    help="rack table (racks_private.csv with the real per-rack loads if present; racks.csv uses equal loads)")
    ap.add_argument("--rack-model", choices=["fan", "fixed"], default="fan",
                    help="fan = porous block + momentum source (default, robust); fixed = fixed velocities")
    ap.add_argument("--scheme", choices=["simple", "coupled"], default="simple",
                    help="simple = robust (default); coupled = pseudo-transient coupled")
    ap.add_argument("--tag", default="", help="added to the output case name, e.g. all55")
    ap.add_argument("--probes", type=int, default=40,
                    help="number of highest-power racks that get an inlet temperature probe (0 = none)")
    a = ap.parse_args()

    import ansys.fluent.core as pyfluent
    global RACK_MODEL, SCHEME
    RACK_MODEL = a.rack_model
    SCHEME = a.scheme
    racks, vents = read_csv(a.racks), read_csv(a.vents)
    log(f"Using {a.racks} ({len(racks)} racks) and {a.vents} ({len(vents)} vents)")
    log(f"Launching Fluent ({a.procs} processes)...")
    solver = pyfluent.launch_fluent(mode="solver", precision="double", dimension=3,
                                    processor_count=a.procs, ui_mode="gui", cleanup_on_exit=False)
    s = getattr(solver, "settings", solver)
    mesh = os.path.abspath(a.mesh)
    (s.file.read_case if a.case else s.file.read_mesh)(file_name=mesh)

    out = os.path.splitext(os.path.splitext(mesh)[0])[0] + (f"_{a.tag}" if a.tag else "") + "_setup"
    probe_defs = setup_case(s, racks, vents, a.supply_temp, a.probes, save_first=out + ".cas.h5")
    s.file.write_case(file_name=out + ".cas.h5")
    log(f"Case written: {out}.cas.h5")

    if not a.no_run:
        init_flow(s, a.supply_temp + 273.15)
        if SCHEME == "simple":
            n1 = min(FIRST_ORDER_ITERS, a.iters)
            log(f"Iterating {n1} at first order, then {a.iters - n1} at second order")
            s.solution.run_calculation.iterate(iter_count=n1)
            if a.iters > n1:
                set_order(s, "second")
                s.solution.run_calculation.iterate(iter_count=a.iters - n1)
        else:
            s.solution.run_calculation.iterate(iter_count=a.iters)
        s.file.write_case_data(file_name=out + ".cas.h5")
        write_report(s, racks, probe_defs, os.path.join(os.path.dirname(mesh), "fluent_rack_report" + (f"_{a.tag}" if a.tag else "") + ".csv"))

    if skipped:
        log("\nItems to set by hand in the GUI:")
        for k in skipped:
            log("  - " + str(k))
    log("\nDone. Fluent stays open; close it when finished.")
    if not a.no_run:
        input("Press Enter to close Fluent...")
        solver.exit()


if __name__ == "__main__":
    main()
