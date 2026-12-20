import importlib.util, csv, sys, time
from OCP.BRepPrimAPI import BRepPrimAPI_MakeBox
from OCP.gp import gp_Pnt
from OCP.BRepAlgoAPI import BRepAlgoAPI_Cut
from OCP.TopTools import TopTools_ListOfShape
from OCP.BRepBuilderAPI import BRepBuilderAPI_MakePolygon, BRepBuilderAPI_MakeFace
from OCP.TCollection import TCollection_ExtendedString
from OCP.TDocStd import TDocStd_Document
from OCP.XCAFDoc import XCAFDoc_DocumentTool
from OCP.TDataStd import TDataStd_Name
from OCP.STEPCAFControl import STEPCAFControl_Writer
from OCP.STEPControl import STEPControl_AsIs
from OCP.Interface import Interface_Static
from OCP.IFSelect import IFSelect_RetDone

spec = importlib.util.spec_from_file_location("p", sys.argv[1]); P = importlib.util.module_from_spec(spec); spec.loader.exec_module(P)
MM = 1000.0
def box(x, y, z):
    return BRepPrimAPI_MakeBox(gp_Pnt(x[0]*MM, y[0]*MM, z[0]*MM), gp_Pnt(x[1]*MM, y[1]*MM, z[1]*MM)).Shape()
def rect(pts):
    poly = BRepBuilderAPI_MakePolygon()
    for p in pts: poly.Add(gp_Pnt(*[c*MM for c in p]))
    poly.Close()
    return BRepBuilderAPI_MakeFace(poly.Wire()).Face()

Lx, Ly, Lz = P.ROOM["Lx"], P.ROOM["Ly"], P.ROOM["Lz"]
room = box((0, Lx), (0, Ly), (0, Lz))
EPS = 0.001   # m: grow every removed solid by 1 mm so pieces that only touch along an
              # edge overlap instead -> AIR becomes one manifold solid with no cavities
def grow(r, lo, hi):
    return (max(lo, r[0] - EPS), min(hi, r[1] + EPS))
obst = [(o["name"], box(grow(o["x"], 0, Lx), grow(o["y"], 0, Ly), grow(o["z"], 0, Lz))) for o in P.OBSTACLES]

PLUG = 0.05   # m: a 1 mm notch in a rack corner/edge can't be meshed (Fluent Meshing: "overlapping faces
              # sharing edge ... multi-connections"), so partial overlaps are deepened to 5 cm and the
              # removed piece is added to the removed solids (no air leaks through it).
def plan_rack(r):
    """Return (effective rack box, plug boxes)."""
    b = [list(r["x"]), list(r["y"]), [0.0, r["height"]]]
    grown = [[grow(o[k], 0, L) for k, L in zip("xyz", (Lx, Ly, Lz))] for o in P.OBSTACLES]
    ov = lambda a, c: (max(a[0], c[0]), min(a[1], c[1]))
    # 1) overlaps covering a whole rack face just shave that face (uniform, harmless)
    for g in grown:
        I = [ov(b[k], g[k]) for k in range(3)]
        if any(i[1] - i[0] <= 1e-9 for i in I):
            continue
        thin = [k for k in range(3) if I[k][1] - I[k][0] < PLUG]
        full = [k for k in range(3) if k not in thin and I[k][0] <= b[k][0] + 1e-9 and I[k][1] >= b[k][1] - 1e-9]
        if len(thin) == 1 and len(full) == 2:
            k = thin[0]
            if I[k][0] <= b[k][0] + 1e-9: b[k][0] = I[k][1]
            else: b[k][1] = I[k][0]
    # 2) remaining partial overlaps -> 5 cm plug
    plugs = []
    for g in grown:
        I = [list(ov(b[k], g[k])) for k in range(3)]
        if any(i[1] - i[0] <= 1e-9 for i in I):
            continue
        for k in range(3):
            if I[k][1] - I[k][0] < PLUG:
                if I[k][0] <= b[k][0] + 1e-9: I[k][1] = b[k][0] + PLUG
                elif I[k][1] >= b[k][1] - 1e-9: I[k][0] = b[k][1] - PLUG
        plugs.append(I)
    return b, plugs

racks, plugs = [], []
for r in P.RACKS:
    b, pl = plan_rack(r)
    rb = box(*b)
    if pl:
        c = BRepAlgoAPI_Cut()
        a1 = TopTools_ListOfShape(); a1.Append(rb)
        t1 = TopTools_ListOfShape()
        for p in pl:
            ps = box(*p); t1.Append(ps); plugs.append(("plug_" + r["name"], ps))
        c.SetArguments(a1); c.SetTools(t1); c.Build(); assert c.IsDone()
        rb = c.Shape()
    racks.append((r["name"], rb))
print("racks with a 5 cm plug instead of a 1 mm notch:", len({n for n, _ in plugs}), "plugs:", len(plugs))
obst = obst + plugs

t = time.time()
cut = BRepAlgoAPI_Cut()
args = TopTools_ListOfShape(); args.Append(room)
tools = TopTools_ListOfShape()
for _, s in racks + obst: tools.Append(s)
cut.SetArguments(args); cut.SetTools(tools); cut.SetRunParallel(True); cut.Build()
assert cut.IsDone()
air = cut.Shape()
print("boolean", round(time.time()-t, 1), "s")

VENT_T = 0.05  # m: thin plenum box under each supply / above each return
vents = []
vent_boxes = []
for v in P.VENTS:
    (a0, a1), (b0, b1) = v["a"], v["b"]
    z = (-VENT_T, 0.0) if v["face"] == "floor" else (Lz, Lz + VENT_T)
    nm = ("SUPPLY_" if v["kind"] == "supply" else "RETURN_") + v["name"]
    vents.append(("VENT_" + nm, box((a0, a1), (b0, b1), z)))
    vent_boxes.append([nm, a0, a1, b0, b1, z[0], z[1]])


def write(path, parts):
    doc = TDocStd_Document(TCollection_ExtendedString("XmlOcaf"))
    st = XCAFDoc_DocumentTool.ShapeTool_s(doc.Main())
    for name, shp in parts:
        lab = st.AddShape(shp, False)
        TDataStd_Name.Set_s(lab, TCollection_ExtendedString(name))
    Interface_Static.SetCVal_s("write.step.unit", "MM")
    Interface_Static.SetCVal_s("write.step.schema", "AP214IS")
    w = STEPCAFControl_Writer(); w.SetNameMode(True)
    w.Transfer(doc, STEPControl_AsIs)
    assert w.Write(path) == IFSelect_RetDone
    print("wrote", path)

out = sys.argv[2]
OUTNAME = sys.argv[3] if len(sys.argv) > 3 else "ACB_Room200"
write(f"{out}/" + OUTNAME + "_full.step",
      [("AIR", air)] + [("RACK_" + n, s) for n, s in racks] + vents)
write(f"{out}/" + OUTNAME + "_solids_reference.step", [("SOLID_" + n, s) for n, s in obst])

# tables
d = {"-x": "-X face", "+x": "+X face", "-y": "-Y face", "+y": "+Y face"}
with open(f"{out}/racks.csv", "w", newline="") as f:
    w = csv.writer(f)
    w.writerow(["body", "power_W", "airflow_m3s", "airflow_CFM", "fan_velocity_ms", "intake_face", "exhaust_face",
                "flow_direction", "design_dT_K", "xmin_m", "xmax_m", "ymin_m", "ymax_m", "zmin_m", "zmax_m"])
    for r in P.RACKS:
        Q = r["power"]; V = Q / (P.AIR["rho"] * P.AIR["cp"] * P.RACK_DESIGN_DT)
        vert = r["intake"] in ("+x", "-x")
        area = (r["y"][1]-r["y"][0] if vert else r["x"][1]-r["x"][0]) * r["height"]
        opp = {"-x": "+x", "+x": "-x", "-y": "+y", "+y": "-y"}[r["intake"]]
        dirn = {"-x": "(1,0,0)", "+x": "(-1,0,0)", "-y": "(0,1,0)", "+y": "(0,-1,0)"}[r["intake"]]
        w.writerow(["RACK_" + r["name"], round(Q, 1), round(V, 5), round(V/P.CFM, 1), round(V/area, 4),
                    d[r["intake"]], d[opp], dirn, P.RACK_DESIGN_DT,
                    *[round(c, 4) for c in (*r["x"], *r["y"], 0.0, r["height"])]])
sup_total = P.TOTAL_SUPPLY_FLOW
areas = {v["name"]: (v["a"][1]-v["a"][0])*(v["b"][1]-v["b"][0]) for v in P.VENTS}
sa = sum(a for n, a in areas.items() if any(v["name"] == n and v["kind"] == "supply" for v in P.VENTS))
with open(f"{out}/vents.csv", "w", newline="") as f:
    w = csv.writer(f)
    w.writerow(["face_body", "kind", "on", "area_m2", "flow_m3s_area_split", "velocity_ms", "temperature_C"])
    for v in P.VENTS:
        a = areas[v["name"]]
        if v["kind"] == "supply":
            q = v["flow"] if v.get("flow") else sup_total * a / sa
            w.writerow(["SUPPLY_" + v["name"], "velocity inlet", v["face"], round(a, 3), round(q, 3), round(q/a, 3), round(P.SUPPLY_TEMP_C, 2)])
        else:
            w.writerow(["RETURN_" + v["name"], "pressure outlet (0 Pa gauge)", v["face"], round(a, 3), "", "", ""])
print("racks", len(racks), "solids", len(obst), "vents", len(vents))
