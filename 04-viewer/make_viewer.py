#!/usr/bin/env python3
"""Collect the data of the Valkyrie-4 viewer into 04-viewer/viewer/manifest.json.

    python3 04-viewer/make_viewer.py                  # read everything and run the gate (1 to 3 minutes)
    python3 04-viewer/make_viewer.py --keep-gate      # read everything, keep the gate result already stored
    python3 04-viewer/make_viewer.py --gate-python /path/to/python
                                                      # interpreter that has the packages of 05_Tools/gate.py

What the manifest holds, and where each block comes from
    machine, views, sections   02_CAD_Master_Assembly/voron24_stealthchanger_v2_master.scad (layout) and
                               03_Klipper_Config_RPi/printer.cfg (travel)
    groups, callouts           the assembly .obj: one entry per material group, measured from the mesh; what a group
                               stands for is written in group_table() and callout_table() and checked against the mesh
    parts                      01_STLs_Print_Ready_V2/*.stl, measured; quantity, material, settings and purpose from
                               the sheet "3D Print Manifest" of the BOM workbook
    printers                   PRINTER_VOLUME of 05_Tools/gate.py (Kobra S1) and KOBRA_X_VOLUME_MM below
    upstream                   05_Tools/upstream_parts.json
    gate                       every check of 05_Tools/gate.py with PASS / FAIL / SKIP
    premortem                  the newest dated section of PREMORTEM.md

This script needs only the Python 3.9+ standard library. The gate needs numpy, trimesh, rtree, openpyxl and the
`openscad` command; when the interpreter running this script lacks them, name one that has them with --gate-python.
Without --keep-gate the gate has to run; with it a stored result has to exist. Otherwise the script stops with an
error and leaves the manifest as it was. A stored result is marked stale when a file the gate reads has changed.
`assembly`, `assemblySTL`, `materials` and `parts[].url` are read by 05_Tools/gate.py (B09, B10): keep them.
"""
import argparse
import ast
import configparser
import csv
import hashlib
import json
import math
import operator
import os
import re
import struct
import subprocess
import sys
import time
import urllib.parse
import zipfile
from datetime import datetime, timezone
from pathlib import Path
from xml.etree import ElementTree

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
MANIFEST = HERE / "viewer" / "manifest.json"
PRINT_DIR = ROOT / "01_STLs_Print_Ready_V2"
CAD = ROOT / "02_CAD_Master_Assembly"
MASTER = CAD / "voron24_stealthchanger_v2_master.scad"
PRINTER_CFG = ROOT / "03_Klipper_Config_RPi" / "printer.cfg"
TOOLS = ROOT / "05_Tools"
GATE = TOOLS / "gate.py"
UPSTREAM = TOOLS / "upstream_parts.json"
BOM_CSV = ROOT / "BOM_Voron24_StealthChanger_V2.csv"
BOM_XLSX = ROOT / "BOM_Voron24_StealthChanger_V2.xlsx"
PREMORTEM = ROOT / "PREMORTEM.md"
GUIDE = ROOT / "README_BUILD_GUIDE.md"

SCHEMA = 2
GATE_TIMEOUT_S = 3600
# Everything 05_Tools/gate.py reads. A stored gate result is marked stale when one of these files changes.
GATE_INPUTS = ("01_STLs_Print_Ready_V2", "02_CAD_Master_Assembly", "03_Klipper_Config_RPi", "05_Tools",
               "BOM_Voron24_StealthChanger_V2.csv", "BOM_Voron24_StealthChanger_V2.xlsx",
               "README.md", "README_BUILD_GUIDE.md", "PREMORTEM.md")
# "filament_density" of the Anycubic ABS and ASA profiles for the Kobra S1 (Anycubic Slicer Next); the data
# sheets of unfilled ABS and ASA give 1.04 to 1.07 g/cm3.
PRINT_DENSITY_G_CM3 = 1.04
# The owner's second printer. It is not part of the gate, which checks every part against the smaller Kobra S1
# (PRINTER_VOLUME in 05_Tools/gate.py). Volume as in the Anycubic Slicer Next machine profile.
KOBRA_X_VOLUME_MM = (260.0, 260.0, 260.0)
SEVERITIES = ("BLOCKER", "HIGH", "MEDIUM", "LOW")
CALLOUT_SNAP_MM = 25.0
# Labels whose point lies behind the bed or the power supply when the machine is seen from below (view "bay").
COVERED_FROM_BELOW = {"frame", "tophat", "active", "plate", "nozzle"}


def fail(message):
    raise SystemExit(f"make_viewer.py: {message}")


def text_of(path):
    try:
        return path.read_text(encoding="utf-8")
    except OSError as error:
        fail(f"cannot read {path.relative_to(ROOT)}: {error}")


def url(path):
    """Address of a repository file as seen from 04-viewer/viewer/."""
    return "../../" + path.relative_to(ROOT).as_posix()


def clean(value):
    """Whole floats become integers and the rest is rounded: the manifest reads 460 and 0.1, not 460.0 and 0.1000001."""
    if isinstance(value, float):
        return int(value) if value == int(value) else round(value, 4)
    if isinstance(value, dict):
        return {key: clean(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [clean(item) for item in value]
    return value


def g(value):
    """A dimension in running text: 460, 143.8."""
    return f"{value:g}"


# ---------------------------------------------------------------- OpenSCAD parameters ----------
OPERATORS = {ast.Add: operator.add, ast.Sub: operator.sub, ast.Mult: operator.mul, ast.Div: operator.truediv}


def scad_statements(text):
    """Top-level statements of an OpenSCAD file, without comments and without module bodies."""
    statements, current, depth, i = [], [], 0, 0
    while i < len(text):
        char = text[i]
        if char == '"':
            end = i + 1
            while end < len(text) and text[end] != '"':
                end += 2 if text[end] == "\\" else 1
            current.append(text[i:end + 1])
            i = end + 1
            continue
        if text.startswith("//", i):
            end = text.find("\n", i)
            i = len(text) if end < 0 else end
            continue
        if text.startswith("/*", i):
            end = text.find("*/", i)
            i = len(text) if end < 0 else end + 2
            continue
        if char == "{":
            depth += 1
        elif char == "}":
            depth -= 1
            if depth == 0:
                current = []
                i += 1
                continue
        elif char == ";" and depth == 0:
            statements.append("".join(current).strip())
            current = []
            i += 1
            continue
        current.append(char)
        i += 1
    return statements


def evaluate(node, names):
    if isinstance(node, ast.Constant) and type(node.value) in (int, float, str):
        return node.value
    if isinstance(node, ast.Name):
        return names[node.id]
    if isinstance(node, ast.List):
        return [evaluate(item, names) for item in node.elts]
    if isinstance(node, ast.UnaryOp) and isinstance(node.op, (ast.USub, ast.UAdd)):
        value = evaluate(node.operand, names)
        return -value if isinstance(node.op, ast.USub) else value
    if isinstance(node, ast.BinOp) and type(node.op) in OPERATORS:
        return OPERATORS[type(node.op)](evaluate(node.left, names), evaluate(node.right, names))
    raise ValueError("not plain arithmetic")


def scad_values(path):
    """Top-level `name = expression;` assignments that are numbers, strings, lists or arithmetic over earlier names."""
    values = {}
    for statement in scad_statements(text_of(path)):
        found = re.fullmatch(r"(\w+)\s*=\s*(.+)", statement, re.S)
        if not found:
            continue
        try:
            values[found.group(1)] = evaluate(ast.parse(found.group(2).strip(), mode="eval").body, values)
        except (SyntaxError, ValueError, KeyError, TypeError, ZeroDivisionError):
            continue
    return values


# ---------------------------------------------------------------- meshes -----------------------
def read_obj(path):
    """(vertices, {material group: [triangle as 3 vertex numbers]}) of a triangulated OBJ, groups in file order."""
    vertices, groups, current = [], {}, None
    for number, line in enumerate(text_of(path).splitlines(), 1):
        fields = line.split()
        if not fields:
            continue
        if fields[0] == "v":
            vertices.append(tuple(float(v) for v in fields[1:4]))
        elif fields[0] == "usemtl":
            current = fields[1]
            groups.setdefault(current, [])
        elif fields[0] == "f":
            corners = [int(field.split("/")[0]) for field in fields[1:]]
            if current is None or len(corners) != 3 or not all(1 <= c <= len(vertices) for c in corners):
                fail(f"{path.name}:{number}: expected a triangle of known vertices inside a `usemtl` group")
            groups[current].append(tuple(c - 1 for c in corners))
    if not groups:
        fail(f"{path.name} has no `usemtl` group")
    return vertices, groups


def read_mtl(path):
    """Names of the materials of an MTL file that carry a diffuse colour."""
    names, current = [], None
    for line in text_of(path).splitlines():
        fields = line.split()
        if fields[:1] == ["newmtl"] and len(fields) == 2:
            current = fields[1]
        elif fields[:1] == ["Kd"] and current is not None and len(fields) == 4:
            names.append(current)
            current = None
    return names


def bounds(points):
    return [[min(p[k] for p in points) for k in range(3)], [max(p[k] for p in points) for k in range(3)]]


def extent(box):
    return [box[1][k] - box[0][k] for k in range(3)]


def solids(faces):
    """Faces grouped into bodies that share vertices."""
    parent = {}

    def find(i):
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i

    for face in faces:
        for i in face:
            parent.setdefault(i, i)
        for i in face[1:]:
            parent[find(i)] = find(face[0])
    bodies = {}
    for face in faces:
        bodies.setdefault(find(face[0]), []).append(face)
    return list(bodies.values())


def closest_on_triangle(p, a, b, c):
    """Point of the triangle abc nearest to p (Ericson, Real-Time Collision Detection, 5.1.5)."""
    def sub(u, v):
        return (u[0] - v[0], u[1] - v[1], u[2] - v[2])

    def dot(u, v):
        return u[0] * v[0] + u[1] * v[1] + u[2] * v[2]

    def along(origin, direction, t):
        return tuple(origin[k] + direction[k] * t for k in range(3))

    ab, ac, ap = sub(b, a), sub(c, a), sub(p, a)
    d1, d2 = dot(ab, ap), dot(ac, ap)
    if d1 <= 0 and d2 <= 0:
        return a
    bp = sub(p, b)
    d3, d4 = dot(ab, bp), dot(ac, bp)
    if d3 >= 0 and d4 <= d3:
        return b
    vc = d1 * d4 - d3 * d2
    if vc <= 0 and d1 >= 0 and d3 <= 0:
        return along(a, ab, d1 / (d1 - d3))
    cp = sub(p, c)
    d5, d6 = dot(ab, cp), dot(ac, cp)
    if d6 >= 0 and d5 <= d6:
        return c
    vb = d5 * d2 - d1 * d6
    if vb <= 0 and d2 >= 0 and d6 <= 0:
        return along(a, ac, d2 / (d2 - d6))
    va = d3 * d6 - d5 * d4
    if va <= 0 and d4 - d3 >= 0 and d5 - d6 >= 0:
        return along(b, sub(c, b), (d4 - d3) / ((d4 - d3) + (d5 - d6)))
    total = va + vb + vc
    if total == 0:
        return a
    return tuple(a[k] + ab[k] * vb / total + ac[k] * vc / total for k in range(3))


def snap(point, vertices, faces):
    """(nearest point of the surface, its distance) for a point aimed at a group."""
    best, best_d = None, math.inf
    for face in faces:
        q = closest_on_triangle(point, *(vertices[i] for i in face))
        d = math.dist(point, q)
        if d < best_d:
            best, best_d = q, d
    return best, best_d


def read_stl(path):
    """Triangles of a binary STL."""
    data = path.read_bytes()
    count = struct.unpack_from("<I", data, 80)[0] if len(data) >= 84 else 0
    if count < 1 or len(data) != 84 + 50 * count:
        fail(f"{path.relative_to(ROOT)} is not a binary STL with at least one triangle")
    return [(row[3:6], row[6:9], row[9:12]) for row in struct.iter_unpack("<12fH", data[84:])]


def volume_mm3(triangles):
    """Volume enclosed by a closed mesh whose normals point outwards."""
    total = 0.0
    for a, b, c in triangles:
        total += (a[0] * (b[1] * c[2] - b[2] * c[1]) - a[1] * (b[0] * c[2] - b[2] * c[0])
                  + a[2] * (b[0] * c[1] - b[1] * c[0]))
    return total / 6.0


# ---------------------------------------------------------------- workbook, csv, cfg -----------
def xlsx_rows(path, sheet):
    """Cell values of one sheet of an .xlsx workbook, row by row."""
    main = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"
    relation = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}"
    try:
        with zipfile.ZipFile(path) as book:
            targets = {r.get("Id"): r.get("Target") for r in ElementTree.fromstring(book.read("xl/_rels/workbook.xml.rels"))}
            names = {s.get("name"): targets[s.get(relation + "id")]
                     for s in ElementTree.fromstring(book.read("xl/workbook.xml")).iter(main + "sheet")}
            if sheet not in names:
                fail(f'{path.name} has no sheet "{sheet}" (it has: {", ".join(names)})')
            member = names[sheet].lstrip("/") if names[sheet].startswith("/") else "xl/" + names[sheet]
            shared = []
            if "xl/sharedStrings.xml" in book.namelist():
                shared = ["".join(t.text or "" for t in item.iter(main + "t"))
                          for item in ElementTree.fromstring(book.read("xl/sharedStrings.xml")).iter(main + "si")]
            rows = []
            for row in ElementTree.fromstring(book.read(member)).iter(main + "row"):
                cells = {}
                for cell in row.iter(main + "c"):
                    column = 0
                    for letter in re.match(r"[A-Z]+", cell.get("r")).group(0):
                        column = column * 26 + ord(letter) - 64
                    kind, value = cell.get("t", "n"), cell.find(main + "v")
                    if kind == "inlineStr":
                        cells[column] = "".join(t.text or "" for t in cell.iter(main + "t"))
                    elif value is None or value.text is None:
                        cells[column] = None
                    elif kind == "s":
                        cells[column] = shared[int(value.text)]
                    elif kind == "n":
                        cells[column] = float(value.text)
                    else:
                        cells[column] = value.text
                rows.append([cells.get(n) for n in range(1, max(cells, default=0) + 1)])
            return rows
    except (OSError, KeyError, IndexError, TypeError, ValueError, AttributeError, zipfile.BadZipFile, ElementTree.ParseError) as error:
        fail(f'cannot read the sheet "{sheet}" of {path.name}: {error!r}')


def own_part_notes():
    """{STL file name: (quantity, material, slicer settings, purpose)} from the print manifest of the BOM workbook."""
    rows = xlsx_rows(BOM_XLSX, "3D Print Manifest")
    wanted = ["STL Filename", "Qty to Print", "Material", "Slicer Settings", "Purpose"]
    if not rows or rows[0] != wanted:
        fail(f'the sheet "3D Print Manifest" of {BOM_XLSX.name} must start with the columns {wanted}')
    notes = {}
    for row in rows[1:]:
        if len(row) != 5 or not all(isinstance(cell, str) and cell for cell in (row[0], row[2], row[3], row[4])) \
                or not isinstance(row[1], float) or row[1] < 1 or row[1] != int(row[1]):
            fail(f'the sheet "3D Print Manifest" of {BOM_XLSX.name} has an incomplete row: {row}')
        notes[row[0]] = (int(row[1]), row[2], row[3], row[4])
    return notes


def bom_summary():
    rows = list(csv.reader(text_of(BOM_CSV).splitlines()))
    try:
        column = rows[0].index("Total (USD)")
        total = sum(float(row[column]) for row in rows[1:])
    except (ValueError, IndexError) as error:
        fail(f'{BOM_CSV.name}: no usable "Total (USD)" column: {error}')
    if len(rows) < 2:
        fail(f"{BOM_CSV.name} lists no line")
    return dict(xlsx=url(BOM_XLSX), csv=url(BOM_CSV), lines=len(rows) - 1, total_usd=round(total, 2))


def klipper_travel():
    """[minimum, maximum] of X, Y and Z as shipped in printer.cfg, read the way Klipper reads the file."""
    text = "\n".join(line.split("#")[0] for line in text_of(PRINTER_CFG).splitlines())
    parser = configparser.RawConfigParser(strict=True, inline_comment_prefixes=(";", "#"))
    try:
        parser.read_string(text, str(PRINTER_CFG))
        return {axis: [float(parser.get(f"stepper_{axis}", "position_min")), float(parser.get(f"stepper_{axis}", "position_max"))]
                for axis in "xyz"}
    except (configparser.Error, ValueError) as error:
        fail(f"{PRINTER_CFG.relative_to(ROOT)}: position_min / position_max of the X, Y and Z steppers: {error}")


# ---------------------------------------------------------------- machine layout ---------------
def read_machine():
    """The layout numbers of the master file plus the travel limits of printer.cfg."""
    s = scad_values(MASTER)
    needed = ["E", "W", "H", "D", "y_extension", "tophat_h", "buffer_t", "crossbar_z", "crossbar_len", "dock_w", "dock_upright_h",
              "dock_xs", "bed", "bed_x0", "bed_y0", "bed_ext_x", "bed_top_z", "park_y", "park_z", "active", "tool_w", "tool_d",
              "tool_h", "nozzle_to_front", "groups"]
    missing = [name for name in needed if name not in s]
    if missing:
        fail(f"{MASTER.name} no longer defines {', '.join(missing)} as plain values; make_viewer.py reads the layout from them")
    if len(s["dock_xs"]) < 2 or len(s["active"]) != 3:
        fail(f"{MASTER.name}: dock_xs must list the docks and active must be [x, y, z]")
    travel = klipper_travel()
    if travel["y"][0] >= 0:
        fail(f"{PRINTER_CFG.name}: [stepper_y] position_min is {g(travel['y'][0])}; the docks need travel at negative Y")
    origin = [s["bed_x0"], s["bed_y0"], s["bed_top_z"]]         # frame coordinates of Klipper X = Y = Z = 0

    def frame_box(lo, hi):
        return [[origin[k] + lo[k] for k in range(3)], [origin[k] + hi[k] for k in range(3)]]

    x, y, z_max = travel["x"], travel["y"], travel["z"][1]
    machine = dict(
        frame_mm=[s["W"], s["D"], s["H"]], y_extension_mm=s["y_extension"],
        tophat_mm=s["tophat_h"], height_mm=s["H"] + s["tophat_h"],
        bed_mm=[s["bed"], s["bed"]], bed_origin_mm=origin, tools=len(s["dock_xs"]),
        dock_xs_mm=s["dock_xs"], dock_xs_klipper_mm=[dock - s["bed_x0"] for dock in s["dock_xs"]],
        crossbar=dict(length_mm=s["crossbar_len"], z_mm=[s["crossbar_z"], s["crossbar_z"] + s["E"]], in_front_mm=s["buffer_t"]),
        travel_mm=travel,
        print_volume=dict(size_mm=[x[1] - max(x[0], 0), y[1] - max(y[0], 0), z_max],
                          box_mm=frame_box([max(x[0], 0), max(y[0], 0), 0], [x[1], y[1], z_max])),
        dock_zone=dict(y_mm=[y[0], 0], box_mm=frame_box([x[0], y[0], 0], [x[1], 0, z_max])))
    return machine, s


def group_table(s):
    """What each material group of the master file stands for. `solids` is the number of separate bodies the
    description accounts for; it is compared with the mesh, so the words cannot drift from the model.
    `explode` is the travel at 100 % in mm, `shell` marks what X-ray makes see-through."""
    n = len(s["dock_xs"])
    e, w, d, h = s["E"], s["W"], s["D"], s["H"]
    pitch = sorted({b - a for a, b in zip(s["dock_xs"], s["dock_xs"][1:])})
    return {
        "frame_black": dict(
            label="Frame, tophat, dock crossbar and gantry", kind="frame", material="2020 aluminium extrusion",
            shell=True, explode=[0, 0, 0], solids=2,
            contents=[
                f"Frame {g(w)} × {g(d)} × {g(h)} mm outside: 4 × {g(h)} mm verticals, 4 × {g(w - 2 * e)} mm (X) and "
                f"4 × {g(d - 2 * e)} mm (Y) horizontals, 2 × {g(d - 2 * e)} mm bed extrusions",
                f"Tophat: 4 × {g(s['tophat_h'])} mm verticals and two rings of horizontals; total height {g(h + s['tophat_h'])} mm",
                f"Dock crossbar {g(s['crossbar_len'])} mm at Z {g(s['crossbar_z'])} to {g(s['crossbar_z'] + e)} mm, "
                f"{g(s['buffer_t'])} mm in front of the frame",
                "Gantry: two Y extrusions and the X beam, drawn at the height of the tool on the shuttle",
            ]),
        "printed_black": dict(
            label="Door buffer, shuttle and umbilical plate", kind="printed", material="Printed ASA / ABS (upstream parts)",
            shell=True, explode=[0, -160, 0], solids=4,
            contents=[
                f"Door buffer: {g(s['buffer_t'])} mm printed frame around the front opening; its side pieces carry the crossbar",
                "StealthChanger shuttle on the X carriage",
                f"Umbilical plate for {n} tools at the rear top (schematic position)",
            ]),
        "voron_red": dict(
            label=f"{n} docks, {n} tools and the Raspberry Pi tray", kind="printed", material="Printed ASA / ABS",
            shell=False, explode=[0, -340, 0], solids=3 * n + 1,
            contents=[
                f"{n} Modular Docks, {g(s['dock_w'])} mm wide, at frame X = {', '.join(g(dock) for dock in s['dock_xs'])} mm"
                + (f" ({g(pitch[0])} mm pitch)" if len(pitch) == 1 else ""),
                f"{n} tool envelopes of {g(s['tool_w'])} × {g(s['tool_d'])} × {g(s['tool_h'])} mm (Anthead + Sherpa Mini + EBB36): "
                f"T0 on the shuttle, T1 to T{n - 1} in their docks",
                "Raspberry Pi tray under a bed extrusion (envelope of the print-ready part)",
            ]),
        "metal_silver": dict(
            label="Bed plate, linear rails, power supply, heat sinks", kind="bought", material="Aluminium and steel",
            shell=False, explode=[470, 0, 0], solids=9 + n,
            contents=[
                f"Cast bed plate {g(s['bed'])} × {g(s['bed'])} mm",
                "Linear rails: 4 × Z and 2 × Y (MGN9), 1 × X (MGN12)",
                "24 V power supply LRS-350-24 in the electronics bay",
                f"Heat sinks of the {n} hot ends, inside the tool envelopes",
            ]),
        "bed_pei": dict(
            label=f"PEI sheet {g(s['bed'])} × {g(s['bed'])} mm", kind="bought", material="Spring steel with PEI",
            shell=False, explode=[470, 0, 150], solids=1,
            contents=[f"Print surface, drawn {g(s['bed_top_z'])} mm above the underside of the frame "
                      "(schematic height: measure it on the build)"]),
        "pcb_green": dict(
            label="Tool boards, Raspberry Pi and mainboard", kind="bought", material="Circuit boards",
            shell=False, explode=[-420, 0, 0], solids=n + 2,
            contents=[
                f"{n} × EBB36 CAN board, one on the extruder motor of each tool",
                "Raspberry Pi on its tray",
                "Octopus V1.1 mainboard in the electronics bay",
            ]),
        "brass": dict(
            label=f"{n} nozzles", kind="bought", material="Brass",
            shell=False, explode=[0, -340, -50], solids=n,
            contents=[f"Nozzle of each hot end; T0 is drawn at bed X {g(s['active'][0])}, Y {g(s['active'][1])}, "
                      f"Z {g(s['active'][2])} mm (schematic pose)"]),
        "umbilical_dark": dict(
            label=f"{n} umbilicals", kind="bought", material="Cable and PTFE tube",
            shell=False, explode=[0, 0, 220], solids=n,
            contents=["One umbilical per tool, from the top of the tool to the umbilical plate, arching inside the tophat"]),
    }


def callout_table(s):
    """Labels on the model, the most important first: (id, group, words, aim). The aim is a point in frame
    coordinates or a function of the group's vertices; the leader line starts at the point of the group nearest
    to it. Where the stage has no room for all labels the last ones give way. The labels named in COVERED_FROM_BELOW
    are left out while the camera looks up at the underside of the machine."""
    n = len(s["dock_xs"])
    e, w, d, h = s["E"], s["W"], s["D"], s["H"]
    tool = [s["active"][0] + s["bed_x0"], s["active"][1] + s["bed_y0"], s["active"][2] + s["bed_top_z"]]
    parked_y, parked_z = s["park_y"] + s["bed_y0"], s["park_z"] + s["bed_top_z"]
    right_of_docks = (s["dock_xs"][-1] + s["dock_w"] / 2 + (w + s["crossbar_len"]) / 2) / 2
    return [
        ("frame", "frame_black", f"Frame {g(w)} × {g(d)} × {g(h)} mm", [w, d - e / 2, h / 2]),
        ("docks", "voron_red", f"{n} docks at X {' · '.join(g(dock) for dock in s['dock_xs'])} mm",
         [s["dock_xs"][0] - s["dock_w"] / 2, 14, s["crossbar_z"] + e + 12 + s["dock_upright_h"] / 2]),
        ("crossbar", "frame_black", f"Dock crossbar {g(s['crossbar_len'])} mm, in front of the frame",
         [right_of_docks, -s["buffer_t"], s["crossbar_z"] + e / 2]),
        ("tophat", "frame_black", f"Tophat {g(s['tophat_h'])} mm · top at {g(h + s['tophat_h'])} mm", [w, e / 2, h + s["tophat_h"] / 2]),
        ("bed", "bed_pei", f"Bed {g(s['bed'])} × {g(s['bed'])} mm", [s["bed_x0"] + 0.2 * s["bed"], s["bed_y0"] + 0.15 * s["bed"], s["bed_top_z"]]),
        ("active", "voron_red", "T0 on the shuttle", [tool[0], tool[1] - s["nozzle_to_front"], tool[2] + 8 + s["tool_h"] / 2]),
        ("parked", "voron_red", f"T1 to T{n - 1} in their docks", [s["dock_xs"][-1], parked_y, parked_z + 8 + s["tool_h"]]),
        ("buffer", "printed_black", f"Door buffer {g(s['buffer_t'])} mm", [e / 2, -s["buffer_t"], s["crossbar_z"] / 2]),
        ("umbilical", "umbilical_dark", f"{n} umbilicals", lambda vertices: max(vertices, key=lambda v: v[2])),
        ("plate", "printed_black", "Umbilical plate", [w / 2 + 60, d - 30, h + 30]),
        ("psu", "metal_silver", "24 V supply LRS-350-24", [w - e, 357.5, -25]),
        ("mainboard", "pcb_green", "Octopus V1.1", [40, 340, -13]),
        ("pi", "pcb_green", "Raspberry Pi on its tray", [s["bed_ext_x"][0], 75.5, -11]),
        ("nozzle", "brass", f"{n} nozzles", [tool[0], tool[1], tool[2] + 4]),
    ]


def read_assembly(s):
    """Groups, labels and bodies of the assembly OBJ, checked against the master file and the MTL."""
    objs = sorted(CAD.glob("*.obj"))
    if len(objs) != 1:
        fail(f"expected exactly one .obj in {CAD.relative_to(ROOT)}, found {len(objs)}")
    obj, mtl, stl = objs[0], objs[0].with_suffix(".mtl"), objs[0].with_suffix(".stl")
    for path in (mtl, stl):
        if not path.is_file():
            fail(f"{path.relative_to(ROOT)} is missing; run 02_CAD_Master_Assembly/src/build.py")
    vertices, faces = read_obj(obj)
    if list(faces) != s["groups"] or read_mtl(mtl) != s["groups"]:
        fail(f"{obj.name} / {mtl.name} do not carry the groups of {MASTER.name} ({', '.join(s['groups'])}); "
             "run 02_CAD_Master_Assembly/src/build.py")
    table = group_table(s)
    unknown = [name for name in faces if name not in table]
    if unknown:
        fail(f"the master file has the new group(s) {', '.join(unknown)}; describe them in group_table() of make_viewer.py")
    groups, bodies = [], {}
    for name, triangles in faces.items():
        spec = dict(table[name])
        bodies[name] = [bounds([vertices[i] for face in body for i in face]) for body in solids(triangles)]
        wanted = spec.pop("solids")
        if len(bodies[name]) != wanted:
            fail(f"the group {name} has {len(bodies[name])} separate bodies, its description in group_table() accounts for "
                 f"{wanted}; bring the description in line with the master file")
        box = bounds([vertices[i] for face in triangles for i in face])
        groups.append(dict(id=name, **spec, triangles=len(triangles), bbox_mm=box, size_mm=extent(box)))
    callouts = []
    for key, group, words, aim in callout_table(s):
        points = [vertices[i] for face in faces[group] for i in face]
        anchor, distance = snap(aim(points) if callable(aim) else aim, vertices, faces[group])
        if distance > CALLOUT_SNAP_MM:
            fail(f'the label "{words}" aims {distance:.0f} mm away from the group {group}; correct its aim in callout_table()')
        callouts.append(dict(id=key, group=group, label=words, anchor_mm=[round(c, 1) for c in anchor],
                             below=key not in COVERED_FROM_BELOW))
    unknown = sorted(COVERED_FROM_BELOW - {c["id"] for c in callouts})
    if unknown:
        fail(f"COVERED_FROM_BELOW names the label(s) {', '.join(unknown)}, which callout_table() does not have")
    unlabelled = [name for name in faces if name not in {c["group"] for c in callouts}]
    if unlabelled:
        fail(f"no label for the group(s) {', '.join(unlabelled)} in callout_table()")
    everything = bounds([vertices[i] for triangles in faces.values() for face in triangles for i in face])
    return dict(obj=obj, mtl=mtl, stl=stl, groups=groups, callouts=callouts, bodies=bodies, bounds=everything)


def camera_views(s, box):
    """Camera presets: direction from the target to the camera, and the box the view has to show.
    `whole` views show the complete machine (and follow the explode slider); the others are close-ups."""
    w, d, h = s["W"], s["D"], s["H"]
    parked_y, tool_top = s["park_y"] + s["bed_y0"], s["active"][2] + s["bed_top_z"] + 8 + s["tool_h"]
    return [
        dict(id="iso", label="Isometric", dir=[1, -1, 0.75], box_mm=box, whole=True),
        dict(id="front", label="Front", dir=[0, -1, 0], box_mm=box, whole=True),
        dict(id="side", label="Right side", dir=[1, 0, 0], box_mm=box, whole=True),
        dict(id="top", label="Top", dir=[0, -0.0001, 1], box_mm=box, whole=True),
        dict(id="docks", label="Dock bar", dir=[0.5, -1, 0.3], whole=False,
             box_mm=[[0, -s["buffer_t"], s["crossbar_z"] - 20], [w, parked_y - s["nozzle_to_front"] + s["tool_d"], h]]),
        dict(id="bed", label="Bed & active tool", dir=[1, -0.35, 0.8], whole=False,
             box_mm=[[s["bed_x0"], s["bed_y0"], s["bed_top_z"] - 10], [s["bed_x0"] + s["bed"], s["bed_y0"] + s["bed"], tool_top]]),
        dict(id="tophat", label="Tophat & umbilicals", dir=[-0.9, -1, 0.5], whole=False, box_mm=[[0, 0, h - 60], [w, d, h + s["tophat_h"]]]),
        # from below, the front of the machine at the top of the picture: the way the bay is seen with the printer on its back
        dict(id="bay", label="Electronics bay", dir=[0, -0.35, -1], whole=False, box_mm=[[0, 0, box[0][2]], [w, d, s["E"]]]),
    ]


def section_cuts(s):
    """Section planes: the kept side is normal . p + constant >= 0 (frame coordinates, mm)."""
    w, d = s["W"], s["D"]
    dock = s["dock_xs"][1]
    parked_y = s["park_y"] + s["bed_y0"]
    return [
        dict(id="x-mid", label=f"Left / right mid-plane (X = {g(w / 2)} mm)", normal=[-1, 0, 0], constant=w / 2),
        dict(id="y-mid", label=f"Front / rear mid-plane (Y = {g(d / 2)} mm)", normal=[0, 1, 0], constant=-d / 2),
        dict(id="x-dock", label=f"Through a dock and its tool (X = {g(dock)} mm)", normal=[-1, 0, 0], constant=dock),
        dict(id="y-docks", label=f"Through the docked nozzles (Y = {g(parked_y)} mm)", normal=[0, 1, 0], constant=-parked_y),
    ]


# ---------------------------------------------------------------- printed parts ----------------
def part_label(stem):
    words = stem.split("_", 1)[-1].replace("_", " ")
    for lower, proper in (("abs ", "ABS "), ("raspberry pi", "Raspberry Pi")):
        words = words.replace(lower, proper)
    return words[:1].upper() + words[1:]


def read_parts(assembly):
    """The print-ready STLs of this repository, measured."""
    notes = own_part_notes()
    stls = sorted(PRINT_DIR.glob("*.stl"))
    if not stls:
        fail(f"no STL in {PRINT_DIR.relative_to(ROOT)}")
    if sorted(notes) != [path.name for path in stls]:
        fail(f'the sheet "3D Print Manifest" of {BOM_XLSX.name} lists {sorted(notes)}, {PRINT_DIR.name}/ holds '
             f"{[path.name for path in stls]}; run 05_Tools/build_bom.py")
    parts = []
    for path in stls:
        triangles = read_stl(path)
        box = bounds([vertex for triangle in triangles for vertex in triangle])
        volume = volume_mm3(triangles)
        if volume <= 0:
            fail(f"{path.name} encloses no volume ({volume:.1f} mm3): its normals point inwards or it is not closed")
        source = CAD / "src" / (path.stem + ".scad")
        if not source.is_file():
            fail(f"{path.name} has no source {source.relative_to(ROOT)}")
        size = extent(box)
        # The layout model draws a part as a box. A body with the footprint of this STL marks its place in the machine.
        footprint = sorted(size)[1:]
        places = [(group, body) for group, group_bodies in assembly["bodies"].items() for body in group_bodies
                  if all(abs(a - b) < 0.01 for a, b in zip(sorted(extent(body))[1:], footprint))]
        if len(places) > 1:
            fail(f"{len(places)} bodies of the layout model have the footprint of {path.name}; its place in the machine is ambiguous")
        quantity, material, settings, purpose = notes[path.name]
        parts.append(dict(
            id=path.stem, label=part_label(path.stem), url=url(path), file=path.name, source=url(source),
            qty=quantity, material=material, settings=settings, purpose=purpose,
            triangles=len(triangles), bbox_mm=box, size_mm=size,
            volume_cm3=round(volume / 1000, 3), mass_solid_g=round(volume / 1000 * PRINT_DENSITY_G_CM3, 1),
            place=dict(group=places[0][0], box_mm=places[0][1]) if places else None))
    return parts


def read_printers():
    found = re.search(r"^PRINTER_VOLUME = \(([\d., ]+)\)", text_of(GATE), re.M)
    if not found:
        fail("05_Tools/gate.py no longer defines PRINTER_VOLUME; the viewer draws the print bed from it")
    return [
        dict(id="s1", name="Anycubic Kobra S1", volume_mm=[float(v) for v in found.group(1).split(",")], gate=True,
             note="Enclosed. 05_Tools/gate.py checks every part of this package against this volume."),
        dict(id="x", name="Anycubic Kobra X", volume_mm=list(KOBRA_X_VOLUME_MM), gate=False,
             note="Open frame with a moving bed. Not part of the gate: this package plans its ASA / ABS parts for the "
                  "enclosed Kobra S1."),
    ]


def read_upstream():
    """The parts printed from the upstream projects, each with the address of its file at the pinned commit."""
    try:
        data = json.loads(text_of(UPSTREAM))
        repositories = data["repositories"]
        parts = []
        for part in data["parts"]:
            commit = repositories[part["repo"]]["commit"]
            parts.append(dict(
                group=part["group"], file=part["path"].rsplit("/", 1)[-1], path=part["path"], repo=part["repo"], commit=commit,
                link=f"https://github.com/{part['repo']}/blob/{commit}/{urllib.parse.quote(part['path'])}",
                qty=int(part["qty"]), material=part["material"], purpose=part["purpose"], note=part["note"],
                size_mm=[float(v) for v in part["bbox_mm"]], bytes=int(part["bytes"]), sha256=part["sha256"]))
        also = [dict(repo=repo, note=note, link=f"https://github.com/{repo}/tree/{repositories[repo]['commit']}")
                for repo, note in data.get("reference_only", {}).items()]
    except (ValueError, KeyError, TypeError, AttributeError) as error:
        fail(f"{UPSTREAM.relative_to(ROOT)} does not have the expected shape: {error!r}")
    if not parts or any(len(part["size_mm"]) != 3 or part["qty"] < 1 for part in parts):
        fail(f"{UPSTREAM.relative_to(ROOT)}: every part needs a quantity and a bbox_mm of three numbers")
    largest = max(parts, key=lambda part: max(part["size_mm"]))
    return dict(
        fetch="python3 05_Tools/fetch_upstream.py", files=len(parts), pieces=sum(part["qty"] for part in parts),
        groups=list(dict.fromkeys(part["group"] for part in parts)),
        largest=dict(file=largest["file"], mm=max(largest["size_mm"])),
        parts=parts, also=also)


# ---------------------------------------------------------------- premortem --------------------
def table_cells(line):
    return [cell.strip() for cell in re.split(r"(?<!\\)\|", line.strip())[1:-1]]


def read_premortem():
    """Verdict, findings, recorded check results and the owner's order of work from the newest dated section."""
    text = text_of(PREMORTEM)
    dated = list(re.finditer(r"^## (\d{4}-\d{2}-\d{2}) (.+)$", text, re.M))
    if not dated:
        fail(f"{PREMORTEM.name} has no dated section (## YYYY-MM-DD ...)")
    head = max(dated, key=lambda found: found.group(1))
    following = re.search(r"^## ", text[head.end():], re.M)
    body = text[head.end():head.end() + following.start()] if following else text[head.end():]
    verdict = re.search(r"^\*\*(Verdict:.+?)\*\*(.*?)(?=\n\s*\n)", body, re.M | re.S)
    if not verdict:
        fail(f'{PREMORTEM.name}: the section "{head.group(2)}" has no "**Verdict: ...**" paragraph')
    findings, results, steps = [], [], []
    for block in re.split(r"^### ", body, flags=re.M)[1:]:
        title, _, rest = block.partition("\n")
        title = title.strip()
        rows = [table_cells(line) for line in rest.splitlines() if line.startswith("|")]
        if rows and rows[0] == ["ID", "Severity", "Finding", "Evidence", "Status"]:
            for row in rows[2:]:
                if len(row) != 5 or not re.fullmatch(r"[A-Z]-\d+", row[0]) or row[1] not in SEVERITIES \
                        or not row[2] or not re.match(r"(FIXED|OWNER ACTION)\b", row[4]):
                    fail(f'{PREMORTEM.name}, "{title}": the row {row[:2]} needs an ID, a severity ({", ".join(SEVERITIES)}), '
                         "a finding, evidence and a status that starts with FIXED or OWNER ACTION")
                state = "OWNER ACTION" if row[4].startswith("OWNER ACTION") else "FIXED"
                findings.append(dict(id=row[0], severity=row[1], section=title, finding=row[2], evidence=row[3],
                                     status=row[4], state=state, owner="OWNER ACTION" in row[4]))
        elif rows and rows[0] == ["Check", "Before", "After"]:
            results = [dict(check=row[0], before=row[1], after=row[2]) for row in rows[2:] if len(row) == 3]
        elif title.lower().startswith("order of work"):
            steps = [" ".join(item.group(1).split())
                     for item in re.finditer(r"^\d+\. (.+?)(?=^\d+\. |\n\s*\n|\Z)", rest, re.M | re.S)]
    if not findings:
        fail(f"{PREMORTEM.name}: no finding table (| ID | Severity | Finding | Evidence | Status |) in the dated section")
    ids = [finding["id"] for finding in findings]
    if len(set(ids)) != len(ids):
        fail(f"{PREMORTEM.name}: finding IDs are not unique: {sorted(i for i in set(ids) if ids.count(i) > 1)}")
    order = []
    for number, words in enumerate(steps, 1):
        named = []
        for prefix, first, last in re.findall(r"\b([A-Z])-(\d+)(?: to [A-Z]-(\d+))?", words):
            named += [f"{prefix}-{n:0{len(first)}d}" for n in range(int(first), int(last or first) + 1)]
        unknown = [i for i in named if i not in ids]
        if unknown:
            fail(f"{PREMORTEM.name}: step {number} of the order of work names {', '.join(unknown)}, which is not a finding")
        order.append(dict(step=number, text=words, findings=list(dict.fromkeys(named))))
    left_open = re.search(r"^(Left open, and why:.+?)(?=\n\s*\n|\Z)", body, re.M | re.S)
    return dict(
        file=url(PREMORTEM), date=head.group(1), title=head.group(2).strip(),
        verdict=" ".join((verdict.group(1) + verdict.group(2)).split()),
        counts=dict(total=len(findings),
                    severity={name: sum(f["severity"] == name for f in findings) for name in SEVERITIES},
                    fixed=sum(f["state"] == "FIXED" for f in findings),
                    owner_action=sum(f["state"] == "OWNER ACTION" for f in findings),
                    fixed_with_owner_step=sum(f["state"] == "FIXED" and f["owner"] for f in findings)),
        findings=findings, results=results, order=order,
        left_open=" ".join(left_open.group(1).split()) if left_open else "")


def read_status():
    """(the status sentence of the build guide, whether the machine is built)."""
    found = re.search(r"^Status: \*\*(.+?)\*\*", text_of(GUIDE), re.M)
    if not found:
        fail(f'{GUIDE.name} has no "Status: **...**" line; the viewer shows the build status from it')
    words = found.group(1).strip().rstrip(".")
    return words, "nothing is built" not in words.lower()


# ---------------------------------------------------------------- gate -------------------------
class GateUnavailable(Exception):
    """The gate gave no result: it could not start, crashed or printed something else."""


def fingerprint():
    """One hash over every file the gate reads."""
    digest = hashlib.sha256()
    for name in GATE_INPUTS:
        top = ROOT / name
        if not top.exists():
            fail(f"{name} is missing from the repository")
        for path in [top] if top.is_file() else sorted(p for p in top.rglob("*") if p.is_file()):
            relative = path.relative_to(ROOT)
            if any(part.startswith(".") or part == "__pycache__" for part in relative.parts):
                continue
            digest.update(relative.as_posix().encode() + b"\0" + hashlib.sha256(path.read_bytes()).digest())
    return digest.hexdigest()


def gate_sections():
    """{letter: title} from the section comments of gate.py, e.g. A -> printed parts."""
    return {letter: title.strip() for letter, title in re.findall(r"^# -+ ([A-Z]): (.+?) -+$", text_of(GATE), re.M)}


def parse_gate(output):
    """([check, ...], (passed, total)) of the gate's output; the second item is None without the summary line."""
    checks, summary, open_detail = [], None, False
    for line in output.splitlines():
        found = re.match(r"(PASS|FAIL|SKIP)  ([A-Z]\d\d[a-z]?) (.+)$", line)
        total = re.match(r"gate: (\d+)/(\d+) checks passed$", line)
        if found:
            status, key, name = found.groups()
            name, bracket, detail = name.partition("  [") if status == "FAIL" else (name, "", "")
            open_detail = bool(bracket) and not detail.endswith("]")
            checks.append(dict(id=key, name=name.strip(), status=status, detail=detail[:-1] if detail.endswith("]") else detail))
        elif total:
            summary, open_detail = (int(total.group(1)), int(total.group(2))), False
        elif open_detail:
            checks[-1]["detail"] += "\n" + (line[:-1] if line.endswith("]") else line)
            open_detail = not line.endswith("]")
    return [{key: value for key, value in check.items() if value != ""} for check in checks], summary


def run_gate(python, inputs):
    """Runs 05_Tools/gate.py and returns the block stored in the manifest."""
    started = time.time()
    try:
        done = subprocess.run([python, str(GATE)], cwd=ROOT, capture_output=True, text=True, timeout=GATE_TIMEOUT_S)
        version = subprocess.run([python, "-c", "import platform; print(platform.python_version())"],
                                 capture_output=True, text=True, timeout=60).stdout.strip()
    except OSError as error:
        raise GateUnavailable(f"the interpreter {python} cannot be started ({error})")
    except subprocess.TimeoutExpired:
        raise GateUnavailable(f"no result after {GATE_TIMEOUT_S} s")
    checks, summary = parse_gate(done.stdout)
    if summary is None:
        said = (done.stderr.strip() or done.stdout.strip() or f"exit code {done.returncode} and no output").splitlines()
        raise GateUnavailable(said[-1])
    passed = sum(check["status"] == "PASS" for check in checks)
    failed = sum(check["status"] == "FAIL" for check in checks)
    if (passed, passed + failed) != summary or (failed == 0) != (done.returncode == 0):
        raise GateUnavailable(f"its output was not understood: {passed} PASS and {failed} FAIL lines, summary "
                              f"{summary[0]}/{summary[1]}, exit code {done.returncode}")
    return dict(
        command="python 05_Tools/gate.py", ran=datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        seconds=round(time.time() - started, 1), python=version,
        passed=passed, failed=failed, total=passed + failed, skipped=sum(check["status"] == "SKIP" for check in checks),
        inputs_sha256=inputs, stale=fingerprint() != inputs, sections=gate_sections(), checks=checks)


def stored_gate(previous):
    """The gate block of an earlier manifest, or None when there is no usable one."""
    try:
        gate = json.loads(previous)["gate"]
        usable = (isinstance(gate["checks"], list) and gate["checks"]
                  and all(check["status"] in ("PASS", "FAIL", "SKIP") and check["id"] and check["name"] for check in gate["checks"])
                  and gate["passed"] + gate["failed"] == gate["total"] and gate["ran"] and gate["inputs_sha256"])
        return gate if usable else None
    except (TypeError, ValueError, KeyError):
        return None


def describe(gate):
    return f"{gate['passed']}/{gate['total']} passed, run {gate['ran']}"


# ---------------------------------------------------------------- manifest ---------------------
def collect():
    """Everything except the gate result."""
    machine, s = read_machine()
    assembly = read_assembly(s)
    status, built = read_status()
    return dict(
        schema=SCHEMA, generator="04-viewer/make_viewer.py", generated=datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        project=dict(id="valkyrie-4", name="Valkyrie-4", version="V2", printer="Voron 2.4 R2", toolchanger="StealthChanger",
                     status=status, built=built),
        assembly=url(assembly["obj"]), assemblySTL=url(assembly["stl"]), materials=url(assembly["mtl"]), source=url(MASTER),
        bounds_mm=assembly["bounds"],
        machine=machine, groups=assembly["groups"], callouts=assembly["callouts"],
        views=camera_views(s, assembly["bounds"]), sections=section_cuts(s),
        parts=read_parts(assembly), print_density_g_cm3=PRINT_DENSITY_G_CM3, printers=read_printers(),
        upstream=read_upstream(), bom=bom_summary(),
        documents=[dict(label="Build guide", url=url(GUIDE)), dict(label="Premortem", url=url(PREMORTEM))],
        premortem=read_premortem())


def write(manifest):
    scratch = MANIFEST.with_name(MANIFEST.name + ".part")
    scratch.write_text(json.dumps(clean(manifest), indent=2, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n")
    os.replace(scratch, MANIFEST)


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--keep-gate", action="store_true", help="do not run the gate; keep the result stored in the manifest")
    parser.add_argument("--gate-python", default=sys.executable, metavar="PYTHON",
                        help="interpreter for 05_Tools/gate.py (default: the one running this script)")
    args = parser.parse_args()

    previous = MANIFEST.read_bytes() if MANIFEST.is_file() else None
    kept = stored_gate(previous) if previous is not None else None
    manifest = collect()
    inputs = fingerprint()
    if kept is not None:
        kept["stale"] = kept["inputs_sha256"] != inputs

    if args.keep_gate:
        if kept is None:
            fail("--keep-gate needs a gate result stored in viewer/manifest.json and there is none; run without --keep-gate")
        gate = kept
    else:
        # gate.py reads the manifest (B09, B10), so the new one has to be in place while it runs.
        write(dict(manifest, gate=kept))
        print(f"running {GATE.relative_to(ROOT)} with {args.gate_python} (1 to 3 minutes) ...", flush=True)
        try:
            gate = run_gate(args.gate_python, inputs)
        except BaseException as problem:
            if previous is None:
                MANIFEST.unlink()
            else:
                MANIFEST.write_bytes(previous)
            if not isinstance(problem, GateUnavailable):
                raise
            fail(f"the gate did not run: {problem}\n"
                 "  Run it with an interpreter that has numpy, trimesh, rtree and openpyxl:\n"
                 "      python3 04-viewer/make_viewer.py --gate-python /path/to/python\n"
                 + (f"  or keep the stored result ({describe(kept)}):\n      python3 04-viewer/make_viewer.py --keep-gate\n" if kept
                    else "  There is no stored gate result to keep.\n")
                 + "  viewer/manifest.json was left as it was.")
    write(dict(manifest, gate=gate))

    premortem, upstream = manifest["premortem"], manifest["upstream"]
    print(f"wrote {MANIFEST.relative_to(ROOT)}: {len(manifest['groups'])} assembly groups, {len(manifest['parts'])} print-ready parts, "
          f"{upstream['files']} upstream files ({upstream['pieces']} pieces), {premortem['counts']['total']} premortem findings")
    print(f"gate: {describe(gate)}" + (" (kept)" if args.keep_gate else f", {gate['seconds']:.0f} s")
          + (f", {gate['skipped']} skipped" if gate["skipped"] else ""))
    for check in gate["checks"]:
        if check["status"] == "FAIL":
            print(f"  FAIL  {check['id']} {check['name']}")
    if gate["stale"]:
        print("  WARNING: files of the package changed after this gate run; the viewer marks the result as out of date.")


if __name__ == "__main__":
    main()
