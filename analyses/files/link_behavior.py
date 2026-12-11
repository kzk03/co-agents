"""RRR4-2: ファイルの重要さ(file_importance.py)と人の振る舞いを、同じ人の中(できれば同じセッションの中)で結ぶ。

何をするか(どれも関連の記述。原因は言わない)
  共通の比べ: 「重要の束(CI・DB・依存・ビルド・設定・インフラ・認証・セキュリティ)対 普通の束(ソース・テスト・文書)」、
    「重要の各種類 対 ソース」、「ホットスポット 対 そうでない(履歴のあるリポジトリのファイルだけ)」、参考に「エージェント設定 対 ソース」。
    層の中の差 = 層ごとの率の差を重み n1*n0/(n1+n0) で平均(practice_vs_debt.py と同じ)。層 = 人(主)/ セッション / commit。
    素 = 層を作らない率の差。区間は人を単位の bootstrap 2000 回(比べごとに numpy default_rng(0))の 2.5・97.5 百分位。
    MDE = 2.8 × bootstrap の標準偏差(検出力 80%・両側 5%)、相対 MDE = MDE / もとの率(層の重みでの普通側の率)。
    n_people = 両側を持つ層のある人の数。
  (a) 止め: 編集の呼び出し 1 回を単位に
      画面: screen_infer.parquet の screen_expected=True(default モードで画面が出るはずの編集)の呼び出し。止め = outcome='rejected'。
      auto 系: perm_mode が auto・bypassPermissions・dontAsk・acceptEdits(acceptEdits の編集は画面が出ない)。止め = turn_interrupts の
        中断の直前の呼び出し(t_call)がこの呼び出し(同じ session_id・turn_number)。
      モード不明(perm_mode が空。ログに権限モードが無い古い版。画面の有無が分からない): 止め = rejected か 直後の中断(参考)。
  (b) 止めの後の種類: veto_labels.parquet の action='file_edit' で label_k3 が 直させた / やめさせた のもの(tool_call_id で種類を付ける)。
      率 = 直させた /(直させた + やめさせた)。
  (c) 人が自分で書いたファイル: file_attr.parquet(commits.file_attribution)で、エージェントが書いたファイル(agent_only・mixed)が 1 つ以上ある
      commit の各ファイル。人だけ = attr='human_only'。生成物(self_files.py の GEN の写し: lockfile・dist・build・画像など)を除き、
      さらに同じ checkpoint のセッションでエージェントが Bash のコマンドにそのファイル名(basename、4 文字以上)を書いていた行は
      「コマンドで作った・変えた疑い」として除く。種類は commit のパスに file_kind を当て、ホットスポットは commit の時刻より前の履歴で数える。
      層 = 人 / commit(同じ commit の中で、重要なファイルは人だけになりやすいか)。
  (d) 後の手戻り: file_rework_items.parquet(file_rework.py)の足した行。add_call(= tool_call_id)で編集の呼び出しに結び、種類・ホットスポットを付ける。
      セッションの終わりまで生き残った行(kind が 手戻り・生きている・14日より後・並行のセッション。その場の書き直し・移動は除く)のうち
      手戻り(別の後のセッションが 14 日以内に消した)の割合(行)。観測窓: セッションの終わり + 14 日 ≤ 2026-09-04。
      加えて、同じセッションでそのファイルへの編集が止められた(rejected か直後の中断)ファイル × セッションの行と、止められなかった行の比べ
      (同じ人・同じ束の中)。記述のみ(file_rework_validity.py で正の対照に失敗した印であることに注意)。
使ったデータ
  data/derived/file_importance_calls.parquet(file_importance.py)、screen_infer.parquet、turn_interrupts.parquet、veto_labels.parquet、
  file_attr.parquet、file_rework_items.parquet、file_git_history.parquet、data/swe-chat/conversations.parquet(Bash のコマンドと checkpoint_pk)
出力
  data/derived/file_importance_links.csv     部分 × 比べ × 層 ごとの n・率・差・区間・MDE・人数
  data/derived/file_importance_attr_examples.csv  (c) の人だけ(重要の束)の例(読んで確かめるため)
再現
  docker compose run --rm -T app python analyses/files/link_behavior.py(file_importance.py の後。約 1.5 分)
結果(2026-12-08。差は百分率ポイント、[ ] は人を単位の bootstrap 95%)
  (a) 止め。画面の出るはずの編集(default)は 6,884 回・119 人で、拒否 88 回は 26 人だけ。重要 対 普通 同じ人の中 +1.30 [+0.05, +3.22]
      (3.0% 対 1.1%、両側を持つ 57 人、MDE 2.25)、同じセッションの中 +0.71 [−0.94, +3.03]。auto 系の直後の中断は 60,040 回で 68 回しかなく何も言えない。
      全モード(拒否か直後の中断)で 重要 対 普通 同じ人の中 +0.22 [+0.09, +0.38](0.52% 対 0.23%、371 人、MDE 0.21)、同じセッションの中
      +0.13 [+0.01, +0.32]。種類別: 依存・ビルド +0.22 [+0.06, +0.41]、DB +0.99 [−0.07, +2.83](13 回)、CI +0.20 [−0.01, +0.47]、
      設定 +0.15 [−0.02, +0.38]、認証 −0.09 [−0.24, +0.05]。テストはソースより止められにくい −0.10 [−0.16, −0.04](セッションの中 −0.07)。
      ホットスポット 対 そうでない +0.04 [−0.01, +0.10](セッションの中 0.00)= 履歴の中心さでは差が無い。
  (b) 止めの後の種類: 重要 46 件・普通 167 件、両側を持つ人 15 人。直させた の割合 43% 対 57%、同じ人の中 −2.0 [−26, +20]、MDE 33 → 決められない。
  (c) file_attr の human_only を読むと(audit_samples/file_importance_attr_2026-12-08.csv、重要の束 20 件)人が書いたと言えるもの 0、
      エージェント・コマンドとみられる 7、PR の squash など分からない 10、ありうる 3 → 「人が自分で書いたファイル」の印として使えない。
      参考の数字: 同じ commit の中で 重要 対 普通 −0.4 [−3.6, +2.7](MDE 4.5)。
  (d) 後の手戻り(行の割合、もとの率 2.6%): 重要 対 普通 同じ人の中 +0.53 [−0.20, +1.20](MDE 0.99)、セッションの中 +0.20 [−0.47, +0.79]。
      テストはソースより手戻りが少ない −1.34 [−1.79, −0.88]。ホットスポット +0.73 [−0.16, +1.86](セッションの中 +1.05 [+0.25, +2.23])。
      止めたファイル × セッション(320、113 人)は後の手戻りが多い: 行 +5.1 [+2.1, +8.7]、受けた +9.4 [+4.5, +14.8](普通の束で同じ、
      重要の束は 40 人で −/+ 決まらない)。止めた場所は作業の途中で揺れているファイルでもあるので、止めの働きとは読めない(記述のみ)。
"""
import re
import sys

import duckdb
import numpy as np
import pandas as pd

sys.path.insert(0, "analyses/files")
from file_importance import load_paths, prior_metrics, to_rel  # noqa: E402
from file_kind import IMPORTANT, group, kind  # noqa: E402

B = 2000
OUT = []


def strat(df, label, xcol, ycol, scol, pcol="user_id", ncol=None, part=""):
    """df: x(0/1)、y(和)、n(件数。None なら 1)、層 scol、人 pcol。差は百分率ポイント。"""
    d = df[[pcol, xcol, ycol] + ([ncol] if ncol else [])].copy()
    d["_s"] = df[scol].values
    d["_n"] = d[ncol] if ncol else 1
    lab_s = scol
    scol = "_s"
    g = d.groupby([pcol, scol, xcol]).agg(n=("_n", "sum"), s=(ycol, "sum")).reset_index()
    w = g.pivot_table(index=[pcol, scol], columns=xcol, values=["n", "s"], fill_value=0)
    w.columns = [f"{a}{int(b)}" for a, b in w.columns]
    for c in ["n0", "n1", "s0", "s1"]:
        if c not in w:
            w[c] = 0
    w = w.reset_index()
    # 素(人ごとの和)
    pp = w.groupby(pcol)[["n0", "n1", "s0", "s1"]].sum()
    both = w[(w.n0 > 0) & (w.n1 > 0)].copy()
    both["w"] = both.n1 * both.n0 / (both.n1 + both.n0)
    both["d"] = both.w * (both.s1 / both.n1 - both.s0 / both.n0)
    both["b"] = both.w * both.s0 / both.n0
    per = both.groupby(pcol)[["w", "d", "b"]].sum().reindex(pp.index, fill_value=0)
    P = len(pp)
    rng = np.random.default_rng(0)
    raw_b, st_b = [], []
    A = pp.values
    Wd = per.values
    for _ in range(B):
        c = np.bincount(rng.integers(0, P, P), minlength=P).astype(float)
        sm = c @ A
        raw_b.append(100 * (sm[3] / sm[1] - sm[2] / sm[0]) if sm[1] > 0 and sm[0] > 0 else np.nan)
        sw = c @ Wd
        st_b.append(100 * sw[1] / sw[0] if sw[0] > 0 else np.nan)
    tot = A.sum(0)
    raw = 100 * (tot[3] / tot[1] - tot[2] / tot[0]) if tot[1] > 0 and tot[0] > 0 else np.nan
    sw = Wd.sum(0)
    for name, est, bs, base in [("素", raw, raw_b, 100 * tot[2] / tot[0] if tot[0] else np.nan),
                                (f"層={lab_s}", 100 * sw[1] / sw[0] if sw[0] > 0 else np.nan, st_b,
                                 100 * sw[2] / sw[0] if sw[0] > 0 else np.nan)]:
        bs = np.array(bs, float)
        bs = bs[~np.isnan(bs)]
        sd = bs.std() if len(bs) > 10 else np.nan
        OUT.append({"部分": part, "比べ": label, "比べ方": name, "n1": int(tot[1]), "y1": float(tot[3]), "n0": int(tot[0]),
                    "y0": float(tot[2]), "率1%": round(100 * tot[3] / tot[1], 3) if tot[1] else np.nan,
                    "率0%": round(100 * tot[2] / tot[0], 3) if tot[0] else np.nan,
                    "もとの率%": round(base, 3), "差pt": round(est, 3),
                    "下": round(np.percentile(bs, 2.5), 3) if len(bs) > 10 else np.nan,
                    "上": round(np.percentile(bs, 97.5), 3) if len(bs) > 10 else np.nan,
                    "MDEpt": round(2.8 * sd, 3), "相対MDE": round(2.8 * sd / base, 2) if base and base > 0 else np.nan,
                    "人(全体)": P, "人(両側)": int((per.w > 0).sum()) if name != "素" else int(((pp.n0 > 0) & (pp.n1 > 0)).sum()),
                    "層(両側)": len(both) if name != "素" else np.nan})
    r = OUT[-1]
    print(f"  {part} {label} [{r['比べ方']}] 率1 {r['率1%']} 率0 {r['率0%']} 差 {r['差pt']} [{r['下']}, {r['上']}] MDE {r['MDEpt']} "
          f"人 {r['人(両側)']} (n1 {r['n1']} y1 {r['y1']:.0f} / n0 {r['n0']} y0 {r['y0']:.0f})")


def contrasts(df, part, ycol, scols, ncol=None):
    df = df.copy()
    sets = [("重要 対 普通", df.grp == "重要", df.grp == "普通")]
    for k in IMPORTANT:
        sets.append((f"{k} 対 ソース", df.kind == k, df.kind == "ソース"))
    sets.append(("エージェント設定 対 ソース", df.kind == "エージェント設定", df.kind == "ソース"))
    sets.append(("テスト 対 ソース", df.kind == "テスト", df.kind == "ソース"))
    if "hotspot" in df:
        hh = df.hotspot.notna()
        sets.append(("ホットスポット 対 そうでない", hh & (df.hotspot == True), hh & (df.hotspot == False)))  # noqa: E712
        sets.append(("ホットスポット 対 そうでない(ソースのみ)", hh & (df.hotspot == True) & (df.kind == "ソース"),
                     hh & (df.hotspot == False) & (df.kind == "ソース")))
    for lab, a, b in sets:
        sub = df[a | b].copy()
        sub["x"] = a[a | b].astype(int)
        if sub.x.sum() == 0 or (1 - sub.x).sum() == 0:
            continue
        for s in scols:
            strat(sub, lab, "x", ycol, s, ncol=ncol, part=part)


con = duckdb.connect()
calls = pd.read_parquet("data/derived/file_importance_calls.parquet")
calls = calls[calls.user_id.notna()].reset_index(drop=True)
# 直後の中断
ti = con.sql("select session_id, t_call::bigint turn_number, 1 intr from 'data/derived/turn_interrupts.parquet' "
             "where t_call is not null group by all").df()
calls = calls.merge(ti, on=["session_id", "turn_number"], how="left")
calls["intr"] = calls.intr.fillna(0).astype(int)
sc = con.sql("select session_id, turn_number, tool_name, bool_or(screen_expected) scr from 'data/derived/screen_infer.parquet' "
             "group by all").df()
calls = calls.merge(sc, on=["session_id", "turn_number", "tool_name"], how="left")
calls["rej"] = (calls.outcome == "rejected").astype(int)
calls["stop"] = ((calls.rej == 1) | (calls.intr == 1)).astype(int)

print("== (a) 止め")
print(calls.groupby(calls.perm_mode.fillna("不明")).agg(n=("rej", "size"), rej=("rej", "sum"), intr=("intr", "sum"),
                                                         人=("user_id", "nunique")).to_string())
scr = calls[calls.scr == True]  # noqa: E712
print(f"画面の出るはずの編集 {len(scr)}(人 {scr.user_id.nunique()}、拒否 {scr.rej.sum()}、拒否のある人 {scr[scr.rej == 1].user_id.nunique()})")
contrasts(scr, "a 画面: 拒否", "rej", ["user_id", "session_id"])
au = calls[calls.perm_mode.isin(["auto", "bypassPermissions", "dontAsk", "acceptEdits"])]
print(f"auto 系の編集 {len(au)}(人 {au.user_id.nunique()}、中断 {au.intr.sum()})")
contrasts(au, "a auto系: 直後の中断", "intr", ["user_id", "session_id"])
un = calls[calls.perm_mode.isna()]
print(f"モード不明の編集 {len(un)}(人 {un.user_id.nunique()}、拒否 {un.rej.sum()}、中断 {un.intr.sum()})")
contrasts(un, "a モード不明: 拒否か中断", "stop", ["user_id", "session_id"])
contrasts(calls, "a 全モード: 拒否か中断", "stop", ["user_id", "session_id"])
# 止めの率を種類ごとに(参考)
kt = calls.groupby("kind").agg(編集=("stop", "size"), 止め=("stop", "sum"), 拒否=("rej", "sum"), 中断=("intr", "sum"),
                               人=("user_id", "nunique"))
kt["止め‰"] = (1000 * kt.止め / kt.編集).round(2)
print(kt.sort_values("編集", ascending=False).to_string())
for k, r in kt.iterrows():
    OUT.append({"部分": "a 種類ごとの止め(全モード)", "比べ": k, "比べ方": "記述", "n1": r.編集, "y1": r.止め, "率1%": round(100 * r.止め / r.編集, 3),
                "人(全体)": r.人})

print("== (b) 止めの後の種類")
v = con.sql("select tool_call_id, user_id, session_id, label_k3 from 'data/derived/veto_labels.parquet' "
            "where action = 'file_edit' and label_k3 in ('直させた', 'やめさせた')").df()
v = v.merge(calls[["tool_call_id", "kind", "grp", "hotspot"]].drop_duplicates("tool_call_id"), on="tool_call_id", how="inner")
v["fix"] = (v.label_k3 == "直させた").astype(int)
print(v.groupby("kind").agg(n=("fix", "size"), 直させた=("fix", "mean"), 人=("user_id", "nunique")).to_string())
contrasts(v, "b 止めの後: 直させた の割合", "fix", ["user_id"])

print("== (c) 人が自分で書いたファイル")
ps = load_paths(con)
GEN = (r"(?i)(\.lock|-lock\.json|-lock\.yaml|\.sum|\.min\.(js|css)|\.map|\.snap|\.pyc|/dist/|/build/|node_modules/|"
       r"\.(png|jpe?g|gif|ico|svg|pdf|woff2?|ttf))$|/dist/|/build/|node_modules/|__pycache__")
fa = con.sql(f"""with a as (select * from 'data/derived/file_attr.parquet' where attr is not null and not regexp_matches(path, '{GEN}')
                              and repo_id not ilike '%entireio/cli%'),
                     w as (select distinct commit_sha from a where attr in ('agent_only', 'mixed'))
                 select a.* from a join w using (commit_sha)""").df()
fa = fa[fa.user_id.notna()].reset_index(drop=True)
fa["kind"] = fa.path.map(kind)
fa["grp"] = fa.kind.map(group)
fa["human"] = (fa.attr == "human_only").astype(int)
# エージェントの Bash がそのファイル名に触れた疑い
cps = tuple(sorted(fa.checkpoint_pk.dropna().unique()))
con.register("cp_df", pd.DataFrame({"checkpoint_pk": list(cps)}))
bc = con.sql("""select c.checkpoint_pk, string_agg(c.command, ' ' order by c.turn_number) cmd
                from 'data/swe-chat/conversations.parquet' c join cp_df using (checkpoint_pk)
                where c.agent = 'Claude Code' and c.turn_type = 'tool_use' and c.tool_name = 'Bash' and c.command is not null
                group by 1""").df()
cmd = dict(zip(bc.checkpoint_pk, bc.cmd))
base = fa.path.str.split("/").str[-1]
fa["bash_touch"] = [isinstance(c, str) and len(b) >= 4 and b in cmd.get(c, "") for c, b in zip(fa.checkpoint_pk, base)]
n_before = len(fa)
print(f"エージェントが働いた commit のファイル {n_before}(commit {fa.commit_sha.nunique()}、人 {fa.user_id.nunique()})、"
      f"人だけ {fa.human.mean():.1%}、そのうち Bash で触れた疑い {fa[fa.human == 1].bash_touch.mean():.1%}")
fa = fa[~((fa.human == 1) & fa.bash_touch)].reset_index(drop=True)
# ホットスポット(commit の時刻より前の履歴)
u = fa[["repo_id", "path", "commit_date"]].drop_duplicates().rename(columns={"path": "rel", "commit_date": "st"}).reset_index(drop=True)
u["uid"] = np.arange(len(u))
con.register("ua_df", u)
con.sql("create or replace table ua as select * from ua_df")
m = prior_metrics(con, "ua")
u = u.merge(m[["uid", "hotspot", "n_prior"]], on="uid")
fa = fa.merge(u.rename(columns={"rel": "path", "st": "commit_date"}).drop(columns="uid"), on=["repo_id", "path", "commit_date"], how="left")
fa.loc[~fa.repo_id.isin(ps.keys()), "hotspot"] = np.nan
kt = fa.groupby("kind").agg(ファイル=("human", "size"), 人だけ=("human", "mean"), 人=("user_id", "nunique"))
print(kt.round(3).to_string())
for k, r in kt.iterrows():
    OUT.append({"部分": "c 種類ごとの人だけ", "比べ": k, "比べ方": "記述", "n1": r.ファイル, "率1%": round(100 * r.人だけ, 2), "人(全体)": r.人})
contrasts(fa, "c 人だけで書いたファイル", "human", ["user_id", "commit_sha"])
ex = fa[(fa.human == 1) & (fa.grp == "重要")].sort_values(["commit_sha", "path"]).sample(20, random_state=0)
msg = con.sql("select commit_sha, any_value(left(commit_message, 200)) msg, any_value(numstat) numstat from 'data/swe-chat/commits.parquet' "
              "group by 1").df()
ex = ex.merge(msg, on="commit_sha", how="left")
ex["numstat_file"] = [next((ln for ln in str(ns).split("\n") if p in ln), "")[:120] for ns, p in zip(ex.numstat, ex.path)]
ex[["commit_sha", "user_id", "repo_id", "path", "kind", "msg", "numstat_file"]].to_csv(
    "data/derived/file_importance_attr_examples.csv", index=False)

print("== (d) 後の手戻り")
it = con.sql("""select key, session_id, user_id, add_call, kind k, en, (kind = '手戻り')::int rw
                from 'data/derived/file_rework_items.parquet'
                where kind in ('手戻り', '生きている', '14日より後', '並行のセッション')
                  and en + interval 14 day <= timestamp '2026-09-04'""").df()
it = it.merge(calls[["tool_call_id", "rel", "kind", "grp", "hotspot"]].drop_duplicates("tool_call_id")
              .rename(columns={"tool_call_id": "add_call"}), on="add_call", how="inner")
fs = calls.groupby(["session_id", "rel"]).stop.max().rename("stopped").reset_index()
it = it.merge(fs, on=["session_id", "rel"], how="left")
# ファイル × セッションに束ねる
g = it.groupby(["user_id", "session_id", "rel", "kind", "grp"], dropna=False).agg(
    lines=("rw", "size"), rw=("rw", "sum"), hotspot=("hotspot", "max"), stopped=("stopped", "max")).reset_index()
g["any"] = (g.rw > 0).astype(int)
print(f"生き残った行 {len(it)}(手戻り {it.rw.sum()})、ファイル × セッション {len(g)}、人 {g.user_id.nunique()}")
kt = g.groupby("kind").agg(ファイルxセッション=("lines", "size"), 行=("lines", "sum"), 手戻り行=("rw", "sum"), 人=("user_id", "nunique"))
kt["行の手戻り%"] = (100 * kt.手戻り行 / kt.行).round(2)
print(kt.to_string())
for k, r in kt.iterrows():
    OUT.append({"部分": "d 種類ごとの手戻り(行)", "比べ": k, "比べ方": "記述", "n1": r.行, "y1": r.手戻り行, "率1%": r["行の手戻り%"],
                "人(全体)": r.人})
contrasts(g, "d 手戻り(行の割合)", "rw", ["user_id", "session_id"], ncol="lines")
contrasts(g, "d 手戻りを受けた(ファイル×セッション)", "any", ["user_id"])
g["x"] = g.stopped.fillna(0).astype(int)
print(f"止めのあったファイル × セッション {g.x.sum()}(人 {g[g.x == 1].user_id.nunique()})")
for lab, sub in [("全体", g), ("重要", g[g.grp == "重要"]), ("普通", g[g.grp == "普通"])]:
    if sub.x.sum() > 0:
        strat(sub, f"止めたファイル 対 止めていない({lab})", "x", "rw", "user_id", ncol="lines", part="d 手戻り(行の割合)")
        strat(sub, f"止めたファイル 対 止めていない({lab})", "x", "any", "user_id", part="d 手戻りを受けた")

out = pd.DataFrame(OUT)
out.to_csv("data/derived/file_importance_links.csv", index=False)
print("書いた data/derived/file_importance_links.csv", len(out))
