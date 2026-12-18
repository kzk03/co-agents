"""主張 216 の掘り直し: 人が避けたいと読める旧の識別子だけで、エージェントの後戻りを数える(2026-12-14 朝、B)。

なぜ
  主張 216 は旧の側に当たった識別子を全部使い、41% が後の編集に戻るが、読むと退けたものの書き戻しは 0 だった。
  原因は向きが無いこと(旧の側に当たった = 人が話題にした、が多い)。人が避けたいと言った識別子だけに絞れば、後戻りを測れるかもしれない。
やり方
  edit_revert.py が書き出した旧の識別子の判断 245 から、seed 3 で 40 件、続けて seed 4 で 40 件を、**後戻りの結果を見ずに**読み、
  人の言葉が旧の識別子を避けたい(消す・使わない・触らない・別のものに替える)と言っているものに、避けたい識別子そのものを付けた(下の AVOID)。
  後戻り = 新の案(止めの後の最初の編集)を除いた後の 10 編集の新しい文に、避けたい識別子が語として出る(前後が英数字・_・- でない)。
  出た文は書き出して読み、本当に書き戻したかを付ける。
再現手順
  edit_revert.py の後に docker compose run --rm -T app python analyses/triples_edit/revert_directed.py
"""
import json
import re

import duckdb
import pandas as pd

OUT = "data/derived"
o = pd.read_parquet(f"{OUT}/edit_revert_old.parquet")
s3 = o.sample(40, random_state=3).reset_index(drop=True)
# (seed 3 の番号, 避けたい識別子)。結果を見る前に人の言葉だけを読んで付けた
AVOID3 = {3: ["mcp/playwright.json", "playwright/mcp@latest"], 4: ["Bun.serve"], 5: ["Applications/cmux.app/Contents/Resources/bin"],
          6: ["proxy_no_policy"], 8: ["etc/profile.d", "etc/profile.d/sandcastle-path.sh", "profile_d"], 10: ["FastAPI", "fastapi.testclient"],
          21: ["has_firecracker_resources"], 27: ["indexCheckpoint"], 28: ["continuum-restore"], 35: ["anchor-spl"]}
cases = [(s3.loc[i], v) for i, v in AVOID3.items()]
try:
    import sys
    sys.path.insert(0, "analyses/triples_edit")
    from revert_directed_seed4 import AVOID4  # noqa: E402
    s4 = o.sample(40, random_state=4).reset_index(drop=True)
    cases += [(s4.loc[i], v) for i, v in AVOID4.items()]
except ImportError:
    pass
con = duckdb.connect()
con.sql("set enable_progress_bar=false")
ss = tuple({r.session_id for r, _ in cases})
e = con.sql(f"""select session_id, any_value(timestamp) ts, any_value(tool_input_json) j from 'data/swe-chat/conversations.parquet'
                where turn_type='tool_use' and tool_name in ('Edit','Write','MultiEdit') and tool_input_json is not null
                  and timestamp is not null and session_id in {ss} group by session_id, tool_call_id""").df()
e["ts"] = pd.to_datetime(e.ts, utc=True).dt.tz_localize(None)


def newtext(s):
    try:
        j = json.loads(s)
    except Exception:
        return ""
    if isinstance(j.get("edits"), list):
        return "\n".join(str(x.get("new_string", "")) for x in j["edits"] if isinstance(x, dict))
    return str(j.get("content") if j.get("content") is not None else j.get("new_string") or "")


e["txt"] = e.j.map(newtext)
rows = []
for r, names in cases:
    g = e[(e.session_id == r.session_id) & (e.ts > r.ts)].sort_values("ts")
    first, later = g.txt.head(1).tolist(), g.txt.iloc[1:11].tolist()
    pats = [re.compile(r"(?<![\w-])" + re.escape(n) + r"(?![\w-])") for n in names]
    f = lambda t: [m for p in pats for m in p.finditer(t)]  # noqa: E731
    hits = [(t, f(t)) for t in later if f(t)]
    ctx = ""
    if hits:
        t, ms = hits[0]
        ctx = t[max(0, ms[0].start() - 150): ms[0].end() + 100].replace("\n", " ⏎ ")
    rows.append({"session_id": r.session_id, "避けたい": " ".join(names), "新の案に出る": bool(f(first[0])) if first else None,
                 "後の編集": len(later), "戻った": bool(hits), "文脈": ctx})
d = pd.DataFrame(rows)
print(f"避けたいと読めた判断 {len(d)}・後の編集がある {(d.後の編集 > 0).sum()}")
print(f"  新の案にまだ出る {d.新の案に出る.sum()}・後の 10 編集に戻る {d.戻った.sum()}")
d.assign(判定="").to_csv(f"{OUT}/audit_samples/revert_directed.tsv", sep="\t", index=False)
for x in d[d.戻った | (d.新の案に出る == True)].itertuples():  # noqa: E712
    print("-", x.避けたい[:40], "| 新の案に", x.新の案に出る, "| 戻る", x.戻った, "|", x.文脈[:260])
