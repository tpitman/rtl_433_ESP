"""Side-by-side image of an ordered board and the current build: python3 compare.py [ordered folder name]

Renders the top view (F.Cu, B.Cu, courtyards, silk, edge) of hardware/<ordered folder>/TPMS_Board.kicad_pcb (default: the newest ordered_* folder) and of
hardware/build/TPMS_Board.kicad_pcb with kicad-cli, crops both to the board and writes hardware/compare/ordered_vs_new.png. The ordered folder is only read.
"""
import glob, os, subprocess, sys
from PIL import Image, ImageChops, ImageDraw, ImageFont

HERE = os.path.dirname(os.path.abspath(__file__))
HW = os.path.join(HERE, "..")
OUT = os.path.join(HW, "compare")
K = "/Applications/KiCad/KiCad.app/Contents/MacOS/kicad-cli"
LAYERS = "F.Cu,B.Cu,F.Courtyard,F.Silkscreen,Edge.Cuts"


def render(pcb, tag):
    svg = os.path.join(OUT, tag + ".svg")
    subprocess.run([K, "pcb", "export", "svg", "--layers", LAYERS, "--mode-single", "--exclude-drawing-sheet", "--page-size-mode", "2", "-o", svg, pcb],
                   check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    subprocess.run(["qlmanage", "-t", "-s", "2200", "-o", OUT, svg], check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    im = Image.open(svg + ".png").convert("RGB")
    box = ImageChops.difference(im, Image.new("RGB", im.size, (255, 255, 255))).getbbox()
    return im.crop(box)


def font(size):
    for path in ("/System/Library/Fonts/Helvetica.ttc", "/System/Library/Fonts/Supplemental/Arial.ttf"):
        if os.path.exists(path):
            return ImageFont.truetype(path, size)
    return ImageFont.load_default()


def main():
    os.makedirs(OUT, exist_ok=True)
    name = sys.argv[1] if len(sys.argv) > 1 else os.path.basename(sorted(glob.glob(os.path.join(HW, "ordered_*")))[-1])
    old = render(os.path.join(HW, name, "TPMS_Board.kicad_pcb"), "ordered")
    new = render(os.path.join(HW, "build", "TPMS_Board.kicad_pcb"), "new")
    h = max(old.height, new.height)
    top, gap = 130, 60
    canvas = Image.new("RGB", (old.width + new.width + gap * 3, h + top + gap), (255, 255, 255))
    d = ImageDraw.Draw(canvas)
    for x, title, sub, im in ((gap, "ORDERED  (%s)" % name, "J3 vertical, J4 and J5 openings face into the board", old),
                              (old.width + gap * 2, "NEW  (hardware/build)", "J3 right angle facing the bottom edge, J4 and J5 face their edges, F1 beside J3", new)):
        d.text((x, 20), title, fill=(0, 0, 0), font=font(46))
        d.text((x, 80), sub, fill=(80, 80, 80), font=font(30))
        canvas.paste(im, (x, top))
    canvas.save(os.path.join(OUT, "ordered_vs_new.png"))
    print(os.path.join(OUT, "ordered_vs_new.png"), canvas.size)


if __name__ == "__main__":
    main()
