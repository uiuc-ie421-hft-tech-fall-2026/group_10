# ACB Room 200 – OpenFOAM 14 CFD case generator

`params_2026.py` describes ACB Data Center Room 200 as laid out in 2026. The model was first built for the 2021 floor plan in the Group 15 midterm report (parts of this document describe that 2021 version, whose parameter file is not published). `generate_case.py` turns a parameter file into a complete OpenFOAM case.

## Files
| File | Purpose |
|---|---|
| `params_2026.py` | **All inputs** for the 2026 layout: room, pods/racks, cold aisles, returns, assumptions. Per-rack loads are read from `rack_loads_private.json`, which is not published (without it, racks get an equal share of the total). Lines marked `ASSUMED` need confirming. The 2021-layout parameter file described below is also not published. |
| `generate_case.py` | Writes the case: mesh, boundary conditions, physics, monitoring. |
| `plot_layout.py` | Top-view picture of the model (`layout_check.png`) to compare with the floor plan. Needs `sudo apt install python3-matplotlib`. |
| `report.py` | Copied into the case; summarises rack inlet temperatures after the run. |
| `params_example.py` | The small generic test room (`python3 generate_case.py -p params_example.py`). |

## Run (Ubuntu / WSL terminal)
```bash
cp -r /mnt/c/Users/<WindowsUser>/Downloads/serverRoomCFD ~/OpenFOAM/brandon-14/run/
cd ~/OpenFOAM/brandon-14/run/serverRoomCFD
nproc                                  # number of cores -> set N_PROCS in params_2026.py
python3 generate_case.py --force       # read the hand-calc summary it prints
cd acbRoom200 && ./Allrun              # mesh + solve + report (roughly 1-3 h on a laptop)
paraFoam                               # results
```
To check the mesh before committing to the full run, run `blockMesh` then `paraFoam` instead of `./Allrun`. Tick *Read Zones* in ParaView to see the racks.

## How the room is modelled
* **Domain:** plan columns 1–47 × rows D–OO (28.65 × 23.16 m), using the 2 ft floor-tile grid. The Tech Serv room, the freight elevator and the NE corner are solid blocks. The ICCP alcove (rows A–C) and the small alcoves in rows PP–RR are left out.
* **Racks:** 187 rack positions; the 150 with a kW value on the plan are modelled as heat sources. They total **723 kW**, against the report's 729 kW current load. Each rack's fans push air from the cold aisle to the hot side at Q/(ρ·cp·12 K). Racks marked "No Load", or with no value on the plan, are solid blanked boxes. All of POD27 falls in this group because the plan shows no kW for it.
* **Cold aisles:** the 5 blue areas on the plan, 1,192 sq ft in total (report: 1,120 sq ft). Each is contained by a roof at 10 ft, solid panels above the racks and across gaps in the rack rows, and end doors. The whole aisle floor is a supply inlet at 62 °F.
* **Containment leakage:** the end doors are 7 ft tall, so the 3 ft gap up to the roof is where excess cold air leaks out, or where hot air gets in if the supply is short. The model needs this gap: supply flow and rack flow are both fixed, so a fully sealed aisle has no solution.
* **Returns:** ceiling grilles over the hot aisles and the hot open areas. This is an **assumption**; edit `RETURNS` if you know where the real grilles are.

## Assumptions to confirm (search `ASSUMED` in params_2026.py)
| Item | Value used | Why it matters |
|---|---|---|
| Ceiling height | 14 ft | affects how hot air stratifies |
| Supply air temperature | 62 °F (16.7 °C) | sets every rack inlet temperature |
| AHU airflow | 1.15 × rack airflow ≈ 121,600 CFM | **most important unknown.** Set `TOTAL_SUPPLY_FLOW = <AHU CFM>*CFM` from the AHU nameplate or BAS; below 1.0 × rack airflow the racks pull in recirculated hot air |
| Server ΔT | 12 K | sets the rack airflow |
| Return grille locations | over hot aisles | changes the recirculation pattern |
| Rack height / door height | 2.0 m / 7 ft | sets the containment leakage area |
| Rack kW | read from a low-resolution plan image | a few values may be misread; the total checks out |

## Results
* `case_summary.txt` (written before the run): energy balance, supply/rack airflow ratio, each rack's flow and ΔT.
* `report.txt` (written after the run): inlet temperature of every powered rack against ASHRAE's recommended range (18–27 °C), plus a heat-in = heat-out check.
* ParaView: **Slice** at z = 1.0 m and z = 1.8 m coloured by `T`; **Stream Tracer** seeded in a cold aisle.

## Suggested study sequence for the report
1. Baseline: as delivered.
2. Sensitivity: `SUPPLY_TO_RACK_FLOW` = 1.0 and 1.3, and a different supply temperature.
3. Failure scenario (the report's motivation): halve the supply flow, or raise the supply temperature, and see which pods exceed 27 °C / 32 °C first. The steady result is the eventual state, not the time to reach it.
4. Mesh check: `CELL_SIZE = 0.15` and compare the rack inlet temperatures.
5. Final run with `HIGH_ACCURACY = True`.

## 2026 layout (plan revised 12/01/2026): `params_2026.py`
```bash
python3 generate_case.py -p params_2026.py --force    # writes ./acbRoom200_2026/
cd acbRoom200_2026 && ./Allrun
```
* The geometry comes straight from the vector PDF: 33 rack rows and 220 cabinets, 187 of them powered and the rest blanked.
* **Supply:** each perforated tile (or run of adjacent tiles of the same type) is its own inlet. The 28 high-output (55 % open) tiles get 55/26 ≈ 2.1× the airflow of the 225 standard (26 %) tiles.
* **Loads:**
  * racks in pods that existed in 2021 keep their 2021 kW (pods whose cabinet count changed have their 2021 pod total split evenly across the new cabinets)
  * 2021 POD31 → 2026 POD30, since it sits in the same spot
  * the new pods (04, 20, 24, 26, 27, 28, 31, 32) share the rest of 729 kW, about 4.4 kW per cabinet. **This is an assumption.**
* **Containment:** four contained cold aisles. The tile row in front of POD31/20/32 has racks on one side only and is left open.
* `layout_check_2026.png` shows the model; compare it with the PDF.

## Tile-upgrade study: `run_sweep.py` (8 runs)
Compares the current tile mix with all-55 % tiles at four supply airflows (1.15, 1.0, 0.9 and 0.8 × total rack airflow).
```bash
source /opt/openfoam14/etc/bashrc
python3 run_sweep.py                  # all 8 cases, one after another (several hours, so leave it running)
python3 run_sweep.py --flows 1.0 0.9  # a subset
python3 run_sweep.py --collect-only   # rebuild the table from finished cases
```
Output: `sweep_results.txt` / `.csv`, one row per case:
* hottest rack inlet
* racks above 27 °C / 32 °C
* **RCI_HI**: 100 % means no rack inlet above 27 °C
* **RTI**: below 100 % means cold air bypasses the racks, above 100 % means recirculation
* return temperature
* energy balance

It ends with the **lowest airflow that keeps every rack ≤ 27 °C** for each layout. That ratio goes to Riley for the fan-energy savings (P ∝ Q³).
Case folders are `sweep_<layout>_q<flow×100>/`, so each can be opened in ParaView as usual.
