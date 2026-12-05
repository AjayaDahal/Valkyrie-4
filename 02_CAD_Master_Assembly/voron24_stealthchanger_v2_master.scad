// Valkyrie-4 - Voron 2.4 R2 (300 mm bed) "Vorlong +100y" + 4-tool StealthChanger: machine layout.
//
// This file is the parametric SOURCE of the assembly model
//   voron24_stealthchanger_v2_complete_assembly.stl / .obj / .mtl
// (regenerate with: python3 02_CAD_Master_Assembly/src/build.py).
//
// It is a LAYOUT / ENVELOPE model: frame, tophat, door buffer, crossbar, bed and dock positions
// use the real dimensions cited below; tools, docks, gantry and electronics are simple boxes of
// the measured overall size. Print the real parts from the upstream repositories listed in
// 05_Tools/upstream_parts.json - nothing in this file is a printable part.
//
// Frame coordinates: X = 0 left outer face, Y = 0 FRONT outer face of the frame (the door
// buffer and crossbar sit in front of it at Y < 0), Z = 0 underside of the frame.
// Printer (Klipper) coordinates of the nozzle:  X = Xframe - bed_x0,  Y = Yframe - bed_y0,
// Z = Zframe - bed_top_z.

part = "all";       // "all", or one material group (see the list at the end) for export
$fn = 24;

// ---------------------------------------------------------------- frame -------------------
E = 20;                     // 2020 extrusion
// Voron 2.4 R2 300 mm: side/back panel 433 x 453 mm = frame - 27 mm -> 460 x 460 x 480 outside,
// i.e. 420 mm horizontals and 480 mm verticals.
// https://github.com/VoronDesign/Voron-2/blob/Voron2.4/Drawing_DXFs/Panels/300_Side_Panel.dxf
W = 460;
H = 480;
// Vorlong +100y: the six Y-direction frame extrusions grow 420 -> 520 mm, gantry 400 -> 500 mm,
// Y rails 350 -> 450 mm, A/B belts 1800 -> 2000 mm.
// https://github.com/DraftShift/StealthChanger/tree/main/UserMods/TheSin-/Vorlong_%2B100y
y_extension = 100;
D = 460 + y_extension;      // 560
// Extrusion tophat for a Voron 300: 4 x 200 mm verticals + 2 rings of horizontals.
// https://github.com/DraftShift/Docs/blob/main/docs/hardware/tophat.md
tophat_h = 200;

// ---------------------------------------------------------------- docks -------------------
// DraftShift Door Buffer, "Standard docks", Voron 300: 20 mm thick printed frame on the front
// face; its side pieces carry the 2020 crossbar in a notch at Z = 270..290 mm, X = 5..455 mm
// (measured on Left.stl / Right.stl, 450 mm crossbar).
// https://github.com/DraftShift/DoorBuffer/tree/main/STL/Stock%20Voron/Standard%20docks/300
buffer_t = 20;
crossbar_z = 270;
crossbar_len = 450;
// Anthead Modular Dock base is 59.7 mm wide ("standard" 60 mm dock); uprights are 143.8 mm.
// https://github.com/DraftShift/ModularDock/tree/main/STLs
dock_w = 60;
dock_upright_h = 143.8;
dock_xs = [95, 185, 275, 365];      // frame X of the 4 dock centres, 90 mm pitch
// The gantry needs about 20 mm at each end of the 420 mm front extrusion to pass the docks:
// https://github.com/DraftShift/StealthChanger/wiki/Docks
dock_side_clear = 20;

// ---------------------------------------------------------------- bed ---------------------
bed = 300;
bed_x0 = (W - bed) / 2;             // 80
// Bed mount slots of the Vorlong 300 deck panel are 124.5 mm and 244.5 mm from its notched
// (rear) edge, i.e. 145 mm and 265 mm from the rear outer face (300_+100y_Deck_Panel.dxf), so
// the bed centre is 205 mm from the rear face.  Confirm on the built frame.
bed_y0 = D - 205 - bed / 2;         // 205
bed_ext_x = [155, 305];             // bed extrusion centre lines (deck panel slots, 150 mm apart)
// SCHEMATIC: height of the print surface above the frame underside. Measure on the build.
bed_top_z = 45;

// ---------------------------------------------------------------- pose --------------------
// SCHEMATIC nozzle positions in printer coordinates.
park_y = -114;      // docked nozzle; DraftShift documentation example 10.8 minus the 125 mm of the Vorlong deck
park_z = 264;       // DraftShift dock_positions.md example for standard docks
active = [150, 150, 20];            // T0 on the shuttle
tool_w = 52; tool_d = 72; tool_h = 110;     // Anthead + Sherpa Mini + EBB36 envelope
nozzle_to_front = 36;               // nozzle to the front face of the tool
gantry_above_nozzle = 50;           // underside of the X beam above the nozzle

function fx(x) = x + bed_x0;
function fy(y) = y + bed_y0;
function fz(z) = z + bed_top_z;

module box(p0, p1) { translate(p0) cube([p1[0] - p0[0], p1[1] - p0[1], p1[2] - p0[2]]); }

// ---------------------------------------------------------------- groups ------------------
module frame_black() {
    for (x = [0, W - E], y = [0, D - E]) box([x, y, 0], [x + E, y + E, H]);             // 4 x 480
    for (z = [0, H - E], y = [0, D - E]) box([E, y, z], [W - E, y + E, z + E]);         // 4 x 420
    for (z = [0, H - E], x = [0, W - E]) box([x, E, z], [x + E, D - E, z + E]);         // 4 x 520
    for (x = bed_ext_x) box([x - E / 2, E, 0], [x + E / 2, D - E, E]);                  // 2 x 520 bed
    // tophat: 4 x 200 verticals, 4 x 420 + 4 x 520 horizontals
    for (x = [0, W - E], y = [0, D - E]) box([x, y, H], [x + E, y + E, H + tophat_h]);
    for (z = [H, H + tophat_h - E], y = [0, D - E]) box([E, y, z], [W - E, y + E, z + E]);
    for (z = [H, H + tophat_h - E], x = [0, W - E]) box([x, E, z], [x + E, D - E, z + E]);
    // dock crossbar, in the door-buffer plane IN FRONT of the frame
    box([(W - crossbar_len) / 2, -buffer_t, crossbar_z], [(W + crossbar_len) / 2, 0, crossbar_z + E]);
    // gantry: 2 x 500 mm Y extrusions and the X beam
    gz = fz(active[2]) + gantry_above_nozzle;
    for (x = [30, W - 50]) box([x, 30, gz], [x + E, D - 30, gz + E]);
    box([50, fy(active[1]) + 40, gz], [W - 50, fy(active[1]) + 60, gz + E]);
}

module printed_black() {
    // door buffer: 20 mm frame around the front opening, split around the crossbar
    box([0, -buffer_t, 0], [W, 0, E]);
    box([0, -buffer_t, H - E], [W, 0, H]);
    for (x = [0, W - E]) {
        box([x, -buffer_t, E], [x + E, 0, crossbar_z]);
        box([x, -buffer_t, crossbar_z + E], [x + E, 0, H - E]);
    }
    // StealthChanger shuttle on the X carriage
    gz = fz(active[2]) + gantry_above_nozzle;
    box([fx(active[0]) - 23, fy(active[1]) + 30, gz - 20], [fx(active[0]) + 23, fy(active[1]) + 40, gz + 38]);
    // umbilical plate (4 tools, Voron 300: 165 x 109 mm) at the rear top; SCHEMATIC position
    box([W / 2 - 82.5, D - 109, H], [W / 2 + 82.5, D, H + 30]);
}

module dock(x) {
    z0 = crossbar_z + E;
    for (s = [-1, 1]) box([x + s * dock_w / 2 - (s > 0 ? 14.8 : 0), 0, z0 + 12], [x + s * dock_w / 2 + (s < 0 ? 14.8 : 0), 28, z0 + 12 + dock_upright_h]);
    box([x - dock_w / 2, -buffer_t, crossbar_z - 4], [x + dock_w / 2, 28, z0 + 12]);        // bottom clamp
    box([x - dock_w / 2, 0, H - E - 14], [x + dock_w / 2, 28, H - E]);                      // top clamp
    box([x - dock_w / 2, 28, z0], [x + dock_w / 2, 62, z0 + 12]);                           // base under the nozzle
}

module tool_body(n) {   // n = nozzle position in frame coordinates
    box([n[0] - tool_w / 2, n[1] - nozzle_to_front, n[2] + 8], [n[0] + tool_w / 2, n[1] - nozzle_to_front + tool_d, n[2] + 8 + tool_h]);
}

module voron_red() {
    for (x = dock_xs) dock(x);
    for (i = [1 : 3]) tool_body([dock_xs[i], fy(park_y), fz(park_z)]);
    tool_body([fx(active[0]), fy(active[1]), fz(active[2])]);
    // Raspberry Pi tray (08_raspberry_pi_2020_tray.stl, 116 x 62 x 4) under a bed extrusion
    box([bed_ext_x[0] - 31, 60, -4], [bed_ext_x[0] + 31, 176, 0]);
}

module metal_silver() {
    box([bed_x0, bed_y0, bed_top_z - 10], [bed_x0 + bed, bed_y0 + bed, bed_top_z - 2]);    // 8 mm plate
    // Z rails MGN9 350 mm on the verticals, Y rails MGN9 450 mm, X rail MGN12 350 mm
    for (x = [E, W - E - 9], y = [E + 6, D - E - 15]) box([x, y, 70], [x + 9, y + 9, 420]);
    gz = fz(active[2]) + gantry_above_nozzle;
    for (x = [34, W - 46]) box([x, 55, gz + E], [x + 12, 505, gz + E + 8]);
    box([55, fy(active[1]) + 32, gz + 4], [405, fy(active[1]) + 40, gz + 16]);
    // LRS-350-24 (215 x 115 x 30) in the electronics bay
    box([W - 20 - 115, 250, -40], [W - 20, 465, -10]);
    // heat sinks of the 4 hotends
    for (i = [1 : 3]) box([dock_xs[i] - 11, fy(park_y) - 11, fz(park_z) + 8], [dock_xs[i] + 11, fy(park_y) + 11, fz(park_z) + 34]);
    box([fx(active[0]) - 11, fy(active[1]) - 11, fz(active[2]) + 8], [fx(active[0]) + 11, fy(active[1]) + 11, fz(active[2]) + 34]);
}

module bed_pei() {
    box([bed_x0, bed_y0, bed_top_z - 2], [bed_x0 + bed, bed_y0 + bed, bed_top_z]);
}

module pcb_green() {
    // EBB36 on the back of every extruder motor (51.5 x 37 mm board)
    for (i = [1 : 3]) box([dock_xs[i] - 18.5, fy(park_y) + 30, fz(park_z) + 80], [dock_xs[i] + 18.5, fy(park_y) + 33, fz(park_z) + 131.5]);
    box([fx(active[0]) - 18.5, fy(active[1]) + 30, fz(active[2]) + 80], [fx(active[0]) + 18.5, fy(active[1]) + 33, fz(active[2]) + 131.5]);
    // Raspberry Pi on its tray, Octopus V1.1 (160 x 100 mm) in the electronics bay
    box([bed_ext_x[0] - 28, 75.5, -12], [bed_ext_x[0] + 28, 160.5, -10]);
    box([40, 260, -14], [140, 420, -12]);
}

module brass() {
    for (i = [1 : 3]) translate([dock_xs[i], fy(park_y), fz(park_z)]) cylinder(d1 = 1.5, d2 = 7, h = 8);
    translate([fx(active[0]), fy(active[1]), fz(active[2])]) cylinder(d1 = 1.5, d2 = 7, h = 8);
}

function unit(v) = v / norm(v);
function tangent(p, i) = unit(p[min(i + 1, len(p) - 1)] - p[max(i - 1, 0)]);

// One polyhedron per tube (a swept hexagon): no CSG between segments, so the export is repeatable.
module tube(points, d = 6, sides = 6) {
    n = len(points);
    rings = [for (i = [0 : n - 1]) let (t = tangent(points, i), u = unit(cross(t, [1, 0, 0])), w = cross(t, u))
             for (k = [0 : sides - 1]) points[i] + d / 2 * (cos(360 * k / sides) * u + sin(360 * k / sides) * w)];
    walls = [for (i = [0 : n - 2], k = [0 : sides - 1]) let (a = i * sides + k, b = i * sides + (k + 1) % sides)
             each [[a, b + sides, b], [a, a + sides, b + sides]]];
    caps = [[for (k = [0 : sides - 1]) k], [for (k = [sides - 1 : -1 : 0]) (n - 1) * sides + k]];
    polyhedron(rings, concat(walls, caps));
}

module umbilical(n, x_exit) {   // from the top of a tool to the umbilical plate, as one arc
    top = [n[0], n[1] + 20, n[2] + 8 + tool_h];
    exit = [x_exit, D - 55, H + 30];
    apex = H + tophat_h - 40;
    tube([for (t = [0 : 0.1 : 1.001])
        [top[0] + (exit[0] - top[0]) * t, top[1] + (exit[1] - top[1]) * t,
         top[2] + (exit[2] - top[2]) * t + (apex - max(top[2], exit[2])) * 4 * t * (1 - t)]]);
}

module umbilical_dark() {
    for (i = [1 : 3]) umbilical([dock_xs[i], fy(park_y), fz(park_z)], W / 2 - 60 + 40 * i);
    umbilical([fx(active[0]), fy(active[1]), fz(active[2])], W / 2 - 60);
}

// ---------------------------------------------------------------- output ------------------
groups = ["frame_black", "printed_black", "voron_red", "metal_silver", "bed_pei", "pcb_green", "brass", "umbilical_dark"];
module group(name) {
    if (name == "frame_black") frame_black();
    if (name == "printed_black") printed_black();
    if (name == "voron_red") voron_red();
    if (name == "metal_silver") metal_silver();
    if (name == "bed_pei") bed_pei();
    if (name == "pcb_green") pcb_green();
    if (name == "brass") brass();
    if (name == "umbilical_dark") umbilical_dark();
}
palette = [[0.10, 0.11, 0.13], [0.16, 0.17, 0.20], [0.82, 0.14, 0.16], [0.75, 0.77, 0.80],
           [0.18, 0.20, 0.23], [0.12, 0.48, 0.22], [0.85, 0.68, 0.22], [0.25, 0.27, 0.30]];

// layout rules that must hold; the build stops here if a parameter change breaks one
assert(dock_xs[0] - dock_w / 2 >= E + dock_side_clear, "left dock is inside the idler clearance");
assert(dock_xs[3] + dock_w / 2 <= W - E - dock_side_clear, "right dock is inside the idler clearance");
for (i = [0 : 2]) assert(dock_xs[i + 1] - dock_xs[i] >= dock_w, "docks overlap");
assert(tophat_h >= 200, "tophat lower than the DraftShift extrusion tophat for a Voron 300");
assert(fy(park_y) - nozzle_to_front + tool_d <= bed_y0, "docked tools reach over the bed");

if (part == "all") {
    for (i = [0 : len(groups) - 1]) color(palette[i]) group(groups[i]);
} else {
    assert(len(search([part], groups)) == 1 && search([part], groups)[0] != [], str("unknown part: ", part));
    group(part);
}
