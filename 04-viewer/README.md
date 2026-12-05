# 04 — Interactive 3-D viewer (Valkyrie-4)

A self-contained three.js r160 viewer (no CDN, works offline). It follows Viewer Standard v1, the same shell,
controls and keyboard shortcuts as every other project viewer: `Mach-X/08-viewer/VIEWER_STANDARD.md` in the
Mach-X repository.

```bash
python3 04-viewer/make_viewer.py     # rewrite viewer/manifest.json and run 05_Tools/gate.py (see "The gate result")
python3 04-viewer/serve_viewer.py    # -> http://127.0.0.1:28784/viewer/
```

| Tab | What it shows |
| --- | --- |
| Model | The layout model. Camera views (whole machine, dock bar, bed, tophat, electronics bay), color modes (as drawn, printed / bought, by group), one row per assembly group to show or hide it, explode, section cuts through the frame, a dock and the docked nozzles, part labels, X-ray (frame and door buffer see-through), turntable, the print volume and the dock zone of `printer.cfg`, the file downloads, and the build guide and the premortem to read on the stage |
| Parts | Every assembly group and every print-ready part. A click shows its measured facts: size, triangles, material; for a print-ready part also volume, mass if printed solid, STL, SCAD and "View on Print Bed" |
| Checks | The machine in numbers, every check of `05_Tools/gate.py` with PASS / FAIL / not run, the premortem findings with evidence and status, the owner's order of work (a step shows its findings), the checks recorded in the premortem |
| Print | The print-ready parts on the bed of the Anycubic Kobra S1 or the Kobra X (stage and tab say which bed is drawn), and every upstream file to print: quantity, material, purpose, size, its envelope on the bed and a link to the file at its pinned commit |

Keys: `?` lists them all. Besides the standard keys this viewer has `V` (print volume), `D` (dock zone) and `B`
(the print-ready parts on the bed). `#tab=checks` in the address opens a tab directly.

## Where the numbers come from

The page holds no numbers of its own: everything it shows is in `viewer/manifest.json`, written by
`make_viewer.py`. The script needs only the Python standard library.

| Block of the manifest | Source |
| --- | --- |
| `machine`, `views`, `sections` | `02_CAD_Master_Assembly/voron24_stealthchanger_v2_master.scad` (layout) and `03_Klipper_Config_RPi/printer.cfg` (travel) |
| `groups`, `callouts` | the assembly `.obj`, measured. What a group stands for and where its labels point is written in `group_table()` and `callout_table()` of `make_viewer.py`; both are checked against the mesh |
| `parts` | `01_STLs_Print_Ready_V2/*.stl`, measured: size, triangles, volume, and the mass of the solid part at 1.04 g/cm3 (an upper limit; the slicer gives the real figure). Quantity, material, settings and purpose come from the sheet "3D Print Manifest" of the BOM workbook |
| `printers` | Kobra S1: `PRINTER_VOLUME` of `05_Tools/gate.py`. Kobra X: `make_viewer.py` |
| `upstream` | `05_Tools/upstream_parts.json` |
| `gate` | the output of `05_Tools/gate.py` |
| `premortem` | the newest dated section of `PREMORTEM.md` |
| `project.status` | the `Status:` line of `README_BUILD_GUIDE.md` |

`make_viewer.py` stops with a message when one of these sources is missing or does not have the expected shape,
and the page shows a red box on the stage when the manifest or a model file is missing, stale or incomplete.

## The gate result

`make_viewer.py` runs `05_Tools/gate.py` and stores every check with its result. The gate needs numpy, trimesh,
rtree, openpyxl and the `openscad` command, and takes 1 to 3 minutes.

```bash
python 04-viewer/make_viewer.py                                  # from the environment that has the gate's packages
python3 04-viewer/make_viewer.py --gate-python /path/to/python   # or name the interpreter that has them
python3 04-viewer/make_viewer.py --keep-gate                     # do not run the gate, keep the stored result
```

- When the gate cannot run, the script stops and leaves the manifest as it was. `--keep-gate` stops when no
  result is stored.
- A stored result remembers the files it was run on (one hash over everything the gate reads). When one of them
  has changed since, the Checks tab marks the result "out of date" until the gate has run again.
- The Klipper run of the gate (`gate.py --klipper`, check F01) is not started from here; the tab shows it as
  "not run".
- `05_Tools/gate.py` reads `assembly`, `assemblySTL`, `materials` and `parts[].url` of the manifest (checks B09
  and B10): keep these fields.

## Files

- `make_viewer.py` — writes `viewer/manifest.json`
- `serve_viewer.py` — serves the repository on localhost; `/viewer/` leads to the page
- `viewer/` — `index.html`, `app.js`, `style.css` (project-only rules), `kit/` (the shared kit: a copy, never
  edited here), `manifest.json` (generated), `vendor/` (three.js)

Project-specific in this viewer: the rows of the assembly groups, the print volume and dock zone switches, the
document reader, the gate and premortem lists of the Checks tab, and the upstream list of the Print tab. The
labels stand in two columns beside the model and are placed anew for every camera position. The Electronics
bay view shows the underside with the front at the top; while the whole machine is seen from below, the labels
of the parts that the bed and the power supply cover are left out (`COVERED_FROM_BELOW` in `make_viewer.py`).

Check the viewer against the standard (from the folder that holds all the projects):

```bash
python3 Mach-X/08-viewer/viewer_standard.py test --only valkyrie-4
```
