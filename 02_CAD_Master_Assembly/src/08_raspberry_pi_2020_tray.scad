// 08_raspberry_pi_2020_tray - carries a Raspberry Pi 3B+ / 4B / 5 on one 2020 extrusion
// (for example under a bed extrusion in the electronics bay).
//
//   - 4 stand-offs on the 58 x 49 mm Raspberry Pi pattern, 6 mm tall (room for the SD card and
//     the solder side), 6 mm top diameter (the board's keep-out circle), 2.2 mm pilot for an
//     M2.5 x 8 screw driven straight into the plastic.
//   - 2 x M5 clearance holes on the centre line, OUTSIDE the board outline, so the tray can be
//     bolted to (or removed from) the extrusion with the Pi in place.
//   - SD-card end of the board is at X = end_tab; USB / Ethernet end points to +X.
//
// Print flat as modelled (stand-offs up), 0.2 mm layers, 3 walls, 25 % infill, no supports.
include <hardware.scad>

$fn = 96;
plate_t = 4;
standoff_h = 6;
end_tab = 15.5;                 // tray length beyond each short edge of the board
side_margin = 3;                // tray width beyond each long edge of the board
corner_r = 3;
m5_edge = 7;                    // M5 hole centre from the tray end
boss_base_d = 9;                // cone foot of each stand-off
boss_cone_h = 2;
pilot_depth = 8.5;
vent_l = 46; vent_w = 28; vent_r = 4;

L = pi_board_l + 2 * end_tab;   // 116
W = pi_board_w + 2 * side_margin;   // 62
board_x0 = end_tab;
board_y0 = side_margin;

function pi_holes() = [for (i = [0, 1], j = [0, 1])
    [board_x0 + pi_hole_inset + i * pi_hole_dx, board_y0 + pi_hole_inset + j * pi_hole_dy]];
function m5_holes() = [[m5_edge, W / 2], [L - m5_edge, W / 2]];

module rounded_rect(l, w, r) {
    translate([r, r]) offset(r = r) square([l - 2 * r, w - 2 * r]);
}

difference() {
    union() {
        linear_extrude(height = plate_t) difference() {
            rounded_rect(L, W, corner_r);
            translate([board_x0 + (pi_board_l - vent_l) / 2, (W - vent_w) / 2]) rounded_rect(vent_l, vent_w, vent_r);
        }
        for (p = pi_holes()) translate([p[0], p[1], plate_t]) {
            cylinder(d1 = boss_base_d, d2 = pi_hole_keepout_d, h = boss_cone_h);
            cylinder(d = pi_hole_keepout_d, h = standoff_h);
        }
    }
    for (p = pi_holes()) translate([p[0], p[1], plate_t + standoff_h - pilot_depth])
        cylinder(d = m25_pilot, h = pilot_depth + 1);
    for (p = m5_holes()) translate([p[0], p[1], -1]) cylinder(d = m5_clear, h = plate_t + 2);
}
