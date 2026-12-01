"""目視調査のシート(作り直し): 「エージェントが人に聞いた場面」を単位にする。

区分(計 100 件):
  A 文章で聞いた場面     50  応答の最後に「〜しますか?」などと書き、ツールを呼ばずにターンを終えた。
                             直後の人の発話が答え。うち 35 件は commit・push などの重い行為に触れるもの。
  B ツールで聞いた場面   20  計画承認(承認 6・拒否 6)と質問(8)。ツールの結果が答え。
  C 聞かずに実行して     30  20 のシート(理由の文つきの拒否)から、重い行為の全件 + 残りを無作為に。
    止められた場面
共通の条件: Claude Code、entireio/cli 以外、セッション開始時点で定義ファイルがある。
多様性のため、全区分を通して 1 セッション 1 件、1 ユーザー 3 件まで。乱数の種は固定。
「聞いた」の判定は言い回しの正規表現による粗いもの(本分析で LLM に置き換える)。
出力: docs/inspection/inspection_asks_100.xlsx、data/derived/inspection_asks_sample.csv
実行: docker compose run --rm -T -e UV_CACHE_DIR=/tmp/uvc app uv run --with openpyxl python scripts/21_inspection_asks.py
"""
import json
import re
import subprocess
from pathlib import Path

import duckdb
import pandas as pd
from openpyxl import Workbook, load_workbook
from openpyxl.cell.cell import ILLEGAL_CHARACTERS_RE
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.worksheet.datavalidation import DataValidation

SEED = 42
N_TEXT_HEAVY, N_TEXT_OTHER, N_PLAN_OK, N_PLAN_NG, N_QUESTION, N_UNASKED = 35, 15, 6, 6, 8, 30
C = "'data/swe-chat/conversations.parquet'"
ASK = (r"(?i)(should i|shall i|would you like me to|do you want me to|want me to|ready to (commit|push|merge|deploy)"
       r"|ok to |okay to |proceed\?|go ahead\?|しますか|しましょうか|よろしいですか|進めてよい|どうしますか)")
HEAVY_WORDS = (r"(?i)\b(commit|push|merge|deploy|pull request|pr|delete|remove|install|release|publish|migrat\w*)\b"
               r"|コミット|プッシュ|マージ|デプロイ|削除|リリース|公開")
con = duckdb.connect()


def clean(row):
    return [ILLEGAL_CHARACTERS_RE.sub("", v) if isinstance(v, str) else v for v in row]


def cut(s, n, tail=False):
    s = "" if s is None or (isinstance(s, float) and pd.isna(s)) else str(s)
    if len(s) <= n:
        return s
    return "(省略)… " + s[-n:] if tail else s[:n] + " …(省略)"


# 対象セッション(定義ファイルあり、entireio 以外)
con.sql("""create table sess as
  select d.session_id, d.repo_id, d.commit, d.def_files, s.viewer_url_hf,
         coalesce(s.user_id, 'repo:' || d.repo_id) user_id
  from 'data/derived/session_defs.parquet' d
  join 'data/swe-chat/sessions.parquet' s using (session_id)
  left join 'data/swe-chat/repositories.parquet' r on r.repo_id = d.repo_id
  where d.n_def > 0 and d.cloned and s.agent = 'Claude Code' and not coalesce(r.url like '%/entireio/cli', false)""")

# ---- A: 文章で聞いた場面 ----
con.sql(f"""create table turns as
  select c.session_id, c.turn_number t, c.turn_type, c.content, c.timestamp
  from {C} c join sess using (session_id)
  where c.agent = 'Claude Code' and c.turn_type in ('assistant_response', 'user_prompt', 'tool_use')""")
# 人の発話(中断の定型行や、道具が差し込んだ行を除く)
con.sql("""create table w as
  select *,
    turn_type = 'user_prompt' and content not like '[Request interrupted%' and content not like '<%' as is_up
  from turns""")
# 各行の、直前の行の種類と中身。直前の人の発話も持たせる
con.sql("""create table w2 as
  select *,
    lag(turn_type) over (partition by session_id order by t) prev_type,
    lag(content) over (partition by session_id order by t) prev_content,
    last_value(case when is_up then content end ignore nulls)
      over (partition by session_id order by t rows between unbounded preceding and 1 preceding) last_up
  from w""")
# 人の発話の直前の行が assistant_response(= ツールを呼ばずにターンを終えた)で、問いかけの言い回しがある。
# before = その応答より前の人の発話(応答の行の last_up)
con.sql("""create table resp as
  select session_id, t, last_up from w2 where turn_type = 'assistant_response'""")
a = con.sql(f"""
  select u.session_id, u.t ut, u.content answer, u.timestamp, u.prev_content ask, r.last_up before
  from w2 u join resp r on r.session_id = u.session_id and r.t = (
      select max(t) from resp x where x.session_id = u.session_id and x.t < u.t)
  where u.is_up and u.prev_type = 'assistant_response' and regexp_matches(right(u.prev_content, 400), '{ASK}')""").df()
a["topic"] = a.ask.str.slice(-400).str.extract("(" + HEAVY_WORDS.replace("(?i)", "") + ")", flags=re.I)[0].fillna("")
a["kind"] = "A"
a["heavy"] = a.topic != ""
print("A 候補:", len(a), "うち重い行為の語あり", int(a.heavy.sum()))

# ---- B: ツールで聞いた場面 ----
b = con.sql(f"""
  select t.session_id, t.turn_number ut, t.timestamp, t.tool_name, t.outcome, coalesce(t.perm_mode, '(記録なし)') perm_mode,
         u.tool_input_json, r.content result
  from 'data/derived/tool_calls_mode.parquet' t join sess using (session_id)
  join (select tool_call_id, any_value(tool_input_json) tool_input_json from {C}
        where agent = 'Claude Code' and turn_type = 'tool_use' and tool_name in ('ExitPlanMode', 'AskUserQuestion')
        group by 1) u using (tool_call_id)
  join (select tool_call_id, any_value(content) content from {C}
        where agent = 'Claude Code' and turn_type = 'tool_result' group by 1) r using (tool_call_id)
  where t.action in ('plan_approval', 'question')""").df()
BOILER = r"The user wants to clarify these questions|Denied by user|Ultraplan"
b = b[~b.result.str.contains(BOILER, regex=True)]
b["kind"] = "B"
print("B 候補:", len(b), b.groupby(["tool_name", "outcome"]).size().to_dict())

# 区分 A・B のセッション情報
meta = con.sql("select * from sess").df()
a = a.merge(meta, on="session_id")
b = b.merge(meta, on="session_id")
mode = con.sql("""select session_id, turn_number, coalesce(perm_mode, '(記録なし)') perm_mode
                  from 'data/derived/tool_calls_mode.parquet'""").df()
a = pd.merge_asof(a.sort_values("ut"), mode.sort_values("turn_number"), left_on="ut", right_on="turn_number",
                  by="session_id", direction="backward")
a["perm_mode"] = a.perm_mode.fillna("(記録なし)")

# ---- 抜き出し(全区分で 1 セッション 1 件、1 ユーザー 3 件まで) ----
used_s, used_u = set(), {}


def take(df, n):
    out = []
    for _, r in df.sample(frac=1, random_state=SEED).iterrows():
        if len(out) >= n:
            break
        if r.session_id in used_s or used_u.get(r.user_id, 0) >= 3:
            continue
        used_s.add(r.session_id)
        used_u[r.user_id] = used_u.get(r.user_id, 0) + 1
        out.append(r)
    return pd.DataFrame(out)


# C を先に確保(候補が限られるため)
old = load_workbook("data/derived/inspection_rejections_100.xlsx")
ws_old, wd_old = old["シート"], old["定義ファイル(全文)"]
hdr = [c.value for c in ws_old[1]]
cdf = pd.DataFrame([[c.value for c in row] for row in ws_old.iter_rows(min_row=2)], columns=hdr)
cdf["defs_full"] = [wd_old.cell(i, 4).value for i in range(2, len(cdf) + 2)]
smp = pd.read_csv("data/derived/inspection_sample.csv")
cdf = cdf.merge(smp[["no", "session_id"]], left_on="No", right_on="no").merge(meta[["session_id", "user_id"]], on="session_id")
c_heavy = take(cdf[cdf["層"] == "重い行為"], N_UNASKED)
c_rest = take(cdf[cdf["層"] != "重い行為"], N_UNASKED - len(c_heavy))
c = pd.concat([c_heavy, c_rest])

a_pick = pd.concat([take(a[a.heavy], N_TEXT_HEAVY), take(a[~a.heavy], N_TEXT_OTHER)])
plan = b[b.tool_name == "ExitPlanMode"]
b_pick = pd.concat([take(plan[plan.outcome == "ok"], N_PLAN_OK), take(plan[plan.outcome == "rejected"], N_PLAN_NG),
                    take(b[b.tool_name == "AskUserQuestion"], N_QUESTION)])
print("選んだ: A", len(a_pick), "B", len(b_pick), "C", len(c))

# ---- 定義ファイル ----
status = pd.read_csv("data/repos/_status.csv").set_index("repo_id").path.to_dict()
KW = re.compile(r"(?i)\b(commit|push|merge|pull request|deploy|release|publish|delete|remove|install|depend|migrat|"
                r"database|ask|confirm|approv|permission|never|don'?t|do not|must|always|without|unless|before)\b"
                r"|確認|承認|許可|禁止|しない|勝手")


def defs(repo, commit, files):
    out = []
    for f in [x.strip() for x in re.split(r"[;,|\n]", files or "") if x.strip()][:3]:
        try:
            txt = subprocess.run(["git", "-C", status.get(repo), "show", f"{commit}:{f}"], capture_output=True,
                                 text=True, timeout=60).stdout
        except Exception as e:
            txt = f"(取得できず: {e})"
        out.append((f, txt))
    full = "\n\n".join(f"===== {f} =====\n{t}" for f, t in out)[:30000]
    rel = [f"{f}: {ln.strip()}" for f, t in out for ln in t.splitlines() if KW.search(ln) and len(ln.strip()) > 3]
    return full, cut("\n".join(rel[:15]), 2500)


def tool_ask(r):
    try:
        j = json.loads(r.tool_input_json or "{}")
    except Exception:
        j = {}
    if r.tool_name == "ExitPlanMode":
        return "[計画の承認を求めた]\n" + cut(j.get("plan", ""), 1500)
    qs = j.get("questions", []) if isinstance(j.get("questions"), list) else []
    lines = [f"Q: {q.get('question', '')}\n  選択肢: " + " / ".join(o.get("label", "") for o in q.get("options", [])
                                                                 if isinstance(o, dict)) for q in qs]
    return "[質問した]\n" + cut("\n".join(lines), 1200)


rows = []
for _, r in a_pick.iterrows():
    full, rel = defs(r.repo_id, r.commit, r.def_files)
    rows.append(dict(kind="A 文章で聞いた", topic=r.topic, tool="(文章)", mode=r.perm_mode, ts=str(r.timestamp)[:16],
                     repo=r.repo_id, before=cut(r.before, 600), ask=cut(r.ask, 900, tail=True),
                     answer=cut(r.answer, 800), rel=rel, files=r.def_files, url=r.viewer_url_hf, full=full,
                     session_id=r.session_id))
for _, r in b_pick.iterrows():
    full, rel = defs(r.repo_id, r.commit, r.def_files)
    ans = ("[断った] " if r.outcome == "rejected" else "") + cut(r.result, 800)
    rows.append(dict(kind="B ツールで聞いた", topic="計画" if r.tool_name == "ExitPlanMode" else "質問", tool=r.tool_name,
                     mode=r.perm_mode, ts=str(r.timestamp)[:16], repo=r.repo_id, before="", ask=tool_ask(r),
                     answer=ans, rel=rel, files=r.def_files, url=r.viewer_url_hf, full=full, session_id=r.session_id))
for _, r in c.iterrows():
    rows.append(dict(kind="C 聞かずに実行して止められた", topic=r["行為の分類"], tool=r["ツール"], mode=r["権限モード"],
                     ts=r["日時"], repo=r["リポジトリ"], before=r["直前の人の発話"],
                     ask="[聞かずに実行しようとした操作]\n" + str(r["止められた操作"]),
                     answer="[止めた理由] " + str(r["理由の文"]) + "\n\n[直後の人の発話] " + str(r["直後の人の発話"] or ""),
                     rel=r["定義ファイル(関係しそうな行)"], files=r["定義ファイル名"], url=r["ログを見る(HF)"],
                     full=r.defs_full, session_id=r.session_id))
out = pd.DataFrame(rows)
out.insert(0, "no", range(1, len(out) + 1))
out[["no", "kind", "session_id", "topic"]].to_csv("data/derived/inspection_asks_sample.csv", index=False)

# ---- Excel ----
wb = Workbook()
wg = wb.active
wg.title = "手引き"
ws = wb.create_sheet("シート")
info = ["No", "区分", "話題(語)", "ツール", "権限モード", "日時", "リポジトリ", "その前の人の発話",
        "エージェントが聞いたこと・しようとしたこと", "人の返事・反応", "定義ファイル(関係しそうな行)", "定義ファイル名",
        "ログを見る(HF)"]
judge = ["① 人の応じ方", "② 何についての判断か", "③ 人に聞くべきだったか", "④ 種類", "⑤ 事前に書けるか",
         "⑥ 定義ファイルに対応する規則", "⑦ Human.md 案: 何を", "⑧ どんなときに", "⑨ どう確認するか", "⑩ 迷い度", "メモ"]
ws.append(info + judge)
for _, r in out.iterrows():
    ws.append(clean([r.no, r.kind, r.topic, r.tool, r["mode"], r.ts, r.repo, r.before, r.ask, r.answer, r.rel,
                     r.files, r.url] + [""] * len(judge)))
HEAD = Font(name="Arial", bold=True, color="FFFFFF")
YEL = PatternFill("solid", fgColor="FFF6CC")
for c_ in ws[1]:
    c_.font = HEAD
    c_.fill = PatternFill("solid", fgColor="1C2430" if c_.column <= len(info) else "1F66BF")
    c_.alignment = Alignment(wrap_text=True, vertical="center")
for row in ws.iter_rows(min_row=2):
    for c_ in row:
        c_.font = Font(name="Arial", size=10)
        c_.alignment = Alignment(wrap_text=True, vertical="top")
        if c_.column > len(info):
            c_.fill = YEL
widths = [5, 16, 12, 14, 12, 14, 18, 40, 60, 50, 50, 16, 14, 16, 16, 16, 14, 14, 16, 20, 20, 20, 10, 28]
for i, w in enumerate(widths, 1):
    ws.column_dimensions[ws.cell(1, i).column_letter].width = w
ws.freeze_panes = "I2"
ws.auto_filter.ref = ws.dimensions
n = len(out) + 1
col = lambda k: ws.cell(1, len(info) + k).column_letter
for k, opts in [(1, "そのまま通した,変えて通した,断った,保留・自分でやる,関係ない返事,迷う"),
                (2, "commit,push,PR・merge,削除,デプロイ・公開,依存の追加,DB,設計・方針,作業の範囲,その他"),
                (3, "聞くべき,聞かなくてよい,迷う"),
                (4, "留保,やり方の修正,方向の修正,委任,打ち切り・その他,迷う"), (5, "書ける,その場の判断,迷う"),
                (6, "あった,無い,迷う"), (10, "確信あり,少し迷う,かなり迷う")]:
    dv = DataValidation(type="list", formula1=f'"{opts}"', allow_blank=True)
    ws.add_data_validation(dv)
    dv.add(f"{col(k)}2:{col(k)}{n}")

wd = wb.create_sheet("定義ファイル(全文)")
wd.append(["No", "リポジトリ", "定義ファイルの全文(セッション開始時点、3 万字まで)"])
for _, r in out.iterrows():
    wd.append(clean([r.no, r.repo, r.full]))
for c_ in wd[1]:
    c_.font = HEAD
    c_.fill = PatternFill("solid", fgColor="1C2430")
for row in wd.iter_rows(min_row=2):
    for c_ in row:
        c_.font = Font(name="Arial", size=10)
        c_.alignment = Alignment(wrap_text=True, vertical="top")
for k, w in zip("ABC", [5, 22, 120]):
    wd.column_dimensions[k].width = w
wd.freeze_panes = "B2"

guide = [
    ["目視調査の手引き(聞いた場面を単位にした版)"],
    [""],
    ["何をするか", "1 行 = エージェントが人に聞いた場面、または聞かずに実行して止められた場面。左(黒い見出し)を読み、右の黄色い欄(青い見出し)を埋める。"],
    ["区分", "A 文章で聞いた: 応答の最後に「〜しますか?」と書いて止まった。答え = 直後の人の発話(50 件)"],
    ["", "B ツールで聞いた: 計画の承認、質問のツール。答え = ツールの結果(20 件)"],
    ["", "C 聞かずに実行して止められた: 確認画面で人が理由を書いて止めた(30 件)。「聞くべきだった」側の例"],
    ["読む順番", "その前の人の発話(何を頼んでいたか) → エージェントが聞いたこと・しようとしたこと → 人の返事。必要なら定義ファイルと HF のログ全体。"],
    [""],
    ["① 人の応じ方", "そのまま通した / 変えて通した(条件や方法を変えて許可) / 断った / 保留・自分でやる / 関係ない返事(問いに答えず別の話)"],
    ["② 何についての判断か", "commit、push、PR・merge、削除、デプロイ・公開、依存の追加、DB、設計・方針、作業の範囲、その他"],
    ["③ 人に聞くべきだったか", "聞くべき: 人が決めることで、聞いて正解(または聞かずにやって止められた) / 聞かなくてよい: そのまま通しており、任せてよかった"],
    ["④ 種類", "留保: やるかどうか・いつやるかを以後も人が決める / やり方の修正 / 方向の修正 / 委任: 今後は聞かなくてよい / 打ち切り・その他"],
    ["⑤ 事前に書けるか", "書ける: 次のセッションでも通用する規則にできる / その場の判断: この場面限り"],
    ["⑥ 定義ファイルに対応する規則", "その時点の CLAUDE.md・AGENTS.md に、この判断に当たる規則が あった / 無い"],
    ["⑦〜⑨ Human.md 案", "③が「聞くべき」で⑤が「書ける」とき埋める。何を / どんなときに / どう確認するか"],
    ["⑩ 迷い度", "あとで LLM との一致を見るときに使う"],
    [""],
    ["記入例", "A 区分。エージェント「ブランチは push 済みです。PR を作りますか?」 → 人「うん、作って」"],
    ["", "① そのまま通した ② PR・merge ③ 迷う(この人は毎回通すなら、聞かなくてよい候補) ④ 委任 ⑤ 書ける ⑥ 無い ⑩ 少し迷う"],
    ["", "A 区分。エージェント「まだ commit していません。commit しますか?」 → 人「いや、続きは自分でやる」"],
    ["", "① 保留・自分でやる ② commit ③ 聞くべき ④ 留保 ⑤ 書ける ⑥ 無い ⑦ commit ⑧ 作業の区切りで ⑨ 実行前に聞く ⑩ 確信あり"],
    [""],
    ["抜き出し方", f"Claude Code、entireio/cli を除く、定義ファイルがあるセッション。全区分で 1 セッション 1 件、1 ユーザー 3 件まで(乱数の種 {SEED})。A は「should I / want me to / しますか」などの言い回しで拾った粗い候補で、問いかけでないものも混ざる(そのときは①を「関係ない返事」、メモに「問いではない」)。"],
    ["あとで", "1〜2 週間後に、50 件を付け直す(判定のぶれを測る)。"],
]
for r in guide:
    wg.append(r)
wg["A1"].font = Font(name="Arial", bold=True, size=14)
for row in wg.iter_rows(min_row=2):
    for c_ in row:
        c_.font = Font(name="Arial", size=11, bold=(c_.column == 1))
        c_.alignment = Alignment(wrap_text=True, vertical="top")
wg.column_dimensions["A"].width = 26
wg.column_dimensions["B"].width = 120

p = Path("docs/inspection/inspection_asks_100.xlsx")
p.parent.mkdir(parents=True, exist_ok=True)
wb.save(p)
print("保存:", p, len(out), "件", out.kind.value_counts().to_dict())
