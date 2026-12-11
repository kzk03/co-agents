"""NNN1: 人の判断を 3 つの種類に分け、6 つの出どころでそれぞれどれくらい現れるかを数える。
  (a) やり方の規則      : どうやるか(pytest を使う、commit message は 1 行、.env を commit しない)
  (b) 割り振りの規則    : 重い行為を誰がやるかを前もって決めたもの。2 つの向きを分ける
        b_keep     人に残す(「頼まれるまで push しない」「merge は承認があってから」「commit は人がやる」)
        b_delegate エージェントに任せる(「聞かずに commit・push してよい」「確認はいらない」「いつも自動で commit」)
  (c) 場面ごとの判断    : 今やってよいか・もう済んだか・要るか(待って / まだ / 先に見せて / 要らない / なぜそれを?)
  Human.md = (b) + (c)、CLAUDE.md = (a)。
判定は analyses/taxonomy/kinds_lib.py の語の一致(優先の順: b_delegate → b_keep → c → a → none)。決め方と方向の誤りの直し方は kinds_lib.py の docstring。

何をしたか:
  1. 6 つの出どころの文を集める(定義ファイル系は「行」、発話系は「1 回の発話」が 1 単位。出どころの中で同じ文は 1 つに数える)。
     F1 md_writes     : エージェントが作業中に CLAUDE.md・AGENTS.md・メモリに書き足した行(md_writes.parquet の text を行にばらす)
     F2 git 履歴      : リポジトリの git 履歴で定義ファイルに足された行(def_additions.parquet、repo_id = entireio/cli を除く)
     F3 読み込まれた   : 作業中に読み込まれた定義ファイルの行(conversations の attachment, type = nested_memory。道と中身で重複を除く)
     M1 止めた理由    : veto_labels.parquet の reason_text(label_k3 != '除外'、is_entireio を除く = 1,874 件)
     M2 中断の後      : turn_interrupts.parquet の next(次の人の発話。空を除く)
     M3 計画の拒否    : tool_calls_cond.parquet の action = 'plan_approval' かつ outcome = 'rejected' の feedback(空を除く、is_entireio を除く)
  2. 各文を kinds_lib.classify で 1 つの種類に分け、出どころごとに件数と割合(全文に対する割合、と none を除いた「判断の文」に対する割合)を出す。
  3. 種類 × 出どころごとに無作為に 20 文ずつ例を出す(seed=0)。正しさ(precision)は例を読んで手で数えた(報告に記す)。
  定義ファイル系では kind='file'、発話系では kind='msg' で判定する(条件の無い「push しないで」は file では b_keep、msg では c)。

使ったデータ(列、件数は実行時に表示し、decision_kinds.csv の n_texts 列に残す):
  data/derived/md_writes.parquet      : session_id, t, file_path, text(6,936 書き込み。entireio は md_writes.py で除き済み)
  data/derived/def_additions.parquet  : repo_id, file, text(398,110 行 → entireio/cli を除く)
  data/swe-chat/conversations.parquet : agent='Claude Code', turn_type='attachment', content に "nested_memory" を含む行(session_id, content)
  data/derived/veto_labels.parquet    : session_id, label_k3, is_entireio, reason_text
  data/derived/turn_interrupts.parquet: session_id, next
  data/derived/tool_calls_cond.parquet: session_id, action, outcome, feedback, is_entireio
絞った後の件数(2026-12-03 の実行、出どころの中で重複を除いた文の数):
  F1 66,820 行 → 53,172、F2 393,640 行 → 253,430、F3 83,530 行 → 13,479、M1 1,874 → 1,678、M2 2,874 → 2,512、M3 540 → 515
例を読んで数えた正しさ(decision_kinds_examples.csv の 20 件ずつ、seed=0。判定の作り直しは 3 回、最後の版の数):
  F1: a 14/20、b_keep 19/20、b_delegate 17/20 / F2: a 12/20、b_keep 15/20、b_delegate 17/20 / F3: a 17/20、b_keep 1/1、b_delegate 3/4
  M1: a 15/20、c 15/20 / M2: a 15/20、c 16/20、b_delegate 0/1 / M3: a 16/20、c 13/20、b_delegate 1/1
  見落とし(再現率)は測っていない。b_keep の見落としの例:「let the user take care of that」「Never run destructive git commands ... unless explicitly」。
出力:
  data/derived/decision_kinds.csv         : source × kind ごとの件数・割合
  data/derived/decision_kinds_examples.csv : source × kind ごとの例 20 件(seed=0)。列 source, kind, text
  data/derived/decision_kinds_texts.parquet: 全文の判定(allocation_enforcement.py と読み直し用。列 source, key, text, kind, c_go)
再現手順:
  入力を作るスクリプト(この順): pipeline/tool_calls.py → pipeline/conditions.py(tool_calls_cond.parquet)、
    analyses/humanmd/md_writes.py(md_writes.parquet)、pipeline/def_additions.py(def_additions.parquet、data/repos の clone が要る)、
    veto_labels.parquet を作るパイプライン(analyses/labels/ 下)、analyses/interrupts/turn_interrupts.py(turn_interrupts.parquet)
  実行: docker compose run --rm -T app python analyses/taxonomy/decision_kinds.py
  乱数: 例の抽出に pandas sample(random_state=0)
"""
import json
import sys

import duckdb
import pandas as pd

sys.path.insert(0, "analyses/taxonomy")
from kinds_lib import classify  # noqa: E402

con = duckdb.connect()
ent = set(con.sql("select distinct session_id from 'data/derived/tool_calls_cond.parquet' where is_entireio").df().session_id)


def lines(df, key, body):
    x = df[[key, body]].copy()
    x["text"] = x[body].astype(str).str.split("\n")
    x = x.explode("text")
    x["text"] = x.text.str.strip()
    return x[x.text.str.len() > 0][[key, "text"]].rename(columns={key: "key"})


src = {}
w = pd.read_parquet("data/derived/md_writes.parquet")
w = w[~w.session_id.isin(ent)]
w["key"] = w.session_id + "|" + w.t.astype(str)
src["F1 md_writes"] = ("file", lines(w, "key", "text"))
d = pd.read_parquet("data/derived/def_additions.parquet", columns=["repo_id", "file", "text"])
d = d[d.repo_id != "entireio/cli"]
src["F2 git 履歴"] = ("file", d.assign(key=d.repo_id + "|" + d.file, text=d.text.astype(str).str.strip())[["key", "text"]].query("text.str.len() > 0"))
att = con.sql("""select session_id, content from 'data/swe-chat/conversations.parquet'
                 where agent = 'Claude Code' and turn_type = 'attachment' and content like '%"nested_memory"%'""").df()
rows = []
for s, c in zip(att.session_id, att.content):
    if s in ent:
        continue
    try:
        x = json.loads(c)["attachment"]
        body = x["content"]["content"] if isinstance(x.get("content"), dict) else x.get("content")
        rows.append(dict(session_id=s, path=x.get("path"), body=str(body)))
    except Exception:
        continue
f = pd.DataFrame(rows).drop_duplicates(["path", "body"]).reset_index(drop=True)
f["key"] = f.path.fillna("") + "|" + f.index.astype(str)
src["F3 読み込まれた"] = ("file", lines(f, "key", "body"))
v = pd.read_parquet("data/derived/veto_labels.parquet")
v = v[(v.label_k3 != "除外") & (v.is_entireio.fillna(False) == False) & (v.repo_id != "entireio/cli") & ~v.session_id.isin(ent)]
src["M1 止めた理由"] = ("msg", v.assign(key=v.session_id + "|" + v.t.astype(str), text=v.reason_text)[["key", "text"]])
ti = pd.read_parquet("data/derived/turn_interrupts.parquet")
ti = ti[~ti.session_id.isin(ent) & ti.next.notna()]
src["M2 中断の後"] = ("msg", ti.assign(key=ti.session_id + "|" + ti.t.astype(str), text=ti.next)[["key", "text"]])
p = con.sql("""select session_id, turn_number, feedback from 'data/derived/tool_calls_cond.parquet'
               where action = 'plan_approval' and outcome = 'rejected' and not is_entireio and feedback is not null""").df()
src["M3 計画の拒否"] = ("msg", p.assign(key=p.session_id + "|" + p.turn_number.astype(str), text=p.feedback)[["key", "text"]])

allt, out, ex = [], [], []
KINDS = ["a", "b_keep", "b_delegate", "c", "none"]
for name, (k, x) in src.items():
    x = x[x.text.astype(str).str.strip().str.len() > 0]
    u = x.drop_duplicates("text").copy()  # 出どころの中で同じ文は 1 つ
    r = u.text.map(lambda s: classify(s, k))
    u["kind"] = [a for a, _ in r]
    u["c_go"] = [b for _, b in r]
    u["source"] = name
    allt.append(u)
    n = len(u)
    nj = int((u.kind != "none").sum())
    print(f"{name}: 元 {len(x):,} 文 → 重複を除いて {n:,} 文、判断の文(none 以外){nj:,}、c_go(続けて等){int(u.c_go.sum())}")
    for kk in KINDS:
        m = int((u.kind == kk).sum())
        out.append(dict(source=name, kind=kk, n_texts=n, n=m, pct_all=round(100 * m / n, 3),
                        pct_of_judgments=(round(100 * m / nj, 2) if kk != "none" and nj else None)))
        s = u[u.kind == kk]
        for t in s.text.sample(min(20, len(s)), random_state=0):
            ex.append(dict(source=name, kind=kk, text=str(t)[:600]))
    out.append(dict(source=name, kind="c_go(参考)", n_texts=n, n=int(u.c_go.sum()), pct_all=round(100 * u.c_go.mean(), 3), pct_of_judgments=None))
o = pd.DataFrame(out)
o.to_csv("data/derived/decision_kinds.csv", index=False)
pd.DataFrame(ex).to_csv("data/derived/decision_kinds_examples.csv", index=False)
pd.concat(allt)[["source", "key", "text", "kind", "c_go"]].to_parquet("data/derived/decision_kinds_texts.parquet", index=False)
pd.set_option("display.width", 250)
print(o.pivot(index="kind", columns="source", values="pct_all").to_string())
print("\n判断の文(none を除く)に対する割合(%)")
print(o[o.kind.isin(["a", "b_keep", "b_delegate", "c"])].pivot(index="kind", columns="source", values="pct_of_judgments").to_string())
print("\n件数")
print(o.pivot(index="kind", columns="source", values="n").to_string())
if "--show" in sys.argv:
    for (s, kk), g in pd.DataFrame(ex).groupby(["source", "kind"], sort=False):
        if kk == "none" and "--none" not in sys.argv:
            continue
        print(f"\n### {s} × {kk}")
        for i, t in enumerate(g.text):
            print(f"  {i + 1:2d}. {' '.join(str(t).split())[:260]}")
