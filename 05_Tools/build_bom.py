#!/usr/bin/env python3
"""Write the bill of materials of Valkyrie-4 as .csv and .xlsx from ONE list, so they cannot drift.

    python 05_Tools/build_bom.py            # needs openpyxl
    python 05_Tools/build_bom.py --check    # exit 1 if the files in the repository are out of date

The print manifest sheets are built from 01_STLs_Print_Ready_V2/ (own parts) and
05_Tools/upstream_parts.json (parts printed from the upstream projects).
Prices are planning estimates in USD, not quotes.
"""
import argparse
import csv
import io
import json
import sys
from pathlib import Path

from openpyxl import Workbook, load_workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side

TOOLS = Path(__file__).resolve().parent
ROOT = TOOLS.parent
CSV_PATH = ROOT / "BOM_Voron24_StealthChanger_V2.csv"
XLSX_PATH = ROOT / "BOM_Voron24_StealthChanger_V2.xlsx"
TOOLS_N = 4

HEADER = ["Category", "Component", "Specification / V2 Premortem Notes", "Qty", "Unit Cost (USD)", "Total (USD)", "Suggested Source"]
VORLONG = "Vorlong +100y (DraftShift/StealthChanger UserMods/TheSin-)"

# (category, component, specification, quantity, unit cost, source)
BOM = [
    # ---- frame: Voron 2.4 R2 300 mm, extended 100 mm in Y ------------------------------------
    ("Frame & Motion", "2020 extrusion, frame verticals", "4 x 480 mm (Voron 2.4 R2 300 mm, unchanged)", 4, 6.00, "Misumi HFSB5-2020 / LDO / Formbot"),
    ("Frame & Motion", "2020 extrusion, frame X horizontals", "4 x 420 mm, front and rear, top and bottom (unchanged)", 4, 5.50, "Misumi HFSB5-2020 / LDO / Formbot"),
    ("Frame & Motion", "2020 extrusion, frame Y horizontals + bed rails", f"6 x 520 mm instead of 420 mm: {VORLONG}. Outside size 460 x 560 x 480 mm", 6, 6.50, "Misumi HFSB5-2020-520-TPW"),
    ("Frame & Motion", "2020 extrusion, gantry Y", "2 x 500 mm instead of 400 mm (Vorlong +100y)", 2, 6.50, "Misumi HFSB5-2020-500"),
    ("Frame & Motion", "2020 extrusion, gantry X", "1 x, length per the official Voron 2.4 R2 300 mm BOM (unchanged)", 1, 5.50, "Misumi / LDO / Formbot"),
    ("Frame & Motion", "MGN12H linear rail, X", "1 x 350 mm (300 mm spec per the official Voron BOM, unchanged)", 1, 22.00, "AliExpress / Fabreeko"),
    ("Frame & Motion", "MGN9H linear rail, Y", "2 x 450 mm instead of 350 mm (Vorlong +100y)", 2, 18.00, "AliExpress / Fabreeko"),
    ("Frame & Motion", "MGN9H linear rail, Z", "4 x 350 mm (300 mm spec per the official Voron BOM, unchanged: the Z drive and idler parts are designed for it)", 4, 16.00, "AliExpress / Fabreeko"),
    ("Frame & Motion", "GT2 6 mm open belt, A/B", "2 x 2000 mm Gates LL-2GT-6 instead of 1800 mm (Vorlong +100y)", 2, 9.00, "Formbot / West3D"),
    ("Frame & Motion", "Voron 2.4 R2 motion hardware", "9 mm Z belts, pulleys, idler bearings, Z-drive gear sets per the official Voron BOM", 1, 65.00, "Formbot / West3D"),
    ("Frame & Motion", "NEMA17 stepper motors", "6 x 1.8 deg 48 mm (2 x A/B + 4 x Z), e.g. LDO-42STH48-2004AC", 6, 14.00, "StepperOnline / LDO"),
    ("Frame & Motion", "Panels, 3 mm", "Vorlong +100y: 2 side 533x453, top 533x433, deck + bottom 519x419 (DXF in the usermod); stock back 433x453 and 2 doors 216.5x453", 1, 90.00, "Local plastics supplier"),
    ("Frame & Motion", "Rest of the Voron 2.4 R2 300 mm BOM", "Everything not listed here (feet, Z drives, DIN rails, fused mains inlet, wiring, bay fans, panel hardware): official BOM at vorondesign.com/voron2.4. Not needed: X cable chain, Stealthburner, Tap rail", 1, 180.00, "Voron kit vendor / self-sourced"),
    # ---- bed ----------------------------------------------------------------------------------
    ("Bed & Heating", "300 x 300 mm cast aluminium bed + PEI", "8 mm MIC-6 plate + magnet + textured PEI sheet", 1, 85.00, "Formbot / LDO"),
    ("Bed & Heating", "Mains silicone bed heater + SSR", "600 W heater with 100K 3950 thermistor (Keenovo); SSR switched by Octopus HE1 (PA3). Bond the bed plate to protective earth", 1, 50.00, "Keenovo / Omron"),
    ("Bed & Heating", "Bed thermal fuse 115-125 C", "In series with the mains heater, fixed to the plate (Voron electrical guide)", 1, 3.00, "DigiKey / AliExpress"),
    # ---- power and control ----------------------------------------------------------------------
    ("Power & Mainboard", "24 V power supply", "Mean Well LRS-350-24 (350 W, 14.6 A, 215x115x30 mm). Set the 115/230 V switch before first power-up. Heat the tools one after the other (PREHEAT_TOOLS)", 1, 36.00, "DigiKey / Mouser"),
    ("Power & Mainboard", "5 V power supply for the Raspberry Pi", "Mean Well RS-25-5 (5 A), Voron spec, bracket rs25_psu_bracket.stl. Join 0 V of both supplies", 1, 12.00, "DigiKey / Mouser"),
    ("Power & Mainboard", "Printer mainboard", "BigTreeTech Octopus V1.1 (STM32F446, NOT the Pro: printer.cfg uses its pin map) + 6 x TMC2209", 1, 72.00, "BigTreeTech / Amazon"),
    ("Power & Mainboard", "Raspberry Pi + display (owned)", "Pi 3B+/4B/5 on 08_raspberry_pi_2020_tray.stl with 4 x M2.5x8 screws. Display model unknown: choose its mount when the display is identified", 1, 0.00, "Already owned"),
    # ---- CAN bus ----------------------------------------------------------------------------------
    ("CAN & Wiring", "USB-to-CAN adapter", "BigTreeTech U2C V2.1 (candleLight firmware); 120 ohm jumper fitted", 1, 15.00, "BigTreeTech / AliExpress"),
    ("CAN & Wiring", "24 V + CAN distribution board", "Passive board with at least 4 outputs for the Fanny Pack, e.g. BTT CEB. It must not add a third 120 ohm terminator", 1, 15.00, "BigTreeTech / AliExpress"),
    ("CAN & Wiring", "24 V trunk wire, PSU to distribution board", "2 m of 14 AWG (2.1 mm2) red/black pair, fused 15 A at the supply", 1, 5.00, "Amazon / AliExpress"),
    ("CAN & Wiring", "Fuses", "1 x 15 A for the 24 V trunk + 4 x 5 A in-line, one per umbilical (EBB36 input is rated 6 A)", 1, 6.00, "DigiKey / Amazon"),
    ("CAN & Wiring", "Umbilical cable", "4 x 1.5 m high-flex: 2 x 20 AWG (0.5 mm2) power + 1 twisted pair 24 AWG for CAN H/L", TOOLS_N, 10.00, "Igus / AliExpress"),
    ("CAN & Wiring", "Umbilical PTFE tube 4 mm OD", "4 x 1.5 m filament path, clipped to the cable", TOOLS_N, 3.00, "Capricorn / AliExpress"),
    ("CAN & Wiring", "Flat spring steel 3 x 0.3 mm", "4 x about 1 m, spine of each umbilical (DraftShift umbilical guide)", TOOLS_N, 3.00, "AliExpress / LDO"),
    ("CAN & Wiring", "Molex Micro-Fit 3.0 2x2 plug + crimps", "Power/CAN plug of each EBB36 V1.2", TOOLS_N, 2.00, "DigiKey / AliExpress"),
    # ---- StealthChanger ----------------------------------------------------------------------------
    ("StealthChanger", "Brass bushing 4 x 6 x 6 mm", "3 in the shuttle. Buy spares: the fit of pin and bushing decides the repeatability", 3, 1.50, "AliExpress / Amazon"),
    ("StealthChanger", "Dowel pin 4 x 12 mm, rounded end, M3 internal thread", "3 per backplate", 3 * TOOLS_N, 0.80, "AliExpress / Amazon"),
    ("StealthChanger", "Magnet 6 x 3 mm N52", "3 shuttle + 4 backplates + 8 dock bases + 8 Anthead ducts + 8 Fanny Pack", 3 + TOOLS_N + 2 * TOOLS_N + 2 * TOOLS_N + 8, 0.40, "KB-3D / AliExpress"),
    ("StealthChanger", "OptoTap PCB", "1 per tool: Z probe and tool detection, on the EBB36 end-stop port (5 V)", TOOLS_N, 5.00, "AliExpress / West3D"),
    ("StealthChanger", "M3 x 6 FHCS, magnetic steel", "2 per backplate (preload screws; stainless does not work)", 2 * TOOLS_N, 0.20, "McMaster / AliExpress"),
    ("StealthChanger", "M3 x 40 SHCS, fully threaded", "2, stiffen the printed shuttle", 2, 0.30, "McMaster / AliExpress"),
    ("StealthChanger", "SexBall nozzle probe kit", "Hartk-style Z end-stop body with sleeve + M5x30 shaft + 12 mm ball with M5 thread + 8x10x5 bushing, on Octopus DIAG_2 (PG10)", 1, 20.00, "West3D / AliExpress"),
    # ---- docks, door buffer, tophat ----------------------------------------------------------------
    ("Docks & Tophat", "2020 extrusion, dock crossbar", "1 x 450 mm, held by the Door Buffer in FRONT of the frame at Z 270-290 mm (DraftShift Door Buffer, Voron 300)", 1, 5.50, "Misumi / AliExpress"),
    ("Docks & Tophat", "Nozzle blocker hardware", "Per dock: 1 pen spring + 1 M3x16 SHCS; high-temperature RTV silicone for the 4 cups", TOOLS_N, 2.00, "Hardware store / AliExpress"),
    ("Docks & Tophat", "M5 x 10 BHCS + M5 T-nut", "4 per dock (Modular Dock on the top extrusion and on the crossbar)", 4 * TOOLS_N, 0.25, "McMaster / AliExpress"),
    ("Docks & Tophat", "2020 extrusion, tophat verticals", "4 x 200 mm (DraftShift extrusion tophat for a Voron 300; adds 200 mm, total height 680 mm)", 4, 3.50, "Misumi / AliExpress"),
    ("Docks & Tophat", "2020 extrusion, tophat horizontals", "4 x 420 mm (X) + 4 x 520 mm (Y, because of the Vorlong frame)", 8, 6.00, "Misumi / AliExpress"),
    ("Docks & Tophat", "Tophat panels, 3 mm", "2 x 433x173 mm front/back (DraftShift table) + 2 x 533x173 mm sides (100 mm longer for the Vorlong: check against the built frame)", 1, 40.00, "Local plastics supplier"),
    ("Docks & Tophat", "Tophat hardware", "2 x 625-2RS bearing, 18 x M5x16 BHCS, 2 x M5 shim, 59 x M3x8 + 12 x M3x12 SHCS, 82 x M3 T-nut, 15 m of 5x1 mm foam tape", 1, 25.00, "LDO Tophat and Door Buffer kit / AliExpress"),
    ("Docks & Tophat", "Door buffer hardware", "22 x M3 T-nut, 20 x M3x8 + 2 x M3x20 SHCS", 1, 6.00, "LDO Tophat and Door Buffer kit / AliExpress"),
    # ---- four tools --------------------------------------------------------------------------------
    ("4x Toolheads", "TZ-V6 2.0 hot end", "24 V ceramic heater. CHECK ON THE LISTING before wiring: heater watts, thermistor type (sensor_type), top thread M2.5 or M3 (Anthead mount)", TOOLS_N, 18.00, "Trianglelab / AliExpress"),
    ("4x Toolheads", "Sherpa Mini hardware kit + NEMA14 motor", "BMG gear set, bearings, 36 mm round pancake with pinion, e.g. LDO-36STH20-1004AHG. Count the pinion teeth: 10 -> gear_ratio 50:10, 8 -> 50:8", TOOLS_N, 24.00, "AliExpress / Fysetc"),
    ("4x Toolheads", "BigTreeTech EBB36 CAN V1.2", "1 per tool (51.5 x 37 mm, 2 x M3 on 43.85 mm); 120 ohm jumper fitted on T3 only", TOOLS_N, 19.00, "BigTreeTech / Amazon"),
    ("4x Toolheads", "Hot-end fan 2510, 24 V axial", "Anthead: 1 per tool, on EBB36 FAN2", TOOLS_N, 4.00, "GDSTime / AliExpress"),
    ("4x Toolheads", "Part-cooling fan 4010, 24 V blower", "Anthead: 2 per tool, in parallel on EBB36 FAN1", 2 * TOOLS_N, 4.00, "GDSTime / AliExpress"),
    ("4x Toolheads", "Anthead screw set", "Per tool: 4 M3x6 + 12 M3x8 + 5 M3x12 + 2 M3x14 BHCS, 4 M3x8 + 2 M3x28 SHCS, 40 mm of 4x2 mm PTFE (DraftShift Anthead guide, written for the Orbiter 2: the extruder screws differ for the Sherpa Mini)", TOOLS_N, 4.00, "McMaster / AliExpress"),
    # ---- common ------------------------------------------------------------------------------------
    ("Fasteners & Print", "M3 heat-set insert, M3 x 5 x 4", "About 300: roughly 200 for the StealthChanger, dock, tophat and Anthead parts (upstream guides) + the Voron set", 300, 0.06, "Amazon / AliExpress"),
    ("Fasteners & Print", "M3 / M5 screws and T-nuts", "Voron fastener kit + the screws of the upstream guides; 4 x M2.5x8 for the Pi tray, 2 x M5x10 + T-nuts to mount it", 1, 45.00, "Amazon / AliExpress"),
    ("Fasteners & Print", "ASA / ABS filament, 1 kg", "5 kg: the toolchanger, dock, door buffer and tophat parts are 2.2 litres solid; plus the Voron 2.4 printed-part set. No ABS+ for shuttle and backplates", 5, 22.00, "Polymaker / eSUN"),
    ("Fasteners & Print", "TPU filament, 95A", "Small roll for the umbilical clips, reliefs and terminators", 1, 20.00, "Polymaker / eSUN"),
]

DARK, RED, PALE, INK = "1E2430", "B8252A", "E8ECF2", "1F2328"
THIN = Side(style="thin", color="D0D7DE")
BOX = Border(left=THIN, right=THIN, top=THIN, bottom=THIN)


def csv_text():
    out = io.StringIO()
    writer = csv.writer(out, lineterminator="\r\n")
    writer.writerow(HEADER)
    for category, component, spec, qty, unit, source in BOM:
        writer.writerow([category, component, spec, qty, f"{unit:.2f}", f"{qty * unit:.2f}", source])
    return out.getvalue()


def own_parts():
    """(file, quantity, material, settings, purpose) of the parts designed in this repository."""
    notes = {
        "00_abs_tolerance_test_coupon.stl": (1, "ASA / ABS (same spool as the parts)", "0.20 mm, 4 walls, 40 % infill, 0 supports",
                                             "PRINT FIRST: try inserts, 4 mm pins, 6 mm bushings and magnets, M2.5/M3/M5 screws and the Pi stand-off; measure 80.00 x 46.00 mm for shrink"),
        "08_raspberry_pi_2020_tray.stl": (1, "ASA / ABS", "0.20 mm, 3 walls, 25 % infill, 0 supports",
                                          "Raspberry Pi 3B+/4B/5 on one 2020 extrusion (58 x 49 mm pattern, M2.5 x 8 into the plastic)"),
    }
    names = sorted(p.name for p in (ROOT / "01_STLs_Print_Ready_V2").glob("*.stl"))
    missing = [n for n in names if n not in notes] + [n for n in notes if n not in names]
    if missing:
        raise SystemExit(f"build_bom.py: print manifest and 01_STLs_Print_Ready_V2/ disagree about {missing}")
    return [(name,) + notes[name] for name in names]


def upstream_parts():
    manifest = json.loads((TOOLS / "upstream_parts.json").read_text())
    rows = []
    for part in manifest["parts"]:
        commit = manifest["repositories"][part["repo"]]["commit"][:7]
        size = " x ".join(f"{v:g}" for v in part["bbox_mm"])
        rows.append((part["group"], Path(part["path"]).name, part["qty"], part["material"], f"{size} mm",
                     part["purpose"] + (f" - {part['note']}" if part["note"] else ""), f"{part['repo']} @ {commit}: {part['path']}"))
    return rows


def style_header(ws, row, columns, centred=()):
    for col in range(1, columns + 1):
        cell = ws.cell(row=row, column=col)
        cell.font = Font(name="Calibri", size=11, bold=True, color="FFFFFF")
        cell.fill = PatternFill("solid", fgColor=DARK)
        cell.border = BOX
        cell.alignment = Alignment(horizontal="center" if col in centred else "left", vertical="center")


def style_body(cell, horizontal="left"):
    cell.font = Font(name="Calibri", size=10.5, color=INK)
    cell.border = BOX
    cell.alignment = Alignment(horizontal=horizontal, vertical="center")


def workbook():
    wb = Workbook()
    ws = wb.active
    ws.title = "Master BOM (4-Head V2)"
    ws.merge_cells("A1:G1")
    ws["A1"] = "Voron 2.4 (300 mm bed, Vorlong +100y) + 4-Tool StealthChanger - Master Bill of Materials"
    ws["A1"].font = Font(name="Calibri", size=13, bold=True, color="FFFFFF")
    ws["A1"].fill = PatternFill("solid", fgColor=RED)
    ws["A1"].alignment = Alignment(horizontal="left", vertical="center")
    ws.row_dimensions[1].height = 28
    ws.append(["Category", "Component", "Specification / V2 Premortem Notes", "Qty", "Unit Cost", "Line Total", "Suggested Source"])
    style_header(ws, 2, 7, centred=(4, 5, 6))
    ws.row_dimensions[2].height = 22
    for category, component, spec, qty, unit, source in BOM:
        row = ws.max_row + 1
        ws.append([category, component, spec, qty, unit, f"=D{row}*E{row}", source])
        ws.row_dimensions[row].height = 20
        for col, align in zip(range(1, 8), ("left", "left", "left", "center", "right", "right", "left")):
            style_body(ws.cell(row=row, column=col), align)
        ws.cell(row=row, column=5).number_format = "$#,##0.00"
        ws.cell(row=row, column=6).number_format = "$#,##0.00"
    last = ws.max_row
    total = last + 1
    ws.merge_cells(f"A{total}:E{total}")
    ws[f"A{total}"] = "TOTAL ESTIMATED BUILD COST (4 TOOLHEADS)"
    ws[f"F{total}"] = f"=SUM(F3:F{last})"
    ws[f"G{total}"] = "Planning estimate; excludes Pi & display (owned)"
    for col in range(1, 8):
        cell = ws.cell(row=total, column=col)
        cell.font = Font(name="Calibri", size=11, bold=True, color=DARK)
        cell.fill = PatternFill("solid", fgColor=PALE)
        cell.border = BOX
    ws[f"F{total}"].number_format = "$#,##0.00"
    ws[f"F{total}"].alignment = Alignment(horizontal="right", vertical="center")
    ws.freeze_panes = "A3"
    ws.auto_filter.ref = f"A2:G{last}"
    for column, width in zip("ABCDEFG", (18, 44, 110, 7, 12, 13, 38)):
        ws.column_dimensions[column].width = width

    ws = wb.create_sheet("3D Print Manifest")
    ws.append(["STL Filename", "Qty to Print", "Material", "Slicer Settings", "Purpose"])
    style_header(ws, 1, 5)
    for row in own_parts():
        ws.append(list(row))
        for col in range(1, 6):
            style_body(ws.cell(row=ws.max_row, column=col))
    ws.freeze_panes = "A2"
    for column, width in zip("ABCDE", (36, 13, 34, 40, 110)):
        ws.column_dimensions[column].width = width

    ws = wb.create_sheet("Upstream Printed Parts")
    ws.append(["Group", "STL Filename", "Qty to Print", "Material", "Size as published", "Purpose", "Source (repository @ commit: path)"])
    style_header(ws, 1, 7)
    for row in upstream_parts():
        ws.append(list(row))
        for col in range(1, 8):
            style_body(ws.cell(row=ws.max_row, column=col))
    ws.freeze_panes = "A2"
    for column, width in zip("ABCDEFG", (22, 46, 13, 12, 22, 90, 120)):
        ws.column_dimensions[column].width = width
    return wb


def cells(wb):
    """Every cell value of a workbook, for comparing a fresh build with the file in the repository."""
    return {ws.title: [[c.value for c in row] for row in ws.iter_rows()] for ws in wb.worksheets}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    fresh = workbook()
    if args.check:
        stale = []
        if not CSV_PATH.exists() or CSV_PATH.read_bytes().decode() != csv_text():
            stale.append(CSV_PATH.name)
        if not XLSX_PATH.exists() or cells(load_workbook(XLSX_PATH)) != cells(fresh):
            stale.append(XLSX_PATH.name)
        for name in stale:
            print(f"STALE: {name} does not match 05_Tools/build_bom.py - run it")
        sys.exit(1 if stale else 0)
    CSV_PATH.write_bytes(csv_text().encode())
    fresh.save(XLSX_PATH)
    total = sum(qty * unit for _, _, _, qty, unit, _ in BOM)
    print(f"wrote {CSV_PATH.name} and {XLSX_PATH.name}: {len(BOM)} lines, estimated total ${total:,.2f}")
