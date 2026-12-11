"""2026-12-10: [[Codex・OpenCode への広げ]](WWW3)の「慣れ」(主張 11 系を他エージェントに広げた版)を、
始め/慣れた後の二値ではなく、経験の段階の用量反応で確かめ直す。

背景
  other_agents.py の (b) 慣れは、通算の場面番号 k を「始め(k≤3)」「慣れた後(k≥10)」の二値にしてから
  self の率の差を出していた。Claude Code は減る向き(commit −5.5pt [−9.9,−0.9]、push −7.9pt [−13.6,−2.0])
  だったが、ほか(Codex+OpenCode)は commit が逆に増える向き(+8.7pt [−1.7,+18.9])、push はほぼ決まらず
  (−4.2pt [−15.4,+7.4])だった。二値の分け方だけでは、これが本当になめらかな傾向の違いなのか、途中の
  4〜9 回目を欠いた分け方のアーティファクトなのかが分からない。

何をしたか
  other_agents.py の 1〜3 節(呼び出しの取り出し・セッションの表・場面の表 S の構築)をそのまま複製して
  実行し(既存スクリプトは変更しない。`exec` で該当部分だけ走らせる)、場面ごとの通算番号 k を使って、
  1-2 / 3-5 / 6-10 / 11+ の 4 段階に分け直した。元の二値版が捨てていた 4〜9 回目の場面も含め、各段階の
  self の率を、人を単位の bootstrap 2000・seed 0 で出した(段階ごとの水準、1-2 回目を基準にした差ではなく
  各段階そのものの率と区間)。

使ったデータ
  data/swe-chat/conversations.parquet・sessions.parquet・checkpoints.parquet・commits.parquet、
  data/derived/tool_calls_cond.parquet、data/derived/self_merge_prs.csv(other_agents.py と同じ)

出力
  data/derived/other_agents_dose.csv

再現手順
  docker compose run --rm -T app python analyses/generalize/other_agents_dose.py(約 2〜3 分)
"""
import numpy as np
import pandas as pd

SEED, B, K_MDE = 0, 2000, 1.96 + 0.84

# ---------------------------------------------------------------- other_agents.py の 1〜3 節(場面の表 S)を複製実行
src = open("analyses/generalize/other_agents.py", encoding="utf-8").read()
CUT = "# ================= 3(a) 持ち越し ================="
exec(src[:src.index(CUT)])  # noqa: S102  既存スクリプトは変更しない。S・ACTS・AG・OTH を得るためだけに複製実行

rng = np.random.default_rng(SEED)
GROUPS = {"Claude Code": ["Claude Code"], "Codex": ["Codex"], "OpenCode": ["OpenCode"], "ほか(Codex+OpenCode)": OTH, "全部": AG + ["混在"]}
BINS = [0, 2, 5, 10, 10 ** 9]
LABELS = ["1-2", "3-5", "6-10", "11+"]

F = S[S.k.notna()].copy()
F["段階"] = pd.cut(F.k, BINS, labels=LABELS)
print(f"場面(k が分かるもの) {len(F):,}", flush=True)


OUT = []
for a in ["commit", "push"]:  # merge は件数が薄すぎるため除く(other_agents.py 本体と同じ理由)
    for gn, ags in GROUPS.items():
        d = F[(F.A == a) & F.agent.isin(ags)]
        if d.user_id.nunique() < 5:
            print(f"  [{a}/{gn}] 人数が足りないので出さない({d.user_id.nunique()} 人)", flush=True)
            continue
        for lab in LABELS:
            dd = d[d.段階 == lab]
            if dd.user_id.nunique() < 5 or len(dd) < 10:
                continue
            est = dd.y.mean()
            users = dd.user_id.to_numpy()
            yv = dd.y.to_numpy()
            # 人を単位の bootstrap
            uu = np.sort(np.unique(users))
            ix = np.searchsorted(uu, users)
            bs = []
            for _ in range(B):
                cnt = np.bincount(rng.integers(0, len(uu), len(uu)), minlength=len(uu)).astype(float)
                w = cnt[ix]
                bs.append(np.average(yv, weights=w) if w.sum() > 0 else np.nan)
            bs = np.array(bs)
            se = np.nanstd(bs, ddof=1)
            row = dict(行為=a, 群=gn, 段階=lab, 場面=len(dd), 人=dd.user_id.nunique(),
                       self率=est * 100, lo95=np.nanpercentile(bs, 2.5) * 100, hi95=np.nanpercentile(bs, 97.5) * 100,
                       SE=se * 100, MDE=K_MDE * se * 100)
            OUT.append(row)
            print(f"  [{a}/{gn}] {lab}回目: self率 {row['self率']:.1f}% [{row['lo95']:.1f}, {row['hi95']:.1f}] "
                  f"(場面 {row['場面']}・人 {row['人']})", flush=True)

OUTDF = pd.DataFrame(OUT)
OUTDF.to_csv("data/derived/other_agents_dose.csv", index=False)
print("\n== 段階ごとの self 率(%)、行為×群×段階 ==", flush=True)
print(OUTDF.pivot_table(index=["行為", "群"], columns="段階", values="self率", aggfunc="first").reindex(columns=LABELS).round(1).to_string(), flush=True)
print("done", flush=True)
