"""LLL-B1: エージェントは「いつ」聞くか。聞くタイミングと、人の返事(「はい」だけか、人が決めたか)の関係。

何をしたか:
  ask_units.parquet の 1 行 = 重い行為(commit, push, PR 作成・merge, merge, deploy, publish, 削除, 依存の追加)の 1 場面。
  「聞いた」(asked=True)か「聞かずに呼んだ」(asked=False)かを、場面の位置・直前の状況・権限モードで分けて比べる。
  1. 位置
     - 会話の中の位置: その会話(Claude Code の行)の turn_number の最小〜最大で t_unit を 0〜1 に直し、前・中・後の 3 分の 1
     - 自走の深さ: 直前の人の発話(ask_2x2.py と同じ定義の user_prompt)から、その場面より前に何回ツールを呼んだか
       (場面そのものは数えない)。0 / 1–5 / 6–30 / 31+。聞かずに呼んだ場面ではこれは tool_calls_cond.depth_n − 1 と同じ意味。
  2. 直前の状況(どれもログの構造だけで決める)
     - 頼まれていたか: 直前の人の発話に、その行為の語(ask_2x2.py / followthrough.py の TOPIC と同じ正規表現)があるか。
       ask_units.requested は経路ごとに作り方が違い(聞かず=tool_calls_cond、A=followthrough、B=空)、比べられないので、
       ここで全場面を同じ規則で作り直す(req)。例 30 件を目で読んだ精度は 24/30 = 80%(誤りは議論の中の語: "deploy noise", "NEVER merge", "the commit adds" など。聞いた場面の例に多い)。
     - 同じ自走の中で、場面より前に file_edit があったか / test_build があったか
     - 同じ会話の中で、場面より前に同じ行為が止められた(rejected / interrupted)ことがあるか
  3. 返事との関係: 聞いた場面のうち「聞いたが「はい」だけ」(cell)の割合(はいだけ率)を同じ区分で出す。
     cell_narrow(返事が短い了承の言い回しだけ)でも出す。
  4. 権限モード: 自動系(auto, bypassPermissions)/ 確認系(default, acceptEdits)/ plan / 記録なし(4 月より前はほぼ記録なし)
  率は 2 通り: 場面単位(重い使い手が効く)と、一人一票(区分ごとに 5 場面以上ある人の、その人の率の平均)。
  主の集計は ask_2x2 の「厳しい版」(strict=True、許可をはっきり聞いた 2,843 場面)。広い版(全 8,416 の聞いた場面)も出す。

使ったデータ(列と、絞った後の行数は実行時に表示する):
  data/derived/ask_units.parquet  … session_id, user_id, t_unit, act, asked, cell, cell_narrow, strict, perm_mode, route
                                       cell = '除外' を除く(67,175 行。うち厳しい版 61,602 行 = 聞いた 2,843 + 聞かず 58,759)
  data/derived/tool_calls_cond.parquet … session_id, turn_number, action, outcome, depth_n, is_entireio(is_entireio を除く)
       ※ git_merge は ask_2x2.py と同じく action=git_history で command に git merge があるものとして作り直す
  data/swe-chat/conversations.parquet  … agent='Claude Code' の session_id, turn_number, turn_type, content
       (user_prompt のうち '[Request interrupted' と '<' で始まるものを除く = ask_2x2.py と同じ)
出力: data/derived/ask_timing.csv(区分ごとの聞いた率・はいだけ率をまとめた長い表)
      data/derived/ask_timing_by_action.csv(行為 × 自走の深さ)
      data/derived/ask_timing_yes_only_ci.csv(聞いた場面のはいだけ率の 95% 区間と、行為の重みをそろえた率)
再現手順:
  入力を作るスクリプト(この順): analyses/followthrough/followthrough.py → analyses/labels/veto_labels.py
    → analyses/ask/ask_2x2.py(ask_units.parquet を作る)。tool_calls_cond.parquet は run_all.sh の前段で作られる。
  実行: docker compose run --rm -T app python analyses/ask/ask_timing.py
  乱数: numpy default_rng(0)(正規表現の確認用の例 30 件の抽出、人ごとの塊での取り直し 1,000 回)。
"""
import re
import sys

import duckdb
import numpy as np
import pandas as pd

sys.path.insert(0, "lib")
from actions import skeleton  # noqa: E402

pd.set_option("display.width", 250)
pd.set_option("display.max_columns", 40)
C = "'data/swe-chat/conversations.parquet'"
con = duckdb.connect()
MIN_U = 5  # 一人一票で、その区分に何場面以上ある人を数えるか

# ---- 読み込み ----
u = pd.read_parquet("data/derived/ask_units.parquet",
                    columns=["session_id", "user_id", "t_unit", "act", "asked", "cell", "cell_narrow", "strict",
                             "perm_mode", "route"])
print("ask_units 全行:", len(u))
u = u[u.cell != "除外"].reset_index(drop=True)
print("除外を除いた行:", len(u), " 聞いた:", int(u.asked.sum()), " 厳しい版の聞いた:", int((u.asked & u.strict).sum()))

calls = con.sql("""select session_id, turn_number t, action, outcome, depth_n, command
                   from 'data/derived/tool_calls_cond.parquet' where not is_entireio""").df()
GIT_MERGE = re.compile(r"\bgit\s+(-C\s+\S+\s+)?merge\b")
calls["act"] = np.where((calls.action == "git_history") &
                        calls.command.fillna("").map(skeleton).str.contains(GIT_MERGE), "git_merge", calls.action)
calls = calls.drop(columns="command")
print("tool_calls_cond(entireio を除く):", len(calls))
up = con.sql(f"""select session_id, turn_number t, content from {C}
                 where agent = 'Claude Code' and turn_type = 'user_prompt'
                   and content not like '[Request interrupted%' and content not like '<%'""").df()
print("人の発話(user_prompt、中断・タグを除く):", len(up))
span = con.sql(f"""select session_id, min(turn_number) t0, max(turn_number) t1 from {C}
                   where agent = 'Claude Code' group by 1""").df()

# ---- 1. 位置 ----
u = u.merge(span, on="session_id", how="left")
u["pos"] = (u.t_unit - u.t0) / (u.t1 - u.t0).replace(0, np.nan)
u["pos_bin"] = pd.cut(u.pos, [-0.001, 1 / 3, 2 / 3, 1.001], labels=["前 1/3", "中 1/3", "後 1/3"]).astype(str)

# 直前の人の発話(場面より前、同じ turn は含めない)
upd = up.sort_values("t").rename(columns={"t": "t_up", "content": "before"})
u = pd.merge_asof(u.sort_values("t_unit"), upd, left_on="t_unit", right_on="t_up", by="session_id",
                  direction="backward", allow_exact_matches=False)
u["t_up"] = u.t_up.fillna(-1)

# 自走の深さ・直前の作業・前の止め(会話ごとに配列で数える)
by_s = {s: g.sort_values("t") for s, g in calls.groupby("session_id")}
depth, edit, test, stopped = [], [], [], []
for s, tu, tp, act in zip(u.session_id, u.t_unit, u.t_up, u.act):
    g = by_s.get(s)
    if g is None:
        depth.append(0); edit.append(False); test.append(False); stopped.append(False)
        continue
    run = g[(g.t > tp) & (g.t < tu)]
    depth.append(len(run))
    edit.append(bool((run.action == "file_edit").any()))
    test.append(bool((run.action == "test_build").any()))
    prev = g[(g.t < tu) & (g.act == act)]
    stopped.append(bool(prev.outcome.isin(["rejected", "interrupted"]).any()))
u["depth"], u["edit_before"], u["test_before"], u["stopped_before"] = depth, edit, test, stopped
u["depth_bin"] = pd.cut(u.depth, [-1, 0, 5, 30, np.inf], labels=["0", "1–5", "6–30", "31+"]).astype(str)

# 聞かずに呼んだ場面で、自分の数え方が tool_calls_cond.depth_n − 1 と合うか確かめる
chk = u[~u.asked].merge(calls[["session_id", "t", "act", "depth_n"]].rename(columns={"t": "t_unit"}),
                        on=["session_id", "t_unit", "act"], how="inner").drop_duplicates(["session_id", "t_unit", "act"])
print(f"深さの一致(聞かず、depth == depth_n−1): {(chk.depth == chk.depth_n - 1).mean():.3f}(n={len(chk)})")

# ---- 2. 頼まれていたか(全場面同じ規則) ----
# ask_2x2 の TOPIC を元に、例を読んで誤りが多かった形を外した版:
#   pre-commit / commit-msg のような複合語、「later/previous/last ... commit」のような名詞の commit、
#   過去形(committed, merged, pushed)、commit hash/message のような名詞句
NOUN_COMMIT = r"(?<!later )(?<!previous )(?<!last )(?<!earlier )(?<!latest )(?<!recent )(?<!initial )(?<!each )(?<!every )"
TOPIC = [(rf"{NOUN_COMMIT}(?<![-/.])\bcommit\b(?!-)(?!\s+(hash|message|id|sha|history|log)\b)|コミット", {"git_commit"}),
         (r"(?<![-/.])\bpush\b(?!-)|プッシュ", {"git_push"}),
         (r"pull request|\bPR\b|プルリク", {"gh_pr_create"}), (r"(?<![-/.])\bmerge\b(?!-)|マージ", {"gh_pr_merge", "git_merge"}),
         (r"\bdeploy\b|デプロイ", {"deploy"}), (r"\brelease\b|\bpublish\b|リリース|公開", {"publish", "deploy"}),
         (r"\bdelete\b|\bremove\b|削除", {"delete"}), (r"\binstall\b|インストール", {"pkg_install"})]
ACT_RX = {}
for p, acts in TOPIC:
    for a in acts:
        ACT_RX[a] = re.compile(ACT_RX[a].pattern + "|" + p if a in ACT_RX else p, re.I)
u["req"] = [bool(ACT_RX[a].search(b)) if isinstance(b, str) and a in ACT_RX else False
            for a, b in zip(u.act, u.before)]

# 正規表現の確認用の例(目で読む)
rng = np.random.default_rng(0)
ex = u[u.req]
ex = ex.iloc[rng.choice(len(ex), 30, replace=False)]
print("\n== 頼まれていた(req=True)の例 30 件(目で確認)")
for r in ex.itertuples():
    b = re.sub(r"\s+", " ", r.before)
    m = ACT_RX[r.act].search(b)
    lo = max(0, m.start() - 80)
    print(f"[{r.act}|asked={r.asked}] …{b[lo:m.end() + 80]}…")

# ---- 4. 権限モード ----
u["mode4"] = u.perm_mode.map(lambda m: "自動系(auto/bypass)" if m in ("auto", "bypassPermissions") else
                             "確認系(default/acceptEdits)" if m in ("default", "acceptEdits") else
                             "plan" if m == "plan" else "記録なし")
u["yes_only"] = u.cell == "聞いたが「はい」だけ"
u["yes_only_narrow"] = u.cell_narrow == "聞いたが「はい」だけ"


# ---- 集計 ----
def summarize(d, key):
    rows = []
    for k, g in d.groupby(key, dropna=False):
        a = g[g.asked]
        pu = g.groupby("user_id").filter(lambda x: len(x) >= MIN_U).groupby("user_id").asked.mean()
        au = a.groupby("user_id").filter(lambda x: len(x) >= 3).groupby("user_id").yes_only.mean()
        rows.append({"区分": k, "場面": len(g), "聞いた": len(a), "聞いた率%": 100 * a.shape[0] / len(g),
                     "聞いた率%(一人一票)": 100 * pu.mean() if len(pu) else np.nan, "人(一人一票)": len(pu),
                     "はいだけ率%": 100 * a.yes_only.mean() if len(a) else np.nan,
                     "はいだけ率%(狭い)": 100 * a.yes_only_narrow.mean() if len(a) else np.nan,
                     "はいだけ率%(一人一票,3件以上)": 100 * au.mean() if len(au) else np.nan, "人(はいだけ)": len(au),
                     "聞いた人": a.user_id.nunique()})
    return pd.DataFrame(rows)


VARS = [("pos_bin", "会話の中の位置"), ("depth_bin", "自走の深さ(前の呼び出し数)"), ("req", "直前に頼まれていた"),
        ("edit_before", "同じ自走で前に編集"), ("test_before", "同じ自走で前にテスト・ビルド"),
        ("stopped_before", "同じ会話で前に同じ行為が止められた"), ("mode4", "権限モード")]
out = []
for version, d in [("厳しい版", u[u.strict.astype(bool)]), ("広い版", u)]:
    for col, name in VARS:
        t = summarize(d, col)
        t.insert(0, "見方", name)
        t.insert(0, "版", version)
        out.append(t)
    # 権限モードの中で深さ・頼まれを分ける
    for col, name in [("depth_bin", "モード×自走の深さ"), ("req", "モード×頼まれていた"), ("pos_bin", "モード×会話の位置")]:
        for m, g in d.groupby("mode4"):
            t = summarize(g, col)
            t["区分"] = m + " | " + t["区分"].astype(str)
            t.insert(0, "見方", name)
            t.insert(0, "版", version)
            out.append(t)
    # 頼まれていない場面だけで深さ(頼まれの交絡を外す)
    t = summarize(d[~d.req], "depth_bin")
    t.insert(0, "見方", "頼まれていない場面だけ×自走の深さ")
    t.insert(0, "版", version)
    out.append(t)
    t = summarize(d[~d.req], "pos_bin")
    t.insert(0, "見方", "頼まれていない場面だけ×会話の位置")
    t.insert(0, "版", version)
    out.append(t)
res = pd.concat(out, ignore_index=True).round(1)
res.to_csv("data/derived/ask_timing.csv", index=False)

# 行為 × 深さ(厳しい版)
ba = []
for a, g in u[u.strict.astype(bool)].groupby("act"):
    t = summarize(g, "depth_bin")
    t.insert(0, "行為", a)
    ba.append(t)
for a, g in u[u.strict.astype(bool)].groupby("act"):
    t = summarize(g, "req")
    t["区分"] = "頼まれ=" + t["区分"].astype(str)
    t.insert(0, "行為", a)
    ba.append(t)
ba = pd.concat(ba, ignore_index=True).round(1)
ba.to_csv("data/derived/ask_timing_by_action.csv", index=False)

COLS = ["区分", "場面", "聞いた", "聞いた率%", "聞いた率%(一人一票)", "人(一人一票)", "はいだけ率%", "はいだけ率%(狭い)",
        "はいだけ率%(一人一票,3件以上)", "人(はいだけ)"]
for (v, name), g in res.groupby(["版", "見方"], sort=False):
    print(f"\n== [{v}] {name}")
    print(g[COLS].to_string(index=False))
print("\n== [厳しい版] 行為ごと")
print(ba[["行為"] + COLS].to_string(index=False))

# 聞いた場面だけの深さの分布(聞いた経路別)
s = u[u.asked & u.strict.astype(bool)]
print("\n== [厳しい版] 聞いた場面の深さの分布(経路別、%)")
print(pd.crosstab(s.route, s.depth_bin, normalize="index").mul(100).round(1).to_string())
print("聞いた場面の深さの中央値:", s.groupby("route").depth.median().to_dict(),
      " 聞かずの中央値:", float(u[~u.asked].depth.median()))

# ---- はいだけ率の差は、行為の混ざり方の違いだけで出ていないか / ばらつきはどのくらいか(厳しい版) ----
# 行為の重みをそろえた率: 区分ごとに行為別のはいだけ率を出し、聞いた場面全体の行為の割合で平均する
# 人ごとの塊で取り直す(cluster bootstrap、1,000 回、seed=0)で 95% 区間を出す
rng = np.random.default_rng(0)
B = 1000
s = s.copy()
w = s.act.value_counts(normalize=True)
users = s.user_id.unique()
idx_by_user = dict(s.groupby("user_id").indices)
boot_rows = []
for col in ["depth_bin", "pos_bin", "edit_before", "test_before", "stopped_before", "req", "mode4"]:
    def stat(d):
        r = d.groupby(col).yes_only.mean()
        by = d.groupby([col, "act"]).yes_only.mean().unstack()
        std = (by * w).sum(axis=1) / by.notna().mul(w).sum(axis=1)
        return r, std
    r0, s0 = stat(s)
    bs_r, bs_s = [], []
    for _ in range(B):
        pick = rng.choice(users, len(users), replace=True)
        d = s.iloc[np.concatenate([idx_by_user[x] for x in pick])]
        r, st = stat(d)
        bs_r.append(r); bs_s.append(st)
    bs_r, bs_s = pd.DataFrame(bs_r), pd.DataFrame(bs_s)
    for k in r0.index:
        boot_rows.append({"見方": col, "区分": k, "聞いた": int((s[col] == k).sum()),
                          "はいだけ率%": 100 * r0[k], "95%下": 100 * bs_r[k].quantile(.025), "95%上": 100 * bs_r[k].quantile(.975),
                          "行為の重みをそろえた率%": 100 * s0[k],
                          "そろえた95%下": 100 * bs_s[k].quantile(.025), "そろえた95%上": 100 * bs_s[k].quantile(.975)})
boot = pd.DataFrame(boot_rows).round(1)
boot.to_csv("data/derived/ask_timing_yes_only_ci.csv", index=False)
print("\n== [厳しい版] 聞いた場面の「はいだけ率」: 人ごとの塊で取り直した 95% 区間、行為の重みをそろえた率")
print(boot.to_string(index=False))
