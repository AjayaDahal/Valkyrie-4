// 00_abs_tolerance_test_coupon - PRINT FIRST, in the same ASA / ABS as the structural parts.
//
// The coupon repeats the fits that the real parts of this build use, so they can be tried with
// the real hardware before 4 backplates, 4 docks and a shuttle are printed:
//   row 1  M3 heat-set bores (blind, 6 mm)      4.5 4.6 [4.7] 4.8 4.9   <- 4.7 is what every
//          Voron / DraftShift part uses
//   row 2  D4 dowel-pin bores (through)          3.9 [4.0] 4.1 4.2
//          6 x 3 mm magnet pockets (blind 3.1)   [6.0] 6.1 6.2
//   row 3  6 mm bushing bores (through)          5.9 [6.0] 6.1 6.2
//          M5 clearance (through)                5.3 [5.5]
//   row 4  M2.5 thread-forming pilots (blind 7)  2.0 [2.2] 2.4      (Raspberry Pi tray)
//          M3 clearance (through)                [3.4]
//          one stand-off exactly as on the Raspberry Pi tray (6 mm diameter, 6 mm tall, 2.2 mm
//          pilot): drive an M2.5 x 8 screw into it and check that it does not split
//   end    one horizontal 4.7 mm insert bore in the +X end face (inserts that are printed lying
//          down, as in the dock frame uprights)
// Sizes grow from the chamfered corner (X = 0, Y = 0) towards +X.  [ ] marks the nominal size.
// The outline is exactly 80.00 x 46.00 mm: measure it to get the shrink of your filament.
//
// Print flat as modelled (holes vertical), 0.2 mm layers, 4 walls, 40 % infill, no supports.
include <hardware.scad>

$fn = 64;
L = 80; W = 46; T = 9;
corner_r = 3;
mark = 6;                       // chamfer that marks the X = 0, Y = 0 corner

row1_y = 7;   row2_y = 18;   row3_y = 29.5;   row4_y = 39.5;

insert_d = [4.5, 4.6, m3_insert_bore, 4.8, 4.9];   insert_x = [9, 21, 33, 45, 57];
pin_d    = [3.9, sc_pin_d, 4.1, 4.2];              pin_x    = [9, 19, 29, 39];
magnet_d = [sc_magnet_d, 6.1, 6.2];                magnet_x = [49, 58, 67];
bush_d   = [5.9, sc_bushing_od, 6.1, 6.2];         bush_x   = [10, 22, 34, 46];
m5_d     = [5.3, m5_clear];                        m5_x     = [59, 71];
m25_d    = [2.0, m25_pilot, 2.4];                  m25_x    = [9, 17, 25];
m3c_x    = 35;
standoff_x = 60;                // replica of the tray stand-off, same numbers as 08_raspberry_pi_2020_tray.scad
standoff_h = 6; standoff_base_d = 9; standoff_cone_h = 2; standoff_pilot_depth = 8.5;
m25_depth = 7;
magnet_pocket = sc_magnet_h + 0.1;
side_bore_y = 12.5;             // between rows 1 and 2, 3.9 mm clear of the last magnet pocket
side_bore_z = T / 2;
side_bore_depth = 6;

module outline() {
    difference() {
        translate([corner_r, corner_r]) offset(r = corner_r) square([L - 2 * corner_r, W - 2 * corner_r]);
        polygon([[-1, -1], [mark, -1], [-1, mark]]);
    }
}

module through(d, x, y) { translate([x, y, -1]) cylinder(d = d, h = T + 2); }
module blind(d, x, y, depth) { translate([x, y, T - depth]) cylinder(d = d, h = depth + 1); }

difference() {
    union() {
        linear_extrude(height = T) outline();
        translate([standoff_x, row4_y, T]) {
            cylinder(d1 = standoff_base_d, d2 = pi_hole_keepout_d, h = standoff_cone_h);
            cylinder(d = pi_hole_keepout_d, h = standoff_h);
        }
    }
    translate([standoff_x, row4_y, T + standoff_h - standoff_pilot_depth]) cylinder(d = m25_pilot, h = standoff_pilot_depth + 1);
    for (i = [0 : len(insert_d) - 1]) blind(insert_d[i], insert_x[i], row1_y, m3_insert_depth);
    for (i = [0 : len(pin_d) - 1])    through(pin_d[i], pin_x[i], row2_y);
    for (i = [0 : len(magnet_d) - 1]) blind(magnet_d[i], magnet_x[i], row2_y, magnet_pocket);
    for (i = [0 : len(bush_d) - 1])   through(bush_d[i], bush_x[i], row3_y);
    for (i = [0 : len(m5_d) - 1])     through(m5_d[i], m5_x[i], row3_y);
    for (i = [0 : len(m25_d) - 1])    blind(m25_d[i], m25_x[i], row4_y, m25_depth);
    through(m3_clear, m3c_x, row4_y);
    // horizontal insert bore, open on the +X end face
    translate([L - side_bore_depth, side_bore_y, side_bore_z]) rotate([0, 90, 0])
        cylinder(d = m3_insert_bore, h = side_bore_depth + 1);
}
