"""Verification gate. Run after pcb.py --route with KiCad's python; exits non-zero on any FAIL.

  /Applications/KiCad/KiCad.app/Contents/Frameworks/Python.framework/Versions/Current/bin/python3 verify.py

Checks: DRC at all severities, power-path current capacity, GND return distances, antenna keepout, In1 plane signals, connector direction at the board edge, RF isolation (J2 footprint, RF column, CC1101 supply, ESP32 antenna margin).
Limits and the power path list live in constraints.py.
"""
import os, sys, math, heapq, json, subprocess, re
import pcbnew
import constraints as K

HERE = os.path.dirname(os.path.abspath(__file__))
BUILD = os.path.join(HERE, "..", "build")
PCB = os.path.join(BUILD, "TPMS_Board.kicad_pcb")
M = 1e6
RHO = 1.72e-8
R_VIA = 0.0015
LAYERS = [pcbnew.F_Cu, pcbnew.In1_Cu, pcbnew.In2_Cu, pcbnew.B_Cu]
fails, warns = [], []


def fail(msg):
    fails.append(msg)
    print("  FAIL:", msg)


def warn(msg):
    warns.append(msg)
    print("  warn:", msg)


def thick(layer):
    return K.T_OUTER if layer in (pcbnew.F_Cu, pcbnew.B_Cu) else K.T_INNER


def ipc_amps(width_mm, layer, rise=None):
    k = 0.048 if layer in (pcbnew.F_Cu, pcbnew.B_Cu) else 0.024
    return k * (rise or K.RISE_C) ** 0.44 * ((width_mm / 0.0254) * (thick(layer) * 1e6 / 25.4)) ** 0.725


def check_drc():
    print("DRC (all severities)")
    out = os.path.join(BUILD, "verify_drc.json")
    subprocess.run(["/Applications/KiCad/KiCad.app/Contents/MacOS/kicad-cli", "pcb", "drc", "--severity-error", "--severity-warning",
                    "--format", "json", "-o", out, PCB], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    j = json.load(open(out))
    counts = {}
    for v in j["violations"] + j.get("unconnected_items", []):
        counts.setdefault((v["severity"], v["type"]), 0)
        counts[(v["severity"], v["type"])] += 1
    for (sev, typ), n in sorted(counts.items()):
        if sev == "error" or typ not in K.ALLOWED_WARNINGS:
            fail("DRC %s %s x%d" % (sev, typ, n))
    ok = sum(n for (s, t), n in counts.items() if s == "warning" and t in K.ALLOWED_WARNINGS)
    print("  %d allowed cosmetic warnings (%s)" % (ok, ", ".join(sorted(K.ALLOWED_WARNINGS))))
    os.remove(out)


def graph(b, netname):
    edges = {}
    anchors = []
    for f in b.GetFootprints():
        for p in f.Pads():
            if p.GetNetname() == netname:
                anchors.append((p.GetX() / M, p.GetY() / M))
    for t in b.GetTracks():
        if t.GetClass() == "PCB_VIA" and t.GetNetname() == netname:
            anchors.append((t.GetX() / M, t.GetY() / M))

    def snap(x, y):
        for ax, ay in anchors:
            if math.hypot(ax - x, ay - y) < 0.06:
                return (round(ax, 3), round(ay, 3))
        return (round(x, 3), round(y, 3))

    def add(a, c, r, meta):
        edges.setdefault(a, []).append((c, r, meta))
        edges.setdefault(c, []).append((a, r, meta))

    for t in b.GetTracks():
        if t.GetNetname() != netname:
            continue
        if t.GetClass() == "PCB_VIA":
            xy = snap(t.GetX() / M, t.GetY() / M)
            for i in range(3):
                add((xy, LAYERS[i]), (xy, LAYERS[i + 1]), R_VIA, ("via", 0, 0))
        else:
            s, e = t.GetStart(), t.GetEnd()
            w = t.GetWidth() / M
            r = RHO * (t.GetLength() / M * 1e-3) / (w * 1e-3 * thick(t.GetLayer()))
            add((snap(s.x / M, s.y / M), t.GetLayer()), (snap(e.x / M, e.y / M), t.GetLayer()), r, ("trk", w, t.GetLayer()))
    pads = {}
    for f in b.GetFootprints():
        for p in f.Pads():
            if p.GetNetname() != netname:
                continue
            xy = snap(p.GetX() / M, p.GetY() / M)
            through = p.GetAttribute() == pcbnew.PAD_ATTRIB_PTH
            lays = LAYERS if through else [pcbnew.F_Cu if p.IsOnLayer(pcbnew.F_Cu) else pcbnew.B_Cu]
            pads.setdefault((f.GetReference(), p.GetNumber()), []).extend((xy, l) for l in lays)
            if through:
                for i in range(3):
                    add((xy, LAYERS[i]), (xy, LAYERS[i + 1]), 0.0005, ("pth", 0, 0))
    return edges, pads


def shortest(edges, srcs, dsts):
    dist = {s: 0.0 for s in srcs}
    prev = {}
    pq = [(0.0, i, s) for i, s in enumerate(srcs)]
    heapq.heapify(pq)
    cnt = len(pq)
    done = None
    while pq:
        d, _, u = heapq.heappop(pq)
        if d > dist.get(u, 1e9):
            continue
        if u in dsts:
            done = u
            break
        for v, r, meta in edges.get(u, []):
            nd = d + r
            if nd < dist.get(v, 1e9):
                dist[v] = nd
                prev[v] = (u, meta)
                cnt += 1
                heapq.heappush(pq, (nd, cnt, v))
    if done is None:
        return None
    path, u = [], done
    while u in prev:
        path.append(prev[u][1])
        u = prev[u][0]
    return dist[done], path


def check_power(b):
    print("Power paths (nominal at %.0f C rise, fault/limit current at %.0f C; parallel paths ignored)" % (K.RISE_C, K.RISE_FAULT_C))
    names = {str(n).lstrip("/"): str(n) for n in b.GetNetsByName().keys()}
    for net, sref, dref, inom, ilim, why in K.POWER_PATHS:
        edges, pads = graph(b, names[net])
        src = [n for (r, pn), ns in pads.items() if r == sref for n in ns]
        dst = set(n for (r, pn), ns in pads.items() if r == dref for n in ns)
        res = shortest(edges, src, dst) if src and dst else None
        if res is None:
            fail("%s %s->%s not connected" % (net, sref, dref))
            continue
        r, path = res
        trk = [(w, l) for k, w, l in path if k == "trk"]
        worst = min(trk, key=lambda x: ipc_amps(*x), default=None)
        cap = ipc_amps(*worst) if worst else 99.0
        lays = sorted({pcbnew.BOARD_GetStandardLayerName(l) if hasattr(pcbnew, "BOARD_GetStandardLayerName") else str(l) for w, l in trk})
        line = "%-9s %-3s->%-3s %4.0f mohm  %3.0f mV@%.2fA  min %.2f mm  cap %.2f A" % (net, sref, dref, r * 1000, r * inom * 1000, inom, worst[0] if worst else 0, cap)
        if any(l in (pcbnew.In1_Cu, pcbnew.In2_Cu) for w, l in trk):
            fail("%s %s->%s routed on an inner layer (%s)" % (net, sref, dref, line))
        elif cap < inom:
            fail("%s capacity below nominal (%s)" % (net, line))
        elif ipc_amps(*worst, rise=K.RISE_FAULT_C) < ilim:
            fail("%s cannot carry its %.2f A limit even at %.0f C rise (%s) - %s" % (net, ilim, K.RISE_FAULT_C, line, why))
        else:
            print("  ok  ", line, " | %.2f A limit needs %.0f C" % (ilim, K.RISE_C * (ilim / cap) ** (1 / 0.44)))


def check_gnd_returns(b):
    print("GND return distances (pad to nearest GND via)")
    vias = [(v.GetX() / M, v.GetY() / M) for v in b.GetTracks() if v.GetClass() == "PCB_VIA" and v.GetNetname() == "GND"]
    worst = []
    for f in b.GetFootprints():
        ref = f.GetReference()
        for p in f.Pads():
            if p.GetNetname() != "GND" or p.GetAttribute() != pcbnew.PAD_ATTRIB_SMD or (ref == "U7" and p.GetNumber() == "41"):
                continue
            if re.match(r"[A-Z]+", ref).group() not in K.RETURN_MATTERS:
                continue
            x, y = p.GetX() / M, p.GetY() / M
            d = min(math.hypot(vx - x, vy - y) for vx, vy in vias)
            lim = (K.MAX_GND_VIA_DIST["XTAL"] if ref in K.XTAL_PARTS else K.MAX_GND_VIA_DIST["RF"] if ref in K.RF_PARTS
                   else K.MAX_GND_VIA_DIST["POWER"] if ref in K.POWER_GND_PARTS else K.MAX_GND_VIA_DIST["ALL"])
            if d > lim:
                fail("%s pad %s is %.2f mm from a GND via (limit %.1f)" % (ref, p.GetNumber(), d, lim))
            worst.append((d, ref + "." + p.GetNumber()))
    worst.sort(reverse=True)
    print("  %d SMD GND pads, worst %s" % (len(worst), ", ".join("%s %.2f" % (n, d) for d, n in worst[:4])))


def check_polarity(b):
    print("Diode and LED polarity (anode/cathode nets)")
    names = {str(n).lstrip("/"): str(n) for n in b.GetNetsByName().keys()}
    bad = 0
    for ref, (an, ca) in K.DIODE_ORIENT.items():
        f = b.FindFootprintByReference(ref)
        pads = {p.GetNumber(): p.GetNetname() for p in f.Pads()}
        if pads.get("1") != names[ca] or pads.get("2") != names[an]:
            fail("%s reversed or wrong nets: cathode %s (want %s), anode %s (want %s)" % (ref, pads.get("1"), ca, pads.get("2"), an))
            bad += 1
    if not bad:
        print("  %d diodes/LEDs correct" % len(K.DIODE_ORIENT))


def check_connector_faces(b):
    print("Connector direction (mating face toward its board edge)")
    bb = b.GetBoardEdgesBoundingBox()
    edge_at = {"left": bb.GetLeft() / M, "right": bb.GetRight() / M, "top": bb.GetTop() / M, "bottom": bb.GetBottom() / M}
    edge_dir = {"left": (-1, 0), "right": (1, 0), "top": (0, -1), "bottom": (0, 1)}
    for ref, edge in K.EDGE_CONNECTORS.items():
        f = b.FindFootprintByReference(ref)
        name = str(f.GetFPID().GetLibItemName())
        face = next((v for pat, v in K.CONNECTOR_FACE.items() if re.search(pat, name)), None)
        if face is None:
            fail("%s: footprint %s has no entry in constraints.CONNECTOR_FACE (vertical, or add its mating-face direction)" % (ref, name))
            continue
        r = math.radians(f.GetOrientationDegrees())
        dx = face[0] * math.cos(r) + face[1] * math.sin(r)
        dy = -face[0] * math.sin(r) + face[1] * math.cos(r)
        wx, wy = edge_dir[edge]
        if dx * wx + dy * wy < 0.99:
            fail("%s at rotation %g faces (%.0f, %.0f) but must face the %s edge (%d, %d)" % (ref, f.GetOrientationDegrees(), dx, dy, edge, wx, wy))
            continue
        c = f.GetCourtyard(pcbnew.F_CrtYd).BBox()
        side = {"left": c.GetLeft(), "right": c.GetRight(), "top": c.GetTop(), "bottom": c.GetBottom()}[edge] / M
        gap = side - edge_at[edge]
        if abs(gap) > K.FACE_EDGE_TOL:
            fail("%s faces the %s edge but its courtyard is %+.2f mm from it (limit %.1f)" % (ref, edge, gap, K.FACE_EDGE_TOL))
        else:
            print("  %s faces the %s edge, courtyard %+.2f mm from it" % (ref, edge, gap))


def copper_in(b, rect):
    """{(layer, net): mm of track, or via count under the key ("via", net)} touching rect on any copper layer."""
    acc = {}
    for t in b.GetTracks():
        net = t.GetNetname()
        if t.GetClass() == "PCB_VIA":
            h = t.GetWidth(t.TopLayer()) / M / 2
            x, y = t.GetX() / M, t.GetY() / M
            if rect[0] - h < x < rect[2] + h and rect[1] - h < y < rect[3] + h:
                acc[("via", net)] = acc.get(("via", net), 0) + 1
        else:
            s, e = t.GetStart(), t.GetEnd()
            w = t.GetWidth() / M
            x1, y1, x2, y2 = s.x / M, s.y / M, e.x / M, e.y / M
            length = math.hypot(x2 - x1, y2 - y1)
            n = max(1, int(length / 0.05))
            hit = sum(1 for i in range(n + 1) if rect[0] - w / 2 < x1 + (x2 - x1) * i / n < rect[2] + w / 2 and rect[1] - w / 2 < y1 + (y2 - y1) * i / n < rect[3] + w / 2)
            if hit:
                acc[(t.GetLayerName(), net)] = acc.get((t.GetLayerName(), net), 0) + length * hit / (n + 1)
    return acc


def check_rf_isolation(b):
    print("RF isolation (J2 footprint, RF column, CC1101 supply, ESP32 antenna margin)")
    cy = b.FindFootprintByReference("J2").GetCourtyard(pcbnew.F_CrtYd).BBox()
    jr = (cy.GetLeft() / M, cy.GetTop() / M, cy.GetRight() / M, cy.GetBottom() / M)
    bad = sorted(k for k in copper_in(b, jr) if k[1] not in K.J2_CLEAR_NETS)
    if bad:
        fail("J2 footprint holds copper besides the antenna feed: " + ", ".join("%s %s" % k for k in bad))
    else:
        print("  J2 footprint: only the antenna feed")
    x0, y0, x1, y1 = K.RF_COLUMN
    feed = sorted(k for k in copper_in(b, (x0, K.RF_FEED_Y, x1, y1)) if k[1] not in K.RF_COLUMN_NETS)
    match = sorted(k for k in copper_in(b, (x0, y0, x1, K.RF_FEED_Y)) if k[1] not in K.RF_COLUMN_NETS and not (k[0] == "B.Cu" and k[1] in K.RF_COLUMN_BCU_OK))
    if feed:
        fail("RF antenna feed section (y %.1f..%.1f) holds other nets: %s" % (K.RF_FEED_Y, y1, ", ".join("%s %s" % k for k in feed)))
    if match:
        fail("RF matching network section (y %.1f..%.1f) holds forbidden copper (only quiet DC nets on B.Cu are allowed): %s" % (y0, K.RF_FEED_Y, ", ".join("%s %s" % k for k in match)))
    if not feed and not match:
        print("  RF column: matching network and antenna feed clear (B.Cu: %s)" % (", ".join(sorted(k[1] for k in copper_in(b, (x0, y0, x1, K.RF_FEED_Y)) if k[0] == "B.Cu" and k[1] not in K.RF_COLUMN_NETS)) or "nothing"))
    bad = sorted(k for k in copper_in(b, K.ANT_MARGIN) if k[1].startswith(K.ANT_MARGIN_NO))
    if bad:
        fail("signals in the margin below the ESP32 antenna keepout: " + ", ".join("%s %s" % k for k in bad))
    else:
        print("  ESP32 antenna margin: no SPI, CC, USB, UART or ESP signals")
    fb, u1 = b.FindFootprintByReference("FB1"), b.FindFootprintByReference("U1")
    d = math.hypot((fb.GetX() - u1.GetX()) / M, (fb.GetY() - u1.GetY()) / M)
    if d > K.CC_FB_MAX:
        fail("FB1 is %.1f mm from the CC1101 (limit %.1f)" % (d, K.CC_FB_MAX))
    edges, pads = graph(b, "/+3V3_CC")
    caps = {n for k, ns in pads.items() if k[0].startswith("C") for n in ns}

    def length(r, meta):
        return r * (meta[1] * 1e-3) * thick(meta[2]) / RHO * 1e3 if meta[0] == "trk" else 0.0

    out = []
    for pin, lim in sorted(K.CC_SUPPLY_MAX.items(), key=lambda kv: int(kv[0])):
        starts = pads.get(("U1", pin))
        if not starts:
            fail("U1 pin %s is not connected to /+3V3_CC" % pin)
            continue
        dist, pq = {n: 0.0 for n in starts}, [(0.0, i, n) for i, n in enumerate(starts)]
        heapq.heapify(pq)
        cnt, best = len(pq), None
        while pq:
            dd, _, u = heapq.heappop(pq)
            if dd > dist.get(u, 1e9):
                continue
            if u in caps:
                best = dd
                break
            for v, r, meta in edges.get(u, []):
                nd = dd + length(r, meta)
                if nd < dist.get(v, 1e9):
                    dist[v] = nd
                    cnt += 1
                    heapq.heappush(pq, (nd, cnt, v))
        if best is None or best > lim:
            fail("CC1101 supply pin %s is %s from its decoupling capacitor (limit %.1f mm)" % (pin, "not connected to one" if best is None else "%.1f mm" % best, lim))
        out.append("%s:%.1f" % (pin, best if best is not None else -1))
    print("  CC1101 supply pin to nearest decoupling cap, mm (pin:routed distance): " + "  ".join(out))
    stop = caps | {n for k, ns in pads.items() if k[0] == "FB1" for n in ns}

    def reach(pins):
        seen = {n for p in pins for n in pads.get(("U1", p), [])}
        todo = list(seen)
        while todo:
            u = todo.pop()
            if u in stop:
                continue
            for v, _, _ in edges.get(u, []):
                if v not in seen:
                    seen.add(v)
                    todo.append(v)
        return seen

    joined = []
    for i, ga in enumerate(K.CC_PIN_GROUPS):
        ra = reach(ga)
        for gb in K.CC_PIN_GROUPS[i + 1:]:
            if ra & {n for p in gb for n in pads.get(("U1", p), [])}:
                joined.append("%s with %s" % ("/".join(ga), "/".join(gb)))
    if joined:
        fail("CC1101 supply pins joined by copper that does not pass a capacitor or FB1 (datasheet: power -> capacitor -> pin): " + ", ".join(joined))
    else:
        print("  CC1101 supply pin groups 4/9/11 and 14/15 meet only through a capacitor or FB1")
    xo = [(t.GetStart().x / M, t.GetStart().y / M, t.GetEnd().x / M, t.GetEnd().y / M, t.GetWidth() / M) for t in b.GetTracks()
          if t.GetClass() != "PCB_VIA" and t.GetNetname() in K.XTAL_NETS]
    for f in b.GetFootprints():
        for p in f.Pads():
            if p.GetNetname() in K.XTAL_NETS:
                bb = p.GetBoundingBox()
                xo.append((p.GetX() / M, p.GetY() / M, p.GetX() / M, p.GetY() / M, max(bb.GetWidth(), bb.GetHeight()) / M))

    def gap(px, py, r):
        best = 1e9
        for sx, sy, ex, ey, w in xo:
            dx, dy = ex - sx, ey - sy
            l2 = dx * dx + dy * dy
            u = 0.0 if l2 == 0 else max(0.0, min(1.0, ((px - sx) * dx + (py - sy) * dy) / l2))
            best = min(best, math.hypot(px - sx - u * dx, py - sy - u * dy) - w / 2 - r)
        return best

    near = sorted("%s %.2f mm" % (t.GetNetname(), gap(t.GetX() / M, t.GetY() / M, 0.25)) for t in b.GetTracks()
                  if t.GetClass() == "PCB_VIA" and t.GetNetname() != "GND" and t.GetNetname() not in K.XTAL_NETS | K.XTAL_VIA_OK and gap(t.GetX() / M, t.GetY() / M, 0.25) < K.XTAL_VIA_CLEAR)
    if near:
        fail("vias closer than %.1f mm to the crystal tracks and pads: %s" % (K.XTAL_VIA_CLEAR, ", ".join(near)))
    else:
        print("  crystal: no signal via within %.1f mm of the crystal tracks and pads" % K.XTAL_VIA_CLEAR)


def check_keepout_and_plane(b):
    print("Antenna keepout and In1 plane")
    W = 52.0
    x0, x1, y1 = W / 2 - 11, W / 2 + 11, 5.6
    for t in b.GetTracks():
        s, e = t.GetStart(), t.GetEnd()
        half = (t.GetWidth(t.TopLayer()) if t.GetClass() == "PCB_VIA" else t.GetWidth()) / M / 2
        n = max(1, int(math.hypot(e.x - s.x, e.y - s.y) / M / 0.05))
        for i in range(n + 1):   # exact segment geometry; a long diagonal's bounding box can overlap the keepout without entering it
            x, y = (s.x + (e.x - s.x) * i / n) / M, (s.y + (e.y - s.y) * i / n) / M
            if x0 - half < x < x1 + half and y - half < y1:
                fail("copper in the antenna keepout: %s on layer %s" % (t.GetNetname(), t.GetLayerName()))
                break
    for f in b.GetFootprints():
        if f.GetReference() == "U7":
            continue
        for p in f.Pads():
            bb = p.GetBoundingBox()
            if bb.GetRight() / M > x0 and bb.GetLeft() / M < x1 and bb.GetTop() / M < y1:
                fail("pad %s.%s in the antenna keepout" % (f.GetReference(), p.GetNumber()))
    sig = {t.GetNetname() for t in b.GetTracks() if t.GetClass() != "PCB_VIA" and t.GetLayer() == pcbnew.In1_Cu and t.GetNetname() != "GND"}
    if sig:
        fail("signal tracks on the In1 GND plane: %s" % sorted(sig))
    else:
        print("  keepout clear, no signals on In1")


def check_ep_vias(b):
    print("Exposed pad GND vias")
    for ref, (pn, off, centre) in K.EP_VIAS.items():
        want = 4 + (1 if centre else 0)
        pad = [p for p in b.FindFootprintByReference(ref).Pads() if p.GetNumber() == pn][0]
        bb = pad.GetBoundingBox()
        n = sum(1 for t in b.GetTracks() if t.GetClass() == "PCB_VIA" and t.GetNetname() == "GND"
                and bb.GetLeft() < t.GetPosition().x < bb.GetRight() and bb.GetTop() < t.GetPosition().y < bb.GetBottom())
        if n < want:
            fail("%s exposed pad has %d GND vias (want %d)" % (ref, n, want))
        else:
            print("  %s: %d vias in the pad (want %d)" % (ref, n, want))


def check_rf_lengths(b):
    print("RF net lengths (hand-routed matching network)")
    for net, lim in K.RF_NET_MAX.items():
        n = sum(math.hypot(t.GetEnd().x - t.GetStart().x, t.GetEnd().y - t.GetStart().y) / M
                for t in b.GetTracks() if t.GetClass() == "PCB_TRACK" and t.GetNetname() == "/" + net)
        if n > lim:
            fail("/%s is %.1f mm long (limit %.1f)" % (net, n, lim))
        else:
            print("  /%s %.1f mm (limit %.1f)" % (net, n, lim))


if __name__ == "__main__":
    board = pcbnew.LoadBoard(PCB)
    check_drc()
    check_polarity(board)
    check_connector_faces(board)
    check_rf_isolation(board)
    check_power(board)
    check_gnd_returns(board)
    check_keepout_and_plane(board)
    check_ep_vias(board)
    check_rf_lengths(board)
    print("\nRESULT: %d FAIL, %d warnings" % (len(fails), len(warns)))
    sys.exit(1 if fails else 0)
