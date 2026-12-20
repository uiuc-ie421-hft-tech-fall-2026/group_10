# Meshing guide – ACB Room 200, 2026 layout (Fluent Meshing watertight workflow)

**One mesh serves both scenarios.** The current tile mix and the all-55 % tiles have identical geometry. Only the tile airflows differ, and those are set in `fluent_setup.py` through `--vents`:

| Scenario | Command after meshing |
|---|---|
| Current tiles | `python fluent_setup.py --mesh room2026.msh.h5 --procs 4 --tag current` |
| All 55 % tiles | `python fluent_setup.py --mesh room2026.msh.h5 --procs 4 --vents vents_all55.csv --tag all55` |

Mesh once and run the setup twice.

---

## 0. Which ANSYS version
* **2026 R1 (laptop):** follow the steps as written.
* **2025 R1/R2 (desktop):** a `.scdoc` or `.msh.h5` saved in 2026 will **not** open in 2025. Start from `ACB_Room200_2026_full.step` on the desktop and redo steps 1–2 there. The scripts work on 2025 as they are.
* **Student license:** limited to about 1 M cells. Use the "Student" column below. If you have a full research license, use the "Full license" column for the mesh-check run.

## 1. Discovery / SpaceClaim: prepare the geometry
1. File → Open → `ACB_Room200_2026_full.step`.
2. Script editor → open `spaceclaim_prepare.py` → Run. The log must show:
   * `solids: 271`
   * `AIR volume ≈ 2192 m3`
   * `racks named: 187 / 187`
   * `vent boxes found: 83 / 83`
   * `vent named selections: 83 / 83`
   * share topology finished with no errors

   **If any count is lower, stop there.** Something went wrong on import, and the mesh will be wrong.
3. Save as `room2026.scdoc` (in a folder whose path has no spaces or OneDrive sync, e.g. `C:\cfd\`).
4. Workbench or the Fluent launcher → **Meshing mode**, Double precision, 4 processes (or however many cores you have).

## 2. Fluent Meshing: watertight geometry workflow

| Task | Setting | Student (≤ 1 M cells) | Full license (mesh check) |
|---|---|---|---|
| Import Geometry | file | `room2026.scdoc`, units **m** | same |
| Add Local Sizing | Yes, **Body Size** on all `rack_*` bodies (do **not** pick `air`) | Target 0.15 m | 0.10 m |
| Add Local Sizing | (optional) Face Size on the `vent_*` / `supply_*` / `return_*` labels | skip | 0.05 m |
| Generate Surface Mesh | Min / Max size | 0.05 / 0.2 m | 0.025 / 0.15 m |
| | Growth rate | 1.2 | 1.2 |
| | Size functions | **Curvature** only (Proximity explodes the cell count on the thin vent boxes) | Curvature |
| Describe Geometry | type | "The geometry consists of only **fluid** regions with no voids" | same |
| Update Boundaries | `supply_*` | velocity-inlet | same |
| | `return_*` | pressure-outlet | same |
| | everything else | wall | same |
| Update Regions | `air`, all `rack_*`, all `vent_*` boxes | **fluid** (check that none are listed as solid) | same |
| Add Boundary Layers | | **No** (k-ε with wall functions; prism layers only add cells here) | No |
| Generate Volume Mesh | Fill with | **poly-hexcore** | poly-hexcore |
| | Max cell length | 0.2 m (keep it at min × 2ⁿ: 0.05 × 4) | 0.15 m won't fit 2ⁿ; use **0.2** with min 0.025 (0.025 × 8) |
| | Peel layers | 1 | 1 |
| Improve Volume Mesh | quality limit | Run it if min orthogonal quality < 0.1. Cell quality limit 0.15 | same |

Expected size: about **0.7 M cells** for Student (you got 700,561 on the 2021 model) and about **2–3 M** for Full. If Student goes over the limit, raise the rack target to 0.2 m before you touch the surface minimum. The 0.05 m minimum is what resolves the 0.6 m tile strips and the 5 cm vent boxes.

## 3. Check the mesh before you save it
Run **Volume Mesh → Report Quality** (or `/report/quality` in the console).

| Check | Pass | If it fails |
|---|---|---|
| Minimum orthogonal quality | ≥ 0.1 (≥ 0.2 better) | Run Improve Volume Mesh; check share topology ran in step 1 |
| Maximum skewness | < 0.95 | same |
| Cell count | < 1 M (Student) | coarsen the rack sizing |
| Cell zones | 1 air + 187 rack + 83 vent | a missing zone means a body wasn't set to fluid in Update Regions |
| Boundary zones | 78 `supply_*` velocity-inlet, 5 `return_*` pressure-outlet | fix in Update Boundaries |

Then File → Write → Mesh → `room2026.msh.h5`, and **Switch to Solution**, or close and use `fluent_setup.py`.

## 4. After the setup script, before iterating
* Its heat-balance line should be about **−729 kW** (racks in, vents out).
* The total supply flow should be **57.9 m³/s** for both `current` and `all55`. Only the split between tiles changes.
* Solver → Mesh → **Check**: there must be no negative volumes.

## 5. Mesh-independence (one paragraph in the report)
Run the `current` case on the Student mesh and on the Full mesh (or on a Student mesh with racks at 0.2 m, if you only have Student). Compare the hottest rack inlet and RCI_HI. Within about 0.5 °C, or 1 % RCI, the Student mesh is fine for the comparison. Use the same mesh for both scenarios, so mesh error mostly cancels in the difference.
