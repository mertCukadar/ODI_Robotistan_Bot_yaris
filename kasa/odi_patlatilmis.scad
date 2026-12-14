// Odi patlatilmis gorunum (video icin). Olculer odi_kasa.scad'dan gelir.
//   openscad -D ex=0.7 -o kare.png --camera=... odi_patlatilmis.scad
// ex: 0 = monteli, 1 = tamamen acilmis
use <odi_kasa.scad>

ex = 0.0;
$fn = 40;

// odi_kasa.scad ile ayni olculer (use, degiskenleri disari vermez)
wall = 2.4; in_w = 86; W = in_w + 2*wall; H = 100.8; D = 90; tilt = 15;
pb_w = 70; pb_h = 90; pb_t = 1.1; pb_z0 = 5;
uno_l = 68.58; uno_s = 53.34; uno_t = 1.6; uno_y = 5;
pb_y = uno_y + 10.6; uno_z0 = pb_z0 + pb_h - uno_s;
tft_w = 77.3; tft_h = 43; aa_w = 48.96; aa_h = 36.72; aa_shift = 4.85;
pcb_u = 2.5; win_u = pcb_u - aa_shift; pcb_v = 66.3; boss_h = 6.5;

function e(a, b) = max(0, min(1, (ex - a) / (b - a)));   // asamali acilma
function sm(x) = x * x * (3 - 2 * x);

PETG = [0.55, 0.57, 0.6];
module face_frame() { translate([0, D, 0]) rotate([tilt, 0, 0]) children(); }

module tft() {
  face_frame() translate([0, -wall - boss_h, 0]) {
    color([0.75, 0.1, 0.12]) translate([pcb_u - tft_w/2, -1.6, pcb_v - tft_h/2]) cube([tft_w, 1.6, tft_h]);
    color([0.03, 0.03, 0.05]) translate([win_u - aa_w/2 - 2, 0, pcb_v - aa_h/2 - 2]) cube([aa_w + 4, 2.2, aa_h + 4]);
    // ekrandaki Odi yuzu
    color([0, 1, 1]) for (s = [-1, 1]) translate([win_u + s*9 - 4, 2.2, pcb_v + 2]) cube([8, 0.3, 10]);
    color([1, 1, 1]) translate([win_u - 4, 2.2, pcb_v - 9]) cube([8, 0.3, 1.6]);
    color([0.1, 0.1, 0.1]) translate([pcb_u + tft_w/2 - 4, -12, pcb_v - tft_h/2 + 2]) cube([2.5, 10.4, tft_h - 4]);  // pin basligi
  }
}

module perfboard() {
  translate([-pb_w/2, pb_y, pb_z0]) {
    color([0.1, 0.45, 0.2]) cube([pb_w, pb_t, pb_h]);
    color([0.92, 0.92, 0.9]) translate([6, pb_t, 6]) cube([15, 8, 25]);        // DHT22
    color([0.35, 0.2, 0.55]) translate([28, pb_t, 8]) cube([16, 3, 21]);      // CCS811
    color([0.08, 0.08, 0.08]) translate([56, pb_t, 18]) rotate([-90, 0, 0]) cylinder(d = 12, h = 9);  // buzzer
    color([0.15, 0.15, 0.15]) for (z = [44, 84]) translate([2, -2.6, z]) cube([66, 2.6, 2.5]);         // UNO soketleri
  }
}

module uno() {
  translate([-uno_l/2, uno_y, uno_z0]) {
    color([0.08, 0.3, 0.6]) cube([uno_l, uno_t, uno_s]);
    color([0.12, 0.12, 0.12]) translate([20, uno_t, 20]) cube([14, 1.4, 14]);  // QRB2210
    color([0.12, 0.12, 0.12]) translate([40, uno_t, 24]) cube([9, 1.2, 9]);    // STM32
    color([0.75, 0.75, 0.75]) translate([uno_l - 1, -3.5, 20]) cube([7, 3.5, 9]);  // USB-C
  }
}

e_shell = sm(e(0.0, 0.55));
e_tft = sm(e(0.15, 0.7));
e_uno = sm(e(0.35, 0.85));
e_cov = sm(e(0.3, 1.0));

translate([0, 115 * e_shell, 0]) color(PETG) shell();
translate([0, 12 * e_tft, 22 * e_tft]) tft();
perfboard();
translate([0, -26 * e_uno, 0]) uno();
translate([0, -60 * e_cov, 0]) color([0.42, 0.44, 0.47]) cover();
