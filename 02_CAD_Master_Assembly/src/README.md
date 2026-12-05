# Parametric sources

Everything generated in `01_STLs_Print_Ready_V2/` and `02_CAD_Master_Assembly/` comes from the OpenSCAD
files here and one level up. Do not edit an STL or the OBJ by hand.

| Source | Output |
| --- | --- |
| `hardware.scad` | dimensions of the purchased hardware, each with its source; included by the parts |
| `00_abs_tolerance_test_coupon.scad` | `01_STLs_Print_Ready_V2/00_abs_tolerance_test_coupon.stl` |
| `08_raspberry_pi_2020_tray.scad` | `01_STLs_Print_Ready_V2/08_raspberry_pi_2020_tray.stl` |
| `../voron24_stealthchanger_v2_master.scad` | `../voron24_stealthchanger_v2_complete_assembly.stl`, `.obj`, `.mtl` (layout model, not printable) |

```
python3 02_CAD_Master_Assembly/src/build.py           # rebuild everything (OpenSCAD 2021.01, about 90 s)
python3 02_CAD_Master_Assembly/src/build.py --check   # compare the repository files with a fresh export
python3 04-viewer/make_viewer.py                      # refresh the viewer catalog after adding a part
```

A new printed part is a new `NN_name.scad` here; `build.py` picks it up by its two-digit prefix, and
`05_Tools/gate.py` refuses an STL without a source. The shuttle, backplates, docks, door buffer, tophat,
umbilical and toolhead parts are NOT made here: they are the upstream parts listed in
`05_Tools/upstream_parts.json`.

History: until 2026-12-04 this repository held ten STL files that were flat plates with holes, with no
source. Eight were retired (see `PREMORTEM.md`, P-01 to P-04); the coupon and the Raspberry Pi tray were
redesigned here.
