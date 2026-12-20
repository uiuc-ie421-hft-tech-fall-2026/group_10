# ACB Room 200 – 2026 layout – ANSYS Fluent package

This uses the same workflow as before (see the earlier README). Only the geometry and the tables are new.

| File | What it is |
|---|---|
| `ACB_Room200_2026_full.step` | `AIR` + 187 powered `RACK_…` bodies + 83 thin (5 cm) vent boxes: 78 tile strips and 5 ceiling returns |
| `ACB_Room200_2026_solids_reference.step` | the 93 solids cut out of `AIR`: blanked cabinets, containment, stair/elevator/chase; for viewing only |
| `spaceclaim_prepare.py` | 2026 version. Finds and names AIR, 187 racks and 83 vent boxes, creates 83 Named Selections, and shares topology |
| `fluent_setup.py` | unchanged; reads the new `racks.csv` / `vents.csv` |
| `racks.csv`, `vents.csv` | 2026 rack geometry, flows and directions. In the public `racks.csv` every rack has an equal share of 729 kW; the real per-rack table, `racks_private.csv`, is not published and is used automatically by `fluent_setup.py` when present. Tile velocities: 0.55 m/s for standard 26 % tiles, 1.16 m/s for high-output 55 % tiles |
| `vents_all55.csv` | all-55 % tile scenario: same tiles, every tile at 0.618 m/s, same 57.9 m³/s total. Use with `--vents vents_all55.csv` on the **same mesh** |
| `MESHING_GUIDE.md` | **start here for the mesh**: every watertight-workflow setting, Student and full-license sizes, quality checks, 2025 notes |
| `README_all55.md` | notes on the all-55 % scenario |
| `make_step.py` | the generator that produced the STEP (for reference) |
| `ACB_Room200_2026_layout.png` | top view of the model, to compare with the PDF |

## v2 geometry fix (Dec 2026)
The first 2026 STEP had 1 mm notches in 51 rack corners and edges. Fluent Meshing stopped at Update Regions with
"Found overlapping faces sharing edge ... Fix the overlaps along multi-connections". In this STEP those notches are
5 cm deep and filled with solid, so every rack edge is at least 50 mm long. **A `.scdocx` made from the old STEP
still has the notches: start again from this STEP.**

## Steps
1. **Discovery:** open `ACB_Room200_2026_full.step` and run `spaceclaim_prepare.py`. Expect:
   * `solids: 271`
   * `AIR volume ≈ 2192 m3`
   * `racks named: 187 / 187`
   * `vent boxes found: 83 / 83`
   * `vent named selections: 83 / 83`
   
   Save it as a new `.scdoc`.
2. **Fluent Meshing:** follow `MESHING_GUIDE.md` (racks 0.15 m local size, surface min 0.05 / max 0.2, Curvature only, poly-hexcore max 0.2, everything fluid). Expect about 0.7 M cells, and check quality before saving.
3. **Run the setup:**
   ```
   python fluent_setup.py --mesh <new mesh>.msh.h5 --procs 4 --tag current
   python fluent_setup.py --mesh <new mesh>.msh.h5 --procs 4 --tag all55 --vents vents_all55.csv
   ```
   The heat balance target is about −729 kW.

## What changed vs the 2021 model
* The layout is from the 12/01/2026 plan. The ICCP row is gone, and pods 20/24/28/31/32 are in the caged NE area.
* **Supply:** each tile strip gets airflow in proportion to its open area, instead of an even spread over the whole aisle.
* **Loads:**
  * 2021 kW where the pod still exists
  * 2021 POD31 → 2026 POD30, since it sits in the same spot
  * new pods share the remainder of 729 kW, about 4.4 kW per cabinet (**assumption**)
