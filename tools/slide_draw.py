"""スライドのポンチ絵(SVG)を描く共通の部品。
2026-12-18 に docs/story/slide_2026-12-18/make_diagrams.py から切り出した(それまでは slide フォルダごとに写していた)。
使い方:
    import sys; sys.path.insert(0, "<リポジトリ直下>/tools")
    from slide_draw import *        # S, set_out, 色(INK・BLUE など), SOFT, tw
    set_out(Path(__file__).parent / "figs")
    s = S(1000, 200); s.tbox(...); s.save("d_x.svg")
文字は Noto Sans CJK JP を先頭に、SVG に xml:lang="ja" を付ける(中国語の字形を避ける、2026-12-17)。
"""
from html import escape
from pathlib import Path

OUT = Path("figs")  # 出力先。使う側が set_out() で決める


def set_out(path):
    """図の出力先を決める(無ければ作る)。"""
    global OUT
    OUT = Path(path)
    OUT.mkdir(parents=True, exist_ok=True)

FONT = "'Noto Sans CJK JP','Hiragino Sans','Noto Sans JP',sans-serif"  # 先頭を CJK JP に(rsvg が中国語の字形を選んでいた、2026-12-17)
MONO = "'JetBrains Mono','DejaVu Sans Mono',monospace"
INK, MUTED, LINE = "#1d1b26", "#5f5c6c", "#d8d5e0"
BLUE, ORANGE, AQUA, GRAY, ACCENT = "#2a78d6", "#eb6834", "#1baf7a", "#b4b2ab", "#4f4a64"
FS = 1.15  # 文字の倍率(2026-12-13 ユーザー「もうワンポイント上げて」)
WARN = []


def tw(line, size, mono=False):
    """文字列のおおよその幅(全角 = size、半角 = 0.56 size)。"""
    return sum(size if ord(ch) > 0x2e80 else size * (0.6 if mono else 0.56) for ch in line)


SOFT = {BLUE: "#e5effb", ORANGE: "#fde9e0", AQUA: "#e0f5ec", GRAY: "#f1f0ed", ACCENT: "#ecebf2"}


class S:
    def __init__(self, w, h):
        self.w, self.h, self.p = w, h, []

    def add(self, s):
        self.p.append(s)

    def text(self, x, y, s, size=17, color=INK, anchor="middle", weight="normal", mono=False):
        fam = MONO if mono else FONT
        size = round(size * FS, 1)
        for line in s.split("\n"):
            w = tw(line, size, mono)
            left = x - w / 2 if anchor == "middle" else (x - w if anchor == "end" else x)
            if left < -2 or left + w > self.w + 2:
                WARN.append(f"canvas: {line!r}")
        for i, line in enumerate(s.split("\n")):
            self.add(f'<text x="{x}" y="{y + i * size * 1.32:.1f}" font-size="{size}" fill="{color}" '
                     f'text-anchor="{anchor}" font-weight="{weight}" font-family="{fam}">{escape(line)}</text>')

    def box(self, x, y, w, h, color=ACCENT, fill=None, r=10, dash=False, sw=2.2):
        f = fill if fill is not None else SOFT.get(color, "#fff")
        d = ' stroke-dasharray="7 5"' if dash else ""
        self.add(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="{r}" fill="{f}" stroke="{color}" stroke-width="{sw}"{d}/>')

    def tbox(self, x, y, w, h, s, color=ACCENT, size=17, weight="normal", fill=None, tcolor=INK, mono=False, dash=False):
        self.box(x, y, w, h, color, fill, dash=dash)
        n = len(s.split("\n"))
        fs = size * FS
        for line in s.split("\n"):
            if tw(line, fs, mono) > w - 10:
                WARN.append(f"width {tw(line, fs, mono):.0f}>{w - 10}: {line!r}")
        if n * fs * 1.32 > h + 4:
            WARN.append(f"height {n * fs * 1.32:.0f}>{h}: {s!r}")
        ty = y + h / 2 - (n - 1) * fs * 1.32 / 2 + fs * 0.36
        self.text(x + w / 2, ty, s, size, tcolor, weight=weight, mono=mono)

    def arrow(self, x1, y1, x2, y2, color=MUTED, sw=2.8, dash=False):
        d = ' stroke-dasharray="7 5"' if dash else ""
        self.add(f'<line x1="{x1}" y1="{y1}" x2="{x2}" y2="{y2}" stroke="{color}" stroke-width="{sw}" '
                 f'marker-end="url(#ah{color[1:]})"{d}/>')

    def person(self, x, y, color=BLUE, s=1.0):
        self.add(f'<circle cx="{x}" cy="{y}" r="{11*s}" fill="{color}"/>'
                 f'<path d="M{x-20*s},{y+38*s} Q{x-20*s},{y+14*s} {x},{y+14*s} Q{x+20*s},{y+14*s} {x+20*s},{y+38*s} Z" fill="{color}"/>')

    def robot(self, x, y, color=ORANGE, s=1.0):
        self.add(f'<line x1="{x}" y1="{y-6*s}" x2="{x}" y2="{y-16*s}" stroke="{color}" stroke-width="{3*s}"/>'
                 f'<circle cx="{x}" cy="{y-18*s}" r="{4*s}" fill="{color}"/>'
                 f'<rect x="{x-20*s}" y="{y-6*s}" width="{40*s}" height="{30*s}" rx="{7*s}" fill="{color}"/>'
                 f'<circle cx="{x-8*s}" cy="{y+8*s}" r="{4*s}" fill="#fff"/><circle cx="{x+8*s}" cy="{y+8*s}" r="{4*s}" fill="#fff"/>'
                 f'<rect x="{x-14*s}" y="{y+26*s}" width="{28*s}" height="{14*s}" rx="{4*s}" fill="{color}"/>')

    def doc(self, x, y, color=ACCENT, s=1.0):
        self.add(f'<path d="M{x-16*s},{y-20*s} h{22*s} l{10*s},{10*s} v{30*s} h-{32*s} Z" fill="#fff" stroke="{color}" stroke-width="2"/>'
                 + "".join(f'<line x1="{x-10*s}" y1="{y+(k*7-6)*s}" x2="{x+10*s}" y2="{y+(k*7-6)*s}" stroke="{color}" stroke-width="2"/>' for k in range(3)))

    def term(self, x, y, s=1.0):
        self.add(f'<rect x="{x-22*s}" y="{y-17*s}" width="{44*s}" height="{34*s}" rx="4" fill="{INK}"/>'
                 f'<text x="{x-14*s}" y="{y+5*s}" font-size="{14*s}" fill="#7fe0a6" font-family={MONO!r}>&gt;_</text>')

    def bubble(self, x, y, color=ACCENT, s=1.0):
        self.add(f'<path d="M{x-24*s},{y-16*s} h{48*s} a6,6 0 0 1 6,6 v{20*s} a6,6 0 0 1 -6,6 h-{30*s} l-{10*s},{10*s} v-{10*s} h-{8*s} '
                 f'a6,6 0 0 1 -6,-6 v-{20*s} a6,6 0 0 1 6,-6 Z" fill="#fff" stroke="{color}" stroke-width="2.2"/>'
                 f'<text x="{x}" y="{y+5*s}" font-size="{14*s}" text-anchor="middle" fill="{color}" font-family="{FONT}">…</text>')

    def mark(self, x, y, ok, size=34):
        self.text(x, y, "○" if ok else "✕", size, AQUA if ok else ORANGE, weight="bold")

    def save(self, name):
        cols = {MUTED, BLUE, ORANGE, AQUA, ACCENT, INK, GRAY}
        defs = "".join(f'<marker id="ah{c[1:]}" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="6" markerHeight="6" '
                       f'orient="auto-start-reverse"><path d="M0,0 L10,5 L0,10 z" fill="{c}"/></marker>' for c in sorted(cols))
        svg = (f'<svg xmlns="http://www.w3.org/2000/svg" xml:lang="ja" lang="ja" viewBox="0 0 {self.w} {self.h}" width="{self.w}" height="{self.h}">'
               f'<defs>{defs}</defs>' + "".join(self.p) + "</svg>")
        (OUT / name).write_text(svg, encoding="utf-8")
        print(name, *WARN, sep="\n  ")
        WARN.clear()
