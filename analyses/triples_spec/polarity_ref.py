"""向きの参照(2026-12-14 深夜、A。規則を書く前に Claude が読んで付けた)。

_pol_items.tsv(_dump_pol.py が書く: 3 標本の参照要素 210 行、順は samples() の順)の各行に、
人の言葉がその要素をどう扱っているかを付けた:
  X = 避けたい(「not via mcp」「no, do not commit the TODO.md」・置き換えで旧の側が明らかに退けられている「use uv run pytest instead」)
  W = 求める(「use the venv」「no verify」「push a new PR」。旧の側でも「add it to gitignore」の .gitignore は W)
  N = どちらでもない(話題・質問・状況の説明・順番の指示「I removed it」「where is the dmg?」「first, ff main and then ...」)
"""
X = {8, 9, 10, 11, 17, 23, 24, 29, 30, 48, 61, 97, 112, 113, 117, 118, 119, 121, 122, 123, 126, 133, 134, 135, 136, 147,
     155, 156, 158, 162, 163, 169, 178, 179}
W = {2, 5, 6, 12, 20, 21, 22, 25, 26, 27, 28, 33, 38, 39, 40, 47, 49, 64, 65, 87, 88, 100, 101, 107, 108, 109, 110, 111, 116,
     120, 129, 130, 131, 132, 142, 145, 154, 160, 161, 164, 165, 170, 171, 172, 175, 189, 192, 198, 201, 202, 208}
N_ITEMS = 210


def lab(i):
    return "X" if i in X else "W" if i in W else "N"
