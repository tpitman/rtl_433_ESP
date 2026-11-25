"""Tracks and vias inside a window, for hand routing: KiCad python tracks.py X0 Y0 X1 Y1   (reads hardware/build/TPMS_Board.kicad_pcb)

Lists every track segment and via whose bounding box touches the window (mm from the board corner): layer, net, ends, width.
"""
import os
import sys
import pcbnew

HERE = os.path.dirname(os.path.abspath(__file__))
M = 1e6


def main():
    x0, y0, x1, y1 = [float(a) for a in sys.argv[1:5]]
    b = pcbnew.LoadBoard(os.path.join(HERE, "..", "build", "TPMS_Board.kicad_pcb"))
    rows = []
    for t in b.GetTracks():
        bb = t.GetBoundingBox()
        if bb.GetRight() / M < x0 or bb.GetLeft() / M > x1 or bb.GetBottom() / M < y0 or bb.GetTop() / M > y1:
            continue
        if t.Type() == pcbnew.PCB_VIA_T:
            rows.append(("via", "all", t.GetNetname(), "(%.2f, %.2f)" % (t.GetX() / M, t.GetY() / M), "d%.2f" % (t.GetWidth(pcbnew.F_Cu) / M)))
        else:
            rows.append(("trk", t.GetLayerName(), t.GetNetname(), "(%.2f, %.2f) -> (%.2f, %.2f)" % (t.GetStart().x / M, t.GetStart().y / M, t.GetEnd().x / M, t.GetEnd().y / M), "w%.2f" % (t.GetWidth() / M)))
    for r in sorted(rows, key=lambda r: (r[1], r[2])):
        print("%-4s %-7s %-16s %-36s %s" % r)
    for f in b.GetFootprints():
        for p in f.Pads():
            bb = p.GetBoundingBox()
            if not (bb.GetRight() / M < x0 or bb.GetLeft() / M > x1 or bb.GetBottom() / M < y0 or bb.GetTop() / M > y1):
                print("pad  %s.%-3s %-16s (%.2f, %.2f) %.2f x %.2f" % (f.GetReference(), p.GetNumber(), p.GetNetname(), p.GetX() / M, p.GetY() / M, bb.GetWidth() / M, bb.GetHeight() / M))


if __name__ == "__main__":
    main()
