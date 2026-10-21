import uuid, os, sys, json
import symlib as sl

PROJ = "TPMS_Board"
OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "build")
_n = [0]
NS = uuid.UUID("6f1b6a52-3c1e-4d57-9a0e-5b7d2c1f0a11")

def _uid():
    _n[0] += 1
    return uuid.uuid5(NS, str(_n[0]))

ROOT = str(uuid.uuid5(NS, "root"))

def U():
    return '"%s"' % _uid()

def q(s):
    return '"%s"' % s.replace("\\", "\\\\").replace('"', '\\"')

def f(v):
    return ("%.4f" % v).rstrip("0").rstrip(".") if v != int(v) else str(int(v))

CC1101_PINS = [
    # num, name, type, side, slot
    ("1", "SCLK", "input", "L", 0), ("20", "SI", "input", "L", 1),
    ("2", "SO/GDO1", "tri_state", "L", 2), ("7", "CSn", "input", "L", 3),
    ("6", "GDO0", "bidirectional", "L", 4), ("3", "GDO2", "output", "L", 5),
    ("8", "XOSC_Q1", "input", "L", 7), ("10", "XOSC_Q2", "output", "L", 8),
    ("12", "RF_P", "bidirectional", "R", 0), ("13", "RF_N", "bidirectional", "R", 1),
    ("17", "RBIAS", "passive", "R", 3),
    ("4", "DVDD", "power_in", "T", 0), ("18", "DGUARD", "power_in", "T", 1),
    ("9", "AVDD", "power_in", "T", 2), ("11", "AVDD", "power_in", "T", 3),
    ("14", "AVDD", "power_in", "T", 4), ("15", "AVDD", "power_in", "T", 5),
    ("5", "DCOUPL", "passive", "B", 0),
    ("16", "GND", "power_in", "B", 1), ("19", "GND", "power_in", "B", 2), ("21", "GND", "power_in", "B", 3),
]

def cc1101_symbol():
    W, H = 15.24, 15.24
    s = ['(symbol "CC1101" (pin_names (offset 1.016)) (exclude_from_sim no) (in_bom yes) (on_board yes)',
         '(property "Reference" "U" (at 0 %s 0) (effects (font (size 1.27 1.27))))' % f(H + 2.54),
         '(property "Value" "CC1101" (at 0 %s 0) (effects (font (size 1.27 1.27))))' % f(-H - 2.54),
         '(property "Footprint" "Package_DFN_QFN:QFN-20-1EP_4x4mm_P0.5mm_EP2.5x2.5mm" (at 0 0 0) (effects (font (size 1.27 1.27)) hide))',
         '(property "Datasheet" "" (at 0 0 0) (effects (font (size 1.27 1.27)) hide))',
         '(symbol "CC1101_0_1" (rectangle (start %s %s) (end %s %s) (stroke (width 0.254) (type default)) (fill (type background))))' % (f(-W), f(H), f(W), f(-H))]
    pl = []
    for num, name, typ, side, slot in CC1101_PINS:
        if side == "L":
            at = (-W - 5.08, H - 2.54 - 2.54 * slot, 0)
        elif side == "R":
            at = (W + 5.08, H - 2.54 - 2.54 * slot, 180)
        elif side == "T":
            at = (-12.7 + 5.08 * slot, H + 5.08, 270)
        else:
            at = (-7.62 + 5.08 * slot, -H - 5.08, 90)
        pl.append('(pin %s line (at %s %s %s) (length 5.08) (name %s (effects (font (size 1.27 1.27)))) (number %s (effects (font (size 1.27 1.27)))))' % (typ, f(at[0]), f(at[1]), f(at[2]), q(name), q(num)))
    s.append('(symbol "CC1101_1_1" ' + " ".join(pl) + ")")
    s.append(")")
    return sl.parse(" ".join(s))

class Sch:
    def __init__(self):
        self.libs = {}      # "Lib:Name" -> sexpr
        self.items = []     # text blocks
        self.refs = set()
        self.bom = []       # (ref, value, footprint, lcsc)

    def lib(self, lib, name):
        key = lib + ":" + name
        if key not in self.libs:
            if lib == "custom":
                sym = cc1101_symbol()
            else:
                sym = sl.get(lib, name)
            sym = list(sym)
            sym[1] = q(key)
            self.libs[key] = sym
        return self.libs[key]

    def wire(self, x1, y1, x2, y2):
        self.items.append('(wire (pts (xy %s %s) (xy %s %s)) (stroke (width 0) (type default)) (uuid %s))' % (f(x1), f(y1), f(x2), f(y2), U()))

    def label(self, x, y, ang, net):
        just = "left bottom" if ang in (0, 90) else "right bottom"
        self.items.append('(label %s (at %s %s %s) (effects (font (size 1.27 1.27)) (justify %s)) (uuid %s))' % (q(net), f(x), f(y), ang, just, U()))

    def noconn(self, x, y):
        self.items.append('(no_connect (at %s %s) (uuid %s))' % (f(x), f(y), U()))

    def text(self, x, y, s, size=2.54):
        self.items.append('(text %s (exclude_from_sim no) (at %s %s 0) (effects (font (size %s %s)) (justify left bottom)) (uuid %s))' % (q(s), f(x), f(y), f(size), f(size), U()))

    def power(self, net, x, y, ang_out):
        # place a power symbol whose pin lands on (x,y)
        name = {"GND": "GND", "+3V3": "+3V3", "VBUS": "VBUS", "PWR_FLAG": "PWR_FLAG"}[net]
        self.lib("power", name)
        self.sym("power", name, "#PWR", name if name != "PWR_FLAG" else "PWR_FLAG", x, y, power=True)

    def sym(self, lib, name, ref, value, x, y, fp="", lcsc="", nets=None, nc=(), power=False, hidebom=False, label_dirs=None):
        if not power:
            x, y = round(x / 2.54) * 2.54, round(y / 2.54) * 2.54
        sym = self.lib(lib, name)
        key = lib + ":" + name
        if power:
            idx = len([i for i in self.items if "#PWR" in i]) + 1
            ref = "#PWR%03d" % idx
        pl = sl.pins(sym)
        # property positions
        rx, ry = x + 2.54, y - 2.54
        props = [
            '(property "Reference" %s (at %s %s 0) (effects (font (size 1.27 1.27)) (justify left)%s))' % (q(ref), f(rx), f(ry), " hide" if (power or ref.startswith("#")) else ""),
            '(property "Value" %s (at %s %s 0) (effects (font (size 1.27 1.27)) (justify left)%s))' % (q(value), f(rx), f(ry + 2.54 * 1), " hide" if power else ""),
            '(property "Footprint" %s (at %s %s 0) (effects (font (size 1.27 1.27)) hide))' % (q(fp), f(x), f(y)),
            '(property "Datasheet" "" (at %s %s 0) (effects (font (size 1.27 1.27)) hide))' % (f(x), f(y)),
            '(property "LCSC" %s (at %s %s 0) (effects (font (size 1.27 1.27)) hide))' % (q(lcsc), f(x), f(y)),
        ]
        pinlines = []
        seen = set()
        for p in pl:
            pinlines.append('(pin %s (uuid %s))' % (q(p["num"]), U()))
        self.items.append('(symbol (lib_id %s) (at %s %s 0) (unit 1) (exclude_from_sim no) (in_bom %s) (on_board yes) (dnp no) (uuid %s) %s %s (instances (project %s (path "/%s" (reference %s) (unit 1)))))' % (
            q(key), f(x), f(y), "no" if power or hidebom or ref.startswith("#") else "yes", U(), " ".join(props), " ".join(pinlines), q(PROJ), ROOT, q(ref)))
        if not power and not ref.startswith("#"):
            self.bom.append((ref, value, fp, lcsc))
            self.refs.add(ref)
        # connections
        nets = nets or {}
        for p in pl:
            px, py = x + p["x"], y - p["y"]
            net = nets.get(p["num"])
            key2 = (round(px, 2), round(py, 2))
            if key2 in seen:
                continue
            if p["num"] in nc or net == "NC":
                if p["type"] != "no_connect":
                    self.noconn(px, py)
                    seen.add(key2)
                continue
            if net is None:
                # unconnected unless dup coordinate connected later
                continue
            seen.add(key2)
            rot = int(p["rot"]) % 360
            dx, dy, ang = {0: (-1, 0, 180), 180: (1, 0, 0), 90: (0, 1, 270), 270: (0, -1, 90)}[rot]
            if label_dirs and p["num"] in label_dirs:
                dx, dy, ang = {"L": (-1, 0, 180), "R": (1, 0, 0), "U": (0, -1, 90), "D": (0, 1, 270)}[label_dirs[p["num"]]]
            L = 2.54
            ex, ey = px + dx * L, py + dy * L
            self.wire(px, py, ex, ey)
            if net in ("GND", "+3V3", "VBUS"):
                self.sym("power", net, "#PWR", net, ex, ey, power=True)
            else:
                self.label(ex, ey, ang, net)

    def write(self, path, title):
        out = ['(kicad_sch (version 20260306) (generator "eeschema") (generator_version "10.0") (uuid "%s") (paper "A1")' % ROOT,
               '(title_block (title %s) (date "2026-05-13") (rev "0.1") (company "Holley - TPMS receiver") (comment 1 "ESP32-S3 + CC1101 433 MHz OOK receiver + LIS3DH"))' % q(title),
               "(lib_symbols"]
        for k, v in self.libs.items():
            out.append(sl.dump(v, 1))
        out.append(")")
        out.extend(self.items)
        out.append('(sheet_instances (path "/" (page "1")))')
        out.append("(embedded_fonts no)")
        out.append(")")
        open(path, "w").write("\n".join(out))
