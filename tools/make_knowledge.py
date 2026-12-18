"""分析どうしのつながりを Obsidian の vault(docs/knowledge/)と、リンク集(docs/links.md)に書き出す。

何をするか:
  tools/knowledge_nodes.yaml(目的・土台・問い・分析・確かめのノード。1 ノード = 1 項目)を読み、Markdown のノートに 1 枚ずつ書く。
  各ノートは、背景・手順・使ったデータ・結果・読み方・注意と限界・得た知恵・次の問い・経緯 の節と、
  ExcaliBrain 向けの properties(up = 親、down = 子、related = 横のつながり。値は "[[ノート名]]" のリスト)を持つ。
    up: YAML に書いてあればそれ。無ければ「この名前を つながる先 に持つ問い・目的」。
    down: up の逆。
    related: YAML の related + つながる先のうち down でないもの + ここに来る元のうち up でないもの(どちらの向きにも足す)。
  中身は docs/results/claims.md・docs/research/worklog.md・results_2026-12-04.md・story_2026-12-04.md・各スクリプトの docstring から写したもの。
  数字を変えたら knowledge_nodes.yaml を直して流し直す。
出力:
  docs/knowledge/(毎回作り直す。問いごとのディレクトリ + 直下に 目的・リンク集・入口・地図.canvas・co-agents 現状)
  docs/links.md(上書き)
  この 1 か所が Obsidian の vault。Mac では docs/knowledge/ をそのまま vault のフォルダにコピーする。
  2026-12-09 に export/obsidian/ はやめた(docs/knowledge/ と同じ形になり、二重に持つ意味が無くなったため)。
再現: docker compose run --rm -T app python tools/make_knowledge.py
"""
import json
import re
import shutil
from pathlib import Path

import yaml

ART = {
    "ロードマップ": ("https://claude.ai/artifact/1DQX29LBQMYp8bJwvSnhHw", "分析のロードマップ(目的・問いの地図・分析カード・先の道筋)", "2026-12-04"),
    "進捗ページ": ("https://claude.ai/artifact/CVWv1JRTYnr1NXefLvwgP8", "分析の到達点(図と主張の台帳)", "2026-12-04"),
    "スライド": ("https://claude.ai/artifact/JoWCFEPC3i6hLRvRxNmYro", "現状報告のスライド(言えそうな流れ・結果・弱み)", "2026-12-04"),
    "データの形": ("https://claude.ai/artifact/JV5365ydQsysiqKYGZdCNC", "SWE-chat のデータの形", "2026-12-02"),
    "旧スライド 12-02": ("https://claude.ai/artifact/MAtvFWuA6hGEuofExeAepd", "研究の現状(2026-12-02 版)", "2026-12-02"),
    "事前分析スライド": ("https://claude.ai/artifact/2JCZJh9crxxBF299SCLdSH", "SWE-chat 事前分析", "2026-11-25"),
    "Human.md 研究の流れ": ("https://claude.ai/artifact/7RdBZoECRrokR8ctXeK4VN", "Human.md 研究の流れ(初期)", "2026-11-25"),
    "HUMANS.md の見取り図": ("https://claude.ai/artifact/Y1x9YNsRAPfRmyVZEdYd4X", "HUMANS.md の見取り図(初期)", "2026-11-02"),
}
FILES = [
    ("論文の PDF", "thesis/main.pdf", "2 段組の草稿(ソースは thesis/main.tex、ビルドは thesis/build.sh)"),
    ("主張の台帳", "docs/results/claims.md", "主張 1〜57、確かめの強さと注意(いちばん確かな出どころ)"),
    ("全体の解説(PDF)", "docs/explain/co-agents-full.pdf", "目的・データ・Q1〜Q6・推定のしかた・12/08 以降の分析まで通した資料(30 ページ)"),
    ("並行の解説(PDF)", "docs/archive/explain/parallel-oversight.pdf", "CCC5〜CCC8(並べて走らせたときの見張り)の詳しい資料(8 節)"),
    ("いまの状態(自動生成)", "docs/knowledge/co-agents 現状.md", "問いごとに、どの分析ができて何が言えるかの一覧(make_knowledge.py が作る)"),
    ("結果のまとめ 12-04", "docs/archive/results/results_2026-12-04.md", "12-03 夜〜12-04 の結果"),
    ("結果のまとめ 12-03", "docs/archive/results/results_2026-12-03.md", "12-03 までの結果"),
    ("研究の筋 12-04", "docs/archive/story_doc/story_2026-12-04.md", "筋のメモ(書き直しの経緯)"),
    ("作業の記録", "docs/research/worklog.md", "日付つきの記録・ユーザーとの議論・再現手順・タスク"),
    ("評価の方針", "docs/research/evaluation_plan.md", "人の判定を評価の正解に使わない方針"),
    ("データの注意", "docs/research/data_notes.md", "絞り込み・記録に残らないもの"),
    ("関連研究", "docs/research/related_work.md", "Agent READMEs ほか"),
    ("会話の記録", "docs/chat_logs/", "Claude との会話の書き出し(日付_セッション)"),
    ("Human.md の具体例 第 4 版", "docs/archive/humanmd/humanmd_cases_v4.md", "人ごとの項目の例"),
    ("ノードの中身", "tools/knowledge_nodes.yaml", "このノート群の元(背景・手順・データ・結果・読み方・知恵・経緯)"),
]
# 本文の節(YAML の欄名, 見出し)。中身が空の欄は出さない。
SECTIONS = [
    ("背景", "背景(なぜこの問いか)"),
    ("手順", "手順"),
    ("使ったデータ", "使ったデータ"),
    ("結果", "結果"),
    ("読み方", "読み方(言えること・言えないこと)"),
    ("注意と限界", "注意と限界"),
    ("得た知恵", "得た知恵"),
    ("次の問い", "次の問い"),
    ("経緯", "経緯(直した履歴)"),
]

NODES = yaml.safe_load(Path("tools/knowledge_nodes.yaml").read_text())
for n in NODES:
    for k in ("状態", "一行", "要点", "スクリプト"):
        n[k] = n.get(k) or ""
    for k in ("つながる先", "up", "related", "主張"):
        n[k] = n.get(k) or []
BY = {n["名前"]: n for n in NODES}
assert len(BY) == len(NODES), "名前の重複"
for n in NODES:
    for k in ("つながる先", "up", "related"):
        for l in n[k]:
            assert l in BY, (n["名前"], k, l)
for n in NODES:  # 本文の [[リンク]] も実在のノートか確かめる
    for s, _ in SECTIONS:
        for l in re.findall(r"\[\[([^\]|#]+)", str(n.get(s) or "")):
            assert l in BY, (n["名前"], s, l)

# ---- 関係(ExcaliBrain の up / down / related)----
def backlinks(name):
    return [m["名前"] for m in NODES if name in m["つながる先"]]

UP = {}
for n in NODES:
    UP[n["名前"]] = list(n["up"]) or [b for b in backlinks(n["名前"]) if BY[b]["種類"] in ("問い", "目的", "束")]
DOWN = {n["名前"]: [m["名前"] for m in NODES if n["名前"] in UP[m["名前"]]] for n in NODES}
REL = {n["名前"]: [] for n in NODES}
def add_rel(a, b):
    if a == b or b in UP[a] or b in DOWN[a]:
        return
    if b not in REL[a]:
        REL[a].append(b)
for n in NODES:
    a = n["名前"]
    for b in n["related"] + n["つながる先"] + backlinks(a):
        add_rel(a, b)
        add_rel(b, a)


def frontmatter(n, keep=None, export=False):
    """properties。keep が与えられたら、その中のノートだけを関係に入れる。"""
    f = (lambda xs: [x for x in xs if x in keep]) if keep is not None else (lambda xs: xs)
    name, kind, state = n["名前"], n["種類"], n["状態"]
    fm = ["---", f"種類: {kind}", f"状態: {state or 'なし'}"]
    if export:
        fm += ["プロジェクト: co-agents", "確定日: 2026-12-04"]
    qs = f([b for b in backlinks(name) if BY[b]["種類"] == "問い"])
    if qs:
        fm.append("問い:")
        fm += [f'  - "[[{q}]]"' for q in qs]
    for key, vals in (("up", f(UP[name])), ("down", f(DOWN[name])), ("related", f(REL[name]))):
        if vals:
            fm.append(f"{key}:")
            fm += [f'  - "[[{v}]]"' for v in vals]
    if n["主張"]:
        fm.append("主張: [" + ", ".join(str(c) for c in n["主張"]) + "]")
    tags = (["co-agents"] if export else []) + [kind] + ([state] if state else [])
    fm += ["tags:"] + [f"  - {t}" for t in tags] + ["---", ""]
    return fm


def body(n, keep=None, linkset="リンク集", export=False):
    name = n["名前"]
    def fix(text):
        if keep is None:
            return text
        return re.sub(r"\[\[([^\]|#]+)\]\]", lambda m: m.group(0) if m.group(1) in keep else f"{m.group(1)}(進行中)", text)
    links = [l for l in n["つながる先"] if keep is None or l in keep]
    back = [b for b in backlinks(name) if keep is None or b in keep]
    L = [f"# {name}", ""]
    if not export:
        L += [" ".join(f"#{t}" for t in [n["種類"], n["状態"]] if t), ""]
    L += [n["一行"], ""]
    if n["要点"]:
        L += ["## 要点", n["要点"], ""]
    for key, head in SECTIONS:
        t = str(n.get(key) or "").strip()
        if t:
            L += [f"## {head}", fix(t), ""]
    if n["スクリプト"]:
        L += ["## スクリプト" + ("(サーバーの co-agents/ の中)" if export else ""), f"`{n['スクリプト']}`", ""]
    if n["主張"]:
        L += ["## 主張の台帳", "docs/results/claims.md の主張 " + "・".join(str(c) for c in n["主張"]), ""]
    if links:
        L += ["## つながる先", *[f"- [[{l}]]" for l in links], ""]
    if back:
        L += ["## ここに来る元", *[f"- [[{b}]]" for b in back], ""]
    L += ["## 出どころ", f"- [[{linkset}]]", ""]
    if export:
        L += ["確定日: 2026-12-04(数字は docs/results/claims.md と同じ)", ""]
    return L



# ---- ノートの置き場(2026-12-09): 問いごとにディレクトリを切る ----
QNAMES = [n["名前"] for n in NODES if n["種類"] == "問い"]
BASENAMES = [n["名前"] for n in NODES if n["種類"] == "土台"]
GOALNAMES = [n["名前"] for n in NODES if n["種類"] == "目的"]


def parent_name(n):
    """親を 1 つ返す。`up` があればその先頭、無ければ `つながる先` で指しているノート(問いを優先)。"""
    ups = n.get("up") or []
    if ups:
        return ups[0]
    qs = [m["名前"] for m in NODES if m["種類"] == "問い" and n["名前"] in (m.get("つながる先") or [])]
    if qs:
        return qs[0]
    others = [m["名前"] for m in NODES if n["名前"] in (m.get("つながる先") or [])]
    return others[0] if others else None


def folder_of(n):
    """そのノートを置くディレクトリ名。問いの下は問いの名前、土台の下は「0 土台」、目的は直下。"""
    kind = n["種類"]
    if kind == "目的":
        return ""
    if kind == "土台":
        return "0 土台"
    if kind == "問い":
        return n["名前"]
    name, seen = n["名前"], set()
    while name and name not in seen:
        seen.add(name)
        if name in QNAMES:
            return name
        if name in BASENAMES:
            return "0 土台"
        if name in GOALNAMES:   # 研究全体にかかるノートは直下に置く
            return ""
        nxt = parent_name(BY[name]) if name in BY else None
        name = nxt
    return "9 そのほか"


def children_of(name):
    """その名前を親に持つノート(2026-12-09)。
    親子の決め方:
      - ノート側に `up` があれば、それだけを親とする(はっきり書いた階層が勝つ)。
      - `up` が無いノートは、`つながる先` でそのノートを指している先頭のノートを親とする(今までの形)。
    `つながる先` は「次に読む先」も兼ねていて、横に別の問いを指すことがあるので、
    問い・目的は子にしない(そうしないと問いが問いの下に入ってしまう)。"""
    kids = []
    is_goal = name in BY and BY[name]["種類"] == "目的"
    for n in NODES:
        if n["種類"] == "目的":
            continue
        if n["種類"] == "問い" and not is_goal:
            continue   # 問いは目的の子にだけなる(分析の『つながる先』が横に問いを指すため)
        ups = n.get("up") or []
        if ups:
            if name in ups:
                kids.append(n)
        elif name in BY and n["名前"] in (BY[name].get("つながる先") or []):
            # 問いが指している子は、ほかの分析が「つながる先」で指していても問いの下に置く
            qs_ = [m["名前"] for m in NODES if m["種類"] == "問い" and n["名前"] in (m.get("つながる先") or [])]
            if not qs_ or name in qs_:
                kids.append(n)
    return kids


# ---- docs/knowledge(全ノード)----
out = Path("docs/knowledge")
if out.exists():
    shutil.rmtree(out)
out.mkdir(parents=True)
for n in NODES:
    d = out / folder_of(n)
    d.mkdir(parents=True, exist_ok=True)
    (d / f"{n['名前']}.md").write_text("\n".join(frontmatter(n) + body(n)))
R = ["# リンク集", "", "co-agents の成果物と記録の入口(2026-12-04 更新)。Artifact のリンクは削除しない限り使える。持ち主だけが開ける(共有はページの Share から)。", "",
     "## Artifact(claude.ai)", ""]
for k, (u, d, dt) in ART.items():
    R.append(f"- **{k}**: [{u}]({u}) — {d}(更新 {dt})")
R += ["", "## サーバーの中のファイル(/mnt/data1/kazuki-h/co-agents)", ""]
for k, p, d in FILES:
    R.append(f"- **{k}**: `{p}` — {d}")
R += ["", "## 分析のつながり(Obsidian)", "", "docs/knowledge を vault として開くと、グラフビューで分析のつながりが見える。問いごとにディレクトリを切ってある(リンクは [[名前]] なのでフォルダをまたいでも切れない)。入口:", "",
      "- [[目的]]", *[f"- [[{n['名前']}]]" for n in NODES if n["種類"] == "問い"], ""]
Path("docs/links.md").write_text("\n".join(R))
(out / "リンク集.md").write_text("\n".join(R))
print("docs/links.md を書き出した")

# ---- Canvas と入口のノートに出すノード(状態が できた・取れなかった と、目的・土台・問い・束)----
KEEP = {"できた", "取れなかった", "できた(弱めた)"}
keep = {n["名前"] for n in NODES if n["種類"] in ("目的", "土台", "問い", "束") or n["状態"] in KEEP}
ex = out   # 2026-12-09: 保管用の export/ は docs/knowledge/ と同じ形になったのでやめた(ユーザーの指摘)

# ---- Canvas(Obsidian 標準。プラグイン不要)----
# 親 → 子 を左から右の列に、兄弟を上から下に並べる。親子の決め方は「現状」のノートと同じ(up を優先)。
# 2026-12-09: 箱が近すぎて読みにくかったので、幅も間も広げた(ユーザーの指摘)。
#   前: 箱 400×150、列 460・行 170(すき間が横 60・縦 20 しかなく、問いの帯どうしも重なっていた)
#   今: 箱 480×190、列 820・行 260(すき間 横 340・縦 70)、問いの帯の間にさらに 1 行ぶんの空き
COLOR = {"できた": "4", "取れなかった": "1", "できた(弱めた)": "3"}  # Obsidian の色: 1 赤, 3 黄, 4 緑, 5 水色, 6 紫
# 幅と間隔(2026-12-09: ユーザー「距離感が違くてわかりにくい」→ 列も行も広げた)。
# W/H = ノートの大きさ、X_STEP = 列の間、Y_STEP = 行の間、BAND_GAP = 問いと問いの間。
# 必ず X_STEP > W、Y_STEP > H にすること(近いと重なって読めない)。
# 置き方(2026-12-09: ユーザー「距離感が違くてわかりにくい。もう少し幅広く」)。
# 前は目的 → 問い → 分析 を 1 本の縦並びにしていて、縦 20,000・横 4,500 の細長い形になっていた。
# いまは「問いごとの塊」を横に並べる。塊の中は 左に問い・右に配下の分析(深さ = 列)。
# W/H = ノートの大きさ、X_STEP = 塊の中の列の間、Y_STEP = 行の間、BLOCK_GAP = 塊と塊の間。
# 必ず X_STEP > W、Y_STEP > H にすること(近いと重なって読めない)。
W, H, X_STEP, Y_STEP, BLOCK_GAP = 520, 200, 900, 300, 700
kept = [n for n in NODES if n["名前"] in keep]
pos = {}


def subtree(name, depth=0):
    """親 → 子 の順に (名前, 深さ) を並べる。保管する(keep)ものだけ。"""
    rows = [(name, depth)]
    for k in children_of(name):
        if k["名前"] in keep and k["名前"] not in [r[0] for r in rows]:
            rows += subtree(k["名前"], depth + 1)
    return rows


roots = [n["名前"] for n in NODES if n["種類"] == "問い"] + \
        [n["名前"] for n in NODES if n["種類"] == "土台"]   # 土台も 1 つの塊にする
blocks = []
done = set()
for r in roots:
    rows = [(nm, d) for nm, d in subtree(r) if nm not in done]
    done.update(nm for nm, _ in rows)
    if rows:
        blocks.append(rows)

x0 = X_STEP + BLOCK_GAP          # 目的 の右から始める
tops = []
for rows in blocks:
    for i, (nm, d) in enumerate(rows):
        pos[nm] = (x0 + d * X_STEP, i * Y_STEP)
    tops.append(len(rows) * Y_STEP)
    x0 += (max(d for _, d in rows) + 1) * X_STEP + BLOCK_GAP
# 目的 は左端、全体の高さの真ん中に
goal = next((n["名前"] for n in NODES if n["種類"] == "目的"), None)
if goal:
    pos[goal] = (0, (max(tops) if tops else Y_STEP) // 2 - H // 2)
left = [n["名前"] for n in kept if n["名前"] not in pos]   # どの塊にも入らなかったものは右端に 1 列で積む
for i, nm in enumerate(left):
    pos[nm] = (x0, i * Y_STEP)
cnodes, edges = [], []
for n in kept:
    name, kind, state = n["名前"], n["種類"], n["状態"]
    x, y = pos[name]
    nd = {"id": name, "type": "file", "file": (folder_of(n) + "/" if folder_of(n) else "") + f"{name}.md",
          "x": x, "y": y, "width": W, "height": H}
    if kind == "目的":
        nd["color"] = "6"
    elif kind == "問い":
        nd["color"] = "5"
    elif kind == "束":
        nd["color"] = "3"
    elif state in COLOR:
        nd["color"] = COLOR[state]
    cnodes.append(nd)
seen_edge = set()
for n in kept:
    links = list(n["つながる先"]) + [u for u in (n.get("up") or [])]
    for l in links:
        a, b = (n["名前"], l) if l in n["つながる先"] else (l, n["名前"])  # up は 親 → 子 の向きにする
        if b in keep and a in keep and (a, b) not in seen_edge:
            seen_edge.add((a, b))
            edges.append({"id": f"{a}->{b}", "fromNode": a, "fromSide": "right", "toNode": b, "toSide": "left"})
(out / "地図.canvas").write_text(json.dumps({"nodes": cnodes, "edges": edges}, ensure_ascii=False, indent=1))

# ---- 入口のノート: mermaid の地図(標準で描ける)、状態ごとの一覧(Dataview があれば表になる)----
E = ["---", "tags:", "  - co-agents", "---", "", "# co-agents 入口", "",
     "研究の目的: [[目的]]。地図は [[地図.canvas]](Canvas)。リンク集は [[リンク集]]。", "",
     "各ノートは 背景 → 手順 → 使ったデータ → 結果 → 読み方 → 注意と限界 → 得た知恵 → 次の問い → 経緯 の順。",
     "properties の up(親)・down(子)・related(横)は ExcaliBrain でそのまま親子・横のつながりとして見える。", "",
     "## 問いのつながり(mermaid)", "", "```mermaid", "flowchart LR"]
ids = {n["名前"]: f"n{i}" for i, n in enumerate(kept)}
for n in kept:
    E.append(f'  {ids[n["名前"]]}["{n["名前"]}"]')
for n in kept:
    for l in n["つながる先"]:
        if l in keep:
            E.append(f"  {ids[n['名前']]} --> {ids[l]}")
E += ["```", "", "## 状態ごとの一覧(Dataview プラグインがあれば表になる)", "", "```dataview",
      'TABLE 種類, 状態, 問い FROM #co-agents WHERE 種類 = "分析" OR 種類 = "確かめ" OR 種類 = "束" SORT 状態, file.name', "```", ""]
for st in ["できた", "取れなかった"]:
    E += [f"### {st}", *[f"- [[{n['名前']}]]" for n in kept if n["状態"] == st], ""]
(out / "入口.md").write_text("\n".join(E))


# ---- 2026-12-07 追加: 「どこまでできているか」のノート(保管用にも入れる)----
import datetime  # noqa: E402
today = datetime.date.today().isoformat()
P = ["---", "tags:", "  - co-agents", "  - 現状", "---", "", f"# co-agents 現状({today})", "",
     "研究の目的は [[目的]]。論文の本文は thesis/main.tex(題「誰がやるかは書かれず、行動に出る」)。数字の出どころは docs/results/claims.md。", "",
     "## 問いごとの状態", ""]
MARK = {"できた": "✓", "取れなかった": "✗", "いま進行中": "…"}
shown = set()


def render(name, depth, acc):
    """親から子・孫へ、字下げして並べる。"""
    for k in children_of(name):
        if k["名前"] in shown:
            continue
        shown.add(k["名前"])
        mark = MARK.get(k["状態"], "・")
        link = f"[[{k['名前']}]]" if k["名前"] in keep else k["名前"]
        acc.append(f"{'  ' * depth}- {mark} {link}({k['状態']}): {k.get('要点') or k.get('一行', '')}")
        render(k["名前"], depth + 1, acc)


for q in [n for n in NODES if n["種類"] == "問い"]:
    P += [f"### [[{q['名前']}]]({q['状態']})", q.get("要点") or q.get("一行", ""), ""]
    shown.add(q["名前"])
    render(q["名前"], 0, P)
    P.append("")
# 土台(データ・確かめ方)の下にぶら下がるノートも、同じ形で並べる(2026-12-09)
for b in [n for n in NODES if n["種類"] == "土台"]:
    sub = []
    shown.add(b["名前"])
    render(b["名前"], 0, sub)
    if not sub:          # すでに上で出たものだけなら、空の見出しは作らない
        continue
    P += [f"### [[{b['名前']}]](土台)", b.get("要点") or b.get("一行", ""), ""] + sub + [""]
doing = [n for n in NODES if n["状態"] == "いま進行中"]
P += ["## いま進めている分析", *[f"- {n['名前']}: {n.get('一行', '')}(`{n.get('スクリプト', '')}`)" for n in doing], "",
      "## 判断待ち", "- ラベル付けの表(docs/labeling/label_sheet_2026-12-04.csv、60 件)に本人が判断を入れるか", "",
      "記号: ✓ できた / ✗ 取れなかった(否定の結果)/ … いま進行中。進行中のノートは確定してから保管用に入る。", ""]
(out / "co-agents 現状.md").write_text("\n".join(P))
print("ノート", len(list(out.rglob("*.md"))), "枚・Canvas 1 つ・現状のノートを", out, "に書き出した")
