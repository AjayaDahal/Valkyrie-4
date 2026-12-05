#!/usr/bin/env python3
"""Valkyrie-4 gate: checks the package against the purchased hardware, the printer that will
print it and itself.

    python 05_Tools/gate.py                 # everything that needs no network (about 2 minutes)
    python 05_Tools/gate.py --skip-rebuild  # skip the OpenSCAD re-export (STL-vs-source check)
    python 05_Tools/gate.py --klipper       # also run the configuration in real Klipper
                                            # (05_Tools/klipper_sim/run_sim.py, needs network once)

Needs Python 3.9+ with numpy, trimesh, rtree and openpyxl, and the `openscad` command.
Every hardware number below carries the source it was checked against on 2026-12-04.
"""
import argparse
import configparser
import csv
import json
import re
import subprocess
import sys
from pathlib import Path

try:
    import numpy as np
    import trimesh
    from openpyxl import load_workbook
except ImportError as error:
    raise SystemExit(f"gate.py needs numpy, trimesh, rtree and openpyxl: {error}")

TOOLS = Path(__file__).resolve().parent
ROOT = TOOLS.parent
PRINT_DIR = ROOT / "01_STLs_Print_Ready_V2"
CAD = ROOT / "02_CAD_Master_Assembly"
CFG = ROOT / "03_Klipper_Config_RPi"

# ---------------------------------------------------------------- purchased hardware ---------
# Printer that prints the parts: Anycubic Kobra S1, enclosed, 250 x 250 x 250 mm.
PRINTER_VOLUME = (250.0, 250.0, 250.0)
# Raspberry Pi 3B+/4B/5: board 85 x 56, holes D2.7 (M2.5) on 58 x 49, 3.5 mm from the edges,
# 6 mm keep-out. https://datasheets.raspberrypi.com/rpi5/raspberry-pi-5-mechanical-drawing.pdf
PI = dict(board=(85.0, 56.0), holes=(58.0, 49.0), inset=3.5, keepout=6.0, screw=2.5)
# ISO 273 medium clearance holes.
M3_CLEAR, M5_CLEAR = 3.4, 5.5
# Voron-standard M3 x 5 x 4 heat-set insert: 4.7 mm bore, measured in DraftShift/ModularDock
# Frame/Left.stl, Anthead/Back.stl and DraftShift/DoorBuffer 300/Top.stl.
INSERT_BORE = 4.7
# StealthChanger V1.1: D4 x 12 pins, 4 x 6 x 6 bushings, 6 x 3 magnets.
# https://github.com/DraftShift/StealthChanger/wiki/Bill-of-Materials
SC_PIN, SC_BUSHING, SC_MAGNET = 4.0, 6.0, (6.0, 3.0)
# Voron 2.4 R2 300 mm frame: panels 433 x 453 = frame - 27 mm -> 460 x 460 x 480.
# https://github.com/VoronDesign/Voron-2/blob/Voron2.4/Drawing_DXFs/Panels/300_Side_Panel.dxf
VORON_300 = dict(W=460.0, H=480.0, bed=300.0)
# Vorlong: +100 mm in Y. https://github.com/DraftShift/StealthChanger/tree/main/UserMods/TheSin-/Vorlong_%2B100y
VORLONG_Y = 100.0
# Extrusion tophat, Voron 300: 200 mm verticals. https://github.com/DraftShift/Docs/blob/main/docs/hardware/tophat.md
TOPHAT_MIN = 200.0
# Door Buffer "Standard docks" 300: crossbar notch Z 270..290, X 5..455 (measured on Left.stl).
CROSSBAR = dict(z=270.0, length=450.0, buffer=20.0)
# Dock width 60 mm (Anthead base 59.7), gantry needs 20 mm per side.
# https://github.com/DraftShift/StealthChanger/wiki/Docks
DOCK_W, DOCK_SIDE = 60.0, 20.0
# Octopus V1.1 (non-Pro) pin map of the official Voron 2.4 configuration.
# https://github.com/VoronDesign/Voron-2/blob/Voron2.4/firmware/klipper_configurations/Octopus/Voron2_Octopus_Config.cfg
OCTOPUS = {
    "stepper_x": dict(step_pin="PF13", dir_pin="!PF12", enable_pin="!PF14", endstop_pin="PG6", uart_pin="PC4"),
    "stepper_y": dict(step_pin="PG0", dir_pin="!PG1", enable_pin="!PF15", endstop_pin="PG9", uart_pin="PD11"),
    "stepper_z": dict(step_pin="PF11", dir_pin="!PG3", enable_pin="!PG5", uart_pin="PC6"),
    "stepper_z1": dict(step_pin="PG4", dir_pin="PC1", enable_pin="!PA0", uart_pin="PC7"),
    "stepper_z2": dict(step_pin="PF9", dir_pin="!PF10", enable_pin="!PG2", uart_pin="PF2"),
    "stepper_z3": dict(step_pin="PC13", dir_pin="PF0", enable_pin="!PF1", uart_pin="PE4"),
    "heater_bed": dict(heater_pin="PA3", sensor_pin="PF3"),
}
# EBB36 CAN V1.1/V1.2 pins.
# https://github.com/bigtreetech/EBB/blob/master/EBB%20CAN%20V1.1%20and%20V1.2%20(STM32G0B1)/EBB36%20CAN%20V1.1%20and%20V1.2/Hardware/EBB36%20CAN%20V1.1%26V1.2-PIN.png
EBB36 = dict(step_pin="PD0", dir_pin="PD1", enable_pin="PD2", uart_pin="PA15", heater_pin="PB13",
             sensor_pin="PA3", fans={"PA0", "PA1"}, endstops={"PB5", "PB6", "PB7"})
CAN_BITRATE = 1000000       # Klipper default CAN speed, must match firmware and host
CAN_TXQUEUELEN = 128        # https://www.klipper3d.org/CANBUS_Troubleshooting.html
# KlipperScreen 7aeb1d4: top-level menus of config/main_menu.conf, option names of ks_includes/config.py.
KS_TOP_MENUS = {"move", "temperature", "extrude", "more", "print", "gcodes"}
KS_MENU_KEYS = {"name", "icon", "panel", "method", "params", "enable", "confirm", "style"}
KS_ICONS = {"toolchanger", "extruder-0", "extruder-1", "extruder-2", "extruder-3", "heat-up", "cool-down", "z-tilt", "info"}
# Commands that klipper-toolchanger-easy e881fe4 provides (extras + readonly-configs).
KTC_COMMANDS = {"SELECT_TOOL", "CALIBRATE_ALL_OFFSETS", "STOP_CRASH_DETECTION", "START_CRASH_DETECTION",
                "_TAP_PROBE_ACTIVATE", "INITIALIZE_TOOLCHANGER", "VERIFY_TOOL_DETECTED"}
UNCALIBRATED = 9999.0       # sentinel: outside every axis, so Klipper refuses the move
N_TOOLS = 4

results = []


def check(name, ok, detail=""):
    results.append((name, bool(ok), detail))
    print(f"{'PASS' if ok else 'FAIL'}  {name}" + (f"  [{detail}]" if detail and not ok else ""))


# ---------------------------------------------------------------- mesh helpers ---------------
def circles(mesh, axis, level, rmin=0.5, rmax=20.0):
    """Circular loops (centre in the two remaining axes, diameter) of a cross-section."""
    normal = np.zeros(3)
    normal[axis] = 1.0
    section = mesh.section(plane_origin=normal * level, plane_normal=normal)
    keep = [i for i in range(3) if i != axis]
    found = []
    for loop in ([] if section is None else section.discrete):
        points = np.asarray(loop)[:-1, keep]
        if len(points) < 12:
            continue
        centre = points.mean(axis=0)
        radius = np.linalg.norm(points - centre, axis=1)
        if radius.std() < 0.01 * radius.mean() and rmin < radius.mean() < rmax:
            # vertices lie on the circle; the flats are 0.1 % closer for 64+ segments
            found.append((round(float(centre[0]), 3), round(float(centre[1]), 3), round(2 * float(radius.max()), 2)))
    return sorted(found)


def unsupported_bridge(mesh, limit_deg=50.0):
    """Longest unsupported span (mm) of surface that overhangs more than limit_deg from vertical."""
    steep = (mesh.face_normals[:, 2] < -np.sin(np.radians(limit_deg))) & (mesh.triangles_center[:, 2] > 0.01)
    if not steep.any():
        return 0.0
    faces = np.flatnonzero(steep)
    adjacency = mesh.face_adjacency[np.isin(mesh.face_adjacency, faces).all(axis=1)]
    worst = 0.0
    for patch in trimesh.graph.connected_components(adjacency, nodes=faces):
        points = mesh.triangles[patch].reshape(-1, 3)[:, :2]
        worst = max(worst, float(np.min(points.max(axis=0) - points.min(axis=0))))
    return worst


def thinnest_wall(mesh):
    """Smallest material thickness behind any face, by casting a ray inwards from its centre."""
    big = mesh.area_faces > 0.02
    origins = mesh.triangles_center[big] - mesh.face_normals[big] * 1e-3
    hits, rays, _ = mesh.ray.intersects_location(origins, -mesh.face_normals[big], multiple_hits=False)
    return float(np.linalg.norm(hits - origins[rays], axis=1).min())


def scad_numbers(path):
    """`name = number;` and `name = [numbers];` assignments of an OpenSCAD file."""
    values = {}
    for name, value in re.findall(r"^(\w+)\s*=\s*([^;]+);", path.read_text(), re.M):
        value = value.split("//")[0].strip()
        if re.fullmatch(r"-?[\d.]+", value):
            values[name] = float(value)
        elif re.fullmatch(r"\[[-\d., ]+\]", value):
            values[name] = [float(v) for v in value.strip("[]").split(",")]
    return values


# ---------------------------------------------------------------- A: printed parts -----------
def gate_parts(skip_rebuild):
    stls = sorted(PRINT_DIR.glob("*.stl"))
    sources = sorted((CAD / "src").glob("[0-9][0-9]_*.scad"))
    check("A01 every print-ready STL has a parametric source and vice versa",
          [p.stem for p in stls] == [p.stem for p in sources] and stls, f"{[p.name for p in stls]} vs {[p.name for p in sources]}")
    hardware = scad_numbers(CAD / "src" / "hardware.scad")
    expected = dict(m3_clear=M3_CLEAR, m5_clear=M5_CLEAR, m3_insert_bore=INSERT_BORE, sc_pin_d=SC_PIN, sc_bushing_od=SC_BUSHING,
                    sc_magnet_d=SC_MAGNET[0], sc_magnet_h=SC_MAGNET[1], pi_board_l=PI["board"][0], pi_board_w=PI["board"][1],
                    pi_hole_dx=PI["holes"][0], pi_hole_dy=PI["holes"][1], pi_hole_inset=PI["inset"], pi_hole_keepout_d=PI["keepout"])
    wrong = {k: (hardware.get(k), v) for k, v in expected.items() if hardware.get(k) != v}
    check("A02 hardware.scad carries the datasheet dimensions", not wrong, str(wrong))

    meshes = {}
    for path in stls:
        mesh = trimesh.load(path, process=True, force="mesh")
        meshes[path.name] = mesh
        tag = path.stem[:2]
        check(f"A1{tag[1]}a {path.name}: watertight single solid, normals outward",
              mesh.is_watertight and mesh.is_winding_consistent and mesh.volume > 0 and len(mesh.split(only_watertight=False)) == 1
              and not (mesh.area_faces < 1e-9).any(), f"watertight={mesh.is_watertight} bodies={len(mesh.split(only_watertight=False))}")
        check(f"A1{tag[1]}b {path.name}: lies on the bed and fits the 250 mm Kobra S1 with 10 mm to spare",
              abs(mesh.bounds[0][2]) < 1e-6 and all(e <= v - 10 for e, v in zip(mesh.extents, PRINTER_VOLUME)), str(mesh.extents))
        floor = mesh.area_faces[(mesh.triangles_center[:, 2] < 1e-6) & (mesh.face_normals[:, 2] < -0.99)].sum()
        check(f"A1{tag[1]}c {path.name}: first layer carries the part (no tip-over, contact over half the footprint)",
              mesh.extents[2] < min(mesh.extents[:2]) and floor > 0.5 * mesh.extents[0] * mesh.extents[1], f"contact {floor:.0f} mm2")
        span = unsupported_bridge(mesh)
        check(f"A1{tag[1]}d {path.name}: prints without supports (overhangs beyond 50 deg bridge 6 mm at most)", span <= 6.0, f"{span:.1f} mm")
        wall = thinnest_wall(mesh)
        check(f"A1{tag[1]}e {path.name}: no wall thinner than two 0.4 mm perimeters", wall >= 0.8, f"{wall:.2f} mm")

    tray = meshes.get("08_raspberry_pi_2020_tray.stl")
    if tray is not None:
        top = tray.bounds[1][2]
        rings = circles(tray, 2, top - 1.0)
        pilots = [c for c in rings if abs(c[2] - 2.2) < 0.05]
        bosses = [c for c in rings if c[2] > 3]
        xs, ys = sorted({c[0] for c in pilots}), sorted({c[1] for c in pilots})
        check("A21 Pi tray: 4 pilot holes on the 58 x 49 mm Raspberry Pi pattern",
              len(pilots) == 4 and len(xs) == 2 and len(ys) == 2 and abs(xs[1] - xs[0] - PI["holes"][0]) < 0.02
              and abs(ys[1] - ys[0] - PI["holes"][1]) < 0.02, f"{pilots}")
        up = tray.face_normals[:, 2] > 0.99
        levels = np.round(tray.triangles_center[up, 2], 3)
        plate_top = max(set(levels), key=lambda z: tray.area_faces[up][levels == z].sum())
        check("A22 Pi tray: stand-offs stay inside the 6 mm keep-out of the board and lift it 6 mm (SD card, solder side)",
              len(bosses) == 4 and all(b[2] <= PI["keepout"] + 0.01 for b in bosses) and abs(top - plate_top - 6.0) < 1e-6,
              f"{bosses}, stand-off {top - plate_top:.2f} mm")
        deep = [c for c in circles(tray, 2, top - 8.0) if abs(c[2] - 2.2) < 0.05]
        check("A23 Pi tray: pilot holes take an M2.5 x 8 screw through the 1.6 mm board", len(deep) == 4, f"{len(deep)} holes at 8 mm depth")
        m5 = [c for c in circles(tray, 2, 2.0) if abs(c[2] - M5_CLEAR) < 0.05]
        board_x = (xs[0] - PI["inset"], xs[0] - PI["inset"] + PI["board"][0]) if xs else (0, 0)
        check("A24 Pi tray: 2 M5 clearance holes on the centre line, outside the board outline",
              len(m5) == 2 and all(abs(c[1] - tray.bounds[1][1] / 2) < 0.02 for c in m5)
              and all(c[0] + 4.75 < board_x[0] or c[0] - 4.75 > board_x[1] for c in m5), f"{m5}, board X {board_x}")
        check("A25 Pi tray: the board (85 x 56) lies inside the tray", bool(xs) and board_x[0] >= 0 and board_x[1] <= tray.extents[0]
              and ys[0] - PI["inset"] >= 0 and ys[0] - PI["inset"] + PI["board"][1] <= tray.extents[1])

    coupon = meshes.get("00_abs_tolerance_test_coupon.stl")
    if coupon is not None:
        up = coupon.face_normals[:, 2] > 0.99
        levels = np.round(coupon.triangles_center[up, 2], 3)
        top = max(set(levels), key=lambda z: coupon.area_faces[up][levels == z].sum())     # top face of the plate
        sizes = sorted(c[2] for c in circles(coupon, 2, top - 0.5))
        check("A31 coupon: outline is the 80.00 x 46.00 mm shrink reference", np.allclose(coupon.extents[:2], (80.0, 46.0), atol=1e-6))
        for label, nominal in (("M3 insert bore", INSERT_BORE), ("4 mm pin", SC_PIN), ("6 mm bushing / magnet", SC_BUSHING),
                               ("M5 clearance", M5_CLEAR), ("M3 clearance", M3_CLEAR), ("M2.5 pilot", 2.2)):
            near = [s for s in sizes if abs(s - nominal) <= 0.25]
            bracketed = nominal in near and (label.startswith("M3 c") or label.startswith("M5") or (min(near) < nominal < max(near)) or len(near) >= 3)
            check(f"A32 coupon: has the {label} of the real parts ({nominal} mm)" + ("" if label.startswith(("M3 c", "M5")) else " with a neighbouring size"),
                  bracketed, f"sizes near: {near}")
        through = sorted(c[2] for c in circles(coupon, 2, 1.0))
        check("A33 coupon: insert bores, magnet pockets and M2.5 pilots are blind, pins and bushings go through",
              INSERT_BORE not in through and 2.2 not in through and SC_PIN in through and through.count(SC_BUSHING) == 1
              and sizes.count(SC_BUSHING) == 2 and sizes.count(2.2) == 2, f"through: {through}")
        side = [c for c in circles(coupon, 0, coupon.bounds[1][0] - 1.0) if abs(c[2] - INSERT_BORE) < 0.05]
        check("A34 coupon: one insert bore printed horizontally", len(side) == 1, f"{side}")
        replica = circles(coupon, 2, coupon.bounds[1][2] - 1.0)
        check("A35 coupon: carries one stand-off identical to the Pi tray's (6 mm diameter, 6 mm tall, 2.2 mm pilot)",
              sorted(c[2] for c in replica) == [2.2, PI["keepout"]] and abs(coupon.bounds[1][2] - top - 6.0) < 1e-6, f"{replica}")

    if skip_rebuild:
        print("SKIP  A40 STL / assembly files match their OpenSCAD sources (--skip-rebuild)")
    else:
        done = subprocess.run([sys.executable, str(CAD / "src" / "build.py"), "--check"], capture_output=True, text=True)
        check("A40 STL and assembly files match a fresh export of their OpenSCAD sources", done.returncode == 0,
              (done.stdout + done.stderr).strip()[-300:])


# ---------------------------------------------------------------- B: machine layout ----------
def gate_layout():
    master = scad_numbers(CAD / "voron24_stealthchanger_v2_master.scad")
    check("B01 frame is the Voron 2.4 R2 300 mm frame (460 wide, 480 mm verticals, 300 mm bed)",
          master.get("W") == VORON_300["W"] and master.get("H") == VORON_300["H"] and master.get("bed") == VORON_300["bed"], str(master))
    check("B02 Y extension is the published Vorlong +100 mm", master.get("y_extension") == VORLONG_Y, str(master.get("y_extension")))
    check("B03 tophat is at least the DraftShift extrusion tophat for a Voron 300 (200 mm)", master.get("tophat_h", 0) >= TOPHAT_MIN)
    check("B04 dock crossbar is where the Door Buffer holds it (Z 270-290, 450 mm, in front of the frame)",
          master.get("crossbar_z") == CROSSBAR["z"] and master.get("crossbar_len") == CROSSBAR["length"] and master.get("buffer_t") == CROSSBAR["buffer"])
    docks = master.get("dock_xs", [])
    check("B05 four 60 mm docks fit between the idler clearances without overlapping",
          len(docks) == N_TOOLS and master.get("dock_w") == DOCK_W and docks[0] - DOCK_W / 2 >= 20 + DOCK_SIDE
          and docks[-1] + DOCK_W / 2 <= VORON_300["W"] - 20 - DOCK_SIDE and all(b - a >= DOCK_W for a, b in zip(docks, docks[1:])), str(docks))
    base = CAD / "voron24_stealthchanger_v2_complete_assembly"
    groups = re.findall(r'"(\w+)"', re.search(r"^groups = \[(.*?)\];", (CAD / "voron24_stealthchanger_v2_master.scad").read_text(), re.S | re.M).group(1))
    obj = base.with_suffix(".obj").read_text().splitlines()
    used = [line.split()[1] for line in obj if line.startswith("usemtl ")]
    materials = re.findall(r"^newmtl (\w+)", base.with_suffix(".mtl").read_text(), re.M)
    check("B06 assembly OBJ / MTL carry exactly the material groups of the master file", used == groups and materials == groups, f"{used} / {materials}")
    check("B07 assembly OBJ has triangles only", all(len(line.split()) == 4 for line in obj if line.startswith("f ")))
    whole = trimesh.load(base.with_suffix(".stl"), process=False, force="mesh")
    want = np.array([[0, -CROSSBAR["buffer"], -40], [VORON_300["W"], VORON_300["W"] + VORLONG_Y, VORON_300["H"] + master.get("tophat_h", 0)]])
    check("B08 assembly envelope is 460 x 560 (+20 door buffer) x 680 mm above the electronics bay", np.allclose(whole.bounds, want, atol=0.01), str(whole.bounds))
    manifest = json.loads((ROOT / "04-viewer" / "viewer" / "manifest.json").read_text())
    listed = sorted(Path(p["url"]).name for p in manifest["parts"])
    check("B09 viewer catalog lists exactly the print-ready STLs", listed == sorted(p.name for p in PRINT_DIR.glob("*.stl")), str(listed))
    check("B10 viewer catalog points at existing assembly files",
          all((ROOT / "04-viewer" / "viewer" / manifest[k]).resolve().exists() for k in ("assembly", "assemblySTL", "materials")))
    return master


# ---------------------------------------------------------------- C: bill of materials -------
def gate_bom(master):
    rows = list(csv.reader((ROOT / "BOM_Voron24_StealthChanger_V2.csv").read_text().splitlines()))
    header, lines = rows[0], rows[1:]
    check("C01 BOM csv: every line total equals quantity x unit cost",
          all(abs(float(r[3]) * float(r[4]) - float(r[5])) < 0.005 for r in lines) and len(header) == 7)
    wb = load_workbook(ROOT / "BOM_Voron24_StealthChanger_V2.xlsx")
    ws = wb["Master BOM (4-Head V2)"]
    body = [[c.value for c in row] for row in ws.iter_rows(min_row=3, max_row=2 + len(lines))]
    same = all([b[0], b[1], b[2], str(b[3]), f"{b[4]:.2f}", b[6]] == [r[0], r[1], r[2], r[3], r[4], r[6]] for b, r in zip(body, lines))
    check("C02 BOM xlsx lists the same lines as the csv", same and ws.max_row == len(lines) + 3)
    formulas = all(b[5] == f"=D{i}*E{i}" for i, b in enumerate(body, 3))
    check("C03 BOM xlsx: line totals and grand total are formulas over all lines",
          formulas and ws.cell(row=len(lines) + 3, column=6).value == f"=SUM(F3:F{len(lines) + 2})")
    done = subprocess.run([sys.executable, str(TOOLS / "build_bom.py"), "--check"], capture_output=True, text=True)
    check("C04 BOM csv and xlsx are what build_bom.py generates", done.returncode == 0, (done.stdout + done.stderr).strip()[-200:])

    def line(pattern):
        hits = [r for r in lines if re.search(pattern, r[1] + " | " + r[2])]
        return hits[0] if len(hits) == 1 else None
    E = 20
    lengths = dict(vertical=master["H"], x=master["W"] - 2 * E, y=master["W"] + master["y_extension"] - 2 * E,
                   tophat=master["tophat_h"], crossbar=master["crossbar_len"])
    wanted = [
        (r"^2020 extrusion, frame verticals", 4, f"{lengths['vertical']:g} mm"),
        (r"^2020 extrusion, frame X horizontals", 4, f"{lengths['x']:g} mm"),
        (r"^2020 extrusion, frame Y horizontals", 6, f"{lengths['y']:g} mm"),
        (r"^2020 extrusion, gantry Y", 2, "500 mm"),
        (r"^2020 extrusion, dock crossbar", 1, f"{lengths['crossbar']:g} mm"),
        (r"^2020 extrusion, tophat verticals", 4, f"{lengths['tophat']:g} mm"),
        (r"^2020 extrusion, tophat horizontals", 8, f"4 x {lengths['x']:g} mm (X) + 4 x {lengths['y']:g} mm"),
        (r"^MGN9H linear rail, Y", 2, "450 mm"), (r"^MGN9H linear rail, Z", 4, "350 mm"), (r"^MGN12H linear rail, X", 1, "350 mm"),
        (r"^GT2 6 mm open belt", 2, "2000 mm"), (r"^NEMA17", 6, ""), (r"LRS-350-24", 1, "115/230 V"), (r"RS-25-5", 1, ""),
        (r"Octopus V1\.1", 1, "NOT the Pro"), (r"thermal fuse", 1, ""), (r"U2C", 1, "120 ohm"),
        (r"^Brass bushing 4 x 6 x 6", 3, ""), (r"^Dowel pin 4 x 12", 3 * N_TOOLS, ""), (r"^Magnet 6 x 3 mm", 3 + 5 * N_TOOLS + 8, ""),
        (r"^OptoTap", N_TOOLS, ""), (r"^M3 x 6 FHCS", 2 * N_TOOLS, "magnetic"), (r"^TZ-V6", N_TOOLS, ""), (r"^Sherpa Mini", N_TOOLS, ""),
        (r"^BigTreeTech EBB36", N_TOOLS, "T3 only"), (r"^Hot-end fan 2510", N_TOOLS, ""), (r"^Part-cooling fan 4010", 2 * N_TOOLS, ""),
        (r"^Umbilical cable", N_TOOLS, "20 AWG"), (r"^M5 x 10 BHCS", 4 * N_TOOLS, ""),
    ]
    wrong = []
    for pattern, qty, text in wanted:
        row = line(pattern)
        if row is None or int(row[3]) != qty or text not in row[1] + " | " + row[2]:
            wrong.append((pattern, qty, text, row[3:4] if row else None))
    check("C05 BOM quantities and lengths follow the layout and the upstream part lists", not wrong, str(wrong))

    upstream = json.loads((TOOLS / "upstream_parts.json").read_text())
    bad = [p["path"] for p in upstream["parts"] if not re.fullmatch(r"[0-9a-f]{64}", p["sha256"])
           or not re.fullmatch(r"[0-9a-f]{40}", upstream["repositories"][p["repo"]]["commit"]) or p["qty"] < 1
           or any(e > v for e, v in zip(sorted(p["bbox_mm"]), sorted(PRINTER_VOLUME)))]
    check("C06 upstream parts are pinned (commit + SHA-256) and fit the 250 mm printer", not bad and upstream["parts"], str(bad))
    per_tool = [p for p in upstream["parts"] if p["group"] in ("Modular Dock", "Anthead toolhead", "Sherpa Mini extruder") and p["qty"] != N_TOOLS]
    check("C07 dock, toolhead and extruder parts are listed once per tool", not per_tool, str([p["path"] for p in per_tool]))
    own = [[c.value for c in row] for row in wb["3D Print Manifest"].iter_rows(min_row=2)]
    check("C08 print manifest lists exactly the print-ready STLs", sorted(r[0] for r in own) == sorted(p.name for p in PRINT_DIR.glob("*.stl")))
    sheet = [[c.value for c in row] for row in wb["Upstream Printed Parts"].iter_rows(min_row=2)]
    check("C09 upstream sheet lists the pinned upstream parts with their quantities",
          [(r[1], r[2]) for r in sheet] == [(Path(p["path"]).name, p["qty"]) for p in upstream["parts"]])


# ---------------------------------------------------------------- D: Klipper configuration ---
def read_cfg(path):
    """Sections of one Klipper config file, read the way Klipper reads it."""
    text = "\n".join(line.split("#")[0] for line in path.read_text().splitlines())
    parser = configparser.RawConfigParser(strict=True, inline_comment_prefixes=(";", "#"))
    parser.read_string(text, str(path))
    return {section: dict(parser.items(section)) for section in parser.sections()}


def gate_klipper(master):
    files = [CFG / "printer.cfg", CFG / "macros.cfg", CFG / "KlipperScreen.conf", CFG / "toolchanger" / "toolchanger-config.cfg",
             CFG / "host" / "25-can.network", CFG / "host" / "10-can.rules", CFG / "host" / "can0"] + [CFG / "toolchanger" / "tools" / f"T{n}.cfg" for n in range(N_TOOLS)]
    present = sorted(str(p.relative_to(CFG)) for p in CFG.rglob("*") if p.is_file())
    check("D01 configuration folder holds exactly the expected files", present == sorted(str(p.relative_to(CFG)) for p in files), str(present))
    printer = read_cfg(CFG / "printer.cfg")
    user = read_cfg(CFG / "toolchanger" / "toolchanger-config.cfg")
    macros = read_cfg(CFG / "macros.cfg")
    tools = [read_cfg(CFG / "toolchanger" / "tools" / f"T{n}.cfg") for n in range(N_TOOLS)]

    includes = [s for s in printer if s.startswith("include ")]
    check("D02 printer.cfg includes mainsail, the klipper-toolchanger-easy entry point and the macros, in that order",
          includes == ["include mainsail.cfg", "include toolchanger/readonly-configs/toolchanger-include.cfg", "include macros.cfg"], str(includes))
    wrong = {s: {k: (printer.get(s, {}).get(k) if k != "uart_pin" else printer.get(f"tmc2209 {s}", {}).get(k), v)
                 for k, v in pins.items() if (printer.get(s, {}).get(k) if k != "uart_pin" else printer.get(f"tmc2209 {s}", {}).get(k)) != v}
             for s, pins in OCTOPUS.items()}
    wrong = {s: w for s, w in wrong.items() if w}
    check("D03 mainboard pins are the official Voron 2.4 Octopus V1.1 assignment, including motor directions", not wrong, str(wrong))
    check("D04 Z homes on the tool probe; no [probe], [fan], [homing_override] or [safe_z_home] competes with the toolchanger",
          printer["stepper_z"].get("endstop_pin") == "probe:z_virtual_endstop" and "position_endstop" not in printer["stepper_z"]
          and not {"probe", "fan", "homing_override", "safe_z_home", "extruder"} & set(printer))
    placeholders = [printer["mcu"]["serial"]] + [t[f"mcu et{n}"]["canbus_uuid"] for n, t in enumerate(tools)]
    check("D05 the five board addresses are distinct, clearly marked placeholders",
          len(set(placeholders)) == 5 and all("REPLACE_WITH_" in p for p in placeholders), str(placeholders))

    x, y, z = printer["stepper_x"], printer["stepper_y"], printer["stepper_z"]
    lim = dict(x=(float(x["position_min"]), float(x["position_max"])), y=(float(y["position_min"]), float(y["position_max"])),
               z=(float(z["position_min"]), float(z["position_max"])))
    bed = master["bed"]
    check("D06 the bed is X 0..300, Y 0..300 and the dock zone is in front of it at negative Y",
          lim["x"] == (0, bed) and lim["y"][1] == bed and lim["y"][0] <= -90 and float(x["position_endstop"]) == bed and float(y["position_endstop"]) == bed, str(lim))
    points = [tuple(float(v) for v in p.split(",")) for p in printer["quad_gantry_level"]["points"].split()]
    corners = [tuple(float(v) for v in p.split(",")) for p in printer["quad_gantry_level"]["gantry_corners"].split()]
    mesh = [tuple(float(v) for v in printer["bed_mesh"][k].split(",")) for k in ("mesh_min", "mesh_max")]
    on_bed = all(0 <= px <= bed and 0 <= py <= bed for px, py in points + mesh)
    check("D07 gantry-level and bed-mesh points lie on the bed; the Z belts lie outside the probe points",
          on_bed and corners[0][0] < min(p[0] for p in points) and corners[1][0] > max(p[0] for p in points)
          and corners[0][1] < min(p[1] for p in points) and corners[1][1] > max(p[1] for p in points), f"{points} {corners} {mesh}")
    check("D08 bed heater limits: 120 C maximum, power capped, PID control",
          float(printer["heater_bed"]["max_temp"]) <= 120 and float(printer["heater_bed"]["max_power"]) <= 1.0 and printer["heater_bed"]["control"] == "pid")

    tool_ok, pin_ok, safe_ok, park_ok, guard_ok = [], [], [], [], []
    for n, cfg in enumerate(tools):
        ext = "extruder" if n == 0 else f"extruder{n}"
        e, tool, probe = cfg.get(ext, {}), cfg.get(f"tool T{n}", {}), cfg.get(f"tool_probe T{n}", {})
        tool_ok.append(set(cfg) == {f"mcu et{n}", ext, f"tmc2209 {ext}", f"heater_fan T{n}_hotend_fan", f"fan_generic T{n}_partfan",
                                    f"tool T{n}", f"tool_probe T{n}", f"gcode_macro T{n}"}
                       and tool.get("tool_number") == str(n) and tool.get("extruder") == ext and tool.get("fan") == f"T{n}_partfan"
                       and probe.get("tool") == str(n) and cfg[f"heater_fan T{n}_hotend_fan"].get("heater") == ext
                       and f"HEATER={ext}" in probe.get("activate_gcode", ""))
        used = re.findall(r"(\w+):\s*(P[A-G]\d+)", "\n".join(f"{k}: {v}" for s in cfg.values() for k, v in s.items()))
        fans = {cfg[f"heater_fan T{n}_hotend_fan"]["pin"].split(":")[1], cfg[f"fan_generic T{n}_partfan"]["pin"].split(":")[1]}
        pin_ok.append(all(prefix == f"et{n}" for prefix, _ in used)
                      and e.get("step_pin") == f"et{n}:{EBB36['step_pin']}" and e.get("dir_pin", "").lstrip("!") == f"et{n}:{EBB36['dir_pin']}"
                      and e.get("enable_pin") == f"!et{n}:{EBB36['enable_pin']}" and e.get("heater_pin") == f"et{n}:{EBB36['heater_pin']}"
                      and e.get("sensor_pin") == f"et{n}:{EBB36['sensor_pin']}" and cfg[f"tmc2209 {ext}"].get("uart_pin") == f"et{n}:{EBB36['uart_pin']}"
                      and fans == EBB36["fans"] and probe.get("pin", "").lstrip("^!").split(":")[1] in EBB36["endstops"])
        safe_ok.append(float(e.get("max_temp", 999)) <= 300 and float(e.get("min_extrude_temp", 0)) >= 170 and float(e.get("min_temp", -1)) >= 0
                       and e.get("control") == "pid")
        park = [float(tool.get(f"params_park_{a}", "nan")) for a in "xyz"]
        calibrated = park[1] != UNCALIBRATED and park[2] != UNCALIBRATED
        in_range = (lim["y"][0] <= park[1] and park[1] + 16 <= lim["y"][1] and lim["z"][0] <= park[2] - 10 and park[2] + 4 <= lim["z"][1]) if calibrated \
            else (park[1] == UNCALIBRATED and park[2] == UNCALIBRATED)
        park_ok.append(park[0] == master["dock_xs"][n] - (master["W"] - bed) / 2 and lim["x"][0] <= park[0] <= lim["x"][1] and in_range)
        body = cfg[f"gcode_macro T{n}"].get("gcode", "").split()
        guard_ok.append(body == ["_VALKYRIE_CHECK_DOCKS", f"T={n}", "SELECT_TOOL", f"T={n}"] and cfg[f"gcode_macro T{n}"].get("variable_active") == "0")
    check("D09 tool files: T0..T3 each define their own mcu, extruder, fans, tool, probe and T macro", all(tool_ok), str(tool_ok))
    check("D10 tool files: only EBB36 V1.2 pins, each tool only on its own board", all(pin_ok), str(pin_ok))
    check("D11 hot ends: max_temp <= 300 C, min_extrude_temp >= 170 C, PID control", all(safe_ok), str(safe_ok))
    check("D12 dock X equals the layout (frame X - 80) and is inside the X travel; dock Y/Z are measured-and-in-range or still locked out",
          all(park_ok), str(park_ok))
    check("D13 every T macro passes the dock interlock before SELECT_TOOL", all(guard_ok), str(guard_ok))
    sections = {s for cfg in [printer, user, macros] + tools for s in cfg}
    check("D23 Klipper's heater verification and thermal limits are not overridden anywhere",
          not any(s.startswith(("verify_heater", "homing_heaters", "safe_z_home")) for s in sections)
          and "on_axis_not_homed" not in user.get("toolchanger", {}))
    setup = user.get("gcode_macro VALKYRIE_SETUP", {})
    check("D14 calibration interlocks exist and PRINT_START checks the probe interlock",
          {"variable_probe_calibrated", "variable_docks_calibrated"} <= set(setup) and "docks_calibrated" in user["gcode_macro _VALKYRIE_CHECK_DOCKS"]["gcode"]
          and "probe_calibrated" in macros["gcode_macro PRINT_START"]["gcode"] and "action_raise_error" in macros["gcode_macro PRINT_START"]["gcode"])
    tc = user.get("toolchanger", {})
    check("D15 toolchanger: a tool must be present, documented dock paths, Y end stop by switch",
          tc.get("require_tool_present") == "True" and "'verify':1" in tc.get("params_pickup_path", "")
          and user["gcode_macro homing_override_config"].get("variable_sensorless_y") == "False")
    switch = user["gcode_macro _CALIBRATION_SWITCH"]
    sx, sy = float(switch["variable_x"]), float(switch["variable_y"])
    check("D16 nozzle-probe position is measured-and-in-range or still locked out",
          (sx == UNCALIBRATED and sy == UNCALIBRATED) or (lim["x"][0] <= sx <= lim["x"][1] and lim["y"][0] <= sy <= lim["y"][1]), f"{sx}, {sy}")
    defined = {s.split(" ", 1)[1] for cfg in [printer, user, macros] + tools for s in cfg if s.startswith("gcode_macro ")}
    called = set()
    for cfg in [user, macros] + tools:
        for section, options in cfg.items():
            if section.startswith("gcode_macro "):
                called |= set(re.findall(r"^\s*([A-Z_][A-Z_0-9]{3,})\b", re.sub(r"\{%.*?%\}|\{[^}]*\}", "", options.get("gcode", ""), flags=re.S), re.M))
    builtin = {"RESPOND", "QUAD_GANTRY_LEVEL", "BED_MESH_CALIBRATE", "SET_PRESSURE_ADVANCE", "SET_GCODE_OFFSET", "SET_HEATER_TEMPERATURE",
               "TEMPERATURE_WAIT", "SET_STEPPER_ENABLE"}
    unknown = sorted(c for c in called - defined - builtin - KTC_COMMANDS if not re.fullmatch(r"[GM]\d+", c))
    check("D17 every command used in the macros is defined here, in Klipper or in klipper-toolchanger-easy", not unknown, str(unknown))

    network = (CFG / "host" / "25-can.network").read_text()
    legacy = (CFG / "host" / "can0").read_text()
    rules = (CFG / "host" / "10-can.rules").read_text()
    firmware = [f"{CAN_BITRATE} baud" in (CFG / "toolchanger" / "tools" / f"T{n}.cfg").read_text() for n in range(N_TOOLS)]
    check("D18 CAN speed is 1 Mbit/s in the host files and in the firmware note of every tool",
          re.search(r"^BitRate=1M$", network, re.M) and f"bitrate {CAN_BITRATE}" in legacy and all(firmware))
    check("D19 CAN transmit queue is Klipper's recommended 128 in both host variants",
          f'tx_queue_len}}="{CAN_TXQUEUELEN}"' in rules and f"txqueuelen {CAN_TXQUEUELEN}" in legacy)
    fitted = ["jumper on this board: FITTED" in (CFG / "toolchanger" / "tools" / f"T{n}.cfg").read_text() for n in range(N_TOOLS)]
    check("D20 exactly one tool board (T3) carries the second 120 ohm terminator", fitted == [False, False, False, True], str(fitted))

    screen = read_cfg(CFG / "KlipperScreen.conf")
    menus = {tuple(s.split()[1:]): o for s, o in screen.items() if s.startswith("menu ")}
    orphan = [m for m in menus if len(m) > 2 and m[:-1] not in menus and not (len(m) == 3 and m[1] in KS_TOP_MENUS)]
    scripts = [json.loads(o["params"])["script"].split()[0] for o in menus.values() if "params" in o]
    check("D21 KlipperScreen: valid sections and options, every menu entry reachable, icons exist, scripts exist",
          all(s == "main" or s.split()[0] in ("printer", "preheat", "menu") for s in screen)
          and all(set(o) <= KS_MENU_KEYS and o.get("icon") in KS_ICONS for o in menus.values()) and not orphan
          and set(screen["main"]) <= {"show_heater_power", "default_printer"}
          and f"printer {screen['main']['default_printer']}" in screen
          and all(s in defined | KTC_COMMANDS for s in scripts), f"orphans {orphan}, scripts {scripts}")
    heaters = {"heater_bed"} | {("extruder" if n == 0 else f"extruder{n}") for n in range(N_TOOLS)}
    check("D22 KlipperScreen preheat presets name real heaters and stay below their limits",
          all(set(o) - {"gcode"} <= heaters and all(float(v) <= (120 if k == "heater_bed" else 290) for k, v in o.items() if k != "gcode")
              for s, o in screen.items() if s.startswith("preheat ")))


# ---------------------------------------------------------------- E: documents ---------------
def gate_docs(master):
    guide = (ROOT / "README_BUILD_GUIDE.md").read_text()
    readme = (ROOT / "README.md").read_text()
    size = f"{master['W']:g} x {master['W'] + master['y_extension']:g} x {master['H']:g}"
    check("E01 build guide states the frame, tophat, crossbar and dock positions of the layout",
          size in guide and f"{master['tophat_h']:g} mm" in guide and f"Z = {master['crossbar_z']:g}" in guide
          and ", ".join(f"{x:g}" for x in master["dock_xs"]) in guide, size)
    names = [p.name for p in PRINT_DIR.glob("*.stl")]
    retired = ["01_2020_frame_corner_gusset", "02_dock_mount_ooze_seal_v2", "03_ebb36_can_umbilical_anchor", "04_kinematic_backplate_v2",
               "05_tzv6_carrier_v2", "06_integrated_fan_cowl_duct", "07_sherpa_extruder_plate_v2", "09_display_2020_universal_mount"]
    check("E02 build guide names every print-ready STL and no retired one", all(n in guide for n in names) and not any(r in guide for r in retired))
    check("E03 README points to the build guide, the premortem and the gate",
          all(t in readme for t in ("README_BUILD_GUIDE.md", "PREMORTEM.md", "05_Tools/gate.py")))
    premortem = (ROOT / "PREMORTEM.md").read_text()
    rows = [r for r in premortem.splitlines() if re.match(r"\|\s*[A-Z]-\d+\s*\|", r)]
    open_rows = [r.split("|")[1].strip() for r in rows if not re.search(r"\|\s*(FIXED|OWNER ACTION)\b[^|]*\|\s*$", r)
                 or r.split("|")[2].strip() not in ("BLOCKER", "HIGH", "MEDIUM", "LOW")]
    check("E04 PREMORTEM.md has the dated section and every finding has a severity and a FIXED / OWNER ACTION status",
          "## 2026-12-04 independent premortem" in premortem and len(rows) >= 20 and not open_rows, f"{len(rows)} rows, bad: {open_rows}")
    ids = [r.split("|")[1].strip() for r in rows]
    check("E05 finding IDs are unique", len(ids) == len(set(ids)), str([i for i in ids if ids.count(i) > 1]))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--skip-rebuild", action="store_true")
    parser.add_argument("--klipper", action="store_true")
    args = parser.parse_args()
    gate_parts(args.skip_rebuild)
    layout = gate_layout()
    gate_bom(layout)
    gate_klipper(layout)
    gate_docs(layout)
    if args.klipper:
        sim = subprocess.run([sys.executable, str(TOOLS / "klipper_sim" / "run_sim.py")], capture_output=True, text=True)
        print(sim.stdout.rstrip())
        check("F01 the configuration runs in real Klipper (klipper_sim: all scenarios)", sim.returncode == 0, sim.stderr.strip()[-300:])
    else:
        print("SKIP  F01 the configuration runs in real Klipper (add --klipper)")
    failed = [name for name, ok, _ in results if not ok]
    print(f"\ngate: {len(results) - len(failed)}/{len(results)} checks passed")
    sys.exit(1 if failed else 0)
