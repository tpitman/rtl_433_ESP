"""JLCPCB fabrication outputs from the built board: build/fab/. Run by build_all.sh after the gate passes (python3 fab.py).

  TPMS_Board_gerbers.zip   Gerbers, drill files and ORDER.txt: upload this for the PCB
  BOM_JLC.csv / .xlsx, CPL_JLC.csv   assembly files (J2, J3, J4, J5 are hand soldered and left out of both)
  BOM_HAND_ASSEMBLY.csv, ORDER.txt, review PDFs
"""
import csv, datetime, glob, math, os, re, shutil, subprocess, sys, zipfile
import constraints as K

HERE = os.path.dirname(os.path.abspath(__file__))
BUILD = os.path.join(HERE, "..", "build")
OUT = os.path.join(BUILD, "fab")
GBR = os.path.join(OUT, "gerber")
PCB = os.path.join(BUILD, "TPMS_Board.kicad_pcb")
CLI = "/Applications/KiCad/KiCad.app/Contents/MacOS/kicad-cli"
LAYERS = "F.Cu,In1.Cu,In2.Cu,B.Cu,F.Paste,B.Paste,F.Silkscreen,B.Silkscreen,F.Mask,B.Mask,Edge.Cuts"


def run(*args):
    r = subprocess.run([CLI, *args], capture_output=True, text=True)
    if r.returncode != 0:
        sys.exit("kicad-cli %s failed:\n%s%s" % (" ".join(args[:3]), r.stdout, r.stderr))


def board_size():
    t = open(PCB).read()
    xs, ys = [], []
    for m in re.finditer(r"\(gr_(?:line|rect)\s*\(start ([-\d.]+) ([-\d.]+)\)\s*\(end ([-\d.]+) ([-\d.]+)\)(?:(?!\(gr_).)*?\(layer \"Edge.Cuts\"\)", t, re.S):
        xs += [float(m.group(1)), float(m.group(3))]
        ys += [float(m.group(2)), float(m.group(4))]
    return max(xs) - min(xs), max(ys) - min(ys)


def microstrip_ohm(w, h, t, er):
    return 87 / math.sqrt(er + 1.41) * math.log(5.98 * h / (0.8 * w + t))


def bom_refs(name):
    refs = []
    with open(os.path.join(BUILD, "jlc", name)) as fh:
        for row in csv.DictReader(fh):
            refs += [r.strip() for r in row["Designator"].split(",")]
    return refs


def rows_in(path):
    with open(path) as fh:
        return list(csv.DictReader(fh))


def make_cpl(refs):
    """Write CPL_JLC.csv (with constraints.CPL_ROT and CPL_SHIFT applied) and placement_raw.csv (KiCad's positions, used to compare with released sets)."""
    raw = os.path.join(OUT, "pos_raw.csv")
    run("pcb", "export", "pos", "--format", "csv", "--units", "mm", "--side", "both", "-o", raw, PCB)
    keep = set(refs)
    rows, plain = [], []
    for r in rows_in(raw):
        if r["Ref"] in keep:
            x, y, rot = float(r["PosX"]), float(r["PosY"]), float(r["Rot"])
            side = "Top" if r["Side"] == "top" else "Bottom"
            plain.append([r["Ref"], "%.4f" % x, "%.4f" % y, side, "%g" % (rot % 360)])
            fix = sum(d for pat, d in K.CPL_ROT.items() if re.search(pat, r["Package"]))
            for pat, (dx, dy) in K.CPL_SHIFT.items():
                if re.search(pat, r["Package"]):
                    assert rot % 360 == 0 and side == "Top", "%s: CPL_SHIFT is only defined for rotation 0 on the top side" % r["Ref"]
                    x, y = x + dx, y - dy   # the CPL's y axis points up, the board's down
            rows.append([r["Ref"], "%.4f" % x, "%.4f" % y, side, "%g" % ((rot + fix) % 360)])
    os.remove(raw)
    missing = keep - {r[0] for r in rows}
    assert not missing, "BOM parts with no placement: %s" % sorted(missing)
    order = lambda r: (re.sub(r"\d", "", r[0]), int(re.sub(r"\D", "", r[0]) or 0))
    rows.sort(key=order)
    plain.sort(key=order)
    for name, data in (("CPL_JLC.csv", rows), ("placement_raw.csv", plain)):
        with open(os.path.join(OUT, name), "w", newline="") as fh:
            w = csv.writer(fh)
            w.writerow(["Designator", "Mid X", "Mid Y", "Layer", "Rotation"])
            w.writerows(data)
    return plain


def check_released(rows):
    """Warn when KiCad's placement differs from the newest set in hardware/released/ (its placement_raw.csv, else its CPL): the uploaded Gerbers would no longer match."""
    sets = sorted(glob.glob(os.path.join(HERE, "..", "released", "*", "CPL_JLC.csv")))
    if not sets:
        return
    ref = os.path.join(os.path.dirname(sets[-1]), "placement_raw.csv")
    ref = ref if os.path.exists(ref) else sets[-1]
    with open(ref) as fh:
        old = {tuple(r) for r in list(csv.reader(fh))[1:]}
    diff = old ^ {tuple(r) for r in rows}
    if diff:
        print("WARNING: placement differs from %s (%d lines). The released Gerbers no longer match; regenerate, re-upload and release a new set." %
              (os.path.relpath(os.path.dirname(sets[-1]), os.path.join(HERE, "..")), len(diff)))
    else:
        print("placement identical to the released set %s" % os.path.basename(os.path.dirname(sets[-1])))


def order_text(w_mm, h_mm, n_cpl, hand):
    f = K.FAB
    pp, core = f["prepreg"], f["core"]
    z = microstrip_ohm(f["rf_width_mm"], pp[1], f["cu_outer"], pp[2])
    return """TPMS BOARD: JLCPCB ORDER SHEET   (generated %s by fab.py, do not edit by hand)
Gate: verify.py reported 0 FAIL for this board.

1. PCB (upload TPMS_Board_gerbers.zip)
   Base material      FR-4
   Layers             %d
   Dimensions         %.1f x %.1f mm (single board, no panel)
   PCB thickness      %.1f mm
   Outer / inner Cu   %d oz / %.1f oz
   Surface finish     %s
   IMPEDANCE CONTROL  YES. Select stackup %s. This is the only place the stackup is chosen: the
                      files cannot carry it. Check the order page shows %s before paying.
   Layer sequence     L1 F.Cu signal, L2 In1.Cu solid GND plane, L3 In2.Cu signal, L4 B.Cu signal
   Silkscreen         The bottom silk carries the stackup name; the text JLCJLCJLCJLC marks where
                      JLC may put its order number (tick "specify a location" if offered).
   Everything else    default (green mask, 1 pc per board)

   Stackup (%s, from jlcpcb.com/impedance)
     F.Cu     %.3f mm Cu
     prepreg  %s x 1, %.4f mm, er %.1f
     In1.Cu   %.4f mm Cu
     core     %.3f mm, er %.1f
     In2.Cu   %.4f mm Cu
     prepreg  %s x 1, %.4f mm, er %.1f
     B.Cu     %.3f mm Cu

   Impedance requirement
     The CC1101 matching network and the SMA feed are single-ended microstrip on F.Cu over In1.Cu.
     Target %d ohm, trace width %.2f mm. IPC-2141 estimate for this stackup: about %.0f ohm (mask ignored).
     Ask JLC to confirm or adjust the width; the RF layout assumes 0.38 mm, so keep any change small.
   USB data lines (/USB_DP_C, /USB_DN_C, /USB_DP, /USB_DN) are full speed and are not impedance controlled.

2. ASSEMBLY (BOM_JLC.csv, CPL_JLC.csv; top side only)
   %d unique placements in CPL_JLC.csv. Not placed by JLC, hand soldered afterwards: %s
   (see BOM_HAND_ASSEMBLY.csv). Test points TP1 to TP5 have no part number and are bare pads.
   At "Confirm Parts Placement", CHECK THE ORIENTATION OF EVERY POLARISED PART AGAINST THE 3D VIEW.
   KiCad and JLC rotation conventions differ for some packages. Corrections live in constraints.CPL_ROT (%s) and are applied
   to CPL_JLC.csv; nothing is corrected unless it was listed there after a check in JLC's 3D view. Parts to check:
     U1 CC1101 (QFN)   U2 LIS3DH (LGA)   U3 BQ24072 (QFN)   U4 TPS54360B (HSOP)   U5 RT9080 (SOT-23-5)
     U6 USBLC6 (SOT-23-6)   U7 ESP32-S3 module   Q1..Q5   D1 to D6   LED1 to LED3   Y1 (pin 1 marker)
     L1   J1 USB-C
   J2 to J5 are hand soldered, so they are NOT in JLC's viewer. Before soldering each one, check against the board that its mating face / wire entry points at its board edge
   (J1, J3 bottom edge, J4 right, J5 left; verify.py checks the placement, constraints.CONNECTOR_FACE holds the footprint directions).
   Fix any wrong rotation in the JLC editor, then add it to constraints.CPL_ROT so every rebuild keeps it.

3. FILES
   Gerber/drill zip   TPMS_Board_gerbers.zip (Protel extensions, Excellon drill, PTH and NPTH separate, .gbrjob with the stackup)
   Review PDFs        TPMS_Board_layers.pdf, TPMS_Board_schematic.pdf (not for upload)

Design limits used: min track %.2f mm, min clearance %.2f mm, via %.2f / %.2f mm, board edge clearance 0.3 mm.
""" % (datetime.datetime.now().strftime("%Y-%m-%d %H:%M"), f["layers"], w_mm, h_mm, f["thickness"], f["outer_cu_oz"], f["inner_cu_oz"], f["finish"],
       f["stackup"], f["stackup"], f["stackup"], f["cu_outer"], pp[0], pp[1], pp[2], f["cu_inner"], core[0], core[1], f["cu_inner"],
       pp[0], pp[1], pp[2], f["cu_outer"], f["impedance_ohm"], f["rf_width_mm"], z, n_cpl, ", ".join(hand), K.CPL_ROT or "none set",
       K.MIN_TRACK, K.DRC_CLEARANCE, 0.5, 0.25)


def main():
    if os.path.isdir(OUT):
        shutil.rmtree(OUT)
    os.makedirs(GBR)
    run("pcb", "export", "gerbers", "-o", GBR + "/", "--layers", LAYERS, PCB)
    run("pcb", "export", "drill", "-o", GBR + "/", "--format", "excellon", "--drill-origin", "absolute", "--excellon-units", "mm",
        "--excellon-zeros-format", "decimal", "--excellon-separate-th", PCB)
    for name in ("BOM_JLC.csv", "BOM_JLC.xlsx", "BOM_HAND_ASSEMBLY.csv"):
        shutil.copy(os.path.join(BUILD, "jlc", name), OUT)
    cpl = make_cpl(bom_refs("BOM_JLC.csv"))
    check_released(cpl)
    run("pcb", "export", "pdf", "--mode-multipage", "-o", os.path.join(OUT, "TPMS_Board_layers.pdf"), "--layers",
        "F.Cu,In1.Cu,In2.Cu,B.Cu,F.Silkscreen,B.Silkscreen,Edge.Cuts", "--black-and-white", PCB)
    run("sch", "export", "pdf", "-o", os.path.join(OUT, "TPMS_Board_schematic.pdf"), os.path.join(BUILD, "TPMS_Board.kicad_sch"))
    w_mm, h_mm = board_size()
    txt = order_text(w_mm, h_mm, len(cpl), sorted(bom_refs("BOM_HAND_ASSEMBLY.csv")))
    open(os.path.join(OUT, "ORDER.txt"), "w").write(txt)
    with zipfile.ZipFile(os.path.join(OUT, "TPMS_Board_gerbers.zip"), "w", zipfile.ZIP_DEFLATED) as z:
        for p in sorted(glob.glob(os.path.join(GBR, "*"))):
            if not p.endswith((".pdf", ".rpt")):
                z.write(p, os.path.basename(p))
        z.write(os.path.join(OUT, "ORDER.txt"), "ORDER.txt")
    print("fab outputs:", os.path.abspath(OUT))
    print("  zip files:", len(zipfile.ZipFile(os.path.join(OUT, "TPMS_Board_gerbers.zip")).namelist()), " CPL rows:", len(cpl), " board %.1f x %.1f mm" % (w_mm, h_mm))


if __name__ == "__main__":
    main()
