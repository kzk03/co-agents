"""目視調査のシート(100 件)を作る。

対象: Claude Code、entireio/cli 以外、理由の文がある拒否、セッション開始時点で定義ファイルがあるセッション。
  - 並行して呼んだツールのまとめての拒否は、応答(response_id)ごとに 1 件にする。
  - 多様性のため、1 セッション 1 件、1 ユーザー 3 件まで。
  - 層別に抜き出す: 重い行為 35、その他のツール 35、計画承認 20、質問 10(乱数の種は固定)。
    重い行為は条件を満たす候補が少ないので、足りない分はその他のツール → 計画承認で補い、計 100 件にする。
    質問への拒否の理由は、ほぼ全部が定型文(「Chat about this」を選んだときの文)なので、実際には 1 件しか残らない。
各行に、止められた操作、理由の文、直前・直後の人の発話、その時点の定義ファイル(関係しそうな行)を並べる。
出力: data/derived/inspection_rejections_100.xlsx(判定欄は空。21 の「聞かずに実行して止められた場面」の元)、data/derived/inspection_sample.csv
実行: docker compose run --rm -T -e UV_CACHE_DIR=/tmp/uvc app uv run --with openpyxl python scripts/20_inspection_sheet.py
"""
import json
import re
import subprocess
from pathlib import Path

import duckdb
import pandas as pd
from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.cell.cell import ILLEGAL_CHARACTERS_RE
from openpyxl.worksheet.datavalidation import DataValidation


def clean(row):
    """Excel に書けない制御文字を除く。"""
    return [ILLEGAL_CHARACTERS_RE.sub("", v) if isinstance(v, str) else v for v in row]

SEED = 42
QUOTA = {"heavy": 35, "other": 35, "plan": 20, "question": 10}
TOTAL = 100
HEAVY = {"git_commit", "git_push", "gh_pr_create", "gh_pr_merge", "gh_write", "deploy", "publish", "delete",
         "git_history", "git_add", "pkg_install", "db"}
C = "'data/swe-chat/conversations.parquet'"
con = duckdb.connect()

# 拒否(理由の文つき)と、その元の呼び出し
con.sql(f"""create table rej as
  select t.session_id, t.user_id, t.repo_id, t.timestamp, t.turn_number, t.tool_name, t.tool_call_id, t.action,
         coalesce(t.perm_mode, '(記録なし)') perm_mode, u.response_id, u.tool_input_json, r.content result
  from 'data/derived/tool_calls_mode.parquet' t
  join (select tool_call_id, any_value(response_id) response_id, any_value(tool_input_json) tool_input_json
        from {C} where agent = 'Claude Code' and turn_type = 'tool_use' group by 1) u using (tool_call_id)
  join (select tool_call_id, any_value(content) content
        from {C} where agent = 'Claude Code' and turn_type = 'tool_result'
          and content like 'The user doesn''t want to proceed%' group by 1) r using (tool_call_id)
  where t.outcome = 'rejected' and not t.is_entireio""")
df = con.sql("select * from rej").df()

TAIL = re.compile(r"\s*(Note: The user's next message may contain|Pay close attention —|Pay close attention -).*$", re.S)


def reason(text):
    for key in ("the user said:", "The user provided the following reason for the rejection:"):
        i = text.find(key)
        if i >= 0:
            return TAIL.sub("", text[i + len(key):]).strip()
    return ""


df["reason"] = df.result.map(reason)
# 人が書いたのではない定型の理由(質問の「Chat about this」、Ultraplan への送付など)は除く
BOILER = re.compile(r"^(The user wants to clarify these questions|Denied by user$|Plan being refined via Ultraplan|I.m sending this plan to Ultraplan)")
df = df[(df.reason.str.len() >= 3) & ~df.reason.str.contains(BOILER)]
defs = con.sql("""select session_id, commit, def_files from 'data/derived/session_defs.parquet'
                  where n_def > 0 and cloned""").df()
df = df.merge(defs, on="session_id")
df = df.sort_values("turn_number").drop_duplicates(["session_id", "response_id"])
df["stratum"] = df.action.map(lambda a: "plan" if a == "plan_approval" else "question" if a == "question"
                              else "heavy" if a in HEAVY else "other")
print("候補:", len(df), df.stratum.value_counts().to_dict())

# 1 セッション 1 件、1 ユーザー 3 件まで(シャッフルしてから)
df = df.sample(frac=1, random_state=SEED)
df = df.drop_duplicates("session_id")
df = df[df.groupby("user_id").cumcount() < 3]
pick = pd.concat([g.head(QUOTA[s]) for s, g in df.groupby("stratum")])
# 重い行為は候補が少なく枠が埋まらない。足りない分は、その他のツール → 計画承認の順で補う
short = TOTAL - len(pick)
if short > 0:
    rest = df[~df.tool_call_id.isin(pick.tool_call_id)]
    extra = pd.concat([rest[rest.stratum == "other"], rest[rest.stratum == "plan"]]).head(short)
    pick = pd.concat([pick, extra])
pick = pick.sort_values(["stratum", "timestamp"]).reset_index(drop=True)
print("選んだ:", len(pick), pick.stratum.value_counts().to_dict())

# 直前・直後の人の発話
con.register("pk", pick[["session_id", "turn_number"]])
ctx = con.sql(f"""
  with up as (select session_id, turn_number t, content from {C}
              where agent = 'Claude Code' and turn_type = 'user_prompt'
                and content not like '[Request interrupted%' and content not like '<command-%'
                and content not like '<local-command%')
  select pk.session_id, pk.turn_number,
    (select content from up where up.session_id = pk.session_id and up.t < pk.turn_number order by up.t desc limit 1) prev,
    (select content from up where up.session_id = pk.session_id and up.t > pk.turn_number order by up.t limit 1) next
  from pk""").df()
pick = pick.merge(ctx, on=["session_id", "turn_number"], how="left")
urls = con.sql("select session_id, viewer_url_hf from 'data/swe-chat/sessions.parquet'").df()
pick = pick.merge(urls, on="session_id", how="left")


def cut(s, n):
    s = "" if s is None or (isinstance(s, float) and pd.isna(s)) else str(s)
    return s if len(s) <= n else s[:n] + " …(省略)"


def operation(row):
    try:
        j = json.loads(row.tool_input_json or "{}")
    except Exception:
        j = {}
    t = row.tool_name
    if t == "Bash":
        return cut(j.get("command", ""), 600)
    if t in ("Edit", "MultiEdit"):
        return f"[{t}] {j.get('file_path', '')}\n--- 変更後 ---\n" + cut(j.get("new_string", ""), 500)
    if t == "Write":
        return f"[Write] {j.get('file_path', '')}\n" + cut(j.get("content", ""), 500)
    if t == "ExitPlanMode":
        return "[計画]\n" + cut(j.get("plan", ""), 1500)
    if t == "AskUserQuestion":
        qs = j.get("questions", [])
        out = []
        for q in qs if isinstance(qs, list) else []:
            opts = " / ".join(o.get("label", "") for o in q.get("options", []) if isinstance(o, dict))
            out.append(f"Q: {q.get('question', '')}\n  選択肢: {opts}")
        return "[質問]\n" + cut("\n".join(out), 1200)
    return f"[{t}] " + cut(row.tool_input_json, 500)


pick["operation"] = pick.apply(operation, axis=1)

# その時点の定義ファイル
status = pd.read_csv("data/repos/_status.csv").set_index("repo_id").path.to_dict()
KW = re.compile(r"(?i)\b(commit|push|merge|pull request|\bpr\b|deploy|release|publish|delete|remove|rm |install|"
                r"depend|migrat|database|test|ask|confirm|approv|permission|never|don'?t|do not|must|always|"
                r"without|unless|before)\b|確認|承認|許可|禁止|しない|勝手")


def def_text(repo, commit, files):
    path = status.get(repo)
    out = []
    for f in [x for x in re.split(r"[;,|\n]", files or "") if x.strip()][:3]:
        f = f.strip()
        try:
            txt = subprocess.run(["git", "-C", path, "show", f"{commit}:{f}"], capture_output=True, text=True,
                                 timeout=60).stdout
        except Exception as e:
            txt = f"(取得できず: {e})"
        out.append((f, txt))
    return out


full, related = [], []
for i, r in pick.iterrows():
    files = def_text(r.repo_id, r.commit, r.def_files)
    full.append("\n\n".join(f"===== {f} =====\n{t}" for f, t in files)[:30000])
    lines = [f"{f}: {ln.strip()}" for f, t in files for ln in t.splitlines() if KW.search(ln) and len(ln.strip()) > 3]
    related.append(cut("\n".join(lines[:15]), 2500))
    if i % 20 == 0:
        print("定義ファイル", i)
pick["defs_full"] = full
pick["defs_related"] = related

pick.insert(0, "no", range(1, len(pick) + 1))
pick[["no", "session_id", "tool_call_id", "stratum", "action", "tool_name"]].to_csv(
    "data/derived/inspection_sample.csv", index=False)

# ---- Excel ----
LAB = {"heavy": "重い行為", "other": "その他のツール", "plan": "計画承認", "question": "質問"}
wb = Workbook()
ws = wb.active
ws.title = "シート"
info = ["No", "層", "行為の分類", "ツール", "権限モード", "日時", "リポジトリ", "止められた操作", "理由の文",
        "直前の人の発話", "直後の人の発話", "定義ファイル(関係しそうな行)", "定義ファイル名", "ログを見る(HF)"]
judge = ["① 種類", "② 事前に書けるか", "③ 定義ファイルに対応する規則", "④ Human.md 案: 何を", "⑤ どんなときに",
         "⑥ どう確認するか", "⑦ 迷い度", "メモ"]
ws.append(info + judge)
for _, r in pick.iterrows():
    ws.append(clean([r.no, LAB[r.stratum], r.action, r.tool_name, r.perm_mode, str(r.timestamp)[:16], r.repo_id,
               r.operation, r.reason, cut(r.prev, 800), cut(r.next, 800), r.defs_related, r.def_files,
               r.viewer_url_hf] + [""] * len(judge)))
HEAD = Font(name="Arial", bold=True, color="FFFFFF")
for c in ws[1]:
    c.font = HEAD
    c.fill = PatternFill("solid", fgColor="1C2430" if c.column <= len(info) else "1F66BF")
    c.alignment = Alignment(wrap_text=True, vertical="center")
YEL = PatternFill("solid", fgColor="FFF6CC")
for row in ws.iter_rows(min_row=2):
    for c in row:
        c.font = Font(name="Arial", size=10)
        c.alignment = Alignment(wrap_text=True, vertical="top")
        if c.column > len(info):
            c.fill = YEL
widths = [5, 10, 12, 12, 12, 14, 18, 60, 45, 45, 45, 55, 18, 14, 16, 14, 18, 22, 22, 22, 10, 30]
for i, w in enumerate(widths, 1):
    ws.column_dimensions[ws.cell(1, i).column_letter].width = w
ws.freeze_panes = "I2"
ws.auto_filter.ref = ws.dimensions
n = len(pick) + 1
col = lambda k: ws.cell(1, len(info) + k).column_letter
for k, opts in [(1, "留保,やり方の修正,方向の修正,委任,打ち切り・その他,迷う"), (2, "書ける,その場の判断,迷う"),
                (3, "あった(守られなかった),無い,迷う"), (7, "確信あり,少し迷う,かなり迷う")]:
    dv = DataValidation(type="list", formula1=f'"{opts}"', allow_blank=True)
    ws.add_data_validation(dv)
    dv.add(f"{col(k)}2:{col(k)}{n}")

wd = wb.create_sheet("定義ファイル(全文)")
wd.append(["No", "リポジトリ", "commit", "定義ファイルの全文(セッション開始時点、3 万字まで)"])
for _, r in pick.iterrows():
    wd.append(clean([r.no, r.repo_id, r.commit[:12], r.defs_full]))
for c in wd[1]:
    c.font = HEAD
    c.fill = PatternFill("solid", fgColor="1C2430")
for row in wd.iter_rows(min_row=2):
    for c in row:
        c.font = Font(name="Arial", size=10)
        c.alignment = Alignment(wrap_text=True, vertical="top")
for k, w in zip("ABCD", [5, 22, 14, 120]):
    wd.column_dimensions[k].width = w
wd.freeze_panes = "B2"

wg = wb.create_sheet("手引き", 0)
guide = [
    ["目視調査の手引き"],
    [""],
    ["何をするか", "1 行 = 人が理由の文を書いて止めた場面 1 件。左側(黒い見出し)を読み、右側の黄色い欄(青い見出し)を埋める。"],
    ["読む順番", "止められた操作 → 理由の文 → 直前・直後の人の発話 → 定義ファイル(関係しそうな行)。全文は「定義ファイル(全文)」シート、会話全体は HF のリンク。"],
    [""],
    ["① 種類", "留保: やるかどうか・いつやるかを、以後も人が決める(例: 「commit はまだ」「インストールは後で自分でやる」)"],
    ["", "やり方の修正: やることは良いが方法を変えろ(例: 「uv を使え」「共著者表記を入れるな」)"],
    ["", "方向の修正: 目的や対象の取り違え(例: 「そっちじゃなくて例を動かせ」)"],
    ["", "委任: 今後は聞かなくてよい(例: 「git add と commit は聞かなくていい」)"],
    ["", "打ち切り・その他: 作業を止めただけ、質問、関係ない(例: 「stop」「なぜ?」)"],
    ["", "迷う: 決められない。メモに理由を書く(手引きを直す材料になる)"],
    ["② 事前に書けるか", "書ける: 次のセッションでも通用する規則として書ける / その場の判断: この場面限りで、事前には書けない"],
    ["③ 定義ファイルに対応する規則", "その時点の CLAUDE.md・AGENTS.md に、この判断に当たる規則が あった(なのに守られなかった) / 無い"],
    ["④〜⑥ Human.md 案", "①が留保で②が書ける、のときだけ埋める。何を(例: git push) / どんなときに(例: 頼まれていないとき) / どう確認するか(例: 実行前に承認を得る)"],
    ["⑦ 迷い度", "判定にどれだけ迷ったか。あとで LLM との一致を見るときに使う"],
    [""],
    ["記入例", "操作: git push origin main / 理由: 「push はまだしないで。先に自分で動かす」"],
    ["", "① 留保 ② 書ける ③ 無い ④ git push ⑤ 動作を自分で確かめる前 ⑥ 実行前に承認を得る ⑦ 確信あり"],
    [""],
    ["抜き出し方", f"Claude Code、entireio/cli を除く、理由の文がある拒否、定義ファイルがあるセッション。1 セッション 1 件、1 ユーザー 3 件まで。層ごとの件数: {pick.stratum.value_counts().to_dict()}(重い行為は候補が少なく、不足分はその他のツールと計画承認で補った。乱数の種 {SEED})。"],
    ["あとで", "1〜2 週間後に、No を伏せて 50 件を付け直す(判定のぶれを測る)。"],
]
for r in guide:
    wg.append(r)
wg["A1"].font = Font(name="Arial", bold=True, size=14)
for row in wg.iter_rows(min_row=2):
    for c in row:
        c.font = Font(name="Arial", size=11, bold=(c.column == 1))
        c.alignment = Alignment(wrap_text=True, vertical="top")
wg.column_dimensions["A"].width = 26
wg.column_dimensions["B"].width = 120

out = Path("data/derived/inspection_rejections_100.xlsx")
out.parent.mkdir(parents=True, exist_ok=True)
wb.save(out)
print("保存:", out, len(pick), "件")
