"""2026-12-12: 「何を変えさせるか」の規則は、人単位より リポジトリ単位のほうが取り出せるか。

なぜ
  `docs/research/direction_rules_live_in_chat.md` の「次にやること (4)」。
  `person_rule.py`(主張 172)は **人単位**で測り、「いちばん多い軸」の一致が
  50.8% 対 偶然 32.8%(半分の人まで)、コサインは 0.740〜0.776 対 偶然の上限ときわどかった。
  主張 99 は「論点は共通・答えは固有」—— 答えがリポジトリ固有(チームの流儀)なら、
  **同じ人が複数リポジトリで違う流儀を使っている分だけ、人単位の一致は薄まっている**はずで、
  リポジトリ単位にそろえると一致が上がる可能性がある。
  `person_rule.py` を直さず、**同じ関数をコピーして `user_id` を `repo_id` に替えるだけ**で測る。

やったこと
  `person_rule.py` と全く同じ 3 つの測り方(コマンド側 7 軸の split-half コサイン・
  共通 4 軸でコマンド側と編集側を合わせたコサイン・『いちばん多い軸』の一致)を、
  **`user_id` の代わりに `repo_id` で**半分に割って測る。
  偶然の水準も同じく「対をリポジトリの間で割り直す」(400 回・seed 0)。
  人単位(主張 172)とリポジトリ単位をそろえて比べるため、**最小対数(4 対)も同じにする**。

出力
  data/derived/repo_rule.csv

再現手順
  docker compose run --rm -T app python analyses/decision/repo_rule.py(約 1 分。
  `rejected_vs_accepted.py` を先に走らせて `rejected_vs_accepted_items.csv` を作っておくこと)
"""
import os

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
print(f"== コマンド側 {len(c):,} 対・リポジトリ {c.repo_id.nunique():,}(人 {c.user_id.nunique():,}) ==")


def half_sim(x, cols, unit, minpair=4, B=400, seed=0):
    """unit(人 or リポジトリ)ごとに対を半分に割り、軸の内訳の似かた(コサイン)。
    偶然は対を unit の間で割り直す。person_rule.py の half_sim と同じ、unit 列だけ可変。"""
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
    return {"単位": k, "対": len(y), "本物": round(real, 3),
            "偶然": round(float(np.mean(sh)), 3),
            "偶然95%下": round(float(np.percentile(sh, 2.5)), 3),
            "偶然95%上": round(float(np.percentile(sh, 97.5)), 3)}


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
    return {"単位": tot, "対": len(y), "本物": round(rate, 3),
            "偶然": round(float(np.mean(sh)), 3),
            "偶然95%下": round(float(np.percentile(sh, 2.5)), 3),
            "偶然95%上": round(float(np.percentile(sh, 97.5)), 3)}, hit, tot


rows = []
for unit, label in [("user_id", "人"), ("repo_id", "リポジトリ")]:
    print(f"\n== (1) コマンド側 7 軸、split-half コサイン(単位: {label})==")
    r1 = half_sim(c, AX, unit)
    print(pd.DataFrame([r1]).to_string(index=False))
    rows.append({"表": "コマンド 7 軸", "単位の種類": label, **r1})

    print(f"\n== (3) 『いちばん多い軸』の一致(単位: {label})==")
    r3, hit, tot = argmax_agree(c, AX, unit)
    print(f"  一致 {hit}/{tot}({r3['本物']*100:.1f}%) 対 偶然 {r3['偶然']*100:.1f}% "
          f"[{r3['偶然95%下']*100:.1f}, {r3['偶然95%上']*100:.1f}]")
    rows.append({"表": "いちばん多い軸の一致", "単位の種類": label, **r3})

# ---- 共通 4 軸(編集側と合わせる) ----
C4 = ["やめた", "対象を変えた", "中身を変えた", "そのまま通した"]
cc = pd.DataFrame(0, index=c.index, columns=C4)
cc["対象を変えた"] = c.targets.astype(int)
cc["中身を変えた"] = c.message.astype(int)
cc["そのまま通した"] = (~c[AX].any(axis=1)).astype(int)
cm = pd.concat([c[["user_id", "repo_id", "ts"]], cc], axis=1)

if not os.path.exists(f"{OUT}/rejected_vs_accepted_items.csv"):
    print("\n(編集側の 1 件ごとの軸が無い。rejected_vs_accepted.py を先に走らせること)")
else:
    e = pd.read_csv(f"{OUT}/rejected_vs_accepted_items.csv")
    e["ts"] = pd.to_datetime(e.ts)
    # rejected_vs_accepted_items.csv に repo_id が無いので veto_labels から引く
    rid = con.sql("""select session_id, repo_id from 'data/derived/veto_labels.parquet'
                      where not is_entireio""").df().drop_duplicates("session_id")
    e = e.merge(rid, on="session_id", how="left")
    em = pd.DataFrame(0, index=e.index, columns=C4)
    em["やめた"] = (e.軸 == "やめた").astype(int)
    em["対象を変えた"] = e.軸.isin(["対象を変えた", "場所を変えた"]).astype(int)
    em["中身を変えた"] = (e.軸 == "中身を変えた").astype(int)
    em["そのまま通した"] = (e.軸 == "そのまま通した").astype(int)
    em = pd.concat([e[["user_id", "repo_id", "ts"]], em], axis=1)
    both = pd.concat([cm, em], ignore_index=True)
    for unit, label in [("user_id", "人"), ("repo_id", "リポジトリ")]:
        print(f"\n== (2) 共通 4 軸で合わせる(単位: {label})==")
        r2 = half_sim(both, C4, unit)
        print(pd.DataFrame([r2]).to_string(index=False))
        rows.append({"表": "共通 4 軸", "単位の種類": label, **r2})

pd.DataFrame(rows).to_csv(f"{OUT}/repo_rule.csv", index=False)
print(f"\n{OUT}/repo_rule.csv を書いた")
