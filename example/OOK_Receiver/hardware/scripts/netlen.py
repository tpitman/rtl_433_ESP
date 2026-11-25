"""Routed copper length per net, ordered board against the current build: KiCad python netlen.py [ordered folder name]

Prints the nets whose length changed most (new minus old, mm) and always the buck, supply and RF nets, so a re-route or re-placement that stretches
something sensitive is visible. Via counts are shown too. The ordered folder is only read.
"""
import glob, math, os, sys
import pcbnew

HERE = os.path.dirname(os.path.abspath(__file__))
HW = os.path.join(HERE, "..")
ALWAYS = ("/BUCK_FB", "/BUCK_COMP", "/BUCK_COMP2", "/BUCK_BOOT", "/BUCK_SW", "/BUCK_RT", "/BUCK_5V", "/VIN_RAW", "/VIN_FUSED", "/VIN_PROT", "/VIN_CHG", "/VBUS",
          "/SYS", "/SYS_SW", "/VBAT", "/BATT_RAW", "+3V3", "/+3V3", "/+3V3_CC", "/SPI_SCK", "/SPI_MOSI", "/SPI_MISO", "/CC_GDO0", "/CC_GDO2", "/CC_DCOUPL",
          "/XO1", "/XO2", "/RF_P", "/RF_N", "/RF_X", "/ANT", "/VBAT_SENSE", "/USB_DP", "/USB_DN")


def lengths(path):
    b = pcbnew.LoadBoard(path)
    mm, vias = {}, {}
    for t in b.GetTracks():
        n = t.GetNetname()
        if t.GetClass() == "PCB_VIA":
            vias[n] = vias.get(n, 0) + 1
        else:
            mm[n] = mm.get(n, 0.0) + math.hypot(t.GetEnd().x - t.GetStart().x, t.GetEnd().y - t.GetStart().y) / 1e6
    return mm, vias


def main():
    name = sys.argv[1] if len(sys.argv) > 1 else os.path.basename(sorted(glob.glob(os.path.join(HW, "ordered_*")))[-1])
    old, ov = lengths(os.path.join(HW, name, "TPMS_Board.kicad_pcb"))
    new, nv = lengths(os.path.join(HW, "build", "TPMS_Board.kicad_pcb"))
    nets = sorted((set(old) | set(new)) - {"GND", ""}, key=lambda n: new.get(n, 0) - old.get(n, 0), reverse=True)
    print("%-14s %8s %8s %8s  %s" % ("net", "old mm", "new mm", "delta", "vias old/new"))
    shown = set()
    for n in nets[:15] + [n for n in nets if n in ALWAYS]:
        if n in shown:
            continue
        shown.add(n)
        print("%-14s %8.1f %8.1f %+8.1f  %d/%d" % (n, old.get(n, 0), new.get(n, 0), new.get(n, 0) - old.get(n, 0), ov.get(n, 0), nv.get(n, 0)))
    print("\nall nets except GND: old %.0f mm, new %.0f mm; vias old %d, new %d" % (sum(v for k, v in old.items() if k != "GND"), sum(v for k, v in new.items() if k != "GND"),
                                                                              sum(v for k, v in ov.items() if k != "GND"), sum(v for k, v in nv.items() if k != "GND")))


if __name__ == "__main__":
    main()
