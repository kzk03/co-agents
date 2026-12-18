"""S2(docs/plan/2026-12-13_triples/plan.md): 却下で消えた要素は、その後どうなったか(決着の印)。

なぜ
  「no githubcli」のように言葉が短くても、却下で消えた要素(gh)がその後また出たか・通ったかを見れば、
  判断が「その場だけ」か「セッション中」か「プロジェクトに付く」かが人の判定なしに分かる(ユーザーの提案、2026-12-13)。

定義
  対象の止め: triples_elements の diff_kind = 要素の差あり(却下案と通った案で要素が違う)。重複(dup)は除く。
  要素: コマンドは P/S/F(T の対象は場面ごとに変わるので主には入れず、併記)、編集は I/D(analyses/triples/elements.py)。
  消えた要素(removed): 却下案にあって通った案に無い。
  残った要素(kept, 偽の対照): 却下案にも通った案にもある。同じ止め・同じ時点の、判断と関係ない要素。
  その後:
    同じセッション … 通った案の呼び出し(却下案の後で、コマンド文字列 / 書き換え後の文字列が一致する最初のもの)より後の、
                    エージェントの呼び出し。見つからなければ止めの後の 2 本目から。
    後のセッション … 同じ人 × 同じリポジトリで、止めの時刻より後に始まったセッション。
    前のセッション … 同じ人 × 同じリポジトリで、止めの時刻より前に終わったセッション(前後比べの基準)。
  「出た」= その要素を含む呼び出しがある。「通った」= その呼び出しが拒否されていない(veto_labels に無い)。
  範囲(止め 1 件):
    その場だけ   … 消えた要素が同じセッションの残りで出て、通った
    セッション中 … 同じセッションでは通らず、後のセッションで出て通った
    プロジェクト … 同じセッションでも後のセッションでも、出て通ることがない(後のセッションが 1 つ以上ある)
    決められない … 同じセッションで通らず、後のセッションも無い
  同じ分け方を残った要素にも当てる(偽の対照)。消えた要素で「プロジェクト」が残った要素より多ければ、
  それは要素がまれだからではなく、却下の判断が続いている兆し。
  前後比べ: 要素ごとに「前のセッションで出た割合」と「後のセッションで出た割合」を出し、
    (後 − 前)を消えた要素と残った要素で比べる(差の差)。前と後の両方にセッションがある止めだけ。
  区間は人を単位の bootstrap 2,000 回・seed 0。MDE = 2.8 × 標準誤差。
  user_id は tool_calls_cond のもの(3 分の 1 はリポジトリから補った値)。補っていない人だけの値も併記。

出力
  data/derived/triples_after.parquet   止め 1 件 = 1 行(範囲・前後の割合)
  data/derived/audit_samples/triples_after.tsv   読む用 20 件

再現手順
  docker compose run --rm -T app python analyses/triples/after_effect.py   (約 10 分)
"""
import json
import sys

import duckdb
import numpy as np
import pandas as pd

sys.path.insert(0, "analyses/triples")
from elements import cmd_elements, edit_elements  # noqa: E402

OUT = "data/derived"
con = duckdb.connect()
con.sql("set enable_progress_bar=false")
MAIN = ("P:", "S:", "F:", "I:", "D:")

t = pd.read_parquet(f"{OUT}/triples.parquet")
e = pd.read_parquet(f"{OUT}/triples_elements.parquet")
assert len(t) == len(e) and (t.session_id.values == e.session_id.values).all()
t = pd.concat([t, e[["removed", "added", "diff_kind"]]], axis=1)
s0 = t[(t.diff_kind == "要素の差あり") & ~t.dup].copy()
print(f"対象の止め {len(s0)}(コマンド {(s0.kind=='command').sum()}・編集 {(s0.kind=='file_edit').sum()})")

# ---- 同じ人 × リポジトリのセッションと、その中のエージェントの呼び出し
c = con.sql("""select session_id, user_id, repo_id, user_inferred, timestamp as ts, tool_name, tool_call_id, command
               from 'data/derived/tool_calls_cond.parquet'
               where not is_entireio and timestamp is not null""").df()
c["ts"] = pd.to_datetime(c.ts, utc=True).dt.tz_localize(None)
units = set(zip(s0.user_id, s0.repo_id))
c = c[pd.Series(list(zip(c.user_id, c.repo_id)), index=c.index).isin(units)].copy()
n0 = len(c)
sids = tuple(c.session_id.unique())
print(f"人×リポジトリ {len(units)}・セッション {len(sids)}・呼び出し {n0:,}")
ed = con.sql(f"""select session_id, tool_call_id, tool_input_json
                 from 'data/swe-chat/conversations.parquet'
                 where turn_type = 'tool_use' and tool_name in ('Edit','Write','MultiEdit')
                   and session_id in {sids} and tool_input_json is not null""").df()
ed = ed.drop_duplicates(["session_id", "tool_call_id"])
c = c.merge(ed, on=["session_id", "tool_call_id"], how="left")
assert len(c) == n0


def parse(x):
    try:
        j = json.loads(x)
    except Exception:
        return "", ""
    if "content" in j:
        return str(j.get("file_path", "")), str(j.get("content", ""))
    if isinstance(j.get("edits"), list) and j["edits"]:
        return str(j.get("file_path", "")), str(j["edits"][0].get("new_string", ""))
    return str(j.get("file_path", "")), str(j.get("new_string", ""))


els, keys = [], []
for r in c.itertuples():
    if r.tool_name == "Bash":
        els.append(frozenset(cmd_elements(r.command)))
        keys.append(r.command if isinstance(r.command, str) else "")
    elif isinstance(r.tool_input_json, str):
        fp, new = parse(r.tool_input_json)
        els.append(frozenset(edit_elements(fp, new)))
        keys.append(new)
    else:
        els.append(frozenset())
        keys.append("")
c["els"], c["key"] = els, keys
rej = con.sql("select distinct session_id, tool_call_id from 'data/derived/veto_labels.parquet'").df()
c["rejected"] = pd.Series(list(zip(c.session_id, c.tool_call_id)), index=c.index).isin(set(zip(rej.session_id, rej.tool_call_id)))
c = c.sort_values(["session_id", "ts"]).reset_index(drop=True)
SES = {k: g for k, g in c.groupby("session_id")}
span = c.groupby("session_id").agg(user_id=("user_id", "first"), repo_id=("repo_id", "first"),
                                   start=("ts", "min"), end=("ts", "max"))
inferred = c.groupby("user_id").user_inferred.max()
# セッションごとの「出た要素」「通って出た要素」
APPEAR = {k: frozenset().union(*g.els) for k, g in SES.items()}
PASSED = {k: frozenset().union(*g[~g.rejected].els) if (~g.rejected).any() else frozenset() for k, g in SES.items()}


def elements_of(r):
    if r.kind == "command":
        return cmd_elements(r.rej_cmd), r.acc_cmd
    return edit_elements(r.rej_path, r.rej_new), r.acc_new


rows = []
for r in s0.itertuples():
    rej_els, acc_key = elements_of(r)
    removed = {x for x in r.removed if x.startswith(MAIN)}
    removed_T = {x for x in r.removed if x.startswith("T:")}
    kept = {x for x in rej_els if x.startswith(MAIN)} - set(r.removed)
    g = SES.get(r.session_id)
    if g is None:
        continue
    after = g[g.ts > r.ts]
    hit = np.where(after.key.values == (acc_key or "\0"))[0]
    rest = after.iloc[hit[0] + 1:] if len(hit) else after.iloc[1:]
    same_app = frozenset().union(*rest.els) if len(rest) else frozenset()
    pre = g[(g.ts < r.ts) & (g.tool_call_id != r.tool_call_id)]
    pre_app = frozenset().union(*pre.els) if len(pre) else frozenset()

    def per_call(S, w):
        if not S or len(w) == 0:
            return np.nan
        return float(np.mean([len(S & x) / len(S) for x in w.els]))
    same_pass = frozenset().union(*rest[~rest.rejected].els) if (~rest.rejected).any() else frozenset()
    u = span[(span.user_id == r.user_id) & (span.repo_id == r.repo_id) & (span.index != r.session_id)]
    later, before = u[u.start > r.ts].index, u[u.end < r.ts].index
    later_pass = frozenset().union(*[PASSED[k] for k in later]) if len(later) else frozenset()

    def scope(S):
        if not S:
            return None
        if S & same_pass:
            return "その場だけ"
        if len(later) == 0:
            return "決められない"
        return "セッション中" if S & later_pass else "プロジェクト"

    def rate(S, ses):
        if not S or len(ses) == 0:
            return np.nan
        return float(np.mean([len(S & APPEAR[k]) / len(S) for k in ses]))

    rows.append({"session_id": r.session_id, "tool_call_id": r.tool_call_id, "user_id": r.user_id,
                 "repo_id": r.repo_id, "kind": r.kind, "rule_form": r.rule_form, "label_k3": r.label_k3,
                 "norm_reason": r.norm_reason, "n_removed": len(removed), "n_kept": len(kept),
                 "acc_found": bool(len(hit)), "n_later": len(later), "n_before": len(before),
                 "scope_removed": scope(removed), "scope_kept": scope(kept), "scope_removed_T": scope(removed_T),
                 "same_reappear_removed": bool(removed & same_app) if removed else None,
                 "same_reappear_kept": bool(kept & same_app) if kept else None,
                 "pre_removed": rate(removed, before), "post_removed": rate(removed, later),
                 "pre_kept": rate(kept, before), "post_kept": rate(kept, later),
                 "in_pre_pc_removed": per_call(removed, pre), "in_post_pc_removed": per_call(removed, rest),
                 "in_pre_pc_kept": per_call(kept, pre), "in_post_pc_kept": per_call(kept, rest),
                 "used_before_removed": sorted(removed & pre_app), "used_before_kept": sorted(kept & pre_app),
                 "back_removed": len((removed & pre_app) & same_app), "back_kept": len((kept & pre_app) & same_app),
                 "removed": sorted(removed), "kept": sorted(kept)})
a = pd.DataFrame(rows)
a["inferred_user"] = a.user_id.map(inferred).fillna(False).astype(bool)
a.to_parquet(f"{OUT}/triples_after.parquet", index=False)
print(f"通った案の呼び出しを見つけた {a.acc_found.mean():.1%}")

rng = np.random.default_rng(0)


def boot(df, f, B=2000):
    df = df.reset_index(drop=True)
    us = df.user_id.unique()
    IX = {u: np.flatnonzero(df.user_id.values == u) for u in us}
    v = []
    for _ in range(B):
        ix = np.concatenate([IX[u] for u in rng.choice(us, len(us))])
        v.append(f(df.iloc[ix]))
    v = np.array(v, dtype=float)
    return f(df), np.nanpercentile(v, 2.5), np.nanpercentile(v, 97.5), 2.8 * np.nanstd(v)


def show(df, label):
    print(f"\n==== {label}(止め {len(df)}・人 {df.user_id.nunique()})====")
    CAT = ["その場だけ", "セッション中", "プロジェクト", "決められない"]
    tab = pd.DataFrame({"消えた要素": df.scope_removed.value_counts(normalize=True),
                        "残った要素(偽の対照)": df.scope_kept.value_counts(normalize=True)}).reindex(CAT) * 100
    print(tab.round(1).to_string())
    both = df[df.scope_removed.notna() & df.scope_kept.notna()]
    print(f"  両方ある止め {len(both)}")
    for cat in ["その場だけ", "プロジェクト"]:
        f = lambda d, c=cat: (d.scope_removed == c).mean() - (d.scope_kept == c).mean()  # noqa: E731
        pt, lo, hi, mde = boot(both, f)
        print(f"  「{cat}」消えた − 残った: {pt*100:+.1f}pt [{lo*100:+.1f}, {hi*100:+.1f}]・MDE {mde*100:.1f}pt")
    f = lambda d: d.same_reappear_removed.astype(float).mean() - d.same_reappear_kept.astype(float).mean()  # noqa: E731
    pt, lo, hi, mde = boot(both, f)
    print(f"  同じセッションの残りでまた出た: 消えた {both.same_reappear_removed.mean():.1%}・残った "
          f"{both.same_reappear_kept.mean():.1%}・差 {pt*100:+.1f}pt [{lo*100:+.1f}, {hi*100:+.1f}]・MDE {mde*100:.1f}pt")
    w = both.dropna(subset=["in_pre_pc_removed", "in_post_pc_removed", "in_pre_pc_kept", "in_post_pc_kept"])
    if len(w) >= 10:
        f = lambda x: ((x.in_post_pc_removed - x.in_pre_pc_removed) - (x.in_post_pc_kept - x.in_pre_pc_kept)).mean()  # noqa: E731
        pt, lo, hi, mde = boot(w, f)
        print(f"  同じセッションの前後(呼び出しあたり、{len(w)} 止め): 消えた 前 {w.in_pre_pc_removed.mean():.3f}→後 {w.in_post_pc_removed.mean():.3f}・"
              f"残った 前 {w.in_pre_pc_kept.mean():.3f}→後 {w.in_post_pc_kept.mean():.3f}・差の差 {pt:+.3f} [{lo:+.3f}, {hi:+.3f}]・MDE {mde:.3f}")
    nr, nk = df.used_before_removed.map(len), df.used_before_kept.map(len)
    f = lambda x: x.back_removed.sum() / max(x.used_before_removed.map(len).sum(), 1) - x.back_kept.sum() / max(x.used_before_kept.map(len).sum(), 1)  # noqa: E731
    pt, lo, hi, mde = boot(df[(nr > 0) | (nk > 0)], f)
    print(f"  止める前に同じセッションで使われていた要素だけ: また出た 消えた {df.back_removed.sum()}/{nr.sum()}・"
          f"残った {df.back_kept.sum()}/{nk.sum()}・差 {pt*100:+.1f}pt [{lo*100:+.1f}, {hi*100:+.1f}]・MDE {mde*100:.1f}pt")
    d = both.dropna(subset=["pre_removed", "post_removed", "pre_kept", "post_kept"])
    if len(d) >= 10:
        f = lambda x: ((x.post_removed - x.pre_removed) - (x.post_kept - x.pre_kept)).mean()  # noqa: E731
        pt, lo, hi, mde = boot(d, f)
        print(f"  前後比べ({len(d)} 止め・人 {d.user_id.nunique()}): 消えた 前 {d.pre_removed.mean():.3f}→後 {d.post_removed.mean():.3f}・"
              f"残った 前 {d.pre_kept.mean():.3f}→後 {d.post_kept.mean():.3f}")
        print(f"    差の差 {pt:+.3f} [{lo:+.3f}, {hi:+.3f}]・MDE {mde:.3f}")


show(a, "全体")
show(a[~a.inferred_user], "補っていない人だけ")
for k in ["command", "file_edit"]:
    show(a[a.kind == k], k)
show(a[a.rule_form], "正の対照: 規則の形の言葉が付く止め")
print("\n  参考: 対象(T)の要素での範囲", a.scope_removed_T.value_counts(normalize=True).round(3).to_dict())

z = a[a.scope_removed.notna()].sample(20, random_state=0)
pd.DataFrame({"session_id": z.session_id, "kind": z.kind, "理由文": z.norm_reason.str[:140],
              "消えた要素": z.removed.map(lambda L: " | ".join(L[:6])), "範囲": z.scope_removed,
              "後のセッション数": z.n_later, "判定(範囲が理由文と矛盾しないか)": ""}).to_csv(
    f"{OUT}/audit_samples/triples_after.tsv", sep="\t", index=False)
print(f"\n{OUT}/triples_after.parquet・読む用 20 件")
