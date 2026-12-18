"""2026-12-12: 主張 185(リポジトリ単位は支持されない)の限界を詰める —— 複数人のリポジトリだけで測る。

なぜ
  `docs/research/direction_rules_live_in_chat.md` の「次にやること (7)」。
  `repo_rule.py`(主張 185)は、人単位(主張 172)とリポジトリ単位をほぼ同じ件数で比べ、
  「リポジトリ単位は支持されない」と出た。しかし `change_diff` の対が乗っているリポジトリ 196 本
  のうち **189 本(96.4%)は作者 1 人**で、複数人のリポジトリはわずか 7 本しか無い。
  この偏りのもとでは、**「人単位」と「リポジトリ単位」はほとんどのリポジトリで同じ組を指して
  いる**ので、主張 185 の「差が無い」は当然の結果にすぎない可能性がある。
  複数人のリポジトリだけに絞れば、人の癖とリポジトリの流儀を初めて分けて測れる。

やったこと
  `change_diff` の対にリポジトリごとの作者数を付け、**作者 2 人以上のリポジトリ(7 本・19 人・87 対)**
  だけに絞り、`person_rule.py`/`repo_rule.py` と同じ split-half コサイン・『いちばん多い軸』の一致を、
  `user_id` 単位と `repo_id` 単位の両方で測る(最小対数 4 件、7 リポジトリすべてが対象)。
  **件数が少ないので、これは確かめというより記述であることをあらかじめ明記する。**

出力
  data/derived/multiauthor_repo_vs_person.csv

再現手順
  docker compose run --rm -T app python analyses/decision/multiauthor_repo_vs_person.py(約 2 分)
"""
import duckdb
import numpy as np
import pandas as pd

OUT = "data/derived"
con = duckdb.connect()
con.sql("set enable_progress_bar=false")

AX = ["program", "subcmd", "flags", "targets", "message", "steps", "work_before"]
d = con.sql("select * from 'data/derived/change_diff.parquet'").df()
v = con.sql("""select tool_call_id, session_id, user_id, repo_id, act, ts, label_k3
               from 'data/derived/veto_labels.parquet' where not is_entireio""").df().drop_duplicates("tool_call_id")
c = d.merge(v, on="tool_call_id", how="inner")
c["ts"] = pd.to_datetime(c.ts, utc=True).dt.tz_localize(None)

authors_per_repo = c.groupby("repo_id").user_id.nunique()
print("== リポジトリごとの作者数の分布 ==")
print(authors_per_repo.value_counts().sort_index().to_string())
multi = authors_per_repo[authors_per_repo >= 2].index
cm = c[c.repo_id.isin(multi)].copy()
print(f"\n複数人(2 人以上)のリポジトリ: {len(multi)} / {authors_per_repo.size}")
print(f"そこでの対: {len(cm):,}・人 {cm.user_id.nunique()}・リポジトリ {cm.repo_id.nunique()}")
print(cm.groupby("repo_id").size().rename("対数").to_string())


def half_sim(x, cols, unit, minpair=4, B=400, seed=0):
    def sim(z):
        s = []
        for _, g in z.groupby(unit):
            g = g.sort_values("ts")
            m = g[cols].astype(float).values
            a, b = m[0::2].sum(axis=0), m[1::2].sum(axis=0)
            if a.sum() < 1 or b.sum() < 1:
                continue
            s.append(float(a @ b / (np.linalg.norm(a) * np.linalg.norm(b))))
        return (float(np.mean(s)), len(s)) if s else (np.nan, 0)

    n = x.groupby(unit).size()
    y = x[x[unit].isin(n[n >= minpair].index)].copy().reset_index(drop=True)
    real, k = sim(y)
    rng = np.random.default_rng(seed)
    sh = []
    for _ in range(B):
        z = y.copy()
        z[unit] = rng.permutation(z[unit].values)
        a, _ = sim(z)
        if np.isfinite(a):
            sh.append(a)
    return {"単位数": k, "対": len(y), "本物": round(real, 3),
            "偶然": round(float(np.mean(sh)), 3) if sh else np.nan,
            "偶然95%下": round(float(np.percentile(sh, 2.5)), 3) if sh else np.nan,
            "偶然95%上": round(float(np.percentile(sh, 97.5)), 3) if sh else np.nan}


def argmax_agree(x, cols, unit, minpair=4):
    n = x.groupby(unit).size()
    y = x[x[unit].isin(n[n >= minpair].index)].copy().reset_index(drop=True)

    def _agree(z):
        hit, tot = 0, 0
        for _, g in z.groupby(unit):
            g = g.sort_values("ts")
            m = g[cols].astype(float).values
            a, b = m[0::2].sum(axis=0), m[1::2].sum(axis=0)
            if a.sum() < 1 or b.sum() < 1:
                continue
            tot += 1
            hit += int(np.argmax(a) == np.argmax(b))
        return (hit / tot, hit, tot) if tot else (np.nan, 0, 0)

    rate, hit, tot = _agree(y)
    rng = np.random.default_rng(0)
    sh = []
    for _ in range(400):
        z = y.copy()
        z[unit] = rng.permutation(z[unit].values)
        a, _, _ = _agree(z)
        if np.isfinite(a):
            sh.append(a)
    return {"単位数": tot, "対": len(y), "本物": round(rate, 3),
            "偶然": round(float(np.mean(sh)), 3) if sh else np.nan,
            "偶然95%下": round(float(np.percentile(sh, 2.5)), 3) if sh else np.nan,
            "偶然95%上": round(float(np.percentile(sh, 97.5)), 3) if sh else np.nan}, hit, tot


rows = []
print("\n(件数がとても少ないので、これは確かめではなく記述として読む)")
for unit, label in [("user_id", "人"), ("repo_id", "リポジトリ")]:
    print(f"\n== split-half コサイン(複数人リポジトリのみ、単位: {label})==")
    r1 = half_sim(cm, AX, unit)
    print(pd.DataFrame([r1]).to_string(index=False))
    rows.append({"表": "複数人リポジトリ限定・コマンド 7 軸", "単位の種類": label, **r1})

    print(f"\n== いちばん多い軸の一致(複数人リポジトリのみ、単位: {label})==")
    r3, hit, tot = argmax_agree(cm, AX, unit)
    print(f"  一致 {hit}/{tot} 対 偶然 {r3['偶然']}")
    rows.append({"表": "複数人リポジトリ限定・いちばん多い軸の一致", "単位の種類": label, **r3})

pd.DataFrame(rows).to_csv(f"{OUT}/multiauthor_repo_vs_person.csv", index=False)
print(f"\n{OUT}/multiauthor_repo_vs_person.csv を書いた")
