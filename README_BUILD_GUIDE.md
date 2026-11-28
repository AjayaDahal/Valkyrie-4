# Voron 2.4 (300 mm Full-Bed) + 4-Head StealthChanger V2 — Complete Project Package

## Contents
- `BOM_Voron24_StealthChanger_V2.xlsx` & `.csv` — Complete 4-head Bill of Materials + 3D Print Manifest.
- `01_STLs_Print_Ready_V2/` — 10 verified watertight, zero-support STLs (including Pi & Display mounts).
- `02_CAD_Master_Assembly/` — Complete 1:1 V2 assembled 3D model (`.stl`, color-coded `.obj`/`.mtl`, `.scad`).
- `03_Klipper_Config_RPi/` — Drop-in Klipper + `klipper-toolchanger` + `KlipperScreen` + `can0` config suite.

## Quick-Start Build Order
1. **Print First:** Slice `01_STLs_Print_Ready_V2/00_abs_tolerance_test_coupon.stl` in ASA/ABS-GF (`0.20 mm`, 4 walls, 40% gyroid, 0 supports) to verify hole tolerances.
2. **Print All Parts:** Print the remaining 9 STLs in `01_STLs_Print_Ready_V2/` (see the `3D Print Manifest` tab in the Excel BOM for quantities), plus the core Voron 2.4 R2 gantry STLs (`VoronDesign/Voron-2`) and StealthChanger shuttle (`DraftShift/StealthChanger`).
3. **Frame & Docks:** Build the extended `460(X) x 520(Y) x 480(Z) mm` frame + `140 mm` Tophat (`620 mm` total height). Mount the front dock bar at `Z=270–290 mm` with the 4 docks at `X=95, 185, 275, 365 mm`.
4. **Power & CAN Bus:** Use a 350W 24V PSU (MeanWell LRS-350-24). Keep `120 Ohm` CAN termination jumpers **ON** only at the U2C bridge and on **T3** (remove on T0, T1, T2).
5. **Raspberry Pi & Klipper:** Flash MainsailOS, install `can0` into `/etc/network/interfaces.d/can0`, install `klipper-toolchanger` and `KlipperScreen`, paste your 4 EBB36 CAN UUIDs into `T0.cfg`–`T3.cfg`, copy all `.cfg`/`.conf` files to `~/printer_data/config/`, and run `CALIBRATE_ALL_OFFSETS`.

## Interactive 3D viewer

From the Valkyrie-4 directory, run `python3 04-viewer/serve_viewer.py` and open [the local viewer](http://127.0.0.1:28784/viewer/). Use the model menu to switch between the assembled printer and its ten printable STLs. Run `python3 04-viewer/make_viewer.py` to refresh the catalog after renaming or adding model files.
