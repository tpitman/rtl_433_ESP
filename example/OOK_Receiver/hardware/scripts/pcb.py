"""Stage 1 of the PCB generator. Run with KiCad's bundled Python:

  /Applications/KiCad/KiCad.app/Contents/Frameworks/Python.framework/Versions/Current/bin/python3 pcb.py

Reads build/net.net (exported from the schematic), creates build/TPMS_Board.kicad_pcb.
"""
import os, re, sys
import pcbnew

HERE = os.path.dirname(os.path.abspath(__file__))
BUILD = os.path.join(HERE, "..", "build")
FPDIR = "/Applications/KiCad/KiCad.app/Contents/SharedSupport/footprints"
MYFP = os.path.join(HERE, "..", "footprints", "TPMS_Board.pretty")


def sexp(text):
    tok = re.findall(r'\(|\)|"(?:[^"\\]|\\.)*"|[^\s()"]+', text)
    pos = 0

    def parse():
        nonlocal pos
        out = []
        while pos < len(tok):
            t = tok[pos]
            pos += 1
            if t == "(":
                out.append(parse())
            elif t == ")":
                return out
            else:
                out.append(t[1:-1] if t.startswith('"') else t)
        return out
    return parse()


def find(node, key):
    return [c for c in node if isinstance(c, list) and c and c[0] == key]


def read_netlist(path):
    root = sexp(open(path).read())[0]
    comps = {}
    for comp in find(find(root, "components")[0], "comp"):
        ref = find(comp, "ref")[0][1]
        comps[ref] = {"value": find(comp, "value")[0][1], "fp": find(comp, "footprint")[0][1], "pins": {}}
    nets = {}
    for net in find(find(root, "nets")[0], "net"):
        name = find(net, "name")[0][1]
        for node in find(net, "node"):
            ref, pin = find(node, "ref")[0][1], find(node, "pin")[0][1]
            comps[ref]["pins"][pin] = name
            nets.setdefault(name, []).append((ref, pin))
    return comps, nets


def load_fp(fpid):
    lib, name = fpid.split(":")
    path = MYFP if lib == "TPMS_Board" else os.path.join(FPDIR, lib + ".pretty")
    fp = pcbnew.FootprintLoad(path, name)
    assert fp is not None, "footprint not found: " + fpid
    return fp


def build_board(comps, nets):
    b = pcbnew.BOARD()
    ds = b.GetDesignSettings()
    ds.SetCopperLayerCount(4)
    nc = ds.m_NetSettings.GetDefaultNetclass()
    nc.SetViaDiameter(mm(0.5))
    nc.SetViaDrill(mm(0.25))
    items = {}
    for n in sorted(nets):
        ni = pcbnew.NETINFO_ITEM(b, n)
        b.Add(ni)
        items[n] = ni
    for ref in sorted(comps, key=lambda r: (re.sub(r"\d", "", r), int(re.sub(r"\D", "", r) or 0))):
        c = comps[ref]
        if ref.startswith("#"):
            continue
        fp = load_fp(c["fp"])
        fp.SetReference(ref)
        fp.SetValue(c["value"])
        for pad in fp.Pads():
            n = c["pins"].get(pad.GetNumber())
            if n and not n.startswith("unconnected-"):
                pad.SetNet(items[n])
        b.Add(fp)
    return b



MM = 1000000
W, H = 52.0, 65.0          # board outline (mm), 4 layers
U1Y = 30.5                 # CC1101 centre; RF chain hangs below it toward the SMA
DY = U1Y - 33.0            # shift of the RF chain relative to its original layout
EDGE = 0.4                 # clearance of courtyards to board edge
GAP = 0.25                 # clearance between courtyards
RFW = 0.38                 # ~50 ohm microstrip on JLC 4-layer (assumed 0.21 mm prepreg to In1)
JVM_QUIET = ["-Djava.awt.headless=true", "-Dapple.awt.UIElement=true"]   # keep java from taking macOS focus


def mm(v):
    return int(round(v * MM))


class Placer:
    def __init__(self, board):
        self.b = board
        self.fp = {f.GetReference(): f for f in board.GetFootprints()}
        self.rects = {}

    def rect(self, ref):
        f = self.fp[ref]
        if ref == "U7":
            p = f.GetPosition()
            return (p.x / MM - 10.3, p.y / MM - 12.5, p.x / MM + 10.3, p.y / MM + 13.5)
        bb = f.GetCourtyard(pcbnew.F_CrtYd).BBox()
        return (bb.GetLeft() / MM, bb.GetTop() / MM, bb.GetRight() / MM, bb.GetBottom() / MM)

    def free(self, ref, edge_ok=False):
        r = self.rect(ref)
        if not edge_ok and (r[0] < EDGE or r[1] < EDGE or r[2] > W - EDGE or r[3] > H - EDGE):
            return False
        for o, q in self.rects.items():
            if o != ref and r[0] < q[2] + GAP and r[2] > q[0] - GAP and r[1] < q[3] + GAP and r[3] > q[1] - GAP:
                return False
        return True

    def put(self, ref, x, y, rot=0, edge_ok=False):
        f = self.fp[ref]
        f.SetOrientationDegrees(rot)
        f.SetPosition(pcbnew.VECTOR2I(mm(x), mm(y)))
        self.rects[ref] = self.rect(ref)
        if not self.free(ref, edge_ok):
            r = self.rects[ref]
            hits = [o for o, q in self.rects.items() if o != ref and r[0] < q[2] + GAP and r[2] > q[0] - GAP and r[1] < q[3] + GAP and r[3] > q[1] - GAP]
            print("WARN overlap/outside:", ref, x, y, hits)

    def near(self, ref, x, y, rot=0, step=0.5, maxr=60):
        f = self.fp[ref]
        f.SetOrientationDegrees(rot)
        import math
        cand = [(0.0, 0.0)]
        n = int(maxr / step)
        for i in range(-n, n + 1):
            for j in range(-n, n + 1):
                cand.append((i * step, j * step))
        cand.sort(key=lambda d: d[0] * d[0] + d[1] * d[1])
        for dx, dy in cand:
            f.SetPosition(pcbnew.VECTOR2I(mm(x + dx), mm(y + dy)))
            self.rects.pop(ref, None)
            if self.free(ref):
                self.rects[ref] = self.rect(ref)
                return
        print("WARN no spot for", ref)
        self.off = getattr(self, "off", 0) + 4.0
        f.SetPosition(pcbnew.VECTOR2I(mm(W + 8), mm(self.off)))

    def pad(self, ref, num):
        for p in self.fp[ref].Pads():
            if p.GetNumber() == num:
                return p.GetX() / MM, p.GetY() / MM
        raise KeyError((ref, num))


def place(board):
    P = Placer(board)
    put, near = P.put, P.near
    # mounting holes (M2.5, non-plated); top pair stays copper-free near the antenna
    for i, (x, y) in enumerate(((3.2, 3.2), (W - 3.2, 3.2), (3.2, H - 3.2), (W - 3.2, H - 3.2))):
        f = load_fp("MountingHole:MountingHole_2.5mm")
        f.SetReference("H%d" % (i + 1))
        f.SetPosition(pcbnew.VECTOR2I(mm(x), mm(y)))
        board.Add(f)
        P.fp[f.GetReference()] = f
        P.rects[f.GetReference()] = (x - 2.8, y - 2.8, x + 2.8, y + 2.8)
    # --- fixed anchors -----------------------------------------------------
    put("U7", W / 2, 12.3)                       # antenna end flush with top edge
    P.rects["KO"] = (W / 2 - 24, -40.0, W / 2 + 24, 5.6)   # module antenna keepout
    put("J2", W / 2, H - 4.9, edge_ok=True)      # SMA, bottom edge centre
    put("U1", W / 2, U1Y, -90)                   # CC1101, RF pins face the SMA
    put("J3", 10.5, H - 6.0, 0, edge_ok=True)     # 12 V in, left edge
    put("J1", W - 12.0, H - 5.1, 180, edge_ok=True)  # USB-C, bottom edge right
    put("J4", W - 2.0, 26.0, 270, edge_ok=True)  # battery, right edge
    put("J5", 2.0, 28.0, 90, edge_ok=True)       # power switch, left edge
    put("Q1", 9.0, 36.0)
    put("U4", 9.0, 47.0)
    near("L1", 14.0, 48.0)
    put("U3", W - 9.0, 40.0)
    put("U5", 8.0, 10.0)
    put("U2", W - 8.0, 10.0)
    put("U6", W - 11.0, H - 13.0)
    put("Y1", W / 2 - 6.5, U1Y, 180)             # pad 1 (XO1) toward the upper CC1101 pin so XO1/XO2 don't cross
    for ref, x, y in (("SW1", 8.0, 16.0), ("SW2", W - 8.0, 17.0)):
        put(ref, x, y)
    done = set(P.rects)

    def around(ref, anchor, refs, rot=0, dx=0.0, dy=0.0):
        ax, ay = P.pad(anchor, ref) if isinstance(ref, str) else (0, 0)

    def group(anchor, refs, rot=0):
        a = P.fp[anchor].GetPosition()
        for r in refs:
            near(r, a.x / MM, a.y / MM, rot)

    # --- CC1101 ----------------------------------------------------------------
    # RF chain: fixed column layout (see rf_route); pad 1 of every part is the upstream (top) pad
    def rfput(ref, x, y1):
        pitch = 0.97 if ref.startswith("L") else 0.96
        put(ref, x, y1 + pitch / 2, 270)
    sx = W / 2 - 41.0
    X0, XP, XN = 41.0 + sx, 39.0 + sx, 42.5 + sx
    for ref, x, y in (("L2", XP, 37.2), ("L3", XN, 37.2), ("L6", XP, 39.4), ("L7", XN, 39.4),
                      ("C31", XP, 41.6), ("C32", 37.0 + sx, 37.2), ("C33", 44.5 + sx, 37.2),
                      ("L4", X0, 44.6), ("L8", X0, 46.8), ("L5", X0, 49.0), ("L9", X0, 51.2),
                      ("C36", X0, 53.4)):
        rfput(ref, x, y + DY)
    ym = (P.pad("L8", "2")[1] + P.pad("L5", "1")[1]) / 2
    rfput("C34", 38.5 + sx, ym)
    rfput("C39", 43.5 + sx, ym)
    ym2 = (P.pad("L9", "2")[1] + P.pad("C36", "1")[1]) / 2
    rfput("C35", 43.5 + sx, ym2)
    P.rects["RFKO"] = (36.0 + sx, 35.2 + DY, 46.0 + sx, 55.0 + DY)
    P.rects["RFKO2"] = (40.4 + sx, 54.0 + DY, 41.6 + sx, 60.0 + DY)
    # --- power input ---------------------------------------------------------
    group("J3", ["F1"])
    group("Q1", ["D1", "D4", "R3", "C2", "C3", "C4"])
    group("U4", ["C5", "D2", "C7", "C8", "R6", "R7", "R8", "R9", "C6", "C37"])
    # --- 3V3 -------------------------------------------------------------------
    group("U5", ["C15", "C16", "C17"])
    x2, y2 = P.pad("U7", "2")
    for r in ("C18", "C38", "C20", "C21"):
        near(r, x2, y2, 90)
    x3, y3 = P.pad("U7", "3")
    for r in ("R21", "C19"):
        near(r, x3, y3, 90)
    near("R24", *P.pad("U1", "17"))
    P.rects["CCESC"] = (25.75, 25.6, 27.25, 28.2)    # escape channel above CC1101 pins 1-3 (SCK, MISO, GDO2)
    near("C29", P.pad("Y1", "1")[0], P.pad("Y1", "1")[1] - 1.4, 90)
    near("C30", P.pad("Y1", "3")[0] - 2.2, P.pad("Y1", "3")[1], 180)
    group("U1", ["C22", "C23", "C24", "C25", "C26", "C27", "C28", "FB1"])
    # --- charger / battery -------------------------------------------------------
    group("U3", ["C10", "C11", "C12", "C13", "R12", "R13", "R14", "R15", "R16", "R17", "R18", "D5", "D3", "Q2", "D7", "LED3", "R28"])
    group("J1", ["D6", "C9", "R10", "R11"])
    group("J4", ["Q4", "C14", "R19", "R20"])
    group("U5", ["Q3", "Q5", "R25", "R26", "C40", "R27"])
    # --- UI ------------------------------------------------------------------------
    for r, x, y in (("LED1", 14.0, 23.0), ("LED2", 14.0, 20.0)):
        near(r, x, y)
    near("R22", 17.0, 23.0)
    near("R23", 17.0, 20.0)
    for i in range(1, 6):
        near("TP%d" % i, W - 3.0, 28.0 + i * 2.2)
    return P


def fix_vias(board):
    for p in board.FindFootprintByReference("U7").Pads():
        if p.GetNumber() == "41" and p.GetDrillSizeX() > 0:
            p.SetDrillSize(pcbnew.VECTOR2I(mm(0.3), mm(0.3)))
            p.SetSize(pcbnew.VECTOR2I(mm(0.6), mm(0.6)))


def outline(board):
    pts = [(0, 0), (W, 0), (W, H), (0, H)]
    for i in range(4):
        a, c = pts[i], pts[(i + 1) % 4]
        seg = pcbnew.PCB_SHAPE(board)
        seg.SetShape(pcbnew.SHAPE_T_SEGMENT)
        seg.SetStart(pcbnew.VECTOR2I(mm(a[0]), mm(a[1])))
        seg.SetEnd(pcbnew.VECTOR2I(mm(c[0]), mm(c[1])))
        seg.SetLayer(pcbnew.Edge_Cuts)
        seg.SetWidth(mm(0.1))
        board.Add(seg)


def route(board, plan, passes=40):
    import subprocess
    dsn = os.path.join(BUILD, "route.dsn")
    ses = os.path.join(BUILD, "route.ses")
    pcbnew.ExportSpecctraDSN(board, dsn)
    t = open(dsn).read()
    a, b, c, d = (int(v * 1000) for v in (0.45, W - 0.45, 0.45, H - 0.45))
    plane = "\n    (plane GND (polygon In1.Cu 0 %d %d %d %d %d %d %d %d))" % (a, -c, b, -c, b, -d, a, -d)
    t = re.sub(r"(\(boundary\s*\(path pcb 0[^)]*\)\s*\))", lambda m: m.group(1) + plane, t, count=1)
    t = re.sub(r"(\(layer In1\.Cu\s*\(type) signal", r"\1 power", t)   # In1.Cu = solid GND plane
    ko = ""
    for px, py, qx, qy in plan:
        for ly in ("F.Cu", "In1.Cu", "In2.Cu", "B.Cu"):
            ko += "\n    (keepout \"\" (circle %s 500 %d %d))" % (ly, qx * 1000, -qy * 1000)
        if (px, py) != (qx, qy):
            ko += "\n    (keepout \"\" (path F.Cu 200 %d %d %d %d))" % (px * 1000, -py * 1000, qx * 1000, -qy * 1000)
    e = 700
    for ly in ("F.Cu", "In2.Cu", "B.Cu"):
        ko += "\n    (keepout \"\" (rect %s 0 0 %d %d))" % (ly, e, -int(H * 1000))
        ko += "\n    (keepout \"\" (rect %s %d 0 %d %d))" % (ly, int(W * 1000) - e, int(W * 1000), -int(H * 1000))
        ko += "\n    (keepout \"\" (rect %s 0 0 %d %d))" % (ly, int(W * 1000), -e)
    t = re.sub(r"(\(boundary\s*\(path pcb 0[^)]*\)\s*\))", lambda m: m.group(1) + ko, t, count=1)
    t = t.replace("(clearance 200)", "(clearance 150)").replace("(width 200)", "(width 200)")
    rf = ["/ANT", "/RF_P", "/RF_N", "/RF_X", "/RF_Y", "/RF_Z", "/RF_L2", "/RF_L2m", "/RF_L3m", "/RF_L4m", "/RF_L5m"]
    def gnd_wire(m):
        return '(keepout "" (path %s))' % m.group(1)

    def gnd_via(m):
        return "".join('(keepout "" (circle %s 500 %s %s))\n    ' % (ly, m.group(1), m.group(2))
                       for ly in ("F.Cu", "In1.Cu", "In2.Cu", "B.Cu"))
    t = re.sub(r"\(wire \(path ([^)]*)\)\(net GND\)\(type route\)\)", gnd_wire, t)
    t = re.sub(r'\(via "[^"]*"\s+(-?\d+) (-?\d+) \(net GND\)\(type route\)\)', gnd_via, t)
    t = re.sub(r"\(net GND\s*\(pins[^)]*\)\s*\)", "", t, count=1)
    head, tail = t.split("(class kicad_default", 1)
    tail = re.sub(r"(?<=\s)GND(?=\s)", "", tail, count=1)
    for n in rf:
        tail = re.sub(r"(?<=\s)" + re.escape(n) + r"(?=\s)", "", tail, count=1)
    rfcls = ("(class rf " + " ".join(rf) + "\n      (circuit (use_via \"Via[0-3]_500:250_um\") (use_layer F.Cu))"
             "\n      (rule (width 250) (clearance 150))\n    )\n    ")
    t = head + rfcls + "(class kicad_default" + tail
    open(dsn, "w").write(t)
    tools = os.path.join(HERE, "..", "..", "scratch", "tools")
    if os.path.exists(ses):
        os.remove(ses)
    if os.environ.get("ROUTER", "fr19") == "fr19":
        cmd = ["java"] + JVM_QUIET + ["-jar", os.path.join(tools, "fr19.jar"), "-de", dsn, "-do", ses, "-mp", str(passes)]
    else:
        cmd = [os.path.join(tools, "jdk25", "Contents", "Home", "bin", "java")] + JVM_QUIET + ["-jar", os.path.join(tools, "freerouting-2.5.0.jar"),
               "--gui.enabled=false", "--user_data_path=" + os.path.abspath(os.path.join(tools, "fr25data")),
               "--router.automatic_neckdown=false", "--router.fanout.enabled=false",
               "-de", dsn, "-do", ses, "-mp", str(passes)]
    subprocess.run(cmd, check=False)
    print("ses import:", pcbnew.ImportSpecctraSES(board, ses), flush=True)


def rf_route(board):
    """Hand-routed RF chain: straight top-layer segments, GND shunts via vias."""
    pad = {}
    for f in board.GetFootprints():
        for p in f.Pads():
            pad[(f.GetReference(), p.GetNumber())] = (p.GetX() / MM, p.GetY() / MM)

    def A(ref, n):
        return pad[(ref, n)]

    def trk(net, pts, w=0.25):
        code = board.GetNetcodeFromNetname(net)
        for a, c in zip(pts, pts[1:]):
            t = pcbnew.PCB_TRACK(board)
            t.SetStart(pcbnew.VECTOR2I(mm(a[0]), mm(a[1])))
            t.SetEnd(pcbnew.VECTOR2I(mm(c[0]), mm(c[1])))
            t.SetWidth(mm(w))
            t.SetLayer(pcbnew.F_Cu)
            t.SetNetCode(code)
            board.Add(t)

    def gvia(p, dx, dy):
        q = (p[0] + dx, p[1] + dy)
        trk("GND", [p, q], 0.25)
        v = pcbnew.PCB_VIA(board)
        v.SetPosition(pcbnew.VECTOR2I(mm(q[0]), mm(q[1])))
        v.SetWidth(mm(0.5))
        v.SetDrill(mm(0.25))
        v.SetNetCode(board.GetNetcodeFromNetname("GND"))
        board.Add(v)

    u12, u13 = A("U1", "12"), A("U1", "13")
    trk("/RF_P", [u12, (u12[0], 35.8 + DY), (A("L2", "1")[0], 35.8 + DY), A("L2", "1")], 0.2)
    trk("/RF_P", [A("L2", "1"), A("C32", "1")])
    trk("/RF_N", [u13, (u13[0], 35.8 + DY), (A("L3", "1")[0], 35.8 + DY), A("L3", "1")], 0.2)
    trk("/RF_N", [A("L3", "1"), A("C33", "1")])
    trk("/RF_L2m", [A("L2", "2"), A("L6", "1")])
    trk("/RF_L3m", [A("L3", "2"), A("L7", "1")])
    trk("/RF_L2", [A("L6", "2"), A("C31", "1")])
    yx = 43.6 + DY
    l4 = A("L4", "1")
    trk("/RF_X", [A("C32", "2"), (A("C32", "2")[0], yx), (l4[0], yx), l4], RFW)
    trk("/RF_X", [A("L7", "2"), (A("L7", "2")[0], yx), (l4[0], yx)], RFW)
    trk("/RF_L4m", [A("L4", "2"), A("L8", "1")], RFW)
    ym = A("C34", "1")[1]
    trk("/RF_Y", [A("L8", "2"), (A("L8", "2")[0], ym), A("L5", "1")], RFW)
    trk("/RF_Y", [(A("L8", "2")[0], ym), A("C34", "1")])
    trk("/RF_Y", [(A("L8", "2")[0], ym), A("C39", "1")])
    trk("/RF_L5m", [A("L5", "2"), A("L9", "1")], RFW)
    trk("/RF_Z", [A("L9", "2"), (A("L9", "2")[0], A("C35", "1")[1]), A("C36", "1")], RFW)
    trk("/RF_Z", [(A("L9", "2")[0], A("C35", "1")[1]), A("C35", "1")])
    trk("/ANT", [A("C36", "2"), A("J2", "1")], RFW)
    c31 = A("C31", "2")
    gvia(c31, 1.1, 0)
    gvia(A("C33", "2"), 0, 1.0)
    gvia(A("C34", "2"), 0, 1.0)
    gvia(A("C39", "2"), 0, 1.0)
    gvia(A("C35", "2"), 0, 1.0)


def antenna_keepout(board):
    """Replace the library's very wide keepout with one just over the module's antenna end."""
    u7 = board.FindFootprintByReference("U7")
    for z in list(u7.Zones()):
        u7.Remove(z)
    for g in list(u7.GraphicalItems()):
        if g.GetLayer() == pcbnew.F_CrtYd:
            u7.Remove(g)
    cy = pcbnew.PCB_SHAPE(u7)
    cy.SetShape(pcbnew.SHAPE_T_RECT)
    cy.SetLayer(pcbnew.F_CrtYd)
    cy.SetWidth(mm(0.05))
    cy.SetStart(pcbnew.VECTOR2I(mm(W / 2 - 9.9), mm(5.2)))
    cy.SetEnd(pcbnew.VECTOR2I(mm(W / 2 + 9.9), mm(26.2)))
    u7.Add(cy)
    ko = pcbnew.ZONE(board)
    ko.SetIsRuleArea(True)
    ko.SetDoNotAllowTracks(True)
    ko.SetDoNotAllowVias(True)
    ko.SetDoNotAllowPads(True)
    ko.SetDoNotAllowZoneFills(True)
    ko.SetDoNotAllowFootprints(False)
    ko.SetLayerSet(pcbnew.LSET.AllCuMask())
    o = ko.Outline()
    o.NewOutline()
    for x, y in ((W / 2 - 11, 0), (W / 2 + 11, 0), (W / 2 + 11, 5.6), (W / 2 - 11, 5.6)):
        o.Append(mm(x), mm(y))
    board.Add(ko)


def gnd_zone(board):
    for layer in (pcbnew.In1_Cu,):
        z = pcbnew.ZONE(board)
        z.SetLayer(layer)
        z.SetNetCode(board.GetNetcodeFromNetname("GND"))
        z.SetLocalClearance(mm(0.2))
        z.SetPadConnection(pcbnew.ZONE_CONNECTION_FULL)
        z.SetMinThickness(mm(0.2))
        z.SetIslandRemovalMode(pcbnew.ISLAND_REMOVAL_MODE_ALWAYS)
        o = z.Outline()
        o.NewOutline()
        for x, y in ((0.3, 0.3), (W - 0.3, 0.3), (W - 0.3, H - 0.3), (0.3, H - 0.3)):
            o.Append(mm(x), mm(y))
        board.Add(z)


def plan_pad_vias(board, clr=0.25, skip_within=0.0, only=None):
    """Plan a GND via (with a short stub) next to every GND SMD pad so it reaches the In1.Cu plane."""
    import math
    gnd = board.GetNetcodeFromNetname("GND")
    have = [(v.GetX() / MM, v.GetY() / MM) for v in board.GetTracks() if v.GetClass() == "PCB_VIA" and v.GetNetCode() == gnd]
    items = []
    for f in board.GetFootprints():
        for p in f.Pads():
            if skip_within and not p.IsOnCopperLayer() and p.GetDrillSizeX() == 0:   # paste-only sub-pads aren't obstacles, drilled holes are
                continue
            bb = p.GetBoundingBox()
            items.append((bb.GetLeft() / MM, bb.GetTop() / MM, bb.GetRight() / MM, bb.GetBottom() / MM, p.GetNetCode()))
    segs = []
    for tr in board.GetTracks():
        if skip_within:   # routed board: long diagonal tracks make bounding boxes far too conservative
            s, e = tr.GetStart(), tr.GetEnd()
            segs.append((s.x / MM, s.y / MM, e.x / MM, e.y / MM, tr.GetWidth() / MM, tr.GetNetCode()))
        else:
            bb = tr.GetBoundingBox()
            items.append((bb.GetLeft() / MM, bb.GetTop() / MM, bb.GetRight() / MM, bb.GetBottom() / MM, tr.GetNetCode()))

    def seg_ok(x0, y0, x1, y1, w):
        near = [s for s in segs if s[5] != gnd and min(s[0], s[2]) - s[4] / 2 - w < max(x0, x1) and max(s[0], s[2]) + s[4] / 2 + w > min(x0, x1)
                and min(s[1], s[3]) - s[4] / 2 - w < max(y0, y1) and max(s[1], s[3]) + s[4] / 2 + w > min(y0, y1)]
        n = max(1, int(math.hypot(x1 - x0, y1 - y0) / 0.15))
        for i in range(n + 1):
            x, y = x0 + (x1 - x0) * i / n, y0 + (y1 - y0) * i / n
            for sx, sy, ex, ey, sw, nc in near:
                dx, dy = ex - sx, ey - sy
                l2 = dx * dx + dy * dy
                u = 0.0 if l2 == 0 else max(0.0, min(1.0, ((x - sx) * dx + (y - sy) * dy) / l2))
                if math.hypot(x - sx - u * dx, y - sy - u * dy) < w + sw / 2:
                    return False
        return True

    def clear(x0, y0, x1, y1, w):
        a, b, c, d = min(x0, x1) - w, min(y0, y1) - w, max(x0, x1) + w, max(y0, y1) + w
        if min(a, b) < 0.6 or c > W - 0.6 or d > H - 0.6:
            return False
        if c > W / 2 - 11 and a < W / 2 + 11 and b < 5.9:
            return False
        if any(a < r and c > l and b < bt and d > tp and nc != gnd for l, tp, r, bt, nc in items):
            return False
        if skip_within and any(math.hypot(x1 - vx, y1 - vy) < 0.55 for vx, vy in have):
            return False
        return seg_ok(x0, y0, x1, y1, w) if skip_within else True

    gsegs = [s for s in segs if s[5] == gnd]

    def on_track_spot(px, py):
        """Nearest clear point on GND copper connected to the pad; a via there needs no stub."""
        reach, frontier, seen = [], [(px, py)], set()
        while frontier:
            fx, fy = frontier.pop()
            for i, (sx, sy, ex, ey, sw, nc) in enumerate(gsegs):
                if i in seen:
                    continue
                for (ax, ay), (cx, cy) in (((sx, sy), (ex, ey)), ((ex, ey), (sx, sy))):
                    if math.hypot(ax - fx, ay - fy) < 0.1:
                        seen.add(i)
                        reach.append((sx, sy, ex, ey))
                        frontier.append((cx, cy))
                        break
        best = None
        for sx, sy, ex, ey in reach:
            n = max(1, int(math.hypot(ex - sx, ey - sy) / 0.1))
            for k in range(n + 1):
                x, y = sx + (ex - sx) * k / n, sy + (ey - sy) * k / n
                d = math.hypot(x - px, y - py)
                if d <= 3.0 and (best is None or d < best[0]) and clear(x, y, x, y, 0.42):
                    best = (d, x, y)
        return best

    plan = []
    miss = 0
    for f in list(board.GetFootprints()):
        for p in f.Pads():
            if p.GetNetCode() != gnd or p.GetAttribute() != pcbnew.PAD_ATTRIB_SMD or (f.GetReference() == "U7" and p.GetNumber() == "41"):
                continue
            if only and f.GetReference() not in only:
                continue
            px, py = p.GetPosition().x / MM, p.GetPosition().y / MM
            if skip_within and any(math.hypot(vx - px, vy - py) < skip_within for vx, vy in have):
                continue
            bb = p.GetBoundingBox()
            hw = max(bb.GetWidth(), bb.GetHeight()) / MM / 2
            done = False
            out_dirs = []   # GND tracks already leaving this pad; a new stub at a sharp angle to them makes a copper sliver
            if skip_within:
                for sx, sy, ex, ey, sw, nc in segs:
                    if nc != gnd:
                        continue
                    for (ax, ay), (cx, cy) in (((sx, sy), (ex, ey)), ((ex, ey), (sx, sy))):
                        n = math.hypot(cx - ax, cy - ay)
                        if math.hypot(ax - px, ay - py) < 0.1 and n > 0:
                            out_dirs.append(((cx - ax) / n, (cy - ay) / n))
            if skip_within and bb.GetWidth() / MM >= 2.2 and bb.GetHeight() / MM >= 2.2:   # routed board: exposed pad gets thermal vias inside it first
                n0 = len(plan)
                for ox, oy in ((-.7, -.7), (.7, -.7), (-.7, .7), (.7, .7)):
                    if clear(px + ox, py + oy, px + ox, py + oy, 0.42):
                        plan.append((px + ox, py + oy, px + ox, py + oy))
                        have.append((px + ox, py + oy))
                if len(plan) > n0:
                    continue
            for dist in (hw + 0.6, hw + 0.8, hw + 1.1, hw + 1.5, hw + 2.0):
                for ang in range(0, 360, 15):
                    qx, qy = px + dist * math.cos(math.radians(ang)), py + dist * math.sin(math.radians(ang))
                    if any(math.cos(math.radians(ang)) * dx + math.sin(math.radians(ang)) * dy > 0.82 for dx, dy in out_dirs):
                        continue
                    if clear(qx, qy, qx, qy, 0.42) and clear(px, py, qx, qy, 0.27):
                        plan.append((px, py, qx, qy))
                        have.append((qx, qy))
                        items.append((qx - .3, qy - .3, qx + .3, qy + .3, gnd))
                        items.append((min(px, qx) - .1, min(py, qy) - .1, max(px, qx) + .1, max(py, qy) + .1, gnd))
                        done = True
                        break
                if done:
                    break
            if not done and skip_within:
                spot = on_track_spot(px, py)
                if spot:
                    plan.append((spot[1], spot[2], spot[1], spot[2]))
                    have.append((spot[1], spot[2]))
                    done = True
            bw, bh = bb.GetWidth() / MM, bb.GetHeight() / MM
            if not done and bw >= 2.2 and bh >= 2.2:   # exposed pad: thermal vias inside it
                for ox, oy in ((-.7, -.7), (.7, -.7), (-.7, .7), (.7, .7)):
                    if skip_within and not clear(px + ox, py + oy, px + ox, py + oy, 0.42):
                        continue
                    plan.append((px + ox, py + oy, px + ox, py + oy))
                done = True
            if not done:
                miss += 1
                print("WARN no GND via spot for", f.GetReference(), p.GetNumber())
    print("pad vias planned:", len(plan), "missing:", miss)
    return plan


def apply_pad_vias(board, plan, refs=None, ties=None):
    gnd = board.GetNetcodeFromNetname("GND")
    # GND pins that sit beside an exposed pad: tie them straight into it
    for ref, pins, ep in (ties or (("U1", ("19",), "21"), ("U3", ("6", "8", "15"), "17"))):
        if refs and ref not in refs:
            continue
        f = board.FindFootprintByReference(ref)
        e = [p for p in f.Pads() if p.GetNumber() == ep][0].GetBoundingBox()
        for p in f.Pads():
            if p.GetNumber() in pins:
                px, py = p.GetX() / MM, p.GetY() / MM
                qx = min(max(px, e.GetLeft() / MM + .25), e.GetRight() / MM - .25)
                qy = min(max(py, e.GetTop() / MM + .25), e.GetBottom() / MM - .25)
                tr = pcbnew.PCB_TRACK(board)
                tr.SetLayer(pcbnew.F_Cu)
                tr.SetStart(pcbnew.VECTOR2I(mm(px), mm(py)))
                tr.SetEnd(pcbnew.VECTOR2I(mm(qx), mm(qy)))
                tr.SetWidth(mm(0.2))
                tr.SetNetCode(gnd)
                board.Add(tr)
    for px, py, qx, qy in plan:
        if (px, py) != (qx, qy):
            tr = pcbnew.PCB_TRACK(board)
            tr.SetLayer(pcbnew.F_Cu)
            tr.SetStart(pcbnew.VECTOR2I(mm(px), mm(py)))
            tr.SetEnd(pcbnew.VECTOR2I(mm(qx), mm(qy)))
            tr.SetWidth(mm(0.2))
            tr.SetNetCode(gnd)
            board.Add(tr)
        v = pcbnew.PCB_VIA(board)
        v.SetPosition(pcbnew.VECTOR2I(mm(qx), mm(qy)))
        v.SetWidth(mm(0.5))
        v.SetDrill(mm(0.25))
        v.SetNetCode(gnd)
        board.Add(v)


def stitch(board, pitch=4.0, clr=0.55):
    """GND stitching vias on a grid, only where clear of other copper and the antenna keepout."""
    gnd = board.GetNetcodeFromNetname("GND")
    items = []
    for f in board.GetFootprints():
        for p in f.Pads():
            bb = p.GetBoundingBox()
            items.append((bb.GetLeft() / MM, bb.GetTop() / MM, bb.GetRight() / MM, bb.GetBottom() / MM, p.GetNetCode()))
    for t in board.GetTracks():
        bb = t.GetBoundingBox()
        items.append((bb.GetLeft() / MM, bb.GetTop() / MM, bb.GetRight() / MM, bb.GetBottom() / MM, t.GetNetCode()))
    n = 0
    y = 4.0
    while y < H - 2:
        x = 3.0 + (pitch / 2 if int(y / pitch) % 2 else 0)
        while x < W - 2:
            ko = W / 2 - 24 - 1 < x < W / 2 + 24 + 1 and y < 7.0
            hit = any(a - clr < x < c + clr and b - clr < y < d + clr and nc != gnd for a, b, c, d, nc in items)
            hit = hit or any(a - 0.4 < x < c + 0.4 and b - 0.4 < y < d + 0.4 for a, b, c, d, nc in items if nc == gnd)
            if not ko and not hit:
                v = pcbnew.PCB_VIA(board)
                v.SetPosition(pcbnew.VECTOR2I(mm(x), mm(y)))
                v.SetWidth(mm(0.5))
                v.SetDrill(mm(0.25))
                v.SetNetCode(gnd)
                board.Add(v)
                items.append((x - .3, y - .3, x + .3, y + .3, gnd))
                n += 1
            x += pitch
        y += pitch
    print("stitching vias:", n)


def patch_rules(d=None, min_track=None):
    import json
    p = os.path.join(d or BUILD, "TPMS_Board.kicad_pro")
    j = json.load(open(p))
    r = j["board"]["design_settings"]["rules"]
    r["min_copper_edge_clearance"] = 0.3
    r["min_clearance"] = 0.15
    r["min_through_hole_diameter"] = 0.2
    if min_track:
        r["min_track_width"] = min_track
    j["net_settings"]["classes"][0]["clearance"] = 0.15
    json.dump(j, open(p, "w"), indent=2)


def route25_flow(board, passes=40):
    """Freerouting 2.5.0 with minimal constraints: only the locked RF chain is pre-routed; GND stays a normal net with the In1 plane."""
    import shutil, subprocess
    out = os.path.join(BUILD, "fr25")
    os.makedirs(out, exist_ok=True)
    dsn, ses = os.path.join(out, "route.dsn"), os.path.join(out, "route.ses")
    for t in board.GetTracks():
        t.SetLocked(True)
    cc = {"C22", "C23", "C24", "Y1"}   # RF-critical GND returns stay fixed
    apply_pad_vias(board, plan_pad_vias(board, only=cc), cc if "--no-ties" in sys.argv else cc | {"U1"}, ties=(("U1", ("16", "19"), "21"),))
    for t in board.GetTracks():
        t.SetLocked(True)
    nc = board.GetDesignSettings().m_NetSettings.GetDefaultNetclass()
    nc.SetClearance(mm(0.15))
    nc.SetTrackWidth(mm(0.2))
    gnd_zone(board)
    pcbnew.ExportSpecctraDSN(board, dsn)
    t = open(dsn).read()
    head, tail = t.split("(class kicad_default", 1)
    tail = re.sub(r"(?<=\s)GND(?=\s)", "", tail, count=1)
    tail = tail.replace('(use_via "Via[0-3]_500:250_um")', '(use_via "Via[0-3]_500:250_um")\n        (use_layer F.Cu In2.Cu B.Cu)', 1)   # signals stay off the In1 GND plane
    gcls = '(class gnd GND (circuit (use_via "Via[0-3]_500:250_um")) (rule (width 200) (clearance 150)))\n    '
    for n in ("/USB_DN_C", "/USB_DP_C"):
        tail = re.sub(r"(?<=\s)" + re.escape(n) + r"(?=\s)", "", tail, count=1)
    gcls += ('(class usb /USB_DN_C /USB_DP_C (circuit (use_via "Via[0-3]_500:250_um") (use_layer F.Cu In2.Cu B.Cu))'
             ' (rule (width 150) (clearance 150)))\n    ')   # 0.15 mm D+/D- escape from the 0.5 mm pitch USB-C pads
    t = head + gcls + "(class kicad_default" + tail
    open(dsn, "w").write(t)
    if os.path.exists(ses):
        os.remove(ses)
    tools = os.path.join(HERE, "..", "..", "scratch", "tools")
    cmd = [os.path.join(tools, "jdk25", "Contents", "Home", "bin", "java")] + JVM_QUIET + ["-jar", os.path.join(tools, "freerouting-2.5.0.jar"),
           "--gui.enabled=false", "--user_data_path=" + os.path.abspath(os.path.join(tools, "fr25data")),
           "--router.copperToEdgeClearanceUm=300", "--router.automatic_neckdown=" + ("true" if "--neck" in sys.argv else "false"),
           "-de", dsn, "-do", ses, "-mp", str(passes)]
    subprocess.run(cmd, check=False)
    print("ses import:", pcbnew.ImportSpecctraSES(board, ses), flush=True)
    apply_pad_vias(board, plan_pad_vias(board, skip_within=1.3), {"U3"})   # remaining GND returns, added after routing in free space only
    stitch(board)
    pcb = os.path.join(out, "TPMS_Board.kicad_pcb")
    board.Save(pcb)
    shutil.copy(os.path.join(BUILD, "TPMS_Board.kicad_pro"), os.path.join(out, "TPMS_Board.kicad_pro"))
    patch_rules(out, 0.15)
    subprocess.run(["/Applications/KiCad/KiCad.app/Contents/MacOS/kicad-cli", "pcb", "drc", "--refill-zones",
                    "--save-board", "--severity-error", "-o", os.path.join(out, "drc.rpt"), pcb],
                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    print("fr25 saved")


if __name__ == "__main__":
    comps, nets = read_netlist(os.path.join(BUILD, "net.net"))
    board = build_board(comps, nets)
    place(board)
    fix_vias(board)
    outline(board)
    antenna_keepout(board)
    rf_route(board)
    if "--route25" in sys.argv:
        route25_flow(board)
        sys.exit(0)
    if "--route" in sys.argv:
        plan = plan_pad_vias(board)
        route(board, plan)
        board.Save(os.path.join(BUILD, "TPMS_Board.kicad_pcb"))
        apply_pad_vias(board, plan)
        stitch(board)
        gnd_zone(board)
    board.Save(os.path.join(BUILD, "TPMS_Board.kicad_pcb"))
    print("saved")
    patch_rules()
    if "--route" in sys.argv:
        import subprocess
        pcb = os.path.join(BUILD, "TPMS_Board.kicad_pcb")
        subprocess.run(["/Applications/KiCad/KiCad.app/Contents/MacOS/kicad-cli", "pcb", "drc", "--refill-zones",
                        "--save-board", "--severity-error", "-o", os.path.join(BUILD, "drc.rpt"), pcb],
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

