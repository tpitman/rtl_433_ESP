"""Archive an approved JLC order:  python3 release.py ["note, e.g. the JLC order number"] [--dry-run]

Refuses unless the scripts have not changed since the board was built and the board passes verify.py now. Regenerates build/fab from that board, then copies
the uploaded files and the board source to hardware/released/YYYY-MM-DD_HHMM/. Commit the folder with your git tool; nothing here touches git.
"""
import datetime, hashlib, os, re, shutil, subprocess, sys

HERE = os.path.dirname(os.path.abspath(__file__))
HW = os.path.join(HERE, "..")
BUILD = os.path.join(HW, "build")
FAB = os.path.join(BUILD, "fab")
KPY = "/Applications/KiCad/KiCad.app/Contents/Frameworks/Python.framework/Versions/Current/bin/python3"
BOARD_SOURCES = ("design.py", "pcb.py", "gen.py", "symlib.py")   # constraints.py is left out: a CPL tweak must not force a re-route, and verify.py re-checks its limits
FROM_FAB = ("TPMS_Board_gerbers.zip", "CPL_JLC.csv", "placement_raw.csv", "BOM_JLC.csv", "BOM_JLC.xlsx", "BOM_HAND_ASSEMBLY.csv", "ORDER.txt")
FROM_BUILD = ("TPMS_Board.kicad_pcb", "TPMS_Board.kicad_sch", "TPMS_Board.kicad_pro", "net.net")


def main():
    dry = "--dry-run" in sys.argv
    note = " ".join(a for a in sys.argv[1:] if not a.startswith("--"))
    board = os.path.join(BUILD, "TPMS_Board.kicad_pcb")
    if not os.path.exists(board):
        sys.exit("No build/TPMS_Board.kicad_pcb: run build_all.sh first.")
    stale = [s for s in BOARD_SOURCES if os.path.getmtime(os.path.join(HERE, s)) > os.path.getmtime(board)]
    if stale:
        sys.exit("Refusing: %s changed after the board was built. Run build_all.sh first." % ", ".join(stale))
    r = subprocess.run([KPY, os.path.join(HERE, "verify.py")], capture_output=True, text=True, cwd=HERE)
    text = "\n".join(l for l in (r.stdout + r.stderr).splitlines() if not re.search(r"Debug:|stdpbase|swig|assert|Volumes|builder/", l))
    result = [l for l in text.splitlines() if l.startswith("RESULT")]
    if r.returncode != 0 or not result or not result[-1].startswith("RESULT: 0 FAIL"):
        print(text)
        sys.exit("Refusing: the board does not pass verify.py.")
    print(result[-1])
    subprocess.run([sys.executable, os.path.join(HERE, "fab.py")], check=True, cwd=HERE)   # outputs come from the board as it is now
    stamp = datetime.datetime.now().strftime("%Y-%m-%d_%H%M")
    dest = os.path.join(HW, "released", stamp)
    files = [os.path.join(FAB, f) for f in FROM_FAB] + [os.path.join(BUILD, f) for f in FROM_BUILD]
    missing = [f for f in files if not os.path.exists(f)]
    if missing:
        sys.exit("Missing: %s" % ", ".join(os.path.basename(f) for f in missing))
    if dry:
        print("Dry run: would write %s with %d files:" % (os.path.relpath(dest, HW), len(files) + 1))
        for f in files:
            print("  ", os.path.basename(f))
        print("   MANIFEST.txt")
        return
    if os.path.exists(dest):
        sys.exit("%s already exists (one release per minute)." % dest)
    os.makedirs(dest)
    for f in files:
        shutil.copy(f, dest)
    zsha = hashlib.sha256(open(os.path.join(dest, "TPMS_Board_gerbers.zip"), "rb").read()).hexdigest()
    with open(os.path.join(dest, "MANIFEST.txt"), "w") as fh:
        fh.write("Released %s\nNote: %s\nGate: %s\nTPMS_Board_gerbers.zip sha256: %s\n\nFiles:\n%s\n\n"
                 "Upload to JLC: TPMS_Board_gerbers.zip (PCB), BOM_JLC.csv or .xlsx and CPL_JLC.csv (assembly); settings are in ORDER.txt.\n"
                 "To rebuild or inspect the exact board, open TPMS_Board.kicad_pcb in KiCad (the router result is not reproducible from the scripts).\n"
                 % (datetime.datetime.now().strftime("%Y-%m-%d %H:%M"), note or "-", result[-1], zsha,
                    "\n".join("  " + os.path.basename(f) for f in files)))
    print("Released to", os.path.relpath(dest, HW))


if __name__ == "__main__":
    main()
