"""スライド(現状報告、2026-12-07 の論文に合わせた版)の図のための小さな表を作る。

何をしたか:
  スライドの図は Slides の中に手書きの SVG・HTML で描くので、ここでは図に載せる数字だけを JSON に書き出す。
  新しい推定はしない。既存の集計 CSV から図の形に並べ直すのと、慣れの曲線だけ新しく集計する。
  1. monthly.json   : 月ごとの auto 系モードの割合・重い行為の止め(‰)・エージェントが聞く割合・セッション数(trends_month.csv)。
                      auto 系の割合は権限モードの記録が始まる 2026-04 から。
  2. familiarity_curve.json : 慣れの曲線。familiarity.py と同じ作り(humanmd_method.load() のセッション × 行為、
                      人 × リポジトリの中のセッション番号 k、owned = 自分でやった・止めた・聞かれて決めた)で、
                      familiarity.py の「計」と同じ 209 組(始め k≤3 と 慣れた後 k≥10 の両方に場面がある組)に絞り、
                      k の区切り(1, 2, 3, 4〜5, 6〜9, 10〜14, 15〜19, 20 以上)ごとに 組ごとの割合 → 組の平均(1 組 1 票)。
                      区切りごとの組の数も出す(後ろほど組が少ない)。始め・慣れた後の 2 点は familiarity.csv と一致することを確かめる。
  3. persistence.json : 持ち越し(persistence_baseline.csv の owned(主))。行為ごとの 前半に持つ → 後半も持つ 割合・区間・基準・組・κ。
  4. outcome_power.json : 論文の表 5 の 8 行(required_n.csv から 比べ・版 で選ぶ): もとの率・検出できる最小の差(相対)・
                      25% の差に要る人数・今の人数。
  5. decision_kinds.json : 決まりの 3 種の割合(decision_kinds.csv、決まりの文に対する %)。
  6. screen.json    : 行為ごとの拒否(1 回あたり・画面あたり)と自動モードの中断(‰)。screen_rates.csv から出し、
                      論文の表 3 の値と並べる(論文の値を図に使う。commit の 1 回あたりは CSV では 12.85 で、論文は 12.9)。
使ったデータ: data/derived/trends_month.csv、familiarity.csv、persistence_baseline.csv、required_n.csv、decision_kinds.csv、
  screen_rates.csv、tool_calls_cond.parquet ほか humanmd_method.load() の入力。
出力: data/derived/slide_figures/*.json
再現: docker compose run --rm -T app python analyses/viz/slide_figures.py(乱数なし。load() に数分)
"""
import json
import sys
from pathlib import Path

import duckdb
import numpy as np
import pandas as pd

D = Path("data/derived")
OUT = D / "slide_figures"
OUT.mkdir(parents=True, exist_ok=True)


def dump(name, obj):
    (OUT / name).write_text(json.dumps(obj, ensure_ascii=False, indent=1))
    print("wrote", OUT / name)


# ---- 1. 月ごと ----
m = pd.read_csv(D / "trends_month.csv")
dump("monthly.json", [dict(month=r.month, sessions=int(r.sessions), calls=int(r.calls), heavy=int(r.heavy),
                           auto_share=None if pd.isna(r.auto_share) else float(r.auto_share),
                           heavy_stop_pm=float(r.heavy_veto_pm), ask_share=float(r.ask_share), asked=int(r.asked))
                      for r in m.itertuples()])
print(m[["month", "sessions", "auto_share", "heavy_veto_pm", "ask_share"]].to_string(index=False))

# ---- 3. 持ち越し ----
p = pd.read_csv(D / "persistence_baseline.csv")
p = p[p["版"] == "owned(主)"]
rows = []
for act in ["commit", "push", "merge"]:
    q = p[p["行為"] == act].set_index("指標")
    rows.append(dict(act=act, pairs=int(q.loc["持ち越し率", "組"]), first_half_keep=int(q.loc["持ち越し率", "前半に持つ"]),
                     carry=float(q.loc["持ち越し率", "値"]), carry_lo=float(q.loc["持ち越し率", "lo"]), carry_hi=float(q.loc["持ち越し率", "hi"]),
                     base=float(q.loc["基準", "値"]), kappa=float(q.loc["κ2(持つか)", "値"])))
dump("persistence.json", rows)
print(pd.DataFrame(rows).round(3).to_string(index=False))

# ---- 4. 決められる差の大きさ・要る人数 ----
rn = pd.read_csv(D / "required_n.csv")
SEL = [("直させた 対 黙って通した", "次のテスト失敗", "直させた・中断して指示(1)/黙って通した(0)・次のセッションの最初のテスト・ビルドの失敗", "人×リポジトリの中"),
       ("直させた 対 黙って通した", "短期の手戻り", "直させた・中断して指示(1)/黙って通した(0)・負債 debt_strict(agent_only の書き込み)", "人×リポジトリの中"),
       ("頼まれていない 対 頼まれた", "通った後の問題", "頼まれていない(1)/頼まれた(0)・requested_v2・問題(M1|M2|M3)・重い行為全体", "同じ人の中"),
       ("頼まれていない 対 頼まれた(厳しい判定)", "commit の手戻り", "頼まれていない(1)/頼まれた(0)・厳しい判定・commit の負債 M4", "同じ人の中"),
       ("確認画面で通した 対 自動モード", "通った後の問題", "確認画面で通した(1)/auto系(0)・問題(M1|M2|M3)", "両方のモードの人・素"),
       ("確認画面で通した 対 自動モード", "次のテスト失敗", "確認画面で通した(1)/auto系(0)(セッションの最頻モード)・次のセッションの最初のテスト・ビルドの失敗", "人×リポジトリの中"),
       ("merge を人が持つ 対 任せる", "短期の手戻り", "merge 人が持つ(1)/任せる(0)・負債 debt_strict(agent_only の書き込み)", "規模・期間・エージェント割合・言語の層"),
       ("merge を人が持つ 対 任せる", "次のテスト失敗", "merge 人が持つ(1)/任せる(0)・次のセッションの最初のテスト・ビルドの失敗", "編集数×ファイル数×テスト回数の層")]
rows = []
for name, sig, key, ver in SEL:
    r = rn[(rn["比べ"] == key) & (rn["版"] == ver)]
    if len(r) != 1:
        raise SystemExit(f"not found: {key} / {ver} ({len(r)})")
    r = r.iloc[0]
    rows.append(dict(compare=name, signal=sig, version=ver, unit=r["尺度"], base=float(r["もとの率"]), mde_rel=float(r["MDE相対"]),
                     need_25=int(r["要る人数_25"]), need_50=int(r["要る人数_50"]), now=int(r["人"])))
dump("outcome_power.json", rows)
print(pd.DataFrame(rows)[["compare", "signal", "base", "mde_rel", "need_25", "now"]].round(3).to_string(index=False))

# ---- 5. 決まりの 3 種 ----
k = pd.read_csv(D / "decision_kinds.csv")
k = k[k.kind.isin(["a", "b_keep", "c"])]
rows = [dict(source=s, n_texts=int(g.n_texts.iloc[0]), **{r.kind: float(r.pct_of_judgments) for r in g.itertuples()},
             **{"n_" + r.kind: int(r.n) for r in g.itertuples()}) for s, g in k.groupby("source", sort=False)]
dump("decision_kinds.json", rows)
print(pd.DataFrame(rows).to_string(index=False))

# ---- 6. 確認画面 ----
s = pd.read_csv(D / "screen_rates.csv")
s = s[s.scope == "all"].set_index("action")
PAPER = {"git_push": ("push", 15.5, 15.5, 2.5), "git_commit": ("commit", 12.9, 12.9, 1.8),
         "file_edit": ("ファイル編集", 5.0, 12.7, 0.6), "read": ("ファイルの読み取り", 0.43, None, 2.2)}
rows = []
for a, (lab, per_call, per_screen, intr) in PAPER.items():
    r = s.loc[a]
    rows.append(dict(action=lab, per_call=per_call, per_screen=per_screen, interrupt_auto=intr, calls=int(r.calls), n_screen=int(r.n_screen),
                     csv_per_call=round(float(r.rate_naive), 2), csv_per_screen=None if pd.isna(r.rate_screen) else round(float(r.rate_screen), 2)))
dump("screen.json", rows)
print(pd.DataFrame(rows).to_string(index=False))

# ---- 2. 慣れの曲線 ----
sys.path.insert(0, "analyses/method")
from humanmd_method import load  # noqa: E402

ses, t, v = load()
rp = duckdb.sql("""with c as (select session_id, repo_id, count(*) n from 'data/derived/tool_calls_cond.parquet'
                   where not is_entireio and repo_id is not null group by 1, 2)
                   select session_id, repo_id from (select *, row_number() over (partition by session_id order by n desc, repo_id) r from c) where r = 1""").df()
ses = ses.merge(rp, on="session_id").sort_values(["user_id", "repo_id", "st", "session_id"], kind="stable")
ses["k"] = ses.groupby(["user_id", "repo_id"]).cumcount() + 1
t = t.merge(ses[["session_id", "repo_id", "k"]], on="session_id")
t["phase"] = np.where(t.k <= 3, "始め", np.where(t.k >= 10, "慣れた後", None))
g = t[t.phase.notna()].groupby(["user_id", "repo_id", "phase"]).owned.mean().unstack().dropna()
pairs = g.index
print("pairs (familiarity.py の 計 と同じはず 209):", len(pairs), "始め", round(g["始め"].mean() * 100, 1), "慣れた後", round(g["慣れた後"].mean() * 100, 1))
tt = t.set_index(["user_id", "repo_id"]).loc[pairs].reset_index()
BINS = [(1, 1, "1"), (2, 2, "2"), (3, 3, "3"), (4, 5, "4〜5"), (6, 9, "6〜9"), (10, 14, "10〜14"), (15, 19, "15〜19"), (20, 10**9, "20〜")]
rows = []
for lo, hi, lab in BINS:
    d = tt[(tt.k >= lo) & (tt.k <= hi)]
    pr = d.groupby(["user_id", "repo_id"]).owned.mean()
    rows.append(dict(bin=lab, lo=lo, pairs=int(len(pr)), owned=float(pr.mean() * 100), scenes=int(len(d))))
dump("familiarity_curve.json", dict(pairs=int(len(pairs)), early=float(g["始め"].mean() * 100), late=float(g["慣れた後"].mean() * 100), bins=rows))
print(pd.DataFrame(rows).round(1).to_string(index=False))
