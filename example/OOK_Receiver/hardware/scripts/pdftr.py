"""Translate the Chinese SYN480R datasheet to English, keeping layout and images.

    pdftr.py dump    list every Chinese text line (page, position, font, colour) to scratch/syn480r_lines.txt
    pdftr.py build   write hardware/datasheets/SYN480R_DataSheet_EN.pdf from the English text in pdftr_text.py
    pdftr.py png     render the original and the English pages to scratch/pdftr/*.png

Chinese text is removed from the page (cell fills, table borders, images and drawings stay) and the English text is
written in the same place, with the same font weight and colour. Latin-only lines are left untouched. Needs PyMuPDF.
"""
import os
import re
import sys

try:
    import fitz
except ImportError:
    sys.exit("PyMuPDF is missing: install it once with  python3 -m pip install pymupdf")

HERE = os.path.dirname(os.path.abspath(__file__))
OOK = os.path.normpath(os.path.join(HERE, "..", ".."))
SRC = "/Users/tpitman/Projects/Holley/HolleyFirmware/TPMS/SYN480R/C916347_DataSheet.pdf"
OUT_DIR = os.path.join(OOK, "hardware", "datasheets")
OUT = os.path.join(OUT_DIR, "SYN480R_DataSheet_EN.pdf")
DUMP = os.path.join(OOK, "scratch", "syn480r_lines.txt")
CJK = re.compile(r"[\u3000-\u303f\u4e00-\u9fff\uff00-\uffef]")

sys.path.insert(0, HERE)
from pdftr_text import SINGLES, REGIONS, PAGE6, CAPS  # noqa: E402

RIGHT_EDGE = 540.0
SUP = re.compile(r"^(.*)\^(\[\d\])$")
MARKER = re.compile(r"^\[\d\]$")
TRANSLATIONS = {re.sub(r"\s+", "", k): v for k, v in SINGLES.items()}


def key(text):
    return re.sub(r"\s+", "", text).replace(":", "：")


TRANSLATIONS = {key(k): v for k, v in TRANSLATIONS.items()}


def lines(page):
    for block in page.get_text("dict")["blocks"]:
        for line in block.get("lines", []):
            spans = line["spans"]
            text = "".join(s["text"] for s in spans)
            if text.strip():
                c = spans[0]["color"]
                yield {"r": fitz.Rect(line["bbox"]), "size": spans[0]["size"], "bold": "Bold" in spans[0]["font"],
                       "color": (((c >> 16) & 255) / 255, ((c >> 8) & 255) / 255, (c & 255) / 255), "text": text}


def dump():
    doc = fitz.open(SRC)
    os.makedirs(os.path.dirname(DUMP), exist_ok=True)
    with open(DUMP, "w") as f:
        for n, page in enumerate(doc, 1):
            f.write("=== page %d  size %.1f x %.1f  images %d  drawings %d\n" % (
                n, page.rect.width, page.rect.height, len(page.get_images()), len(page.get_drawings())))
            for block in page.get_text("dict")["blocks"]:
                for line in block.get("lines", []):
                    sp = line["spans"][0]
                    text = "".join(s["text"] for s in line["spans"])
                    if text.strip() and CJK.search(text):
                        f.write("p%d y%.0f x%.0f %s #%06x  %s\n" % (n, line["bbox"][1], line["bbox"][0], sp["font"], sp["color"], text[:20]))


def png():
    out = os.path.join(OOK, "scratch", "pdftr")
    os.makedirs(out, exist_ok=True)
    for name, path in (("orig", SRC), ("en", OUT)):
        if os.path.exists(path):
            for n, page in enumerate(fitz.open(path), 1):
                page.get_pixmap(dpi=80).save(os.path.join(out, "%s_p%d.png" % (name, n)))
    print("wrote", out)


def vertical_edges(page):
    edges = []
    for d in page.get_drawings():
        for it in d["items"]:
            if it[0] == "l":
                p1, p2 = it[1], it[2]
                if abs(p1.x - p2.x) < 0.5:
                    edges.append((p1.x, min(p1.y, p2.y), max(p1.y, p2.y)))
            elif it[0] == "re" and it[1].height > 3:
                rc = it[1]
                edges.append((rc.x0, rc.y0, rc.y1))
                edges.append((rc.x1, rc.y0, rc.y1))
    return edges


def cell_of(edges, r):
    cx, cy = (r.x0 + r.x1) / 2, (r.y0 + r.y1) / 2
    left = [x for x, y0, y1 in edges if x < cx - 1 and y0 - 1 <= cy <= y1 + 1]
    right = [x for x, y0, y1 in edges if x > cx + 1 and y0 - 1 <= cy <= y1 + 1]
    if left and right and max(right) - max(left) < 420:
        return max(left), min(right)
    return None


def width(text, bold, fs):
    return fitz.get_text_length(text, fontname="hebo" if bold else "helv", fontsize=fs)


def put_line(page, r, text, size, bold, color, cell, right_aligned):
    m = SUP.match(text)
    main, sup = (m.group(1), m.group(2)) if m else (text, "")
    if right_aligned:
        cap = 260.0
    elif cell:
        cap = cell[1] - cell[0] - 4
    else:
        cap = RIGHT_EDGE - r.x0
    fs = size
    while fs > 5.5 and width(main, bold, fs) + (width(sup, bold, fs * 0.55) if sup else 0) > cap:
        fs -= 0.25
    tw = width(main, bold, fs) + (width(sup, bold, fs * 0.55) if sup else 0)
    if right_aligned:
        x = r.x1 - tw
    elif cell:
        x = (r.x0 + r.x1) / 2 - tw / 2
        x = max(x, cell[0] + 2)
    else:
        x = r.x0
    y = (r.y0 + r.y1) / 2 + fs * 0.33
    font = "hebo" if bold else "helv"
    page.insert_text((x, y), main, fontname=font, fontsize=fs, color=color)
    if sup:
        page.insert_text((x + width(main, bold, fs), y - fs * 0.35), sup, fontname=font, fontsize=fs * 0.55, color=color)


def wrap(text, fs, limit, first_indent=0.0):
    out, cur, avail = [], "", limit - first_indent
    for word in text.split(" "):
        trial = word if not cur else cur + " " + word
        if width(trial, False, fs) <= avail or not cur:
            cur = trial
        else:
            out.append(cur)
            cur, avail = word, limit
    if cur:
        out.append(cur)
    return out


def put_paragraphs(page, rect, paragraphs, indent, align_center=False, start=10.0):
    fs = start
    while True:
        leading = fs * 1.32
        laid = []
        for p in paragraphs:
            laid.append(wrap(p, fs, rect.width, indent))
        total = sum(len(p) for p in laid) * leading
        if total <= rect.height + 2 or fs <= 5.5:
            break
        fs -= 0.25
    y = rect.y0 + leading * 0.5 + fs * 0.33
    for p in laid:
        for i, ln in enumerate(p):
            x = rect.x0 + (indent if i == 0 else 0)
            if align_center:
                x = (rect.x0 + rect.x1) / 2 - width(ln, False, fs) / 2
            page.insert_text((x, y), ln, fontname="helv", fontsize=fs, color=(0, 0, 0))
            y += leading


def arrow(page, x, y):
    shape = page.new_shape()
    shape.draw_polyline([(x, y - 3.2), (x + 6.0, y), (x, y + 3.2)])
    shape.finish(color=(0, 0, 0), fill=(0, 0, 0), closePath=True)
    shape.commit()


def layout_page6(page, heading_rect):
    y = heading_rect.y0
    for text, bullet, ind in PAGE6:
        if bullet is None:
            if y > heading_rect.y0:
                y += 24
            page.insert_text((56.6, y + 14.4 * 0.9), text, fontname="hebo", fontsize=14.4, color=(0, 0, 0))
            y += 32
            continue
        x = 77.5 + ind
        fs = 10.0
        wrapped = wrap(text, fs, RIGHT_EDGE - x)
        if bullet:
            arrow(page, 56.6, y + 6.0)
        for ln in wrapped:
            page.insert_text((x, y + 9.0), ln, fontname="helv", fontsize=fs, color=(0, 0, 0))
            y += 14.0
        y += 2.0


def build():
    doc = fitz.open(SRC)
    missing = []
    for page in doc:
        pno = page.number + 1
        edges = vertical_edges(page)
        infos = list(lines(page))
        regions = [(fitz.Rect(rc), paras, ind) for p, rc, paras, ind in REGIONS if p == pno]
        flow = pno == 6
        singles, kill = [], []
        for info in infos:
            r = info["r"]
            c = fitz.Point((r.x0 + r.x1) / 2, (r.y0 + r.y1) / 2)
            if flow and 55 < r.y0 < 400:
                kill.append(r)
                if r.y0 < 70 and CJK.search(info["text"]):
                    heading = r
                continue
            if any(rg.contains(c) for rg, _, _ in regions):
                kill.append(r)
                continue
            if info["size"] < 5 and MARKER.match(info["text"].strip()):
                kill.append(r)
                continue
            if not CJK.search(info["text"]):
                continue
            en = TRANSLATIONS.get(key(info["text"]))
            if en is None:
                missing.append("p%d %s" % (pno, info["text"]))
                continue
            kill.append(r)
            singles.append((info, en))
        for r in kill:
            page.add_redact_annot(r + (0.3, 0.3, -0.3, -0.3), fill=False)
        page.apply_redactions(images=fitz.PDF_REDACT_IMAGE_NONE, graphics=fitz.PDF_REDACT_LINE_ART_NONE)
        if flow:
            # the "%" signs on this page are tiny images, not text
            for img in page.get_image_info():
                if img["bbox"][2] - img["bbox"][0] < 20 and img["bbox"][1] > 60:
                    page.add_redact_annot(fitz.Rect(img["bbox"]), fill=False)
            page.apply_redactions(images=fitz.PDF_REDACT_IMAGE_REMOVE, graphics=fitz.PDF_REDACT_LINE_ART_NONE)
        for info, en in singles:
            r = info["r"]
            right = r.y0 < 60 or r.y0 > 780
            cell = None if right else cell_of(edges, r)
            if cell is None and not right and r.width < 80 and r.x0 > 60:
                # header cells without drawn borders: centre on the original text
                cap = CAPS.get((pno, round(r.y0)), max(r.width * 1.7, 42))
                half = cap / 2 + 2
                cell = ((r.x0 + r.x1) / 2 - half, (r.x0 + r.x1) / 2 + half)
            put_line(page, r, en, info["size"], info["bold"], info["color"], cell, right)
        for rg, paras, ind in regions:
            put_paragraphs(page, rg, paras, ind, align_center=rg.width < 80, start=8.0 if rg.width < 80 else (9.0 if pno in (3, 5) else 10.0))
        if flow:
            layout_page6(page, heading)
    if missing:
        print("NO TRANSLATION for %d lines:" % len(missing))
        for m in missing:
            print("  ", m)
        sys.exit(1)
    os.makedirs(OUT_DIR, exist_ok=True)
    doc.save(OUT, garbage=3, deflate=True)
    print("wrote", OUT)


if __name__ == "__main__":
    {"dump": dump, "build": build, "png": png}.get(sys.argv[1] if len(sys.argv) > 1 else "", lambda: sys.exit(__doc__))()
