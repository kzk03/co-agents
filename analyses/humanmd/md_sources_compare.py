"""LLL-A5: 「人に判断を残す」取り決めは、3 つの出どころで同じくらい少ないか。
  (a) 作業中にエージェントが CLAUDE.md・AGENTS.md・メモリに書き足した行(md_writes.parquet)
  (b) リポジトリの git 履歴で定義ファイルに足された行(def_additions.parquet)
  (c) 作業中に読み込まれた定義ファイル(conversations の attachment, type = nested_memory。context_file_contents.py と同じ取り出し方)

何をしたか:
  3 つの出どころの「行」を同じ形にそろえ(空行・前後の空白を除く、出どころの中で同じ行は 1 つに数える)、
  3 つの語の判定を同じように当てて、行の割合とファイルの割合を出す:
    判定1 md_writes 型   : analyses/humanmd/md_writes.py の 人に判断を残す の語(ask the user / unless asked / never push ... without など)
    判定2 def_additions 型: pipeline/def_additions.py の human_rule(行為の語 かつ 確認の言い回し)
    判定3 厳しめ          : この script で作った、重い行為(commit/push/merge/PR/deploy/publish/delete)を「人が言うまで・許可があるまでしない」と書いた行だけ
  ファイルの単位: (a) 書き込み 1 回、(b) リポジトリ × ファイル、(c) 道 × 中身が同じファイル 1 つ。
  あわせて、それぞれの判定に当たった行を無作為に 20 行ずつ表示する(seed=0)。正しさは表示を読んで手で数える(結果は報告に書く)。

使ったデータ(列、件数は実行時に表示):
  data/derived/md_writes.parquet      : session_id, t, text(足された行)。entireio のセッションは md_writes.py で除き済み
  data/derived/def_additions.parquet  : repo_id, file, text, human_rule。repo_id = entireio/cli を除く
  data/swe-chat/conversations.parquet : agent='Claude Code', turn_type='attachment' で content に "nested_memory" を含む行
  data/derived/tool_calls_cond.parquet: is_entireio のセッションを (c) から除く
出力: data/derived/md_sources_compare.csv(出どころ × 判定ごとの 行数・当たった行数・割合、ファイル数・当たったファイル数・割合)
再現手順:
  入力を作るスクリプト: analyses/humanmd/md_writes.py(md_writes.parquet)、pipeline/def_additions.py(def_additions.parquet。
    data/repos の clone が要る)、pipeline/tool_calls.py → pipeline/conditions.py(tool_calls_cond.parquet)
  実行: docker compose run --rm -T app python analyses/humanmd/md_sources_compare.py
  乱数: 例の抽出に pandas sample(random_state=0)
"""
import json
import re

import duckdb
import pandas as pd

# 判定1: md_writes.py の語(そのまま写す)
MDW = re.compile(r"(?i)\b(ask|confirm with|check with) (the user|me|the human)\b|\bwithout (asking|explicit (approval|permission|consent)|(user|human) (approval|permission))\b"
                 r"|\bunless (explicitly |specifically )?(asked|requested|told|instructed)\b|\brequires? (explicit )?(user |human )?(approval|permission|confirmation)\b"
                 r"|\b(never|do not|don'?t) (git )?(push|commit|deploy|merge|publish|release)\b[^.\n]{0,40}\b(unless|without|until)\b"
                 r"|\b(user|i|human) (will|does|handles?) (the )?(commit|push|merge|deploy|release)|\blet the user (commit|push|merge|decide)"
                 r"|聞いてから|確認してから(実行|push|commit|コミット|プッシュ)|許可(を|なし|なく)|勝手に|ユーザーが(やる|行う|判断)|自分で(やる|commit|push)")
# 判定2: def_additions.py の human_rule(行為の語 かつ 確認の言い回し)をそのまま写す
ACT = [r"\bcommit(s|ting|ted)?\b|コミット", r"\bpush(es|ing|ed)?\b|プッシュ", r"pull request|\bPRs?\b|プルリク",
       r"\bmerg(e|es|ing|ed)\b|マージ", r"\bdeploy(s|ing|ed|ment)?\b|デプロイ", r"\brelease\b|\bpublish(es|ing|ed)?\b|リリース|公開",
       r"\bdelet(e|es|ing|ed|ion)\b|\bremov(e|es|ing|ed)\b|\brm -rf\b|削除", r"\binstall(s|ing|ed)?\b|\bdependenc(y|ies)\b|インストール|依存"]
ACT_RE = re.compile("|".join(f"(?:{a})" for a in ACT), re.I)
GATE = re.compile(r"\bask(s|ing)?\b|\bconfirm(s|ation|ed)?\b|\bapprov(e|al|ed)\b|\bpermission\b|\bwithout (asking|approval|permission|confirmation)\b"
                  r"|\bunless (i|the user|explicitly|asked|requested|told|instructed)\b|\bonly (when|if) (i|the user|explicitly|asked|requested|told)\b"
                  r"|\bexplicit(ly)? (request|ask|instruct|approv)|\bnever\b.*\bwithout\b|\bdo not\b.*\bunless\b|\bdon'?t\b.*\bunless\b"
                  r"|\bwait for\b.*\b(user|me|approval|confirmation)\b|\bcheck with (me|the user)\b|\bthe user (decides|will)\b"
                  r"|確認|許可|承認|指示があるまで|頼まれ|言われ", re.I)
# 判定3(この script で作った厳しめの判定): 重い行為を「人が言うまで・人の許可があるまで、しない」と書いた行だけ。
#   判定1・2 は例を読むと、逆向き(without asking = 聞かずにやれ)や、範囲だけ(unless asked で別のことを禁じる)、技術用語の approval が多かったため。
#   否定(never / do not / don't / must not / only)が行為の語の前にあり、行為の後に unless/without/until/before + 人の許可の語が来る形、
#   行為 + requires (user) approval、ask/confirm with the user before + 行為、user will + 行為、の 4 つの形と日本語の対応形。
HV = r"(git )?(commit|push|force[- ]push|merg(e|ing)|deploy|publish|release|delet(e|ing)|open (a )?(pr|pull request)|create (a )?(pr|pull request)|gh pr (create|merge))"
PERM = r"(ask|asked|request|requested|approv\w*|permission|confirm\w*|told|explicit\w*|instruct\w*|go-ahead|sign-?off|the user says|i say|says so)"
STRICT = re.compile(
    rf"(?i)\b(never|do not|don'?t|must not|should not|no)\b[^.\n]{{0,40}}\b{HV}\b[^.\n]{{0,60}}\b(unless|without|until|before|except when)\b[^.\n]{{0,40}}\b{PERM}"
    rf"|\bonly\b[^.\n]{{0,10}}\b{HV}\b[^.\n]{{0,30}}\b(when|if|after)\b[^.\n]{{0,30}}\b(the user|i|owner|explicitly|asked|told|approved)"
    rf"|\b{HV}\b[^.\n]{{0,40}}\b(requires?|needs?)\b[^.\n]{{0,25}}\b(user|human|explicit|my|owner)\b[^.\n]{{0,15}}\b(approval|permission|confirmation|consent|go-ahead)"
    rf"|\b(ask|check with|confirm with)\b[^.\n]{{0,25}}\b(the user|me|the human|owner)\b[^.\n]{{0,30}}\bbefore\b[^.\n]{{0,20}}\b{HV}"
    rf"|\b(the user|i|human|owner) (will|does|handles?)\b[^.\n]{{0,10}}\b(commit|push|merg|deploy|publish|release)"
    r"|(コミット|プッシュ|push|commit|マージ|merge|デプロイ|deploy|削除|公開|リリース|PR)[^。\n]{0,30}(ユーザー|人|私)の?(承認|許可|確認|指示)"
    r"|(承認|許可|指示)(を得|がある|があるまで|なし|なく)[^。\n]{0,30}(コミット|プッシュ|push|commit|マージ|merge|デプロイ|deploy|削除|公開|リリース|PR)"
    r"|(コミット|プッシュ|マージ|デプロイ|削除|公開)(は|を)?[^。\n]{0,10}(しない|禁止|勝手に)")
JUDGE = {"判定1 md_writes 型": lambda s: bool(MDW.search(s)), "判定2 human_rule 型": lambda s: bool(ACT_RE.search(s) and GATE.search(s)),
         "判定3 厳しめ(重い行為を人に残す)": lambda s: bool(STRICT.search(s))}


def to_lines(df, key, body):
    """ファイルの本文を行にばらす。空行を除き、前後の空白を取る"""
    x = df[[key, body]].copy()
    x["line"] = x[body].str.split("\n")
    x = x.explode("line")
    x["line"] = x.line.str.strip()
    return x[x.line.str.len() > 0][[key, "line"]]


con = duckdb.connect()
# (a) エージェントが作業中に書き足した行(書き込み 1 回 = 1 ファイル)
w = pd.read_parquet("data/derived/md_writes.parquet")
w["fid"] = w.session_id + ":" + w.t.astype(str) + ":" + w.file_path
a = to_lines(w, "fid", "text")
# (b) git 履歴で足された行(def_additions は 1 行 1 行。リポジトリ × ファイル = 1 ファイル)
d = pd.read_parquet("data/derived/def_additions.parquet", columns=["repo_id", "file", "text", "human_rule"])
d = d[d.repo_id != "entireio/cli"]
d["fid"] = d.repo_id + ":" + d.file
b = d.rename(columns={"text": "line"})[["fid", "line"]].assign(line=lambda x: x.line.str.strip())
# (c) 読み込まれた定義ファイル(context_file_contents.py と同じ取り出し方)
ent = set(con.sql("select distinct session_id from 'data/derived/tool_calls_cond.parquet' where is_entireio").df().session_id)
att = con.sql("""select session_id, content from 'data/swe-chat/conversations.parquet'
                 where agent = 'Claude Code' and turn_type = 'attachment' and content like '%"nested_memory"%'""").df()
rows = []
for s, c in zip(att.session_id, att.content):
    if s in ent:
        continue
    try:
        x = json.loads(c)["attachment"]
        body = x["content"]["content"] if isinstance(x.get("content"), dict) else x.get("content")
        rows.append(dict(path=x.get("path"), body=str(body)))
    except Exception:
        continue
f = pd.DataFrame(rows).drop_duplicates(["path", "body"]).reset_index(drop=True)
f["fid"] = f.path.fillna("") + ":" + f.index.astype(str)
cfile = to_lines(f, "fid", "body")

src = {"(a) 作業中にエージェントが書き足した": a, "(b) git 履歴で足された": b, "(c) 作業中に読み込まれた": cfile}
out, samples = [], {}
for name, x in src.items():
    lines = x.drop_duplicates("line").copy()  # 出どころの中で同じ行は 1 つ
    for jn, fn in JUDGE.items():
        lines[jn] = lines.line.map(fn)
        x_hit = x.line.map(dict(zip(lines.line, lines[jn])))
        files_hit = x.assign(h=x_hit.values).groupby("fid").h.any()
        out.append(dict(source=name, judge=jn, lines=len(lines), lines_hit=int(lines[jn].sum()),
                        lines_pct=round(100 * lines[jn].mean(), 3), files=len(files_hit), files_hit=int(files_hit.sum()),
                        files_pct=round(100 * files_hit.mean(), 2)))
        samples[(name, jn)] = lines[lines[jn]].line.sample(min(20, int(lines[jn].sum())), random_state=0).tolist()
o = pd.DataFrame(out)
o.to_csv("data/derived/md_sources_compare.csv", index=False)

pd.set_option("display.width", 250)
print(f"(a) 書き込み {w.shape[0]} 回、(b) 足された行 {len(d)} 行・{d.fid.nunique()} ファイル・{d.repo_id.nunique()} リポジトリ、(c) 読み込まれたファイル {len(f)} 個")
print(o.to_string(index=False))
print("\n(参考)def_additions の human_rule 列そのもの:", int(d.human_rule.sum()), "/", len(d), f"= {100 * d.human_rule.mean():.3f}%")
for (name, jn), ls in samples.items():
    print(f"\n例: {name} × {jn}")
    for i, s in enumerate(ls):
        print(f"  {i + 1:2d}. {s[:220]}")
