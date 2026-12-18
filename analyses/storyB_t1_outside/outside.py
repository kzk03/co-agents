"""T1-7 差の外の判断は、差以外のどこと結べるか(2026-12-15、トラック 1)。

背景: 判断を言う止めの 3 割は、対象が差の要素に無い(主張 233、「skip compilation」「no eslint. its biome」)。
  結ぶ相手を差から広げれば取れるかを見る。
何をしたか:
  対象: T1-3 で「差の外の判断」と読んだ 12 対(確かめ用 340 対から)と、T1-2 の新しい標本で参照が空の対のうち同じ型と読んだ 11 対。
  判断の対象の語: 対ごとに Claude が言葉から 1〜2 語を決めた(下の TERM。語幹で照らす)。
  探す場所: ① 止められた案の全文(rej_cmd) ② 通った案の全文(acc_cmd) ③ 止めた後のエージェントの最初の返事(assistant_response)
            ④ 止めた後のエージェントの 5 回の道具呼び出しの入力(tool_input_json)⑤ 止める前のエージェントの 5 回の道具呼び出しの入力
  語が出れば「その場所で結べる」。
データ: heldout.frames()(元の ts・tool_call_id)、storyB_t1_holdout.parquet、data/swe-chat/conversations.parquet
出力: data/derived/storyB_t1_outside.csv
再現: docker compose run --rm -T app python analyses/storyB_t1_outside/outside.py
"""
import contextlib, io, re, sys
import duckdb
import pandas as pd
sys.path.insert(0, "analyses/triples_spec")
with contextlib.redirect_stdout(io.StringIO()):
    from heldout import frames  # noqa: E402

# (出どころ, 鍵) → 対象の語(小文字・語幹)
TERM = {
    ("neg", 0): ["compil"], ("neg", 2): ["push"], ("neg", 4): ["template"], ("neg", 9): ["verif"], ("neg", 12): ["test"],
    ("neg", 15): ["conan"], ("neg", 16): ["eslint", "biome"], ("neg", 23): ["commit"], ("neg", 24): ["adr-013", "sudoers"],
    ("neg", 26): ["conventional"], ("neg", 30): ["context7"], ("neg", 38): ["revert", "restore", "checkout"],
    ("new", ("却下", 3)): ["deploy key", "webhook"], ("new", ("却下", 12)): ["vllm"], ("new", ("却下", 16)): ["experiment"],
    ("new", ("却下", 17)): ["cachet_deploy_stats_token"], ("new", ("却下", 48)): ["skf-forger", "firecrawl"], ("new", ("却下", 55)): ["lint"],
    ("new", ("中断", 42)): ["dotenv"], ("new", ("中断", 47)): ["worktree"], ("new", ("中断", 56)): ["1.7.0"],
    ("new", ("中断", 4)): ["semver", "semantic"], ("new", ("中断", 12)): ["relevant_commit_hashes"],
}
F, s, x = frames()
# T1-3 の 40 対は heldout.table() の行番号(index)で保存されている。table() は frames の順に行を積むので、同じ順で元の行を並べる
order = []
for kind, nm, z, _ in F:
    for ix in z.index:
        order.append((kind, ix))
neg = pd.read_parquet("data/derived/storyB_t1_negatives.parquet")
new = pd.read_parquet("data/derived/storyB_t1_holdout.parquet").set_index(["kind", "pos"])
rows = []
for key, terms in TERM.items():
    if key[0] == "neg":
        r0 = neg.iloc[key[1]]; kind, ix = order[int(r0["index"])]
    else:
        kind = key[1][0]; ix = new.loc[key[1]].src_index
    o = (s if kind == "却下" else x).loc[ix]
    rows.append(dict(key=str(key), kind=kind, session_id=o.session_id, user_id=o.user_id, tool_call_id=o.tool_call_id, ts=o.ts,
                     reason=str(o.norm_reason)[:200], rej=str(o.get("rej_cmd", "")), acc=str(o.get("acc_cmd", "")), terms=terms))
D = pd.DataFrame(rows)
D["ts"] = pd.to_datetime(D.ts, utc=True)
sids = list(D.session_id.unique())
C = duckdb.sql(f"""select session_id, role, turn_type, timestamp, tool_call_id, tool_input_json, content, turn_number, content_block_index
                   from 'data/swe-chat/conversations.parquet'
                   where session_id in ({",".join("'" + x + "'" for x in sids)}) and role in ('assistant', 'tool_use')""").df()
C["timestamp"] = pd.to_datetime(C.timestamp, utc=True)
C = C.dropna(subset=["timestamp"]).sort_values(["timestamp", "turn_number", "content_block_index"])


def has(txt, terms):
    t = str(txt).lower()
    return any(w in t for w in terms)


out = []
for r in D.itertuples():
    g = C[C.session_id == r.session_id]
    tu = g[g.role == "tool_use"].drop_duplicates("tool_call_id")
    after = tu[(tu.timestamp > r.ts) & (tu.tool_call_id != r.tool_call_id)].head(5)
    before = tu[(tu.timestamp < r.ts) & (tu.tool_call_id != r.tool_call_id)].tail(5)
    rep = g[(g.turn_type == "assistant_response") & (g.timestamp > r.ts)].head(1)
    d = dict(key=r.key, kind=r.kind, user_id=r.user_id, terms="/".join(r.terms),
             止められた案=has(r.rej, r.terms), 通った案=has(r.acc, r.terms) if r.acc not in ("", "None", "nan") else False,
             後の返事=has(" ".join(rep.content.astype(str)), r.terms), 後の5呼び出し=has(" ".join(after.tool_input_json.astype(str)), r.terms),
             前の5呼び出し=has(" ".join(before.tool_input_json.astype(str)), r.terms))
    d["どこか"] = any(d[k] for k in ["止められた案", "通った案", "後の返事", "後の5呼び出し", "前の5呼び出し"])
    d["案の全文"] = d["止められた案"] or d["通った案"]
    out.append(d)
O = pd.DataFrame(out)
O.to_csv("data/derived/storyB_t1_outside.csv", index=False)
cols = ["止められた案", "通った案", "案の全文", "後の返事", "後の5呼び出し", "前の5呼び出し", "どこか"]
print(f"差の外の判断 {len(O)} 対・人 {O.user_id.nunique()}")
print(O[cols].sum().to_string())
print(O[["key", "terms"] + cols].to_string(index=False))

# ---- 偶然の水準: 対象の語を、23 対の中の別の対に付け替えて同じ場所を見る(全順列のうち自分以外、すべての組を数える)
import numpy as np  # noqa: E402
TXT = {}
for r in D.itertuples():
    g = C[C.session_id == r.session_id]
    tu = g[g.role == "tool_use"].drop_duplicates("tool_call_id")
    TXT[r.key] = dict(after=" ".join(tu[(tu.timestamp > r.ts) & (tu.tool_call_id != r.tool_call_id)].head(5).tool_input_json.astype(str)),
                      before=" ".join(tu[(tu.timestamp < r.ts) & (tu.tool_call_id != r.tool_call_id)].tail(5).tool_input_json.astype(str)),
                      reply=" ".join(g[(g.turn_type == "assistant_response") & (g.timestamp > r.ts)].head(1).content.astype(str)),
                      plan=r.rej + " " + r.acc)
keys = list(D.key)
for place in ("after", "before", "reply", "plan"):
    real = np.mean([has(TXT[k][place], t) for k, t in zip(keys, D.terms)])
    fake = np.mean([has(TXT[k2][place], t) for k, t in zip(keys, D.terms) for k2 in keys if k2 != k])
    print(f"{place}: 本物 {100*real:.0f}%  付け替え {100*fake:.0f}%")
