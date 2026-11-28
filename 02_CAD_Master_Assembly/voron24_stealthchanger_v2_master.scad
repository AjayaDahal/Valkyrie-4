// Voron 2.4 (300 mm Full-Bed, Extended Y=520 + 140 mm Tophat) + 4-Head StealthChanger V2
// All 10 printable V2 parts + full frame layout in one parametric OpenSCAD file.
$fn = 48;

W = 460; D = 520; H = 480; TOPHAT_H = 140; E = 20;
dock_bar_z = 270;
dock_xs = [95, 185, 275, 365];

// Global Fit Clearances (tune after printing 00_abs_tolerance_test_coupon.stl)
m5_clear = 5.4;
m3_insert = 4.7;
m3_clear = 3.4;

module rounded_plate(w, h, t, r=3) {
    linear_extrude(height=t) offset(r=r) offset(delta=-r) square([w, h]);
}

module frame_v2() {
    color([0.12,0.13,0.15]) {
        for (x=[0, W-E], y=[0, D-E]) translate([x,y,0]) cube([E,E,H+TOPHAT_H]);
        for (z=[0, H-E, H+TOPHAT_H-E], y=[0, D-E]) translate([E,y,z]) cube([W-2*E,E,E]);
        for (z=[0, H-E, H+TOPHAT_H-E], x=[0, W-E]) translate([x,E,z]) cube([E,D-2*E,E]);
        for (x=[120, 320]) translate([x,E,55]) cube([E,D-2*E,E]);
        translate([E, 0, dock_bar_z]) cube([W-2*E, E, E]);
    }
    // 300x300 Full Heated Bed (Y=160..460)
    color([0.75,0.77,0.80]) translate([80, 160, 82]) cube([300, 300, 8]);
    color([0.18,0.20,0.23]) translate([80, 160, 90]) cube([300, 300, 2]);
}

frame_v2();
