"""Pad table for hand routing: KiCad python pads.py   (reads hardware/build/TPMS_Board.kicad_pcb)

Every pad of the CC1101 U1, its crystal and the parts in the supply area, as: ref.pad (x, y) width x height net. Width and height are the pad's real extent on the
board (already rotated with the footprint), in mm.
"""
import os
import pcbnew

HERE = os.path.dirname(os.path.abspath(__file__))
M = 1e6
REFS = ("U1", "Y1", "C22", "C23", "C24", "C25", "C26", "C27", "C28", "C29", "C30", "FB1", "R24")


def main():
    b = pcbnew.LoadBoard(os.path.join(HERE, "..", "build", "TPMS_Board.kicad_pcb"))
    for ref in REFS:
        f = b.FindFootprintByReference(ref)
        print("%s at (%.3f, %.3f) rot %g" % (ref, f.GetX() / M, f.GetY() / M, f.GetOrientationDegrees()))
        for p in sorted(f.Pads(), key=lambda p: (len(p.GetNumber()), p.GetNumber())):
            bb = p.GetBoundingBox()
            print("   %s.%-3s (%.3f, %.3f) %.2f x %.2f  %s" % (ref, p.GetNumber(), p.GetX() / M, p.GetY() / M, bb.GetWidth() / M, bb.GetHeight() / M, p.GetNetname()))


if __name__ == "__main__":
    main()
