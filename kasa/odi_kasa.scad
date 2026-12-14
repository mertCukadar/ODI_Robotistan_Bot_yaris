// Odi kasasi v1 - egik onlu kutu, arkadan takilan kizakli kapak.
// Eksenler: y arkadan one, z yukari; onden bakinca +x SOLDA kalir. Butun olculer mm.
// Uretim:  openscad -D part="\"shell\"" -D pin_side="\"left\"" -o govde_pin_sol.stl odi_kasa.scad
// part: "shell" (govde), "cover" (arka kapak + kizak), "assembly" (kontrol icin hayaletli montaj)

part = "assembly";
pin_side = "left";     // ekranin 14 pinli ucu goruntu duz dururken solda mi sagda mi
for_print = false;     // true: parcayi baski yonune cevirir

$fn = 40;
eps = 0.01;

// ---------- ana olculer ----------
wall = 2.4;
in_w = 86;                       // ic genislik
W = in_w + 2*wall;               // 90.8
H = 100.8;                       // dis yukseklik
D = 90;                          // tabanda derinlik (kapak flansi haric)
tilt = 15;                       // on yuzun geriye yatikligi
t = tan(tilt);
Dtop = D - H*t;                  // ust kenarda derinlik (~63)
hw = W/2; ihw = in_w/2;          // 45.4 / 43

// ---------- elektronik (kapagin ic yuzu y=0) ----------
pb_w = 70; pb_h = 90; pb_t = 1.1;           // delikli plaket
pb_z0 = 5;                                    // plaketin alt kenari
uno_l = 68.58; uno_s = 53.34; uno_t = 1.6;
uno_y = 5;                                    // UNO alt yuzu (kapaktan)
pb_y = uno_y + 10.6;                          // plaket alt yuzu (15.6)
stack_top = uno_y + 32*1.1;                   // en yuksek parca +%10 (40.2)
uno_z0 = pb_z0 + pb_h - uno_s;                // UNO ustte (41.66..95), sensorler altta
usb_z = [56, 85];                             // USB-C icin genis yarik (+x yani sag yan)
usb_ymax = 20;

// ---------- kizak (rail) ----------
clr = 0.6;                                    // plaket kenari bosluk
spine_x0 = pb_w/2 + clr;                      // 35.6
rail_x1 = 38;
lip_in = 34.0;                                // dudaklar plaketin ustune 1 mm biner
front_lip = [pb_y + pb_t + 0.4, pb_y + pb_t + 3.8];   // 17.1..20.5
back_lip  = [pb_y - 4.6, pb_y - 0.4];                  // 11.0..15.2 (yalniz sensor bolgesinde)
rail_ymax = front_lip[1];

// ---------- ekran (LCDWiki MSP2402 + kullanici olcumu) ----------
tft_w = 77.3; tft_h = 43;
hole_dx = 67.26; hole_dz = 36.72;             // delik merkezleri (ic kenar 64.1 x 33.5 + 3.2)
aa_w = 48.96; aa_h = 36.72; aa_shift = 4.85;  // aktif alan pinlerden uzaga kayik
win_w = aa_w + 1.2; win_h = aa_h + 1.2;
pin_dir = pin_side == "left" ? 1 : -1;       // onden bakinca sol = +x (model y'nin onune bakar)
pcb_u = 2.5 * pin_dir;                        // PCB pin tarafina kaydirilir, pencere ortaya yakin kalir
win_u = pcb_u - aa_shift * pin_dir;
pcb_v = 66.3;                                 // PCB merkezinin on yuzde (egik) yuksekligi
boss_h = 6.5; boss_d = 6; pilot = 2.1;       // M2.5x8 kendinden kilavuzlu
tft_depth = 41;                               // pin + dupont + kablo kivrimi

// ---------- isik sensoru ----------
ls_y = 50; ls_pocket = [9.0, 15.0, 1.2];

// on yuz koordinat sistemi: x=u, z=yuz boyunca yukari, -y = iceri
module face_frame() { translate([0, D, 0]) rotate([tilt, 0, 0]) children(); }

module side_profile(inset) {
  // y-z kesiti; inset>0 ic bosluk
  if (inset == 0)
    polygon([[0,0],[D,0],[Dtop,H],[0,H]]);
  else
    polygon([[-1,inset],[D - inset*t - inset/cos(tilt), inset],
             [D - (H-inset)*t - inset/cos(tilt), H-inset],[-1, H-inset]]);
}

module prism(xw, inset) {
  translate([-xw/2, 0, 0]) rotate([90,0,90]) linear_extrude(xw) side_profile(inset);
}

module shell() {
  difference() {
    union() {
      difference() { prism(W, 0); prism(in_w, wall); }
      face_frame() for (su=[-1,1], sv=[-1,1])
        translate([pcb_u + su*hole_dx/2, -wall + eps, pcb_v + sv*hole_dz/2])
          rotate([90,0,0]) cylinder(d=boss_d, h=boss_h);
      // isik sensoru cebinin cevresinde kalinlik
    }
    // ekran penceresi, disa 1 mm pah
    face_frame() translate([win_u, 0, pcb_v]) hull() {
      translate([0, 0.5, 0]) cube([win_w + 2.2, 0.01, win_h + 2.2], center=true);
      translate([0, -1.1, 0]) cube([win_w, 0.01, win_h], center=true);
      translate([0, -wall - 1, 0]) cube([win_w, 0.01, win_h], center=true);
    }
    // vida pilot delikleri (on yuze ulasmaz)
    face_frame() for (su=[-1,1], sv=[-1,1])
      translate([pcb_u + su*hole_dx/2, -wall - boss_h - eps, pcb_v + sv*hole_dz/2])
        rotate([-90,0,0]) cylinder(d=pilot, h=boss_h + 1.2);
    // USB-C: arkaya acik genis yarik, iki yanda da (plaketin yonu degisse de uyar)
    for (s = [-1, 1]) translate([s > 0 ? ihw - 1 : -hw - 1, -1, usb_z[0]]) cube([wall + 2, usb_ymax + 1, usb_z[1] - usb_z[0]]);
    // isik sensoru: icte yapistirma cebi + ustte pencere (goz yeri belirsiz, uzun pencere)
    translate([-ls_pocket[0]/2, ls_y - ls_pocket[1]/2, H - wall - 0.01]) cube([ls_pocket[0], ls_pocket[1], ls_pocket[2]]);
    translate([-2.5, ls_y - 5, H - wall - 1]) cube([5, 10, wall + 2]);
    // taban izgarasi (sensorlerin altindan hava girer)
    for (x = [-27.5 : 5 : 27.5]) translate([x - 1, 12, -1]) cube([2, 28, wall + 2]);
    // yan izgaralar: altta giris, ustte cikis
    for (s = [-1, 1]) {
      for (z = [10 : 5 : 35]) translate([s > 0 ? ihw - 1 : -hw - 1, 14, z]) cube([wall + 2, 26, 2]);
      for (z = [60 : 5 : 80]) translate([s > 0 ? ihw - 1 : -hw - 1, 24, z]) cube([wall + 2, 20, 2]);
      // kapak tirnaklarinin pencereleri
      for (zc = snap_z) translate([s > 0 ? ihw - 1 : -hw - 1, 6.5, zc - 5.5]) cube([wall + 2, 4, 11]);
    }
    // ust izgara (UNO Q'nun sicak havasi)
    for (y = [8 : 5 : 33]) translate([-25, y, H - wall - 1]) cube([50, 2, wall + 2]);
  }
}

snap_z = [23.5, 91.5];

// ---------- arka kapak ----------
lip_t = 1.6; lip_d = 12; lip_c = 0.25;
module snap_arm_bump(s) {
  // s=+1 sag, -1 sol; dis yuzde rampa (iceri girerken kayar) + tutma basamagi
  x0 = s * (ihw - lip_c);
  for (zc = snap_z)
    translate([x0, 0, zc - 4.5]) linear_extrude(9)
      polygon(s > 0 ? [[0,7],[0.9,7],[0.9,8.5],[0,10.4]] : [[0,7],[-0.9,7],[-0.9,8.5],[0,10.4]]);
}

module cover() {
  lx = ihw - lip_c;          // dudak dis yuzu
  difference() {
    union() {
      translate([-hw, -wall, 0]) cube([W, wall, H]);                                   // flans/plaka
      for (s = [-1, 1]) translate([s > 0 ? lx - lip_t : -lx, 0, wall + lip_c]) cube([lip_t, lip_d, H - 2*wall - 2*lip_c]);
      translate([-lx, 0, wall + lip_c]) cube([2*lx, 6, lip_t]);                         // alt dudak
      snap_arm_bump(1); snap_arm_bump(-1);
      // kizaklar
      for (s = [-1, 1]) mirror([s < 0 ? 1 : 0, 0, 0]) {
        translate([spine_x0, 0, wall + lip_c]) cube([rail_x1 - spine_x0, rail_ymax, H - 2*wall - lip_c - 2]);      // sirt
        translate([lip_in, front_lip[0], wall + lip_c]) cube([rail_x1 - lip_in, front_lip[1] - front_lip[0], H - 2*wall - lip_c - 2]);
        translate([lip_in, back_lip[0], wall + lip_c]) cube([rail_x1 - lip_in, back_lip[1] - back_lip[0], uno_z0 - 2 - wall]);
        translate([lip_in - 1, 0, wall + lip_c]) cube([rail_x1 - lip_in + 1, rail_ymax, pb_z0 - wall - lip_c]);   // alt dayanak
        translate([31.5, 0, 62]) cube([2, uno_y - 0.2, 8]);                                                      // UNO arka destegi
      }
    }
    // tirnak kollarini serbest birak (U yarik)
    for (s = [-1, 1], zc = snap_z)
      translate([s > 0 ? lx - lip_t - 1 : -lx - 1, 3, 0]) {
        translate([0, 0, zc - 5.5]) cube([lip_t + 2, lip_d, 1]);
        translate([0, 0, zc + 4.5]) cube([lip_t + 2, lip_d, 1]);
      }
    // USB yariklari (dudak + sag kizak sirti)
    for (s = [-1, 1]) mirror([s < 0 ? 1 : 0, 0, 0])
      translate([spine_x0 - 0.5, -1, usb_z[0]]) cube([hw, 15.5, usb_z[1] - usb_z[0]]);
    // havalandirma
    for (z = [for (a = [10 : 5 : 35]) a, for (b = [50 : 5 : 90]) b]) translate([-28, -wall - 1, z]) cube([56, wall + 2, 2]);
  }
}

// ---------- kontrol icin hayaletler ----------
module ghosts() {
  color("green", 0.5) translate([-pb_w/2, pb_y, pb_z0]) cube([pb_w, pb_t, pb_h]);
  color("blue", 0.5) translate([-uno_l/2, uno_y, uno_z0]) cube([uno_l, uno_t, uno_s]);
  color("yellow", 0.25) translate([-pb_w/2 + 2, pb_y + pb_t, pb_z0 + 2]) cube([pb_w - 4, stack_top - pb_y - pb_t, pb_h - 4]);
  color("gray", 0.6) translate([uno_l/2 - 1, uno_y + uno_t, 62]) cube([7, 3.5, 9]);     // USB-C
  color("red", 0.5) face_frame() {
    translate([pcb_u - tft_w/2, -wall - boss_h - 1.6, pcb_v - tft_h/2]) cube([tft_w, 1.6, tft_h]);
    translate([pcb_u + pin_dir*(tft_w/2 - 2.5) - 1.5, -tft_depth, pcb_v - tft_h/2]) cube([3, tft_depth - wall - boss_h, tft_h]);
  }
}

module place_print_shell() { rotate([-90,0,0]) rotate([-tilt,0,0]) translate([0,-D,0]) children(); }
module place_print_cover() { rotate([90,0,0]) translate([0, wall, 0]) children(); }

if (part == "shell") { if (for_print) place_print_shell() shell(); else shell(); }
else if (part == "cover") { if (for_print) place_print_cover() cover(); else cover(); }
else if (part == "ghosts") ghosts();
// cakisma kontrolu: bos cikmali
else if (part == "check_shell") intersection() { shell(); ghosts(); }
else if (part == "check_cover") intersection() { cover(); ghosts(); }
else if (part == "check_fit") intersection() { shell(); cover(); }
else if (part == "assembly") { color("silver", 0.35) shell(); color("orange") cover(); ghosts(); }
