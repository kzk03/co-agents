"""YYY1 の別の説明を除く(主張 32「同じプロジェクトで慣れるにつれ、人は commit・push を手放す」)。

何をしたか:
  familiarity.py と同じ表を作る: humanmd_method.load() の t(セッション × 行為、happened のもの)に、セッションのリポジトリ
  (tool_calls_cond の repo_id の最頻、同数は名前順)、人×リポジトリの中のセッションの順番 k、人の通算のセッション番号 k_user を付け、
  始め = k ≤ 3、慣れた後 = k ≥ 10 の場面だけを使う。月 = セッション開始の暦の月。
  場面ごとに y(owned / self)を目的変数、late(慣れた後 = 1)を説明にした線形確率モデル。人×リポジトリの固定効果(組の中で中心化)+
  暦の月の固定効果(= familiarity.py の ZZZ1 の「基準」)に、次の別の説明の変数を 1 つずつ足して、late の係数がどう変わるかを見る。
  区間は人を単位にした bootstrap 2000 回(組の中で中心化した X'X・X'y を人ごとに足し、引いた回数で重みづけ。行ごとに seed 0 から)。
  始め・慣れた後の両方に場面がある人×リポジトリだけを使う(版ごとに場面を絞った後で数え直す)。
  (a) 作業の中身(セッション単位。数は log(1+x)):
      a1 大きさ: file_edit の呼び出し数、編集したファイルの数(file_edit の file_path の異なり数)、セッションの長さ(tool_calls の最初〜最後、時間)、
         ツール呼び出しの総数
      a2 種類: 最初の発話の長さ(conversations の role = user・turn_type = user_prompt の最初の 1 件の char_count)、
         ドキュメントだけの変更(編集したファイルがすべて .md/.mdx/.txt/.rst/.adoc か docs/ の下)、編集なし
      a3 commit の量: セッションに結びつく commit の数・追加+削除行(checkpoints.session_pks → checkpoint_pk → commits.parquet、
         commit_sha で重複を除いて total_additions + total_deletions)。commit の有無は self の判定(lib/self_commit.py)と同じ経路で
         決まるので、結果に近い変数(後で決まる変数)であることに注意。
      a = a1 + a2 + a3 全部
      a_first: 最初のセッション(k = 1)を除き、始め = 2〜3 回目にした上で a を全部入れる(立ち上げのセッションを除く)
  (b) モデル: セッションのモデル(conversations の role = assistant の model の最頻、NaN と <synthetic> を除く、同数は名前順。
      無いものは「不明」)の固定効果。
  (c) エージェントの側: c1 その行為のエージェントの呼び出し回数 attempt(log(1+x))と attempt > 0 のダミーを足す。
      c2 attempt > 0 の場面だけで(基準の変数のみ)。c3 目的変数を attempt > 0 にして、慣れた後にエージェントが試みる場面が増えるかを見る。
  (d) 人の通算の経験: log(k_user) を足す(d1)、k_user の区分(1〜10・11〜30・31〜100・101〜300・301〜)のダミーを足す(d2)。
      d1 では log(k_user) の係数(1 単位 = 通算の経験が e 倍)も出す。
  all: a + b + c1 + d1 をまとめて入れる。
  目的変数と行為: 計(6 行為)の owned、commit・push の owned と self。
使ったデータ: humanmd_method.load() の入力、data/derived/tool_calls_cond.parquet(repo_id・perm_mode・action・file_path・timestamp)、
  data/swe-chat/conversations.parquet(model・user_prompt の char_count)、data/swe-chat/checkpoints.parquet(session_pks)、
  data/swe-chat/commits.parquet(commit_sha・total_additions・total_deletions)。
出力: data/derived/familiarity_confounds.csv(列 variant, act, y, n, pairs, users, coef, lo, hi, extra(追加の係数があればその名前と値))
  data/derived/familiarity_confounds_cov.csv(始め・慣れた後での作業の中身の平均、人×リポジトリ 1 票)
再現: humanmd_method.py と同じ前提で(リポジトリ直下)
  docker compose run --rm -T app python analyses/method/familiarity_confounds.py
  (乱数は bootstrap だけ、行ごとに np.random.default_rng(0)。数分)
  あわせて c3(目的変数 = attempt > 0、a+b をそろえた版も)、c4(目的変数 = 頼まれた試み / 頼まれない試み。requested_v2 = 真の呼び出しの有無)、
  a+b+d1・a+b+d2(attempt を入れない全部入り)、self と attempt の重なり、組の中の late と log(k_user) の相関も出す。
結果(2026-12-04、慣れた後 − 始め、pt。基準 = 人×リポジトリ+月 の固定効果):
  基準: 計 owned −10.2 [−15.3, −4.4]、commit self −6.6 [−11.6, −1.8]、push self −8.5 [−14.4, −2.5]。
  始めのセッションは大きい(編集 22.7 対 17.9、ファイル 9.1 対 6.2、commit 5.4 対 3.5、最初の発話 1109 対 870 字。組の中央値の平均)。
  (a) 作業の中身を全部そろえる: 計 −7.5 [−12.1, −2.2]、commit self −5.7 [−10.5, −1.1]、push self −5.9 [−11.7, −0.3]。
      最初のセッションも除くと 計 −6.6 [−11.7, −1.1]、commit self −5.4、push self −7.6。→ 2〜3 割は作業の中身で説明されるが、残る。
  (b) モデルの固定効果: 計 −10.0 [−15.1, −4.5]、commit self −7.0、push self −9.0。→ ほぼ変わらない。
  (c) self と attempt > 0 はほとんど重ならない(self の場面で attempt > 0 は 0.4%・0.1%、self でない場面で 98%)。
      つまり場面は「人がやった」か「エージェントが試みた」のどちらかで、attempt をそろえる(c1: 計 −1.8 [−4.5, +0.9]、self ±0)のは
      「人がやらなかった」をそろえるのと同じで、別の説明の確かめにならない。慣れた後に試みが増える(c3: +8.9 [+3.5, +13.5]、a+b をそろえても +7.3)
      のは手放しの裏返し。増えたのは頼まれない試み(計 +6.6 [+2.4, +10.5]、commit +8.1)で、頼まれた試みは +2.3 [−2.2, +6.1]。
      attempt > 0 の場面だけ(c2)でも、人が止める・決める割合は push で −7.5 [−15.0, −0.3](commit −3.3 [−8.8, +1.9])と下がり、人の側の変化もある。
      エージェントが自分から先に動くようになったのか、人が自分でやるのをやめたので動くようになったのかは、このログでは分けられない。
  (d) 組の中の late と log(k_user) の相関は 0.75 で分けにくい。log(k_user) を足す: 計 −4.3 [−13.7, +4.7]、push owned −1.0 [−11.7, +9.6]、
      push self +0.8 [−9.8, +12.1] だが commit self は −7.7 [−14.1, −1.9] で残る(log(k_user) の係数 計 −3.0 [−6.5, +0.6]、push −5.2 [−10.1, −0.3])。
      区分のダミーにすると 計 −7.2 [−13.8, −0.9]、commit self −9.7、push self −6.6 [−14.2, +0.7]。
      a+b+d1: 計 −2.5 [−11.1, +6.1]、commit self −7.0 [−13.7, −1.2]。a+b+d2: 計 −5.4 [−11.8, +0.9]、commit self −9.3 [−16.1, −3.2]。
  まとめ: 作業の中身(a)・モデル(b)では消えない。push の手放しは、リポジトリの中の慣れと人の通算の経験を分けられない(d)。
  commit を自分でしなくなるのは、どの版でも残る(all の c1 入りを除く。c1 は上の理由で確かめにならない)。
"""
import sys

import duckdb
import numpy as np
import pandas as pd

sys.path.insert(0, "analyses/method")
from humanmd_method import load  # noqa: E402

B = 2000
con = duckdb.connect()
ses, t, v = load()

# ---- familiarity.py と同じ: リポジトリ・k・k_user ----
rp = con.sql("""with c as (select session_id, repo_id, count(*) n from 'data/derived/tool_calls_cond.parquet'
                where not is_entireio and repo_id is not null group by 1, 2)
                select session_id, repo_id from (select *, row_number() over (partition by session_id order by n desc, repo_id) r from c) where r = 1""").df()
ses = ses.merge(rp, on="session_id").sort_values(["user_id", "repo_id", "st", "session_id"], kind="stable")
ses["k"] = ses.groupby(["user_id", "repo_id"]).cumcount() + 1
ses = ses.sort_values(["user_id", "st", "session_id"], kind="stable")
ses["k_user"] = ses.groupby("user_id").cumcount() + 1
t = t.merge(ses[["session_id", "repo_id", "k", "k_user"]], on="session_id")
t["phase"] = np.where(t.k <= 3, "始め", np.where(t.k >= 10, "慣れた後", None))

# ---- セッションの作業の中身 ----
DOC = r"(?i)(\.(md|mdx|txt|rst|adoc)$)|(^|/)docs?/"
work = con.sql(f"""select session_id,
                     sum((action = 'file_edit')::int) n_edit,
                     count(distinct case when action = 'file_edit' then file_path end) n_files,
                     count(distinct case when action = 'file_edit' and not regexp_matches(coalesce(file_path, ''), '{DOC}') then file_path end) n_code_files,
                     count(*) n_calls,
                     epoch(max(timestamp) - min(timestamp)) / 3600.0 as "hours"
                   from 'data/derived/tool_calls_cond.parquet' where not is_entireio group by 1""").df()
work["no_edit"] = (work.n_edit == 0).astype(float)
work["doc_only"] = ((work.n_files > 0) & (work.n_code_files == 0)).astype(float)
fp = con.sql("""select session_id, char_count first_len from (
                  select session_id, char_count, row_number() over (partition by session_id order by timestamp, turn_number, turn_id) r
                  from 'data/swe-chat/conversations.parquet' where role = 'user' and turn_type = 'user_prompt') where r = 1""").df()
cm = con.sql("""with s as (select checkpoint_pk, unnest(from_json(session_pks, '["VARCHAR"]')) session_id
                           from 'data/swe-chat/checkpoints.parquet' where commit_count > 0),
                     c as (select checkpoint_pk, commit_sha, any_value(coalesce(total_additions, 0) + coalesce(total_deletions, 0)) lines
                           from 'data/swe-chat/commits.parquet' group by 1, 2),
                     sc as (select distinct s.session_id, c.commit_sha, c.lines from s join c using (checkpoint_pk))
                select session_id, count(distinct commit_sha) n_commits, sum(lines) n_lines from
                  (select session_id, commit_sha, max(lines) lines from sc group by 1, 2) group by 1""").df()
md = con.sql("""with c as (select session_id, model, count(*) n from 'data/swe-chat/conversations.parquet'
                where role = 'assistant' and model is not null and model <> '<synthetic>' group by 1, 2)
                select session_id, model from (select *, row_number() over (partition by session_id order by n desc, model) r from c) where r = 1""").df()
W = work.merge(fp, on="session_id", how="left").merge(cm, on="session_id", how="left").merge(md, on="session_id", how="left")
W["first_missing"] = W.first_len.isna().astype(float)
for c in ["first_len", "n_commits", "n_lines"]:
    W[c] = W[c].fillna(0)
W["model"] = W.model.fillna("不明")
for c in ["n_edit", "n_files", "n_calls", "hours", "first_len", "n_commits", "n_lines"]:
    W["l_" + c] = np.log1p(W[c].clip(lower=0))

tt = t[t.phase.notna()].merge(W, on="session_id", how="left")
tt["month"] = pd.to_datetime(tt.st, utc=True).dt.strftime("%Y-%m")
tt["late"] = (tt.phase == "慣れた後").astype(float)
tt["pair"] = tt.user_id + "|" + tt.repo_id
tt["l_attempt"] = np.log1p(tt.attempt)
tt["any_attempt"] = (tt.attempt > 0).astype(float)
tt["req_attempt"] = ((tt.attempt > 0) & tt.req).astype(float)
tt["unreq_attempt"] = ((tt.attempt > 0) & ~tt.req).astype(float)
tt["l_kuser"] = np.log(tt.k_user)
tt["kuser_bin"] = pd.cut(tt.k_user, [0, 10, 30, 100, 300, np.inf], labels=["1-10", "11-30", "31-100", "101-300", "301-"]).astype(str)
print("欠け(場面):", tt[["l_n_edit", "l_hours", "model"]].isna().sum().to_dict(), flush=True)
tt = tt[tt.l_n_edit.notna()].copy()
tt["l_hours"] = tt.l_hours.fillna(0)

A1 = ["l_n_edit", "l_n_files", "l_hours", "l_n_calls"]
A2 = ["l_first_len", "first_missing", "doc_only", "no_edit"]
A3 = ["l_n_commits", "l_n_lines"]
C1 = ["l_attempt", "any_attempt"]
D1 = ["l_kuser"]


def fe_parts(d, y, num=(), cats=("month",)):
    """familiarity.py の fe_parts を一般化: late + 数の変数 + カテゴリのダミー。組の中で中心化して人ごとの X'X・X'y を返す。"""
    X = pd.DataFrame({"late": d.late.values})
    for c in num:
        X[c] = d[c].values
    for c in cats:
        X = pd.concat([X, pd.get_dummies(d[c].values, prefix=c, drop_first=True, dtype=float)], axis=1)
    X = X.loc[:, X.std() > 0] if len(X.columns) > 1 else X
    Z = pd.concat([X, pd.Series(d[y].astype(float).values, name="_y")], axis=1)
    Z = Z - Z.groupby(d.pair.values).transform("mean")
    Z = Z.loc[:, (Z.abs().sum() > 1e-12) | (Z.columns == "_y")]
    cols = [c for c in Z.columns if c != "_y"]
    Xm, ym = Z[cols].to_numpy(), Z["_y"].to_numpy()
    us = np.sort(d.user_id.unique())
    uid = d.user_id.to_numpy()
    xtx = np.stack([Xm[uid == u].T @ Xm[uid == u] for u in us])
    xty = np.stack([Xm[uid == u].T @ ym[uid == u] for u in us])
    return xtx, xty, cols


def solve(xtx, xty, w):
    return np.linalg.lstsq(np.tensordot(w, xtx, 1), np.tensordot(w, xty, 1), rcond=None)[0]


VARIANTS = [
    ("基準(人×リポジトリ+月)", {}, None),
    ("a1 大きさ(編集数・ファイル数・長さ・呼び出し数)", dict(num=A1), None),
    ("a2 種類(最初の発話の長さ・ドキュメントだけ・編集なし)", dict(num=A2), None),
    ("a3 commit の量(数・行)", dict(num=A3), None),
    ("a 作業の中身 全部", dict(num=A1 + A2 + A3), None),
    ("a 全部+最初のセッションを除く", dict(num=A1 + A2 + A3), "k>=2"),
    ("b モデルの固定効果", dict(cats=("month", "model")), None),
    ("c1 attempt(回数・有無)をそろえる", dict(num=C1), None),
    ("c2 attempt > 0 の場面だけ", {}, "attempt>0"),
    ("d1 人の通算の経験 log(k_user)", dict(num=D1), None),
    ("d2 人の通算の経験 区分ダミー", dict(cats=("month", "kuser_bin")), None),
    ("a+b+d1(attempt を入れない)", dict(num=A1 + A2 + A3 + D1, cats=("month", "model")), None),
    ("a+b+d2(attempt を入れない)", dict(num=A1 + A2 + A3, cats=("month", "model", "kuser_bin")), None),
    ("all a+b+c1+d1", dict(num=A1 + A2 + A3 + C1 + D1, cats=("month", "model")), None),
]
CELLS = [("計", "owned"), ("commit", "owned"), ("commit", "self"), ("push", "owned"), ("push", "self")]

rows = []


def run(name, spec, filt, act, y, extra_names=()):
    d = tt if act == "計" else tt[tt.A == act]
    if filt == "k>=2":
        d = d[d.k >= 2]
    elif filt == "attempt>0":
        d = d[d.attempt > 0]
    ok = d.groupby("pair").late.agg(lambda s: s.nunique() == 2)
    d = d[d.pair.map(ok)].reset_index(drop=True)
    xtx, xty, cols = fe_parts(d, y, spec.get("num", ()), spec.get("cats", ("month",)))
    nu = len(xtx)
    b = solve(xtx, xty, np.ones(nu))
    rng = np.random.default_rng(0)
    bs = np.array([solve(xtx, xty, np.bincount(rng.integers(0, nu, nu), minlength=nu).astype(float)) for _ in range(B)])
    ex = []
    for e in extra_names:
        j = cols.index(e)
        ex.append(f"{e}={b[j] * 100:+.1f}[{np.percentile(bs[:, j], 2.5) * 100:+.1f},{np.percentile(bs[:, j], 97.5) * 100:+.1f}]")
    rows.append(dict(variant=name, act=act, y=y, n=len(d), pairs=d.pair.nunique(), users=nu, coef=b[0] * 100,
                     lo=np.percentile(bs[:, 0], 2.5) * 100, hi=np.percentile(bs[:, 0], 97.5) * 100, extra=";".join(ex)))
    r = rows[-1]
    print(f"{name:<40s} {act:<6s} {y:<5s} n={r['n']:5d} 組={r['pairs']:3d} 人={nu:3d}  {r['coef']:+5.1f} [{r['lo']:+5.1f}, {r['hi']:+5.1f}] {r['extra']}", flush=True)


for name, spec, filt in VARIANTS:
    for act, y in CELLS:
        extra = ("l_kuser",) if name.startswith("d1") else ()
        run(name, spec, filt, act, y, extra)
# c3: 慣れた後にエージェントが試みる場面が増えるか(目的変数 = attempt > 0、基準の変数)
for act in ["計", "commit", "push"]:
    run("c3 目的変数 = attempt > 0(エージェントが試みた)", {}, None, act, "any_attempt")
    run("c3 目的変数 = attempt > 0、a+b をそろえる", dict(num=A1 + A2 + A3, cats=("month", "model")), None, act, "any_attempt")
# c4: 増えた試みは人が頼んだもの(requested_v2 が真の呼び出しがある)か、頼まれずに(エージェントから / 前からの指示で)か
for act in ["計", "commit", "push"]:
    for y in ["req_attempt", "unreq_attempt"]:
        run(f"c4 目的変数 = {'頼まれた' if y == 'req_attempt' else '頼まれない'}試み", {}, None, act, y)

# c の確かめ: self(人が自分でやった)と attempt > 0 はどれだけ重なるか(重ならなければ attempt をそろえることは「人がやらなかった」をそろえるのと同じ)
for act in ["commit", "push"]:
    d = tt[tt.A == act]
    print(f"[c の重なり] {act}: self の場面で attempt > 0 {(d[d.self].attempt > 0).mean() * 100:.1f}%、self でない場面で attempt > 0 {(d[~d.self].attempt > 0).mean() * 100:.1f}%", flush=True)
# d の確かめ: 組の中で中心化した late と log(k_user) の相関(高いと d1 の区間が広がる)
for act in ["計", "commit", "push"]:
    d = tt if act == "計" else tt[tt.A == act]
    ok = d.groupby("pair").late.agg(lambda s: s.nunique() == 2)
    d = d[d.pair.map(ok)]
    z = d[["late", "l_kuser"]] - d.groupby("pair")[["late", "l_kuser"]].transform("mean")
    print(f"[d の共線] {act}: 組の中の late と log(k_user) の相関 {np.corrcoef(z.late, z.l_kuser)[0, 1]:.2f}", flush=True)

R = pd.DataFrame(rows)
R.to_csv("data/derived/familiarity_confounds.csv", index=False)

# ---- 始め・慣れた後での作業の中身の平均(人×リポジトリ 1 票、セッション単位。計の場面を持つ組だけ) ----
sv = tt.drop_duplicates("session_id")
ok = sv.groupby("pair").late.agg(lambda s: s.nunique() == 2)
sv = sv[sv.pair.map(ok)]
cov = ["n_edit", "n_files", "hours", "n_calls", "first_len", "doc_only", "no_edit", "n_commits", "n_lines"]
med = sv.groupby(["pair", "phase"])[cov].median().groupby("phase").mean().T
med.columns = [f"{c}(組の中央値の平均)" for c in med.columns]
mod = (sv.assign(m=sv.model).groupby("phase").m.value_counts(normalize=True).unstack(0).fillna(0) * 100).round(1)
med.to_csv("data/derived/familiarity_confounds_cov.csv")
pd.set_option("display.width", 220)
print("\n作業の中身(セッション、人×リポジトリの中央値を組で平均):")
print(med.round(2).to_string())
print("\nモデルの内訳(セッションの %):")
print(mod.head(12).to_string())
