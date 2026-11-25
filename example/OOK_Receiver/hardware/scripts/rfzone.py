"""RF and antenna neighbourhood, ordered board against the current build: KiCad python rfzone.py [ordered folder name]

1. Copper (all layers) inside the ESP32 antenna keepout and in a 3.4 mm margin around it.
2. Which other nets run within 2 mm of the hand-routed CC1101 RF and crystal tracks (F.Cu), and which B.Cu tracks cross under them.
3. FB1 and the CC1101 supply: FB1 distance to U1, and the routed path length from FB1 to every pad on /+3V3_CC, with the capacitors on the way.
The ordered folder is only read.
"""
import glob, heapq, math, os, sys
import pcbnew
import verify as V

HERE = os.path.dirname(os.path.abspath(__file__))
HW = os.path.join(HERE, "..")
M = 1e6
ZONES = (("antenna keepout (x 15..37, y 0..5.6)", (15.0, 0.0, 37.0, 5.6)), ("keepout + 3.4 mm margin (x 12..40, y 0..9)", (12.0, 0.0, 40.0, 9.0)))
RF_NETS = ("/RF_P", "/RF_N", "/RF_L2m", "/RF_L3m", "/RF_L2", "/RF_X", "/RF_L4m", "/RF_Y", "/RF_L5m", "/RF_Z", "/ANT", "/XO1", "/XO2")


def items(b):
    segs, vias = [], []
    for t in b.GetTracks():
        if t.GetClass() == "PCB_VIA":
            vias.append((t.GetNetname(), t.GetX() / M, t.GetY() / M, t.GetWidth(t.TopLayer()) / M))
        else:
            s, e = t.GetStart(), t.GetEnd()
            segs.append((t.GetNetname(), t.GetLayerName(), s.x / M, s.y / M, e.x / M, e.y / M, t.GetWidth() / M))
    return segs, vias


def in_rect(rect, x, y, h):
    return rect[0] - h < x < rect[2] + h and rect[1] - h < y < rect[3] + h


def zone_report(segs, vias, zones=ZONES):
    for title, rect in zones:
        acc, box = {}, {}
        for net, layer, x1, y1, x2, y2, w in segs:
            n = max(1, int(math.hypot(x2 - x1, y2 - y1) / 0.05))
            hit = sum(1 for i in range(n + 1) if in_rect(rect, x1 + (x2 - x1) * i / n, y1 + (y2 - y1) * i / n, w / 2))
            if hit:
                acc[(layer, net)] = acc.get((layer, net), 0.0) + math.hypot(x2 - x1, y2 - y1) * hit / (n + 1)
                bb = box.setdefault((layer, net), [9e9, 9e9, -9e9, -9e9])
                for x, y in ((x1, y1), (x2, y2)):
                    bb[:] = [min(bb[0], x), min(bb[1], y), max(bb[2], x), max(bb[3], y)]
        for net, x, y, d in vias:
            if in_rect(rect, x, y, d / 2):
                acc[("via", net)] = acc.get(("via", net), 0.0) + 1
        print("  %s" % title)
        if not acc:
            print("    no copper")
        for (layer, net), v in sorted(acc.items()):
            bb = box.get((layer, net))
            print("    %-5s %-14s %-10s %s" % (layer, net, ("%.1f mm" % v) if layer != "via" else "%d via(s)" % v,
                                             "x %.1f..%.1f y %.1f..%.1f" % (bb[0], bb[2], bb[1], bb[3]) if bb else ""))


def pseg(px, py, x1, y1, x2, y2):
    dx, dy = x2 - x1, y2 - y1
    t = 0.0 if dx == dy == 0 else max(0.0, min(1.0, ((px - x1) * dx + (py - y1) * dy) / (dx * dx + dy * dy)))
    return math.hypot(px - (x1 + t * dx), py - (y1 + t * dy))


def crosses(a, b):
    def o(p, q, r):
        return (q[0] - p[0]) * (r[1] - p[1]) - (q[1] - p[1]) * (r[0] - p[0])
    p1, p2, p3, p4 = (a[0], a[1]), (a[2], a[3]), (b[0], b[1]), (b[2], b[3])
    return o(p1, p2, p3) * o(p1, p2, p4) < 0 and o(p3, p4, p1) * o(p3, p4, p2) < 0


def rf_report(segs, vias):
    rf = [s for s in segs if s[0] in RF_NETS and s[1] == "F.Cu"]
    near, under = {}, {}
    for net, layer, x1, y1, x2, y2, w in segs:
        if net in RF_NETS or net in ("GND", "") or net == "/+3V3_CC":
            continue
        for r in rf:
            if layer == "F.Cu":
                d = min(pseg(x1, y1, r[2], r[3], r[4], r[5]), pseg(x2, y2, r[2], r[3], r[4], r[5]), pseg(r[2], r[3], x1, y1, x2, y2), pseg(r[4], r[5], x1, y1, x2, y2))
                if crosses((x1, y1, x2, y2), r[2:6]):
                    d = 0.0
                d -= w / 2 + r[6] / 2
                near[net] = min(near.get(net, (9e9, "")), (d, r[0]))
            elif layer == "B.Cu" and crosses((x1, y1, x2, y2), r[2:6]):
                under[net] = under.get(net, 0) + 1
    for net, x, y, dia in vias:
        if net in RF_NETS or net in ("GND", "", "/+3V3_CC"):
            continue
        d = min((pseg(x, y, r[2], r[3], r[4], r[5]) - dia / 2 - r[6] / 2, r[0]) for r in rf)
        near[net] = min(near.get(net, (9e9, "")), d)
    print("  F.Cu or via closer than 2 mm to an RF/crystal track (edge to edge):")
    hits = sorted((d, n, rn) for n, (d, rn) in near.items() if d < 2.0)
    for d, n, rn in hits:
        print("    %-14s %.2f mm  (nearest RF/crystal net %s)" % (n, d, rn))
    if not hits:
        print("    none")
    print("  B.Cu tracks crossing under an RF/crystal track (In1 is a solid GND plane between): %s" % (", ".join("%s x%d" % kv for kv in sorted(under.items())) or "none"))


def coupling_report(segs):
    """Top-layer gap (edge to edge) between each digital net and the crystal nets, and how much length runs closer than 0.3, 0.5 and 1.0 mm."""
    print("  top-layer gap between digital nets and the crystal nets (min mm at x,y; length closer than 0.3 / 0.5 / 1.0 mm):")
    for a in ("/CC_CS", "/CC_GDO0", "/SPI_SCK", "/SPI_MOSI", "/SPI_MISO", "/CC_GDO2"):
        for xo in ("/XO1", "/XO2"):
            sa = [s for s in segs if s[0] == a and s[1] == "F.Cu"]
            sb = [s for s in segs if s[0] == xo and s[1] == "F.Cu"]
            best, at, cnt = 9e9, None, [0, 0, 0]
            for _, _, x1, y1, x2, y2, w in sa:
                n = max(1, int(math.hypot(x2 - x1, y2 - y1) / 0.05))
                for i in range(n + 1):
                    px, py = x1 + (x2 - x1) * i / n, y1 + (y2 - y1) * i / n
                    g = min((pseg(px, py, s[2], s[3], s[4], s[5]) - w / 2 - s[6] / 2 for s in sb), default=9e9)
                    if g < best:
                        best, at = g, (px, py)
                    for k, lim in enumerate((0.3, 0.5, 1.0)):
                        if g < lim:
                            cnt[k] += 0.05
            if best < 2.0:
                print("    %-9s to %-4s min %.2f mm at (%.2f, %.2f);  <0.3: %.1f mm  <0.5: %.1f mm  <1.0: %.1f mm" % (a, xo, best, at[0], at[1], cnt[0], cnt[1], cnt[2]))


def supply_report(b):
    fb, u1 = b.FindFootprintByReference("FB1"), b.FindFootprintByReference("U1")
    print("  FB1 at (%.1f, %.1f), U1 at (%.1f, %.1f): %.1f mm apart" % (fb.GetX() / M, fb.GetY() / M, u1.GetX() / M, u1.GetY() / M,
                                                                     math.hypot((fb.GetX() - u1.GetX()) / M, (fb.GetY() - u1.GetY()) / M)))
    edges, pads = V.graph(b, "/+3V3_CC")
    for ref in ("U1", "C22", "C23", "C24", "C25", "C26", "C27", "C28", "FB1"):
        fp = b.FindFootprintByReference(ref)
        print("  pads on /+3V3_CC: " + ref + " " + ", ".join("%s (%.3f, %.3f %.2fx%.2f)" % (p.GetNumber(), p.GetX() / M, p.GetY() / M, p.GetSizeX() / M, p.GetSizeY() / M)
                                                           for p in fp.Pads() if p.GetNetname() == "/+3V3_CC"))
    src = [k for k in pads if k[0] == "FB1"]
    if not src:
        print("  FB1 has no pad on /+3V3_CC")
        return
    caps = {n: k[0] for k, ns in pads.items() if k[0].startswith("C") for n in ns}

    def length(r, meta):
        return r * (meta[1] * 1e-3) * V.thick(meta[2]) / V.RHO * 1e3 if meta[0] == "trk" else 0.0

    dist, prev, pq = {}, {}, []
    for k in src:
        for n in pads[k]:
            dist[n] = 0.0
            heapq.heappush(pq, (0.0, id(n), n))
    while pq:
        d, _, u = heapq.heappop(pq)
        if d > dist.get(u, 1e9):
            continue
        for v, r, meta in edges.get(u, []):
            nd = d + length(r, meta)
            if nd < dist.get(v, 1e9):
                dist[v] = nd
                prev[v] = u
                heapq.heappush(pq, (nd, id(v), v))
    print("  routed path length from FB1 to each /+3V3_CC pad (capacitors passed on the way):")
    for k in sorted(pads, key=lambda k: (k[0], k[1])):
        if k[0] == "FB1":
            continue
        best = min(pads[k], key=lambda n: dist.get(n, 1e9))
        if best not in dist:
            print("    %-8s not connected" % ("%s.%s" % k))
            continue
        path, u = [], best
        while u in prev:
            u = prev[u]
            if u in caps and caps[u] != k[0] and caps[u] not in path:
                path.append(caps[u])
        print("    %-8s %5.1f mm   via %s" % ("%s.%s" % k, dist[best], ", ".join(reversed(path)) or "-"))

    print("  routed distance from each U1 supply pin to its nearest decoupling capacitor (datasheet: as close as possible):")
    for k in sorted(pads, key=lambda k: (k[0], int(k[1]) if k[1].isdigit() else 0)):
        if k[0] != "U1":
            continue
        d2, pq2 = {}, []
        for n in pads[k]:
            d2[n] = 0.0
            heapq.heappush(pq2, (0.0, id(n), n))
        while pq2:
            d, _, u = heapq.heappop(pq2)
            if d > d2.get(u, 1e9):
                continue
            for v, r, meta in edges.get(u, []):
                nd = d + length(r, meta)
                if nd < d2.get(v, 1e9):
                    d2[v] = nd
                    heapq.heappush(pq2, (nd, id(v), v))
        near = sorted((min(d2.get(n, 1e9) for n in ns), c) for c, ns in ((c, [n for n, r in caps.items() if r == c]) for c in sorted(set(caps.values()))))
        print("    U1.%-3s nearest %s at %.1f mm" % (k[1], near[0][1], near[0][0]))


def main():
    name = sys.argv[1] if len(sys.argv) > 1 else os.path.basename(sorted(glob.glob(os.path.join(HW, "ordered_*")))[-1])
    for label, path in (("ORDERED " + name, os.path.join(HW, name, "TPMS_Board.kicad_pcb")), ("NEW (build)", os.path.join(HW, "build", "TPMS_Board.kicad_pcb"))):
        print("=" * 20, label)
        b = pcbnew.LoadBoard(path)
        segs, vias = items(b)
        print("1. Antenna end of the ESP32 module")
        zone_report(segs, vias)
        j2 = b.FindFootprintByReference("J2")
        cy = j2.GetCourtyard(pcbnew.F_CrtYd).BBox()
        jr = (cy.GetLeft() / M, cy.GetTop() / M, cy.GetRight() / M, cy.GetBottom() / M)
        print("1b. CC1101 antenna connector J2: pads " + ", ".join("%s (%.2f, %.2f)" % (p.GetNumber(), p.GetX() / M, p.GetY() / M) for p in j2.Pads()))
        zone_report(segs, vias, (("J2 courtyard (x %.1f..%.1f, y %.1f..%.1f)" % (jr[0], jr[2], jr[1], jr[3]), jr),))
        print("2. CC1101 RF and crystal tracks")
        rf_report(segs, vias)
        coupling_report(segs)
        print("3. CC1101 supply")
        supply_report(b)
        print()


if __name__ == "__main__":
    main()
