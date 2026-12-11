"""2026-12-09-a: 発言そのものを判断の印にする ― 「覚えておいて」「このmdに追加して」型の一言は、本当に書き残しにつながるか。

背景
  既存の「書き残し」の分析(YY1 等)は、CLAUDE.md・AGENTS.md への**実際の編集**から出発していた。しかし人は
  ファイル編集を伴わずに「覚えておいて」「次からはこうして」と言うだけの場面もあるはずで、そこは見ていなかった。
  TODO 2026-12-09-a: 決まった言い回しのリストを作り、頻度・既存の書き残しとの関係・後に定義ファイルへ規則化
  されるかを見る。ここでは「言っただけで終わるのか、実際に定義ファイルへの編集に続くのか(follow-through)」を測る。

何をしたか
  (1) user_prompt(人の発話、差し込み行 '<' 始まりを除く)から、3 つの型の決まった言い回しを正規表現で拾う。
      記憶型: remember this/that/to、keep in mind、don't forget、for future reference、going forward
      書き残し型: add this to、update the (CLAUDE.md|AGENTS.md|README|memory)、write this (down|to)、document this
      確認型: did you (check|read|look at) the (README|docs|CLAUDE.md)、check the docs first
  (2) 定義ファイルへの編集 = tool_calls_cond の action_c='file_edit' で、file_path の basename が
      CLAUDE.md・AGENTS.md・GEMINI.md・README.md・.cursorrules・copilot-instructions.md のいずれかに一致(大小無視)。
  (3) 「書き残し型」の発話があったセッションのうち、その発話のターンより後に定義ファイルへの編集があるか(follow-through)
      を、セッション全体に定義ファイル編集がある割合(基準)と比べる。
  (4) 頻度(セッション・人の数)、3 つの型の重なり、読んだ 20 件での精度確認。

使ったデータ
  data/swe-chat/conversations.parquet、data/derived/tool_calls_cond.parquet

出力
  data/derived/verbal_memory_freq.csv       型ごとの頻度
  data/derived/verbal_memory_followthrough.csv  書き残し型 → 定義ファイル編集の追跡率
  data/derived/audit_samples/verbal_memory_2026-12-09.csv  読んだ 20 件

再現手順
  docker compose run --rm -T app python analyses/humanmd/verbal_memory.py(数分)
"""
import re

import duckdb
import numpy as np
import pandas as pd

con = duckdb.connect()
con.sql("set enable_progress_bar=false")

MEMORY = re.compile(r"(?i)\bremember (this|that|to\b)|keep (it|this|that) in mind|\bdon'?t forget\b|for future reference|\bgoing forward\b")
WRITE = re.compile(r"(?i)\badd (this|that|it) to\b.{0,30}\b(claude\.md|agents\.md|readme|memory)|update the\b.{0,20}\b(claude\.md|agents\.md|readme|memory)|\bwrite (this|that) (down|to)\b|\bdocument this\b")
CHECK = re.compile(r"(?i)did you (check|read|look at) the\b.{0,20}\b(readme|docs|claude\.md|agents\.md)|check the docs first")

up = con.sql("""select session_id, user_id, turn_number t, content from 'data/swe-chat/conversations.parquet'
                 where agent = 'Claude Code' and turn_type = 'user_prompt' and content not like '<%' """).df()
up = up[up.content.notna()]
print(f"人の発話 {len(up):,} 件", flush=True)

for name, rx in (("memory", MEMORY), ("write", WRITE), ("check", CHECK)):
    up[name] = up.content.map(lambda s, rx=rx: bool(rx.search(s)))

FREQ = []
for name in ("memory", "write", "check"):
    n_turn = int(up[name].sum())
    n_sess = up[up[name]].session_id.nunique()
    n_user = up[up[name]].user_id.nunique()
    FREQ.append(dict(型=name, 発話件数=n_turn, セッション数=n_sess, 人数=n_user,
                      発話あたりの率=n_turn / len(up) * 1000))
    print(f"  {name}: 発話 {n_turn} 件・セッション {n_sess}・人 {n_user}", flush=True)
重なり = up[(up.memory) & (up.write)].shape[0]
print(f"  memory と write の重なり: {重なり} 件", flush=True)
pd.DataFrame(FREQ).to_csv("data/derived/verbal_memory_freq.csv", index=False)

# ---------------------------------------------------------------- (3) follow-through
DEFFILES = {"claude.md", "agents.md", "gemini.md", "readme.md", ".cursorrules", "copilot-instructions.md"}
fe = con.sql("""select session_id, turn_number t, file_path from 'data/derived/tool_calls_cond.parquet'
                 where not is_entireio and action_c = 'file_edit' and file_path is not null""").df()
fe["base"] = fe.file_path.str.split("/").str[-1].str.lower()
fe = fe[fe.base.isin(DEFFILES)]
print(f"\n定義ファイルの編集 {len(fe):,} 件・セッション {fe.session_id.nunique()}", flush=True)

sess_all = con.sql("select distinct session_id from 'data/derived/tool_calls_cond.parquet' where not is_entireio").df()
sess_has_def = set(fe.session_id)
baseline = len(sess_has_def) / len(sess_all)
print(f"セッション全体で定義ファイル編集がある割合(基準): {baseline * 100:.2f}%({len(sess_all):,} セッション中)", flush=True)

write_turns = up[up.write][["session_id", "t"]].rename(columns={"t": "t_say"})
fe_min = fe.groupby("session_id").t.min().rename("t_edit")
m = write_turns.merge(fe_min, on="session_id", how="left")
m["follow"] = m.t_edit.notna() & (m.t_edit > m.t_say)
print(f"\n「書き残し型」の発話があったセッション {write_turns.session_id.nunique()}(発話 {len(write_turns)} 件)", flush=True)
print(f"  発話の後に定義ファイル編集がある割合: {m.follow.mean() * 100:.2f}%(基準 {baseline * 100:.2f}%、比 {m.follow.mean() / baseline:.2f} 倍)", flush=True)
rng = np.random.default_rng(0)
B = 2000
boot = []
sids = m.session_id.unique()
for _ in range(B):
    s = rng.choice(sids, size=len(sids), replace=True)
    boot.append(m.set_index("session_id").loc[s].follow.mean())
lo, hi = np.percentile(boot, [2.5, 97.5])
print(f"  区間(セッションを単位の bootstrap 2000・seed 0): [{lo * 100:.2f}, {hi * 100:.2f}]%", flush=True)
pd.DataFrame([dict(セッション数=write_turns.session_id.nunique(), 発話件数=len(write_turns),
                    follow率=m.follow.mean() * 100, lo95=lo * 100, hi95=hi * 100,
                    基準=baseline * 100, 比=m.follow.mean() / baseline)]).to_csv(
    "data/derived/verbal_memory_followthrough.csv", index=False)

# ---------------------------------------------------------------- (4) 読む例
samp = up[up.memory | up.write | up.check].sample(min(20, int((up.memory | up.write | up.check).sum())), random_state=0)
out = []
for _, r in samp.iterrows():
    out.append(dict(session_id=r.session_id, t=r.t, memory=r.memory, write=r.write, check=r.check,
                     content=re.sub(r"\s+", " ", str(r.content))[:300]))
pd.DataFrame(out).to_csv("data/derived/audit_samples/verbal_memory_2026-12-09.csv", index=False)
print(f"\n読む例 {len(out)} 件を書き出した", flush=True)
print("done", flush=True)
