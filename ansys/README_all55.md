# Scenario: every perforated tile is a 55 % high-output tile

The geometry is unchanged: same tile positions, same STEP, same mesh. **Only the airflow per tile changes.**
* **Base 2026 case:** 225 standard 26 % tiles at 0.55 m/s and 28 high-output 55 % tiles at 1.16 m/s.
* **This scenario:** all 253 tiles at **0.618 m/s**.

The total supply stays 57.9 m³/s (1.15 × rack airflow); only its distribution changes. In reality, more open tile area lowers the plenum pressure, so the AHUs would deliver somewhat more air. To include that, also raise the total supply (`SUPPLY_TO_RACK_FLOW` or `TOTAL_SUPPLY_FLOW_SET` in `params_2026_all55.py`) and state it as an assumption.

## Fluent (reuses the 2026 mesh, no new Discovery or meshing)
Copy `vents_all55.csv` and the new `fluent_setup.py` into your 2026 ANSYS folder, next to the mesh, `racks.csv` and `vents.csv`. Then run:
```
python fluent_setup.py --mesh ACB_Room200_2026.msh.h5 --vents vents_all55.csv --tag all55 --procs 4 --no-run
```
It writes `ACB_Room200_2026_all55_setup.cas.h5` and, after a solve, `fluent_rack_report_all55.csv`, so your base-case files aren't overwritten.

## OpenFOAM (Ubuntu)
Copy `params_2026_all55.py` into the `serverRoomCFD` folder, then run:
```bash
python3 generate_case.py -p params_2026_all55.py --force    # writes ./acbRoom200_2026_all55/
cd acbRoom200_2026_all55 && ./Allrun
```
