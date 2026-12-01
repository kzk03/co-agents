"""簡単な Markdown(見出し・段落・箇条書き・表・画像・太字・コード)を、日本語の PDF にする。
実行: docker compose run --rm -T -e UV_CACHE_DIR=/tmp/uvc app uv run --with reportlab --with japanize-matplotlib python scripts/md2pdf.py docs/X.md
出力: 同じ場所の X.pdf
"""
import html
import re
import sys
from pathlib import Path

from reportlab.lib import colors
from reportlab.lib.enums import TA_LEFT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.lib.utils import ImageReader
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import Image, ListFlowable, ListItem, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

import japanize_matplotlib  # IPAexGothic を埋め込むために使う

FONT = Path(japanize_matplotlib.__file__).parent / "fonts" / "ipaexg.ttf"
pdfmetrics.registerFont(TTFont("IPAexG", str(FONT)))
F = "IPAexG"
INK, INK2, RULE, HEAD = colors.HexColor("#1a1a19"), colors.HexColor("#52514e"), colors.HexColor("#d9d8d3"), colors.HexColor("#f1f0ec")
base = dict(fontName=F, textColor=INK, wordWrap="CJK", alignment=TA_LEFT)
S = {
    "h1": ParagraphStyle("h1", fontSize=16, leading=22, spaceAfter=4, **base),
    "h2": ParagraphStyle("h2", fontSize=12.5, leading=18, spaceBefore=10, spaceAfter=4, **base),
    "h3": ParagraphStyle("h3", fontSize=11, leading=16, spaceBefore=6, spaceAfter=2, **base),
    "p": ParagraphStyle("p", fontSize=9.5, leading=15, spaceAfter=4, **base),
    "li": ParagraphStyle("li", fontSize=9.5, leading=14.5, **base),
    "td": ParagraphStyle("td", fontSize=8.5, leading=12, **base),
    "small": ParagraphStyle("small", fontSize=8.5, leading=12, textColor=INK2, fontName=F, wordWrap="CJK"),
}


def inline(s):
    s = html.escape(s, quote=False)
    s = re.sub(r"`([^`]+)`", r'<font color="#7a3b12">\1</font>', s)
    s = re.sub(r"\*\*(.+?)\*\*", r'<font color="#1c5cab">\1</font>', s)
    return s


def build(md_path):
    md = Path(md_path)
    lines = md.read_text().splitlines()
    W = A4[0] - 36 * mm
    story, i = [], 0
    while i < len(lines):
        ln = lines[i]
        if not ln.strip():
            i += 1
            continue
        if ln.startswith("```"):
            j = i + 1
            while j < len(lines) and not lines[j].startswith("```"):
                j += 1
            for c in lines[i + 1:j]:
                story.append(Paragraph(html.escape(c) or "&nbsp;", S["small"]))
            i = j + 1
            continue
        m = re.match(r"(#{1,3}) (.*)", ln)
        if m:
            story.append(Paragraph(inline(m.group(2)), S["h" + str(len(m.group(1)))]))
            i += 1
            continue
        m = re.match(r"!\[[^\]]*\]\(([^)]+)\)", ln.strip())
        if m:
            p = md.parent / m.group(1)
            iw, ih = ImageReader(str(p)).getSize()
            w = min(W, 160 * mm)
            story += [Spacer(1, 4), Image(str(p), width=w, height=w * ih / iw), Spacer(1, 6)]
            i += 1
            continue
        if ln.startswith("|"):
            rows, raw = [], []
            while i < len(lines) and lines[i].startswith("|"):
                cells = [c.strip() for c in lines[i].strip().strip("|").split("|")]
                if not all(re.fullmatch(r":?-+:?", c) for c in cells):
                    rows.append([Paragraph(inline(c), S["td"]) for c in cells])
                    raw.append(cells)
                i += 1
            vis = lambda c: sum(2 if ord(ch) > 0x2E80 else 1 for ch in re.sub(r"[*`]", "", c))
            need = [max(min(vis(r[k]), 60) for r in raw) + 4 for k in range(len(raw[0]))]
            tot = sum(need)
            cw = [W * n / tot for n in need]
            t = Table(rows, colWidths=cw, hAlign="LEFT", repeatRows=1)
            t.setStyle(TableStyle([
                ("BACKGROUND", (0, 0), (-1, 0), HEAD), ("LINEBELOW", (0, 0), (-1, -1), 0.4, RULE),
                ("VALIGN", (0, 0), (-1, -1), "TOP"), ("TOPPADDING", (0, 0), (-1, -1), 3),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 3)]))
            story += [t, Spacer(1, 6)]
            continue
        if re.match(r"\s*(- |\d+\. )", ln):
            items, numbered = [], bool(re.match(r"\s*\d+\. ", ln))
            while i < len(lines) and re.match(r"\s*(- |\d+\. )", lines[i]):
                txt = re.sub(r"^\s*(- |\d+\. )", "", lines[i])
                indent = len(lines[i]) - len(lines[i].lstrip())
                items.append(ListItem(Paragraph(inline(txt), S["li"]), leftIndent=12 + indent * 6))
                i += 1
            story += [ListFlowable(items, bulletType="1" if numbered else "bullet", start="1" if numbered else "•",
                                   bulletFontName=F, bulletFontSize=8, leftIndent=12), Spacer(1, 4)]
            continue
        para = [ln]
        i += 1
        while i < len(lines) and lines[i].strip() and not re.match(r"(#|\||!\[|```|\s*- |\s*\d+\. )", lines[i]):
            para.append(lines[i])
            i += 1
        story.append(Paragraph(inline(" ".join(para)), S["p"]))
    out = md.with_suffix(".pdf")
    doc = SimpleDocTemplate(str(out), pagesize=A4, leftMargin=18 * mm, rightMargin=18 * mm,
                            topMargin=16 * mm, bottomMargin=16 * mm, title=md.stem)

    def footer(c, d):
        c.setFont(F, 7.5)
        c.setFillColor(INK2)
        c.drawRightString(A4[0] - 18 * mm, 9 * mm, f"{d.page}")

    doc.build(story, onFirstPage=footer, onLaterPages=footer)
    print(out)


for a in sys.argv[1:]:
    build(a)
