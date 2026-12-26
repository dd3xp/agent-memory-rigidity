"""Typeset a compact reading copy from the checked manuscript. This is a review layout."""
from argparse import ArgumentParser
from collections import OrderedDict
from html import escape
from pathlib import Path
import re

from importlib.util import find_spec
from reportlab.lib import colors
from reportlab.lib.styles import ParagraphStyle
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen.canvas import Canvas
from reportlab.platypus import Image, Paragraph, Table, TableStyle


HERE = Path(__file__).resolve().parent
INK, MID, BLUE = "#16293A", "#425B6A", "#006C65"
WIDTH, HEIGHT = 612, 856
LEFT, TOP, BOTTOM = 54, 64, 54
AREA = WIDTH-2*LEFT
MARKS = {
    "# When": "Overview",
    "## 2. ": "Measurement",
    "### 2.4": "Comparisons and inspection",
    "### 3.2": "Sources of error",
    "## 4. ": "Choice and acceptance",
    "![Valid alternatives": "Changing tolerance",
    "### 4.2": "Price reversal",
    "### 4.3": "Identification",
    "### 4.4": "Independent replication",
    "## 5. ": "Scope and references",
}
WIDTHS = {
    "Study": (17, 35, 15, 33),
    "Changed environment": (32, 17, 17, 17, 17),
    "Changed job, same 16 inputs": (32, 15, 25, 28),
    "Target": (11, 20, 18, 28, 23),
    "Prices": (14, 14, 9, 22, 22, 8, 11),
    "Replication": (16, 9, 14, 14, 9, 17, 10, 11),
}


def fonts():
    home = Path(find_spec("matplotlib").origin).parent/"mpl-data"/"fonts"/"ttf"
    for family, entries in (("Serif", ["STIXGeneral"+i for i in ("", "Bol", "Italic", "BolIta")]),
                            ("Sans", ["DejaVuSans"+i for i in ("", "-Bold", "-Oblique", "-BoldOblique")])):
        for label, font in zip(("", "B", "I", "BI"), entries, strict=True):
            pdfmetrics.registerFont(TTFont(family+label, str(home/(font+".ttf"))))
        pdfmetrics.registerFontFamily(family, family, family+"B", family+"I", family+"BI")


def bibliography():
    bib = (HERE/"references.bib").read_text("utf-8")
    records = {}
    for fields in bib.split("@")[1:]:
        item = {k: v.replace("{", "").replace("}", "")
                for k, v in re.findall(r"^  (\w+) = \{(.*)\},?$", fields, re.M)}
        records[item["url"]] = item
    return records


def formula(math):
    if "\\" in math:
        raise ValueError("Unrendered inline symbol")
    text = re.sub(r"([_^])(\w)", lambda m: (
        "<sub>"+m[2]+"</sub>" if m[1] == "_" else "<super>"+m[2]+"</super>"), math)
    return "<i>"+text.replace("-", "−")+"</i>"


def inline(source, references):
    def label(match):
        word, uri = match.groups()
        if uri.startswith("https://"):
            number = list(references).index(uri)+1
            return f'<link href="{uri}" color="{BLUE}">{word} [{number}]</link>'
        if not (HERE/uri).is_file():
            raise ValueError("Broken evidence link in source")
        return word

    text = re.sub(r"\[([^]]+)\]\(([^)]+)\)", label, escape(source, quote=False))
    text = re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", text)
    return re.sub(r"\$([^$]+)\$", lambda m: formula(m[1]), text)


def references_list(refs):
    for i, (url, ref) in enumerate(refs.items(), 1):
        names = ref["author"].split(" and ")
        authors = ", ".join(names[:3])+" et al." if len(names) > 4 else ", ".join(names)
        if "eprint" in ref:
            citation = "arXiv "+ref["eprint"]
        else:
            pages = ref["pages"].replace("--", "–")
            citation = f'{ref["journal"]} {ref["volume"]}({ref["number"]}), {pages}'
        yield f'[{i}] {escape(authors)} ({ref["year"]}). {escape(ref["title"])}. ' + (
            f'<link href="{url}" color="{BLUE}">{citation}</link>.')


def sections():
    source = (HERE/"manuscript.md").read_text("utf-8")
    refs = bibliography()
    if set(re.findall(r"\]\((https:[^)]+)\)", source)) != set(refs):
        raise ValueError("Manuscript and bibliography differ")
    pages = OrderedDict()
    page = None
    for raw in source.strip().split("\n\n"):
        for key, title in MARKS.items():
            if raw.startswith(key):
                page = pages.setdefault(title, [])
                break
        if page is None:
            raise ValueError("Set a start marker for the manuscript")
        if raw.startswith(("Working manuscript", "AI-generated research notes")):
            continue
        if raw.startswith("$$"):
            page.append(("equation", raw))
        elif raw.startswith("#"):
            tag, line = raw.split(" ", 1)
            page.append((tag, line))
        elif raw.startswith("!["):
            target, = re.findall(r"\]\(([^)]+)\)", raw)
            page.append(("figure", HERE/target))
        elif raw.startswith("|"):
            cells = [[cell.strip() for cell in line[1:-1].split("|")] for line in raw.splitlines()]
            page.append(("table", [cells[0]]+cells[2:]))
        elif raw.startswith("*") and raw.endswith("*"):
            page.append(("caption" if raw.startswith("*Figure") else "deck", inline(raw[1:-1], refs)))
        else:
            page.append(("body", inline(raw, refs)))
    page.append(("##", "References"))
    page.extend(("ref", line) for line in references_list(refs))
    return pages


def para(text, face, size, lead=1.28, color=INK, align=0):
    return Paragraph(text, ParagraphStyle("reading", fontName=face, fontSize=size,
                                        textColor=colors.HexColor(color), leading=size*lead,
                                        alignment=align, splitLongWords=False))


def grid(cells, scale):
    cols = WIDTHS["Replication" if len(cells[0]) == 8 else cells[0][0]]
    rows = []
    for i, row in enumerate(cells):
        if len(row) != len(cols):
            raise ValueError("Table width changed")
        rows.append([para(escape(text), "SansB" if i == 0 else "Sans",
                          scale*(8.5 if i == 0 else 8.95), 1.28, BLUE if not i else INK,
                          0 if j == 0 or len(cols) == 4 and cells[0][0] == "Study" else 1)
                     for j, text in enumerate(row)])
    table = Table(rows, colWidths=[AREA*c/100 for c in cols])
    table.setStyle(TableStyle([
        ("LINEABOVE", (0, 0), (-1, 0), 1.15, colors.HexColor(BLUE)),
        ("LINEBELOW", (0, -1), (-1, -1), .65, colors.HexColor(BLUE)),
        ("LINEBELOW", (0, 1), (-1, -2), .3, colors.HexColor("#CEDBDD")),
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#EAF3F2")),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("LEFTPADDING", (0, 0), (-1, -1), 4),
        ("RIGHTPADDING", (0, 0), (-1, -1), 4),
        ("TOPPADDING", (0, 0), (-1, -1), 5*scale),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 5*scale),
    ]))
    return table


def equation(raw, size):
    if raw.splitlines()[1:-1] == ["e_g(s,a) = c(s,a) + d_g(T(s,a)) - d_g(s)."]:
        return para(formula("e_g(s,a) = c(s,a) + d_g(T(s,a)) - d_g(s)"), "Serif", size*1.20, align=1)
    if raw.splitlines()[1:-1] != [
        "W(y)-N(x)=",
        r"\underbrace{\tfrac{1}{2}[W(x)-N(x)+W(y)-N(y)]}_{\text{acceptance credit}}",
        "+",
        r"\underbrace{\tfrac{1}{2}[N(y)-N(x)+W(y)-W(x)]}_{\text{choice contribution}}.",
    ]:
        raise ValueError("Unrecognized equation")
    fields = ["W(y) − N(x) =", "½ [W(x) − N(x) + W(y) − N(y)]", "+", "½ [N(y) − N(x) + W(y) − W(x)]"]
    items = [para("<i>"+t+"</i>", "Serif", size, align=1) for t in fields]
    names = [para(t, "Sans", size*.72, color=MID, align=1)
             for t in ("", "Acceptance credit", "", "Choice contribution")]
    eq = Table([items, names], colWidths=[92, 194, 24, 194])
    eq.setStyle(TableStyle([("LINEBELOW", (i, 0), (i, 0), .6, colors.HexColor(BLUE)) for i in (1, 3)]))
    return eq


def layout(blocks, size):
    elements = []
    scale = size/11.7
    y = 0
    for kind, body in blocks:
        pre, post = 0, 7.7
        if kind == "#":
            item, post = para(body, "SerifB", 25.5, 1.13), 4
        elif kind == "deck":
            item, post = para(body, "Sans", 11.25, 1.35, MID), 10
        elif kind in ("##", "###"):
            pre, post = (9 if y else 0), 6
            major = kind == "##"
            item = para(body, "SansB", (15.3 if major else 12.7)*scale, 1.26,
                        BLUE if not major or body == "Abstract" else INK)
        elif kind == "figure":
            item = Image(str(body))
            ratio = item.imageHeight/item.imageWidth
            item.drawWidth, item.drawHeight = AREA, AREA*ratio
            post = 4
        elif kind == "table":
            item, pre, post = grid(body, scale), 3, 11
        elif kind == "equation":
            item, pre, post = equation(body, size), 2, 10
        elif kind == "caption":
            item, post = para(body, "Sans", 9.4*scale, 1.35, MID), 12
        elif kind == "ref":
            item, post = para(body, "Serif", size*.91, 1.21), 7
        else:
            item = para(body, "Serif", size, 1.29)
        _, h = item.wrap(AREA, HEIGHT)
        y += h+(pre if not y else pre*scale)
        elements.append((item, y))
        y += post*scale
    return elements, y


def produce(path):
    fonts()
    pages = sections()
    with path.open("xb") as stream:
        output = Canvas(stream, pagesize=(WIDTH, HEIGHT), pageCompression=1, invariant=1)
        output.setAuthor("Anonymous")
        output.setTitle("When does a saved workflow get in the way?")
        for i, (label, blocks) in enumerate(pages.items(), 1):
            for tenth in range(121, 94, -1):
                elements, height = layout(blocks, tenth/10)
                if height <= HEIGHT-TOP-BOTTOM:
                    break
            else:
                raise ValueError(f"Review page break for {label}, height {height:.2f}")
            print(i, label, "size", tenth/10, "height", round(height))
            output.bookmarkPage(str(i))
            output.addOutlineEntry(label, str(i))
            output.setFillColor(colors.HexColor(BLUE))
            output.setFont("SansB", 8.4)
            output.drawString(LEFT, HEIGHT-36, "PROCEDURAL MEMORY")
            output.setFillColor(colors.HexColor(MID))
            output.setFont("Sans", 8.4)
            output.drawRightString(WIDTH-LEFT, HEIGHT-36, label.upper())
            output.setLineWidth(.65)
            output.setStrokeColor(colors.HexColor("#ACBDC0"))
            for y in (HEIGHT-45, 43):
                output.line(LEFT, y, WIDTH-LEFT, y)
            output.drawString(LEFT, 26, "AI-generated research notes    /    Internal use only")
            output.drawRightString(WIDTH-LEFT, 26, f"{i}   /   {len(pages)}")
            for item, y in elements:
                item.drawOn(output, LEFT, HEIGHT-TOP-y)
            output.showPage()
        output.save()


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("destination", type=Path)
    target = parser.parse_args().destination
    target.parent.mkdir(exist_ok=True, parents=True)
    produce(target)
