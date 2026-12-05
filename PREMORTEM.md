# Valkyrie-4 premortem

Assume the build failed three months from now. This file records why it would have, what was changed
in the repository, and what only the owner can do. Nothing has been printed or built yet, so there is
no rework of existing hardware.

## 2026-12-04 independent premortem

**Verdict: ready to print and build as it was: NO.** 4 blockers (all fixed in the repository), 34 further
findings, 6 of them owner actions that need the hardware in hand.

How it was checked: every STL was measured with trimesh; every purchased-part dimension was taken from
the maker's drawing or from the published part it has to mate with (URLs in the table, in
`02_CAD_Master_Assembly/src/hardware.scad` and in `05_Tools/gate.py`); the Klipper files were run in real
Klipper (commit e6c3e65) with klipper-toolchanger-easy (e881fe4) in batch mode, with a simulator standing
in for the docks and OptoTap sensors.

Baseline before any change (commit 46dd62e): the repository had no gate, no tests and no generator for
its STLs (0 checks to run). The ten STLs were watertight single solids in millimetres (10/10), and every
one was a flat plate: two Z levels, through-holes only. The original configuration loaded in Klipper and
homed, but `T1` only answered "Selected tool 1" without moving to a dock.

Abbreviations: SC = StealthChanger (DraftShift), KTC = klipper-toolchanger-easy.

### Printed parts

| ID | Severity | Finding | Evidence | Status |
| --- | --- | --- | --- | --- |
| P-01 | BLOCKER | The dock, tool backplate, hot-end carrier, "fan cowl duct" and extruder plate (STL 02, 04, 05, 06, 07; 4 of each to print) were flat plates with holes. They cannot work as a tool changer: no pin, bushing or magnet seats, no air channel, no dock arms. | trimesh: each file has exactly two Z levels. `04_kinematic_backplate_v2.stl` = 46 x 64 x 10 mm plate with 7 round 4.7 mm holes; the real Anthead backplate is 55 x 67.4 x 28.7 mm with seats for 3 pins D4 x 12, a 6 x 3 magnet and the OptoTap (https://github.com/DraftShift/StealthChanger/wiki/Bill-of-Materials, `STLs/Backplates/Anthead_SF.stl`). `06_integrated_fan_cowl_duct.stl` = 46 x 52 x 10 mm plate, no duct. `07_sherpa_extruder_plate_v2.stl`: no hole lies on the 43.85 mm screw circle of a round NEMA14 around its 22.2 mm motor bore (holes are 13.6, 16.6, 17.0 and 30.4 mm from the centre, needed 21.9 mm; spacing from the BTT EBB36 manual). No source or generator in the repository; `voron24_stealthchanger_v2_master.scad:2` claimed to contain all 10 parts and contained the frame only. | FIXED in `01_STLs_Print_Ready_V2/` (5 files retired) and `05_Tools/upstream_parts.json`: the build now prints the official SC shuttle and backplates, Modular Docks and Anthead toolheads, pinned by commit and SHA-256 (44 files, 160 pieces; `05_Tools/fetch_upstream.py`). |
| P-02 | HIGH | `03_ebb36_can_umbilical_anchor.stl` could not pass a cable: the cable hole points into the extrusion the block is bolted to. | All 5 holes are parallel. M5 holes at Y 8 put the 20 mm extrusion under Y -2..18; the 7.5 mm cable hole at Y 17 spans Y 13.25..20.75, so 4.75 mm of it is closed by the extrusion. | FIXED in `05_Tools/upstream_parts.json`: part retired, replaced by the DraftShift 4-tool umbilical plate for a Voron 300 with its reliefs, clips and terminators. |
| P-03 | MEDIUM | `01_2020_frame_corner_gusset.stl` (8 to print) are flat 6 mm plates for the outside faces of the frame corners, where the panels sit. | Voron 300 panels are 433 mm on a 460 mm frame (https://github.com/VoronDesign/Voron-2/blob/Voron2.4/Drawing_DXFs/Panels/300_Side_Panel.dxf): only 13.5 mm of each extrusion face stays free; the gusset covers 60 x 60 mm. | FIXED in `01_STLs_Print_Ready_V2/` (retired) and `README_BUILD_GUIDE.md`: the frame is squared as in the Voron manual; the dock load goes into the crossbar (F-01). |
| P-04 | HIGH | `09_display_2020_universal_mount.stl` fits no identified display, and the package never says which display the owner has. | Two 26 x 7 mm slots in one row allow screw spacings of 21..59 mm. The Raspberry Pi 7" display needs M3 on 126.2 x 65.65 mm (https://datasheets.raspberrypi.com/display/7-inch-display-mechanical-drawing.pdf); VESA needs 75 x 75 mm. BOM line 11: "User-supplied Raspberry Pi + Display". | OWNER ACTION: name the display model (or measure its hole pattern and depth). The part was retired; no display mount is shipped until the display is known. |
| P-05 | HIGH | `08_raspberry_pi_2020_tray.stl` did not hold a Pi properly: no stand-offs, 3.0 mm holes that neither clear nor hold an M2.5 screw well, one M5 screw under the board, board longer than the tray. | Old STL: 92 x 64 x 5 mm plate, holes D3.0 at X 17/75, M5 at X 7/85. A Pi (85 mm long, holes 3.5 mm from one end, https://datasheets.raspberrypi.com/rpi5/raspberry-pi-5-mechanical-drawing.pdf) spans X 13.5..98.5: 6.5 mm past the plate and over the M5 hole. The 58 x 49 mm pattern itself was right. | FIXED in `02_CAD_Master_Assembly/src/08_raspberry_pi_2020_tray.scad`: 116 x 62 mm tray, 6 mm stand-offs of 6 mm diameter (board keep-out), 2.2 mm pilots for M2.5 x 8, both M5 holes outside the board. Gate A21-A25. |
| P-06 | MEDIUM | The tolerance coupon did not test the fits of the real parts. | Old coupon: holes 2.95/3.05/3.15 ("3 mm pins"), 4.5/4.7/4.9, 5.2/5.4, all through. SC uses D4 pins, 6 mm bushings and 6 x 3 magnets; the Pi tray uses M2.5; inserts sit in blind bores, some printed horizontally (dock uprights). No shrink reference although DraftShift asks for shrink calibration per filament (https://github.com/DraftShift/Docs/blob/main/docs/getting_started.md). | FIXED in `02_CAD_Master_Assembly/src/00_abs_tolerance_test_coupon.scad`: blind 4.5-4.9 insert bores, 3.9-4.2 pin bores, 5.9-6.2 bushing bores, 6.0-6.2 magnet pockets, M5/M3 clearance, M2.5 pilots, one horizontal insert bore, one stand-off identical to the Pi tray's, 80.00 x 46.00 mm outline. Gate A31-A35. |
| P-07 | MEDIUM | The manifest said "0 supports" and "ASA / ABS-GF" for everything. The upstream parts have their own rules. | DraftShift: the shuttle is the only part that needs supports; ABS+ cracks in shuttle and backplates; tolerances are too tight to pre-scale (https://github.com/DraftShift/Docs/blob/main/docs/hardware/stealthchanger.md, `getting_started.md`). Umbilical clips, reliefs and terminators are TPU. | FIXED in `README_BUILD_GUIDE.md` (step 3) and `05_Tools/upstream_parts.json` (material and note per part). |
| P-08 | MEDIUM | With a short toolhead such as the Anthead the Z carriages of a Voron 2.4 can run out of travel before the nozzle reaches the bed. | "Gantry Can't Reach the Bed": https://github.com/DraftShift/Docs/blob/main/docs/hardware/troubleshooting.md | OWNER ACTION: when the gantry is built, check that the nozzle of an Anthead reaches the bed; if not, remove the Z belt covers, use taller bed spacers or low-profile Z joints (links in the DraftShift page). |
| P-09 | HIGH | Three facts about the TZ-V6 2.0 hot end could not be confirmed from a maker's drawing: thread of the top mount (M2.5 or M3), heater power, thermistor type. The old BOM's "14 mm M3 flange" could not be confirmed either. | Trianglelab product page not reachable on 2026-12-04. Anthead supports the TZ-V6 with its Dragon mount (https://github.com/PrintersForAnts/AntHead), published as `[a]_dragon_x1.stl` and `[a]_dragon_m2.5_x1.stl`. With Klipper's tables a 104NT thermistor configured as "Generic 3950" reads 266 C at a real 250 C; the reverse reads 235 C. | OWNER ACTION: read the listing or measure the hot end before printing the 4 hot-end mounts (`[a]_dragon_m2.5_x1.stl` or `[a]_dragon_x1.stl`) and before the first heat-up; set `sensor_type` in `toolchanger/tools/T*.cfg`. |

### Frame and layout

| ID | Severity | Finding | Evidence | Status |
| --- | --- | --- | --- | --- |
| F-01 | BLOCKER | The dock crossbar was a 420 mm extrusion between the front verticals, in the plane of the frame, at Z 270-290. In that plane it is hit by the front idlers of the gantry when the gantry rises to the docks. | Old `voron24_stealthchanger_v2_master.scad:24`. "With the crossbar in line with the frame, the standard Voron V2 front idlers collide with the crossbar": https://github.com/DraftShift/Docs/blob/main/docs/hardware/door_buffer.md . The Door Buffer side pieces for a Voron 300 hold a 450 mm crossbar in a notch at Z 270..290, X 5..455, 20 mm in front of the frame (measured on `DoorBuffer/STL/Stock Voron/Standard docks/300/Left.stl`). | FIXED in `voron24_stealthchanger_v2_master.scad`, the BOM (450 mm crossbar, door buffer hardware) and `README_BUILD_GUIDE.md`. Gate B04. |
| F-02 | HIGH | "+60 mm in Y recovers the full bed" does not hold, and no panels, deck or skirts exist for a 460 x 520 frame. The tool on the shuttle needs about 90 to 110 mm behind the docked nozzles. | KTC default `params_safe_y: 120` with the documented example dock at Y 10.8 (109 mm); the StealthChanger example tool file has `params_park_y: -71`, `params_safe_y: 20` (91 mm, `StealthChanger/Klipper/Toolhead_T0.cfg`). The published extension is +100 mm: 520 mm Y **extrusions** (outside 560), 500 mm gantry extrusions, 450 mm Y rails, 2000 mm belts, with panel and deck drawings and skirts (https://github.com/DraftShift/StealthChanger/tree/main/UserMods/TheSin-/Vorlong_%2B100y). | FIXED in the master file, BOM and guide: frame is 460 x 560 x 480 mm. Gate B01, B02, C05. |
| F-03 | HIGH | The 140 mm tophat is lower than the published tophat for this printer. The umbilicals need the height to arch from the rear plate to the docks without touching each other. | Extrusion tophat for a Voron 300: 4 x 200 mm verticals (https://github.com/DraftShift/Docs/blob/main/docs/hardware/tophat.md). | FIXED in the master file, BOM and guide: 200 mm tophat, total height 680 mm. Gate B03. |
| F-04 | MEDIUM | `position_max: 310` for Z was claimed on 480 mm verticals. The Voron value for a 300 mm printer is 260; the DraftShift example dock is at Z 264.4 and the pick-up path rises 4 mm above the dock. | Old `printer.cfg:64`; https://github.com/VoronDesign/Voron-2/blob/Voron2.4/firmware/klipper_configurations/Octopus/Voron2_Octopus_Config.cfg ; https://github.com/DraftShift/Docs/blob/main/docs/calibration/dock_positions.md | OWNER ACTION: measure the free Z travel on the finished machine and raise `position_max` in `printer.cfg` (ships with the safe 260). |
| F-05 | MEDIUM | Rails and belts in the BOM did not match a Voron 2.4: MGN12H for Y, 400 mm rails for Z. | Old BOM lines 4-5. Voron 2.4 uses MGN9H on Y and Z; the Vorlong table gives the stock 300 mm Y rail as 350 mm and the extended one as 450 mm. | FIXED in `05_Tools/build_bom.py`: X 1 x MGN12H 350, Y 2 x MGN9H 450, Z 4 x MGN9H 350, belts 2 x 2000 mm. |
| F-06 | MEDIUM | Where the bed sits in Y, and so the Klipper Y limits and the positions of the Z belts, cannot be known before the frame exists. The Vorlong deck panel puts the bed mount slots 25 mm closer to the edge with the cable notch (the rear, as the panel is fitted in the Voron manual) than the stock panel. | Slot centres 124.5 / 244.5 mm from the notched edge in `300_+100y_Deck_Panel.dxf` against 149.5 / 269.5 mm in the stock `300_Deck_Panel.dxf` (ezdxf). | OWNER ACTION: with the gantry built and before the first print, jog to the real front and rear limits and enter `position_min`, `position_endstop`, `position_max` and `gantry_corners` at the `## MEASURE` marks in `printer.cfg`. |

### Klipper configuration

| ID | Severity | Finding | Evidence | Status |
| --- | --- | --- | --- | --- |
| K-01 | BLOCKER | A tool change did nothing mechanical. `T1` only switched the active extruder: the printer would have heated and fed the docked T1 while T0 stayed on the shuttle. | Original files run in Klipper with T0 on the shuttle: `T1` -> "Selected tool 1 (tool T1)", 0 dock moves. Old `toolchanger.cfg` (18 lines) had no pick-up or drop-off g-code, no homing override and no tool detection. | FIXED in `03_Klipper_Config_RPi/`: laid out for KTC as documented by DraftShift (`printer.cfg` includes `toolchanger/readonly-configs/toolchanger-include.cfg`; `toolchanger/toolchanger-config.cfg`; `toolchanger/tools/T0..T3.cfg`). Simulated: every tool is docked and picked up in its own dock. Gate F01. |
| K-02 | BLOCKER | The dock positions were in frame millimetres, not printer coordinates: X 365 on an axis that ends at 300, Z 278 = height of the bar above the floor. | Old `T3.cfg:45` `params_park_x: 365.0`, `T*.cfg:47` `params_park_z: 278.0`, `printer.cfg:33` `position_max: 300`. With real change macros Klipper drops T0 and then stops with "Move out of range" (simulator, regression scenario). | FIXED in `toolchanger/tools/T*.cfg`: X = frame X - 80 = 15/105/195/285. Y and Z are locked out (out of range) until measured; see K-10. Gate D12. |
| K-03 | HIGH | All six motion motors had the direction pin inverted against the official Voron wiring. With motors wired as in the Voron guide, Y homes towards the docks. | Old `printer.cfg:26,42,58,74,86,98` against the official Octopus configuration (URL in F-04). | FIXED in `printer.cfg` (official polarity; gate D03). OWNER ACTION remains in K-11: the direction check with `STEPPER_BUZZ` before the first `G28`. |
| K-04 | HIGH | The configuration named two boards it does not fit. On an Octopus Pro V1.1 pin PA0 is the HE0 heater output, not the Z1 enable; a Manta M8P has a different pin map altogether. | Old `printer.cfg:2` "Octopus Pro / Manta M8P", BOM line 10 "Octopus V1.1 / Pro"; Klipper `config/generic-bigtreetech-octopus-v1.1.cfg` ("Do not use this config with an Octopus Pro v1.1 board") and the Voron configuration (PA2 on the Pro V1.1). | FIXED in `printer.cfg` and the BOM: Octopus V1.1 (STM32F446) only; the Pro V1.1 line is given as a commented alternative. |
| K-05 | HIGH | The bed was placed at Y 60..360 in Klipper with no word about it. A normal 300 x 300 slicer profile would have printed the first 60 mm inside the dock zone. | Old `printer.cfg:47-49,121-128,138-139`. | FIXED in `printer.cfg`: bed is X 0..300, Y 0..300; the docks are at negative Y, as in the upstream examples. Gate D06, D07. |
| K-06 | MEDIUM | `CALIBRATE_ALL_OFFSETS` (build guide step 5) failed at the first tool. | Original files in Klipper: "No recorded sensor location, please run TOOL_LOCATE_SENSOR first" (old `calibrate_offsets.cfg:26`). | FIXED: the KTC macro is used; `toolchanger/toolchanger-config.cfg` holds the probe pin and position. |
| K-07 | MEDIUM | The CAN host file was for ifupdown only and used a transmit queue of 1024. | Old `can0:5`. Klipper recommends 128 (https://www.klipper3d.org/CANBUS_Troubleshooting.html); current images use systemd-networkd (https://canbus.esoterical.online/Getting_Started.html). | FIXED in `03_Klipper_Config_RPi/host/` (`25-can.network`, `10-can.rules`, legacy `can0` with 128). Gate D18, D19. |
| K-08 | MEDIUM | The KlipperScreen "Toolchanger" menu would never have appeared, and one icon does not exist. | Old `KlipperScreen.conf:19` puts it under `__main actions`; KlipperScreen 7aeb1d4 has the top-level menus move, temperature, extrude, more, print, gcodes (`config/main_menu.conf`). `icon: calibrate` is not in `styles/*/images`. `titlebar_items` listed extruders, which are not valid items. | FIXED in `KlipperScreen.conf`. Gate D21, D22. |
| K-09 | MEDIUM | `PRINT_START` homed, levelled and meshed with whatever tool was mounted and did not handle crash detection; `PRINT_END` lifted Z by 15 mm without a limit. | Old `macros.cfg:2-28`. "Only home/QGL/bedmesh with tool 0": https://github.com/DraftShift/Docs/blob/main/docs/calibration/index.md | FIXED in `macros.cfg`, following the DraftShift example macros. Simulated: start on T2, change to T1, end on T0. |
| K-10 | MEDIUM | Values that only the finished machine can give were filled in as if known: probe offset -0.5, dock Y/Z, probe position; a tool change homed by itself. Nothing stopped a first print on guessed values. | Old `T*.cfg:52`, `toolchanger.cfg:11` `on_axis_not_homed: home`. | FIXED: interlocks in `toolchanger/toolchanger-config.cfg` (`VALKYRIE_SETUP`): `PRINT_START` refuses until the probe is calibrated, `T1..T3` refuse until the docks are calibrated, un-measured positions are out of range. Simulated: 5 refusal scenarios. Gate D12-D16. |
| K-11 | MEDIUM | Things the configuration cannot know: motor directions, extruder direction, pinion tooth count (50:10 or 50:8), thermistor type, PID values, speeds. | Voron startup guide: https://docs.vorondesign.com/build/startup/ | OWNER ACTION: do the Voron initial startup checks with one tool before the first `G28`; set the values marked `## VERIFY` and `## MEASURE`; PID-tune the bed and every hot end. The file ships with the Voron defaults 300 mm/s, 3000 mm/s2. |

### Bill of materials

| ID | Severity | Finding | Evidence | Status |
| --- | --- | --- | --- | --- |
| B-01 | HIGH | The StealthChanger hardware was wrong: "12x M3 FHCS cones, M3x16 steel pins". The magnets were missing. | Old BOM line 14. Needed: 3 bushings 4 x 6 x 6, 12 pins D4 x 12, 8 magnetic M3 x 6 FHCS, 31 magnets 6 x 3 N52 (SC BOM; dock, Anthead and Fanny Pack guides in https://github.com/DraftShift/Docs/tree/main/docs/hardware/guides). | FIXED in `05_Tools/build_bom.py` (category StealthChanger). Gate C05. |
| B-02 | HIGH | The fans were for a toolhead that does not exist: 4 x 3010 + 4 x 5015. | Old BOM line 18. Anthead: 1 x 2510 + 2 x 4010 blowers per tool (https://github.com/PrintersForAnts/AntHead). | FIXED in the BOM: 4 x 2510, 8 x 4010. |
| B-03 | HIGH | Whole assemblies were missing: dock crossbar, door buffer and tophat material, Vorlong panels, 5 V supply, bed thermal fuse, fuses, wire sizes, PTFE tubes, the right spring steel (flat 3 x 0.3 mm, not 1.5 mm wire), connectors. The frame was one line without lengths. | Old BOM lines 2-3, 12, 20. Tophat and door buffer part lists: DraftShift guides `tophats/2_extrusion`, `door_buffers/1_voron_sd`; umbilical: `cable_management.md`. | FIXED in the BOM: 53 lines, every extrusion with count and length, checked against the layout by gate C05. |
| B-04 | MEDIUM | Too few inserts and too little filament. | Old BOM lines 21-22: 150 inserts, 2 kg. The upstream guides add up to about 200 inserts for the toolchanger parts alone; those parts measure 2.2 litres solid (trimesh), before the Voron's own printed parts. | FIXED in the BOM: 300 inserts, 5 kg ASA/ABS, TPU. |
| B-05 | LOW | The csv and the xlsx were two hand-kept copies. Their arithmetic was right (21 lines, 1169 USD). | Old files compared cell by cell. | FIXED: both are written by `05_Tools/build_bom.py`; gate C01-C04 checks them. Prices are planning estimates, not quotes. |

### Electrical

| ID | Severity | Finding | Evidence | Status |
| --- | --- | --- | --- | --- |
| E-01 | MEDIUM | The 350 W supply is enough for printing but not for four heaters switched on together. | DraftShift method (https://github.com/DraftShift/Docs/blob/main/docs/electronics/power.md) for 4 tools with heater power H: 1.9 x H + 192 W = 283 W (H = 48 W) to 325 W (H = 70 W), 81 to 93 % of 350 W. All four at full power: 4 x H + 187 W = 379 to 467 W, 108 to 133 %; the LRS-350 goes into hiccup at 110-140 % (https://www.meanwell.com/Upload/PDF/LRS-350/LRS-350-SPEC.PDF). The bed heater is on mains and not part of this. | FIXED in `macros.cfg`: `PRINT_START` heats one tool, `PREHEAT_TOOLS` heats them one after the other. If the hot ends turn out to have 70 W heaters (P-09), a larger supply is the better choice. |
| E-02 | HIGH | No 5 V supply for the Raspberry Pi. | Old BOM line 11. Voron uses a separate 5 V supply and joins the 0 V of all supplies (https://docs.vorondesign.com/build/electrical/). | FIXED in the BOM (Mean Well RS-25-5) and guide step 5. |
| E-03 | HIGH | Safety items were missing: thermal fuse on the mains bed heater, fuses and wire sizes for the 24 V distribution, earth bonding, the 115/230 V switch of the supply. | Voron electrical guide: "Add a 115-125 C thermal fuse to your bed heater". EBB36 input rated 6 A (BTT EBB36 manual). LRS-350 input range "by switch" (datasheet). | FIXED in the BOM and guide step 5: thermal fuse, 15 A trunk fuse on 14 AWG, 5 A per tool on 20 AWG. OWNER ACTION is part of step 5: set the 115/230 V switch before first power-up. |
| E-04 | LOW | The termination rule (U2C and T3 only) was right but had no check. | Klipper: exactly two 120 ohm resistors (https://www.klipper3d.org/CANBUS.html). | FIXED in guide step 5 (measure about 60 ohm between CAN H and CAN L with the power off) and in the header of every `T*.cfg`. Gate D20. |
| E-05 | LOW | Nothing said how to mount the supply, and its case limits how far a screw may enter. | Mean Well LRS-350 drawing: bottom holes "4-M4 L=3mm", side holes "4-M4 (Both Sides) L=5mm"; case 215 x 115 x 30 mm, the same as the LRS-200 of the Voron DIN brackets (`Voron-2/STLs/Electronics_Bay/lrs_200_psu_bracket_x2.stl`; datasheet URL in E-01). No printed part of this package touches the supply. | FIXED in `README_BUILD_GUIDE.md` step 5: Voron DIN brackets, M4 screws no deeper than 5 mm (side) or 3 mm (bottom) into the case. |

### Documents and checks

| ID | Severity | Finding | Evidence | Status |
| --- | --- | --- | --- | --- |
| D-01 | MEDIUM | The package called its parts "verified" and its configuration "drop-in", with nothing in the repository that verified either. | Old `README_BUILD_GUIDE.md:5,7`. | FIXED: `05_Tools/gate.py` and `05_Tools/klipper_sim/run_sim.py` (counts below). |
| D-02 | MEDIUM | The build guide skipped steps without which the printer cannot start: flashing the EBB36, installing KTC, the Voron startup checks, probe and dock calibration. | Old `README_BUILD_GUIDE.md:10-14`. | FIXED in `README_BUILD_GUIDE.md` (steps 6 and 7). |

Checked and found right in the original package: all meshes watertight and in millimetres; 4.7 mm insert
bores (the size measured in the published Voron and DraftShift parts); M5 holes 10 mm from the edge for
2020 slots; the 58 x 49 mm Raspberry Pi pattern; EBB36 pin names (PD0, PD1, PD2, PB13, PA3, PA15, PA0, PA1,
PB6, checked on BigTreeTech's pin drawing); Octopus V1.1 step, enable and UART pins; CAN at 1 Mbit/s on
host and boards; termination at the U2C and T3; Sherpa Mini `rotation_distance` and `gear_ratio`; four docks
at 90 mm pitch (the Anthead dock base is 59.7 mm wide, its backplate 55 mm, the Sherpa Mini 51.2 mm; a Voron
300 takes up to 5 docks of 60 mm); 480 mm verticals for a 300 mm Voron (the frame is 460 x 460 x 480, taken
from the panel drawings); the BOM arithmetic.

Fit on the Anycubic Kobra S1 (250 mm cube, enclosed): the two own parts are 80 x 46 x 15 and 116 x 62 x 10 mm;
the largest of the 44 upstream files is 211 mm, the largest of the 128 Voron 2.4 candidate STLs 180 mm.

### Results of the checks

| Check | Before | After |
| --- | --- | --- |
| `python 05_Tools/gate.py --klipper` | did not exist | 76/76 (75/75 without `--klipper`) |
| `python3 05_Tools/klipper_sim/run_sim.py` | did not exist (original files: `T1` made no dock move) | 13/13 scenarios |
| `python3 02_CAD_Master_Assembly/src/build.py --check` | no sources | files match their sources |
| `python3 05_Tools/fetch_upstream.py` | did not exist | 44/44 files verified |

The gate itself was tested once by seeding 17 known defects into a copy of the package (dock X in frame
coordinates, an inverted motor, a wrong Raspberry Pi pattern, the 140 mm tophat, a retired plate put back, a
stale STL and others): it reported all 17.

### Order of work for the owner

1. Name the display (P-04) and read the TZ-V6 listing: top thread, heater watts, thermistor (P-09). Count
   the pinion teeth of the extruder motors (K-11).
2. Order from the new BOM. Decide on the supply once the heater power is known (E-01).
3. Print the coupon in the real filament, fit the real hardware in it, tune shrink (P-06).
4. `python3 05_Tools/fetch_upstream.py`, then print the upstream parts and the Voron set (P-07).
5. Build frame, door buffer with crossbar, docks, tophat as in the build guide (F-01 to F-03). Check that an
   Anthead nozzle reaches the bed (P-08).
6. Wire as in step 5 of the guide: 115/230 V switch, thermal fuse, fuses, earth, 60 ohm check (E-02 to E-05).
7. Flash, install, enter the five board addresses, do the Voron startup checks with one tool (K-11).
8. Measure the travel limits (F-04, F-06), calibrate the probe, then the docks, then the nozzle offsets;
   release the two interlocks only after each step (K-10).

Left open, and why: the display mount (model unknown); the TZ-V6 facts (no maker's drawing reachable); the
complete Anthead part list for a TZ-V6 with Sherpa Mini (use the Anthead configurator; the manifest lists
the core parts); a mount for the U2C board (none is provided, its hole pattern was not checked); all
positions that exist only on the finished machine; the prices (estimates). No upstream part was printed or
test-fitted here.
