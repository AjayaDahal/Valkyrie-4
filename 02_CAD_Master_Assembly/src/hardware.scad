// Valkyrie-4 - purchased-hardware dimensions used by the parametric sources.
// Every number below was checked against the cited primary source on 2026-12-04.
// 05_Tools/gate.py re-measures the exported STLs against the same numbers.

// ---- 2020 aluminium extrusion (Voron 2.4 frame, Misumi HFSB5-2020) --------------------------
// Slot centre line is 10 mm from either edge of the 20 mm face.
ext = 20;
ext_slot_cl = 10;

// ---- Screws ---------------------------------------------------------------------------------
// ISO 273 clearance holes, medium series: M3 -> 3.4, M5 -> 5.5.
// The DraftShift parts use the same 3.4 mm for M3 (measured 3.3-3.5 in Anthead/Base.stl,
// https://github.com/DraftShift/ModularDock/blob/597fad3/STLs/Anthead/Base.stl).
m3_clear = 3.4;
m5_clear = 5.5;
// ISO 7380 M5 button head: head diameter 9.5 mm, head height 2.75 mm.
m5_bhcs_head_d = 9.5;
m5_bhcs_head_h = 2.75;

// ---- Heat-set insert, Voron-standard short insert M3 x OD 5.0 x L 4.0 --------------------------
// "All parts (screws, magnets, etc) are Voron, and Voron Tap standards":
// https://github.com/DraftShift/StealthChanger/wiki/Bill-of-Materials
// Bore measured at 4.7 mm in the published parts DraftShift/ModularDock Frame/Left.stl and
// Anthead/Back.stl, and DraftShift/DoorBuffer .../300/Top.stl (trimesh circle fit, 2026-12-04).
m3_insert_bore = 4.7;
m3_insert_depth = 6.0;      // 4 mm insert + 2 mm melt relief

// ---- StealthChanger V1.1 hardware (https://github.com/DraftShift/StealthChanger/wiki/Bill-of-Materials)
sc_pin_d = 4.0;             // backplate: 3x D4 x 12 mm dowel pin, rounded end
sc_bushing_od = 6.0;        // shuttle: 3x 4 x 6 x 6 mm brass bushing (ID x OD x L)
sc_magnet_d = 6.0;          // 6 x 3 mm N52 magnet (shuttle 3x, backplate 1x, dock base 2x)
sc_magnet_h = 3.0;

// ---- Raspberry Pi 3B+/4B/5 --------------------------------------------------------------------
// https://datasheets.raspberrypi.com/rpi5/raspberry-pi-5-mechanical-drawing.pdf
// (same board outline and hole pattern as the Pi 3B+/4B):
// board 85 x 56 mm, 4 holes D2.7 (M2.5) on a 58 x 49 mm rectangle, 3.5 mm in from two edges,
// 6 mm component keep-out circle around each hole.
pi_board_l = 85;
pi_board_w = 56;
pi_hole_dx = 58;
pi_hole_dy = 49;
pi_hole_inset = 3.5;
pi_hole_keepout_d = 6.0;
// M2.5 machine screw formed straight into ASA/ABS: pilot 2.2 mm (print the coupon to confirm).
m25_pilot = 2.2;
