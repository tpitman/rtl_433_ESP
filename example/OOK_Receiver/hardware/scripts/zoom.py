"""Zoomed render of one board region: python3 zoom.py X Y W H [layers]   (mm, board corner is 0,0; output hardware/build/zoom.png)

Exports the current build with kicad-cli and rewrites the SVG viewBox to the region, so the picture is exact (about 1600 px wide) and coordinates in the picture are
board millimetres: a pad at (26.075, 31.0) appears at ((26.075 - X) / W, (31.0 - Y) / H) of the image.
"""
import os, re, subprocess, sys

HERE = os.path.dirname(os.path.abspath(__file__))
BUILD = os.path.join(HERE, "..", "build")
K = "/Applications/KiCad/KiCad.app/Contents/MacOS/kicad-cli"


def main():
    x, y, w, h = (float(v) for v in sys.argv[1:5])
    layers = (sys.argv[5] if len(sys.argv) > 5 else "") or "F.Cu,B.Cu,F.Courtyard,F.Silkscreen,Edge.Cuts"
    svg = os.path.join(BUILD, "zoom.svg")
    subprocess.run([K, "pcb", "export", "svg", "--layers", layers, "--mode-single", "--exclude-drawing-sheet", "--page-size-mode", "2", "-o", svg,
                    os.path.join(BUILD, "TPMS_Board.kicad_pcb")], check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    t = open(svg).read()
    # qlmanage draws about 20 px per declared millimetre and never scales a drawing up to -s, so the declared size is what sets the zoom (about 1500 px on the long side)
    big = 74.0
    dw, dh = (big, big * h / w) if w >= h else (big * w / h, big)
    t = re.sub(r'width="[^"]*" height="[^"]*" viewBox="[^"]*"', 'width="%.3fmm" height="%.3fmm" viewBox="%.4f %.4f %.4f %.4f"' % (dw, dh, x, y, w, h), t, count=1)
    open(svg, "w").write(t)
    subprocess.run(["qlmanage", "-t", "-s", "1600", "-o", BUILD, svg], check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    print(os.path.join(BUILD, "zoom.svg.png"))


if __name__ == "__main__":
    main()
