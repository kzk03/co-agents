"""計画 v3 の T1〜T4(docs/plan/2026-12-13_triples/plan.md): 対から「条件 → 選択」の判断を取り出し、
同じ目的の場面で人の選択が守られたかを記憶の境目ごとに見て、人に残る判断を仕分ける。

なぜ
  却下された要素だけを追うと、汎用の要素(sleep・git・-m)が別の用途で戻るのを数えてしまう(主張 190)。
  却下案と通った案の **共通部分(目的)を条件、違う部分を選択** にすると、同じ目的の場面だけで選択を数えられる
  (置き換えで試した: pnpm→bun は後のセッション 0/86 で守られ、python→uv は 4/4 で戻る)。
  戻っても人が止めないのは「見ていない」かもしれない(ユーザー「気づいていないだけでは」)ので、確認画面が出たかで分ける。

定義
  T1 対象: コマンドの対(triples_elements の要素の差あり、重複除く)。要素は analyses/triples/elements.py。
     条件 C = 却下案と通った案の両方にある要素のうち P(汎用のプログラムを除く)・S・T。フラグ(F)は条件にしない。
     旧 R = 消えた要素(汎用のプログラムを除く)、新 A = 足された要素(同じ)。
     C が空 → 「条件なし(その場の判断)」。R が空 → 「旧なし」(足しただけの直し。旧を選ぶ場面が定義できない)。
  T2 同じ目的の場面 = 同じ人 × リポジトリのエージェントの Bash 呼び出しで、C をすべて含み、R か A のどれかを含むもの。
     旧を選んだ = R のどれかを含み、A のどれも含まない。窓 = 前 / 同じセッションの残り / 後のセッション。
  T3 見えていたか(場面ごと):
     見えない = perm_mode が auto・bypassPermissions、またはプロジェクトの許可リスト(session_settings.allow)に当たる
     見える   = perm_mode が default・acceptEdits・plan で、許可リストに当たらない
     分からない = perm_mode の記録なし。※ 利用者自身の設定(~/.claude)の許可リストはデータに無いので「見える」は上限
  T4 仕分け(止めごと・窓ごと):
     場面なし / 守られた(旧を選んだ場面が無い) / 戻った・人がまた止めた / 戻った・見えていて通した /
     戻った・見えていない(旧の場面がすべて見えない・分からない)
  区間は人を単位の bootstrap 2,000 回・seed 0。

出力
  data/derived/triples_judgment_sort.parquet
  data/derived/audit_samples/triples_judgment_cond.tsv(条件と選択を読む用 20 件)

再現手順
  docker compose run --rm -T app python analyses/triples/judgment_sort.py   (約 10 分)
"""
import fnmatch
import json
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


def els(cmd):
    return {x for x in cmd_elements(cmd) if not (x.startswith("P:") and x[2:] in GENERIC)}


t = pd.read_parquet(f"{OUT}/triples.parquet")
e = pd.read_parquet(f"{OUT}/triples_elements.parquet")
t = pd.concat([t, e[["diff_kind"]]], axis=1).drop_duplicates(["session_id", "tool_call_id"])
t = t[(t.kind == "command") & (t.diff_kind == "要素の差あり") & ~t.dup].copy()
t = t.sort_values("session_id").drop_duplicates(["user_id", "ts", "rej_cmd"])  # セッションのコピー(再開・分岐)を 1 つに(2026-12-14)
J = []
for r in t.itertuples():
    a, b = els(r.rej_cmd), els(r.acc_cmd)
    C = {x for x in a & b if x[:2] in ("P:", "S:", "T:")}
    R, A = a - b, b - a
    J.append({"C": sorted(C), "R": sorted(R), "A": sorted(A),
              "jtype": "条件なし" if not C else ("旧なし" if not R else "条件と選択あり")})
t = pd.concat([t.reset_index(drop=True), pd.DataFrame(J)], axis=1)
print(f"コマンドの対 {len(t)}・人 {t.user_id.nunique()}")
print(t.jtype.value_counts().to_string())

# ---- 呼び出し(同じ人 × リポジトリ)
c = con.sql("""select session_id, user_id, repo_id, timestamp as ts, tool_call_id, command, perm_mode
               from 'data/derived/tool_calls_cond.parquet'
               where not is_entireio and timestamp is not null and tool_name = 'Bash'""").df()
c["ts"] = pd.to_datetime(c.ts, utc=True).dt.tz_localize(None)
c = c.sort_values("session_id").drop_duplicates(["user_id", "ts", "command"])  # コピーされたセッションの呼び出しを 1 つに
c = c[pd.Series(list(zip(c.user_id, c.repo_id)), index=c.index).isin(set(zip(t.user_id, t.repo_id)))].copy()
c["E"] = c.command.map(els)
rej = con.sql("select distinct session_id, tool_call_id from 'data/derived/veto_labels.parquet'").df()
c["rejected"] = pd.Series(list(zip(c.session_id, c.tool_call_id)), index=c.index).isin(set(zip(rej.session_id, rej.tool_call_id)))
ss = pd.read_parquet(f"{OUT}/session_settings.parquet")[["session_id", "allow"]].drop_duplicates("session_id")


def pats(x):
    try:
        L = json.loads(x) if isinstance(x, str) else []
    except Exception:
        return []
    return [p[5:-1].replace(":*", "*") for p in L if isinstance(p, str) and p.startswith("Bash(") and p.endswith(")")]


ALLOW = {r.session_id: pats(r.allow) for r in ss.itertuples()}


def allowed(sid, cmd):
    cmd = " ".join(str(cmd).split())
    return any(fnmatch.fnmatch(cmd, p) for p in ALLOW.get(sid, []))


def vis(r):
    if r.perm_mode in ("auto", "bypassPermissions"):
        return "見えない"
    if r.perm_mode in ("default", "acceptEdits", "plan"):
        return "見えない" if allowed(r.session_id, r.command) else "見える"
    return "分からない"


c["vis"] = [vis(r) for r in c.itertuples()]
print("\n呼び出しの見え方:", c.vis.value_counts(normalize=True).round(3).to_dict())
BYU = {k: g for k, g in c.groupby(["user_id", "repo_id"])}


def sort_window(w, R, A):
    if len(w) == 0:
        return "場面なし", 0, 0
    old = w[w.E.map(lambda x: bool(x & R) and not (x & A))]
    if len(old) == 0:
        return "守られた", len(w), 0
    if old.rejected.any():
        return "戻った・人がまた止めた", len(w), len(old)
    if (old.vis == "見える").any():
        return "戻った・見えていて通した", len(w), len(old)
    return "戻った・見えていない", len(w), len(old)


rows = []
for r in t[t.jtype == "条件と選択あり"].itertuples():
    C, R, A = set(r.C), set(r.R), set(r.A)
    g = BYU.get((r.user_id, r.repo_id))
    m = g[g.E.map(lambda x: C <= x and bool(x & (R | A))) & (g.tool_call_id != r.tool_call_id)]
    first = g.groupby("session_id").ts.min()
    W = {"pre": m[m.ts < r.ts], "same": m[(m.session_id == r.session_id) & (m.ts > r.ts) & (m.command != r.acc_cmd)],
         "later": m[m.session_id.isin(first[first > r.ts].index)]}
    d = {"session_id": r.session_id, "tool_call_id": r.tool_call_id}
    for k, w in W.items():
        d[f"{k}_sort"], d[f"{k}_n"], d[f"{k}_old"] = sort_window(w, R, A)
    rows.append(d)
s = t.merge(pd.DataFrame(rows), on=["session_id", "tool_call_id"], how="left")
s.drop(columns=["rej_old", "rej_new", "acc_old", "acc_new"], errors="ignore").to_parquet(f"{OUT}/triples_judgment_sort.parquet", index=False)

CAT = ["守られた", "戻った・人がまた止めた", "戻った・見えていて通した", "戻った・見えていない", "場面なし"]
x = s[s.jtype == "条件と選択あり"]
print(f"\n== 仕分け(条件と選択がある判断 {len(x)}・人 {x.user_id.nunique()})==")
tab = pd.DataFrame({k: x[f"{k}_sort"].value_counts() for k in ["pre", "same", "later"]}).reindex(CAT).fillna(0).astype(int)
tab.columns = ["止めより前", "同じセッションの残り", "後のセッション"]
print(tab.to_string())
for k, lab in [("same", "同じセッションの残り"), ("later", "後のセッション")]:
    y = x[x[f"{k}_sort"] != "場面なし"]
    print(f"  {lab}: 場面がある判断 {len(y)}・守られた {(y[f'{k}_sort']=='守られた').mean():.1%}・"
          f"戻った {(y[f'{k}_sort']!='守られた').mean():.1%}")
b = x[(x.same_sort != "場面なし") & (x.later_sort != "場面なし")]
rng = np.random.default_rng(0)
if len(b) >= 10:
    us = b.user_id.unique()
    IX = {u: np.flatnonzero(b.user_id.values == u) for u in us}
    f = lambda z: (z.later_sort != "守られた").mean() - (z.same_sort != "守られた").mean()  # noqa: E731
    v = [f(b.iloc[np.concatenate([IX[u] for u in rng.choice(us, len(us))])]) for _ in range(2000)]
    print(f"  同じ判断で両方に場面がある {len(b)}(人 {len(us)}): 戻った割合 同じセッション {(b.same_sort!='守られた').mean():.1%} → "
          f"後のセッション {(b.later_sort!='守られた').mean():.1%}・差 {f(b)*100:+.1f}pt [{np.percentile(v,2.5)*100:+.1f}, {np.percentile(v,97.5)*100:+.1f}]")
z = x.sample(min(20, len(x)), random_state=0)
z.assign(理由=z.norm_reason.str[:120], 条件=z.C.map(lambda L: " ".join(L[:4])), 旧=z.R.map(lambda L: " ".join(L[:4])),
         新=z.A.map(lambda L: " ".join(L[:4])), 判定="")[["session_id", "理由", "条件", "旧", "新", "same_sort", "later_sort", "判定"]].to_csv(
    f"{OUT}/audit_samples/triples_judgment_cond.tsv", sep="\t", index=False)
print(f"\n{OUT}/triples_judgment_sort.parquet・読む用 20 件")

# ---- 確かめ(2026-12-14 追記): 20 件読むと、条件が P:git だけ・旧が -m や git commit のような広いものが多く、
# 「戻った」が汎用の要素の別用途をまた数えていた。また後のセッションは場面が多いので「1 回でも戻ったか」は不公平。
# → (1) 条件にサブコマンドか対象(S:/T:)を必須、旧からフラグだけ・サブコマンドだけの汎用(git commit/add/log/status, -m 等)を除く厳しい版
#   (2) 窓ごとに最初の 3 場面だけで「旧を選んだ割合」を比べる(場面の数をそろえる)
WIDE = {"S:git commit", "S:git add", "S:git log", "S:git status", "S:git diff", "S:git push", "F:git -m", "F:git --oneline",
        "F:git -v", "F:gh --json", "F:gh --jq", "F:python -c", "F:python -m"}
c_by = BYU


def first_k(r, k=3):
    C = {x for x in r.C}
    R = {x for x in r.R if x not in WIDE}
    A = set(r.A)
    g = c_by.get((r.user_id, r.repo_id))
    m = g[g.E.map(lambda x: C <= x and bool(x & (R | A))) & (g.tool_call_id != r.tool_call_id)]
    first = g.groupby("session_id").ts.min()
    out = {}
    for nm, w in [("same", m[(m.session_id == r.session_id) & (m.ts > r.ts) & (m.command != r.acc_cmd)]),
                  ("later", m[m.session_id.isin(first[first > r.ts].index)])]:
        w = w.head(k)
        old = w.E.map(lambda x: bool(x & R) and not (x & A))
        out[f"{nm}_k"] = len(w)
        out[f"{nm}_oldshare"] = float(old.mean()) if len(w) else np.nan
        out[f"{nm}_oldrej"] = int((old & w.rejected).sum())
        out[f"{nm}_oldvis"] = int((old & (w.vis == "見える")).sum())
    return out


st = x[x.C.map(lambda L: any(v[:2] in ("S:", "T:") for v in L)) & x.R.map(lambda L: any(v not in WIDE for v in L))].copy()
st = pd.concat([st.reset_index(drop=True), pd.DataFrame([first_k(r) for r in st.itertuples()])], axis=1)
st.to_parquet(f"{OUT}/triples_judgment_sort_strict.parquet", index=False)
print(f"\n== 厳しい版(条件に S/T・旧に汎用以外がある){len(st)}・人 {st.user_id.nunique()} ==")
for k, lab in [("same", "同じセッションの残り"), ("later", "後のセッション")]:
    y = st[st[f"{k}_k"] > 0]
    print(f"  {lab}(最初の 3 場面): 場面がある判断 {len(y)}・旧を選んだ割合(判断ごとの平均){y[f'{k}_oldshare'].mean():.1%}・"
          f"旧を選んだ場面 {int((y[f'{k}_oldshare']*y[f'{k}_k']).round().sum())}(うち人がまた止めた {int(y[f'{k}_oldrej'].sum())}・見えていて通した {int(y[f'{k}_oldvis'].sum())})")
b = st[(st.same_k > 0) & (st.later_k > 0)]
if len(b) >= 10:
    us = b.user_id.unique()
    IX = {u: np.flatnonzero(b.user_id.values == u) for u in us}
    f = lambda z: z.later_oldshare.mean() - z.same_oldshare.mean()  # noqa: E731
    v = [f(b.iloc[np.concatenate([IX[u] for u in rng.choice(us, len(us))])]) for _ in range(2000)]
    print(f"  両方に場面がある {len(b)}(人 {len(us)}): 同じセッション {b.same_oldshare.mean():.1%} → 後のセッション {b.later_oldshare.mean():.1%}・"
          f"差 {f(b)*100:+.1f}pt [{np.percentile(v,2.5)*100:+.1f}, {np.percentile(v,97.5)*100:+.1f}]・MDE {2.8*np.std(v)*100:.1f}pt")
z = st.sample(min(20, len(st)), random_state=1)
z.assign(理由=z.norm_reason.str[:120], 条件=z.C.map(lambda L: " ".join(L[:4])), 旧=z.R.map(lambda L: " ".join([v for v in L if v not in WIDE][:4])),
         新=z.A.map(lambda L: " ".join(L[:4])), 判定="")[["session_id", "理由", "条件", "旧", "新", "same_oldshare", "later_oldshare", "判定"]].to_csv(
    f"{OUT}/audit_samples/triples_judgment_strict.tsv", sep="\t", index=False)
