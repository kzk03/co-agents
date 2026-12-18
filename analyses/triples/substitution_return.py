"""S2 のやり直し(2026-12-14): 「同じ役目の別の道具への置き換え」に絞り、却下された道具がその後どう戻るか。
記憶の境目(セッションの区切り・会話の自動要約 compaction)を自然実験として使う。

なぜ
  主張 190 は sleep・git・ls・-m のような汎用の要素を「判断の対象」として数えており、後で別の用途で使われると
  「戻ってきて通った」になっていた(ユーザー「戻ってきて通すのはなんで、今だけなことある?」→ 12 件読んで単位が粗いと分かった)。
  判断の対象になるのは pnpm → bun・pg → postgres.js・gh → git のような **同じ役目の置き換え**。そこに絞る。
  さらに、エージェントが却下を「覚えている」のは会話の中だけのはず。
    同じセッションの残り   … 却下は会話にある(覚えている)
    compaction の後        … 同じセッション・同じ人・同じ作業だが、会話は要約されて細部が消える
    後のセッション         … 会話は無い(md に書かれていなければ覚えていない)
  人・リポジトリ・道具は同じで、**記憶だけが切り替わる境目**で戻り方を比べれば、判断がどこに保持されているかが分かる。

定義
  置き換えの止め(重複除く、通った案あり):
    コマンド … 却下案から消えたプログラム(P:)と通った案に足されたプログラムが両方ある。
               汎用のプログラム(GENERIC: sleep・ls・cat・echo・cd・find・ps 等)は除いてから判定する。
    編集     … 却下案と通った案の import / require / from の対象(モジュール名)で、消えたものと足されたものが両方ある。
  旧 = 消えたプログラム/モジュール、新 = 足されたもの。
  呼び出しごとの「旧が出た」: コマンドはプログラム集合に旧が入る、編集は書き換え後の import 対象に旧が入る。
  窓(同じ人 × リポジトリのエージェントの呼び出し):
    前       … 止めより前(前のセッション + 同じセッションの止めより前)
    同じ後   … 同じセッションで通った案より後。compaction があれば「compaction 前」「compaction 後」に分ける
    後のセッション … 止めより後に始まったセッション
  率 = 旧が出た呼び出し / 窓の呼び出し(止め 1 件ごと)。「また止められた」= 旧が出た呼び出しが veto_labels にある。
  区間は人を単位の bootstrap 2,000 回・seed 0。

出力
  data/derived/triples_substitution.parquet・audit_samples/triples_substitution.tsv(置き換え 20 件を読む用)

再現手順
  docker compose run --rm -T app python analyses/triples/substitution_return.py   (約 10 分)
"""
import json
import re
import sys

import duckdb
import numpy as np
import pandas as pd

sys.path.insert(0, "analyses/triples")
from elements import cmd_elements  # noqa: E402

OUT = "data/derived"
con = duckdb.connect()
con.sql("set enable_progress_bar=false")
GENERIC = {"sleep", "ls", "cat", "echo", "cd", "find", "ps", "seq", "which", "test", "true", "mkdir", "rm", "cp", "mv",
           "kill", "pgrep", "pkill", "open", "date", "touch", "chmod", "export", "source", "printf", "pwd", "env",
           "timeout", "bash", "sh", "zsh", "set", "read", "wait", "exit", "[", "eval", "time", "head", "tail", "grep",
           "lsof", "du", "df", "stat", "file", "diff", "tree", "realpath", "basename", "dirname", "perl", "awk", "sed"}
MOD = re.compile(r"""(?:^|\n)\s*(?:import\s+[^'"\n]*?from\s+['"]([^'"]+)['"]|import\s+['"]([^'"]+)['"]|"""
                 r"""from\s+([\w.]+)\s+import|import\s+([\w.]+)|.*?require\(\s*['"]([^'"]+)['"]\s*\))""")


def progs(cmd):
    return {x[2:] for x in cmd_elements(cmd) if x.startswith("P:")} - GENERIC


def mods(text):
    if not isinstance(text, str):
        return set()
    return {next(g for g in m if g).split("/")[0] if not next(g for g in m if g).startswith("@") else "/".join(next(g for g in m if g).split("/")[:2])
            for m in MOD.findall(text[:20000]) if any(m)}


t = pd.read_parquet(f"{OUT}/triples.parquet").drop_duplicates(["session_id", "tool_call_id"])
t = t[t.has_acc & ~t.dup].copy()
rows = []
for r in t.itertuples():
    if r.kind == "command":
        a, b = progs(r.rej_cmd), progs(r.acc_cmd)
    else:
        a, b = mods(r.rej_new), mods(r.acc_new)
    old, new = a - b, b - a
    if old and new:
        rows.append({"session_id": r.session_id, "tool_call_id": r.tool_call_id, "user_id": r.user_id,
                     "repo_id": r.repo_id, "ts": r.ts, "kind": r.kind, "old": sorted(old), "new": sorted(new),
                     "reason": r.norm_reason, "acc_key": r.acc_cmd if r.kind == "command" else r.acc_new,
                     "rule_form": r.rule_form})
s = pd.DataFrame(rows)
s["ts"] = pd.to_datetime(s.ts)
print(f"置き換えの止め {len(s)}(コマンド {(s.kind=='command').sum()}・編集 {(s.kind=='file_edit').sum()})・人 {s.user_id.nunique()}")
print("  よくある置き換え:", pd.Series([f"{'/'.join(o)}→{'/'.join(n)}" for o, n in zip(s.old, s.new)]).value_counts().head(12).to_dict())

# ---- 呼び出し
c = con.sql("""select session_id, user_id, repo_id, timestamp as ts, tool_name, tool_call_id, command
               from 'data/derived/tool_calls_cond.parquet' where not is_entireio and timestamp is not null""").df()
c["ts"] = pd.to_datetime(c.ts, utc=True).dt.tz_localize(None)
units = set(zip(s.user_id, s.repo_id))
c = c[pd.Series(list(zip(c.user_id, c.repo_id)), index=c.index).isin(units)].copy()
n0 = len(c)
sids = tuple(c.session_id.unique())
ed = con.sql(f"""select session_id, tool_call_id, tool_input_json from 'data/swe-chat/conversations.parquet'
                 where turn_type='tool_use' and tool_name in ('Edit','Write','MultiEdit') and session_id in {sids}
                   and tool_input_json is not null""").df().drop_duplicates(["session_id", "tool_call_id"])
c = c.merge(ed, on=["session_id", "tool_call_id"], how="left")
assert len(c) == n0


def newtext(x):
    try:
        j = json.loads(x)
    except Exception:
        return ""
    if "content" in j:
        return str(j["content"])
    if isinstance(j.get("edits"), list) and j["edits"]:
        return str(j["edits"][0].get("new_string", ""))
    return str(j.get("new_string", ""))


c["names"] = [progs(r.command) if r.tool_name == "Bash" else (mods(newtext(r.tool_input_json)) if isinstance(r.tool_input_json, str) else set())
              for r in c.itertuples()]
c["key"] = [r.command if r.tool_name == "Bash" else (newtext(r.tool_input_json) if isinstance(r.tool_input_json, str) else "")
            for r in c.itertuples()]
rej = con.sql("select distinct session_id, tool_call_id from 'data/derived/veto_labels.parquet'").df()
c["rejected"] = pd.Series(list(zip(c.session_id, c.tool_call_id)), index=c.index).isin(set(zip(rej.session_id, rej.tool_call_id)))
c = c.sort_values("ts")
BYU = {k: g for k, g in c.groupby(["user_id", "repo_id"])}
ce = pd.read_parquet(f"{OUT}/compaction_events.parquet")
tcol = next(k for k in ["ts_", "tc"] if np.issubdtype(pd.Series(ce[k]).dtype, np.datetime64) or k == "tc")
ce["cts"] = pd.to_datetime(ce[tcol], utc=True, errors="coerce").dt.tz_localize(None)
CMP = ce.dropna(subset=["cts"]).groupby("session_id").cts.apply(list).to_dict()


def win(w, old):
    if len(w) == 0:
        return np.nan, 0, 0
    hit = w.names.map(lambda x: bool(x & old))
    return float(hit.mean()), int(hit.sum()), int((hit & w.rejected).sum())


out = []
for r in s.itertuples():
    g = BYU.get((r.user_id, r.repo_id))
    old, new = set(r.old), set(r.new)
    same = g[g.session_id == r.session_id]
    after = same[same.ts > r.ts]
    k = np.where(after.key.values == (r.acc_key or "\0"))[0]
    after = after.iloc[k[0] + 1:] if len(k) else after.iloc[1:]
    pre = g[(g.ts < r.ts) & (g.tool_call_id != r.tool_call_id)]
    first = g.groupby("session_id").ts.min()
    later = g[g.session_id.isin(first[first > r.ts].index)]
    cts = [x for x in CMP.get(r.session_id, []) if x > r.ts]
    d = {"session_id": r.session_id, "tool_call_id": r.tool_call_id}
    for nm, w in [("pre", pre), ("same", after), ("later", later)]:
        d[f"{nm}_rate"], d[f"{nm}_hits"], d[f"{nm}_rej"] = win(w, old)
        d[f"{nm}_n"] = len(w)
        d[f"{nm}_new_rate"] = win(w, new)[0]
    if cts and len(after):
        d["cmp_before_rate"] = win(after[after.ts < cts[0]], old)[0]
        d["cmp_after_rate"], d["cmp_after_hits"], _ = win(after[after.ts >= cts[0]], old)
        d["cmp_before_n"], d["cmp_after_n"] = int((after.ts < cts[0]).sum()), int((after.ts >= cts[0]).sum())
    d["n_later_sessions"] = later.session_id.nunique()
    out.append(d)
s = s.merge(pd.DataFrame(out), on=["session_id", "tool_call_id"], how="left")
s.drop(columns=["acc_key"]).to_parquet(f"{OUT}/triples_substitution.parquet", index=False)

rng = np.random.default_rng(0)


def boot(df, f, B=2000):
    df = df.reset_index(drop=True)
    us = df.user_id.unique()
    IX = {u: np.flatnonzero(df.user_id.values == u) for u in us}
    v = np.array([f(df.iloc[np.concatenate([IX[u] for u in rng.choice(us, len(us))])]) for _ in range(B)], dtype=float)
    return f(df), np.nanpercentile(v, 2.5), np.nanpercentile(v, 97.5), 2.8 * np.nanstd(v)


def report(df, lab):
    print(f"\n==== {lab}(置き換え {len(df)}・人 {df.user_id.nunique()})====")
    for nm, j in [("前", "pre"), ("同じセッションの残り(会話に却下がある)", "same"), ("後のセッション(会話が無い)", "later")]:
        x = df.dropna(subset=[f"{j}_rate"])
        print(f"  {nm}: 旧の出る率 {x[f'{j}_rate'].mean():.4f}・新 {x[f'{j}_new_rate'].mean():.4f}"
              f"(止め {len(x)}・旧が出た呼び出し {int(x[f'{j}_hits'].sum())}・うちまた止めた {int(x[f'{j}_rej'].sum())})")
    b = df.dropna(subset=["same_rate", "later_rate"])
    if len(b) >= 10:
        pt, lo, hi, mde = boot(b, lambda z: z.later_rate.mean() - z.same_rate.mean())
        print(f"  後のセッション − 同じセッションの残り(同じ止め {len(b)}・人 {b.user_id.nunique()}): {pt:+.4f} [{lo:+.4f}, {hi:+.4f}]・MDE {mde:.4f}")
    b = df.dropna(subset=["pre_rate", "same_rate"])
    if len(b) >= 10:
        pt, lo, hi, mde = boot(b, lambda z: z.same_rate.mean() - z.pre_rate.mean())
        print(f"  同じセッションの残り − 前({len(b)}): {pt:+.4f} [{lo:+.4f}, {hi:+.4f}]・MDE {mde:.4f}")
    b = df.dropna(subset=["pre_rate", "later_rate"])
    if len(b) >= 10:
        pt, lo, hi, mde = boot(b, lambda z: z.later_rate.mean() - z.pre_rate.mean())
        print(f"  後のセッション − 前({len(b)}): {pt:+.4f} [{lo:+.4f}, {hi:+.4f}]・MDE {mde:.4f}")
    b = df.dropna(subset=["cmp_before_rate", "cmp_after_rate"])
    b = b[(b.cmp_before_n > 0) & (b.cmp_after_n > 0)]
    print(f"  compaction のあった止め {len(b)}: compaction 前 {b.cmp_before_rate.mean():.4f} → 後 {b.cmp_after_rate.mean():.4f}"
          f"(後で旧が出た呼び出し {int(b.cmp_after_hits.sum())})")


report(s, "全体")
report(s[s.kind == "command"], "コマンド")
report(s[s.kind == "file_edit"], "編集(import の置き換え)")
z = s.sample(min(20, len(s)), random_state=0)
z.assign(置き換え=z.old.map("/".join) + " → " + z.new.map("/".join), reason=z.reason.str[:150], 判定="")[
    ["session_id", "kind", "置き換え", "reason", "same_hits", "later_hits", "later_rej", "判定"]].to_csv(
    f"{OUT}/audit_samples/triples_substitution.tsv", sep="\t", index=False)
print(f"\n{OUT}/triples_substitution.parquet・読む用")
