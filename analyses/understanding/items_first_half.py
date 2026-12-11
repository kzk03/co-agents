"""QQQ1-4: ユーザー別・リポジトリ別に、セッションの前半だけから「<場所>: 人が理解してから」という項目を作れるかを見る。
後半で同じ場所に同じ種類の印(理解要求 / 人の手直し)がまた出るかで確かめる。

何をしたか
  1. 印(evidence)を 2 種類集める。
       理解要求  comprehension.py の (a)(data/derived/comprehension_requests.parquet の is_a)。場所 = 対象の編集窓のファイルの dir2。
       mixed内容変更(参考) rework_mixed.py の「内容の変更」の mixed。場所 = コミットの相対パスの dir2。
                 ※ 20 例を読んだ結果、人の手直しと言えるのは 2〜3 件(エージェントの別セッションの続き・整形・匿名化が大半)。
                   人の手直しの印としては使えないので、比較の参考としてだけ出す。
     dir2 = 相対パスの 2 段目まで(直下のファイルは (root)、1 段だけなら 1 段目)。種類 = file_key。
  2. 前半・後半: ユーザー×リポジトリごとに Claude Code セッション(sessions.created_at)を時刻順に並べ、中央の時刻より前を前半とする。
     手直しはコミット時刻(commits.commit_date)で同じ境目に分ける。
  3. 項目のルール(決め打ち): 前半で同じ場所(dir2)に thr(=2。理解要求は 1 も試す)以上の別のセッション/コミットから印がある → 「<dir2>: 人が理解してから」。
     (場所でなく種類でも同じことをする: 「<種類>: 人が理解してから」)
  4. 後半での確認: 項目の場所が後半にも編集されたとき、後半にもその場所で印が出たか(再現率)。
     比べる基準: 前半に項目がない場所(後半に編集されたもの)で後半に印が出た割合。
     後半の「編集された」= 理解要求なら編集窓に出た場所、手直しならエージェントが書いたファイル(agent_only + mixed)の場所。

入力: data/derived/comprehension_requests.parquet, comprehension_windows.parquet(comprehension.py)、
      data/derived/rework_mixed.parquet(rework_mixed.py)、data/derived/file_attr.parquet(pipeline/file_attr.py)、
      data/swe-chat/sessions.parquet(created_at)、data/swe-chat/commits.parquet(commit_date)
出力: data/derived/understanding_items.csv(unit=user×repo, signal, level, area, n_first, sessions_first, edited_second, hit_second, quotes)
再現: 実行順 comprehension.py → rework_mixed.py → このスクリプト
      docker compose run --rm -T app python analyses/understanding/items_first_half.py (乱数なし)
"""
import sys

import duckdb
import pandas as pd

sys.path.insert(0, "lib")
from fine_keys import file_key  # noqa: E402


def dir2(r):
    return "/".join(r.split("/")[:2]) if r.count("/") >= 2 else (r.split("/")[0] if "/" in r else "(root)")


con = duckdb.connect()
S = con.sql("""select session_id, user_id, repo_id, created_at from 'data/swe-chat/sessions.parquet'
  where agent='Claude Code' and coalesce(repo_id,'')<>'entireio/cli'""").df()
S["created_at"] = pd.to_datetime(S.created_at, utc=True)
cut = S.groupby(["user_id", "repo_id"]).created_at.median().rename("cut").reset_index()
S = S.merge(cut, on=["user_id", "repo_id"])
S["half"] = (S.created_at > S.cut).map({False: 1, True: 2})
half = S.set_index("session_id").half

# 理解要求
C = pd.read_parquet("data/derived/comprehension_requests.parquet")
C = C[C.is_a].copy()
C["half"] = C.session_id.map(half)
C = C.explode("files").dropna(subset=["files"])
C["area"] = C.files.map(dir2)
C["kind"] = C.files.map(lambda r: file_key("/" + r))
C["unit_ev"] = C.session_id
W = pd.read_parquet("data/derived/comprehension_windows.parquet")
W["half"] = W.session_id.map(half)
W["area"] = W.rel.map(dir2)

# 手直し
M = pd.read_parquet("data/derived/rework_mixed.parquet")
cm = con.sql("select commit_sha, max(commit_date) d from 'data/swe-chat/commits.parquet' group by 1").df()
cm["d"] = pd.to_datetime(cm.d, utc=True)


def add_half(df):
    df = df.merge(cm, on="commit_sha", how="left").merge(cut, on=["user_id", "repo_id"], how="left")
    df["half"] = (df.d > df.cut).map({False: 1, True: 2})
    return df[df.cut.notna() & df.d.notna()]


R = add_half(M[M.cls == "内容の変更"].copy())
R["area"] = R.path.map(dir2)
R["kind"] = R.path.map(lambda p: file_key("/" + p))
R["unit_ev"] = R.commit_sha
FA = con.sql("""select distinct commit_sha, user_id, repo_id, path from 'data/derived/file_attr.parquet'
  where attr in ('agent_only','mixed') and repo_id<>'entireio/cli'""").df()
FA = add_half(FA)
FA["area"] = FA.path.map(dir2)
FA["kind"] = FA.path.map(lambda p: file_key("/" + p))
W["kind"] = W.kind


def items(ev, edited, signal, level, thr=2):
    out = []
    for (u, rp), g in ev.groupby(["user_id", "repo_id"]):
        g1, g2 = g[g.half == 1], g[g.half == 2]
        e2 = set(edited[(edited.user_id == u) & (edited.repo_id == rp) & (edited.half == 2)][level])
        hit2 = set(g2[level])
        cnt = g1.groupby(level).unit_ev.nunique()
        it = set(cnt[cnt >= thr].index)
        for a in it:
            q = g1[g1[level] == a]
            out.append({"user_id": u, "repo_id": rp, "signal": signal, "thr": thr, "level": level, "area": a, "item": True,
                        "n_first": int(cnt[a]), "edited_second": a in e2, "hit_second": a in hit2,
                        "quotes": " || ".join(q.drop_duplicates("unit_ev").get("text", q.get("path")).astype(str).str.slice(0, 160).head(3))})
        for a in e2 - it:  # 基準: 項目のない場所
            out.append({"user_id": u, "repo_id": rp, "signal": signal, "thr": thr, "level": level, "area": a, "item": False,
                        "n_first": int(cnt.get(a, 0)), "edited_second": True, "hit_second": a in hit2, "quotes": ""})
    return out


rows = []
for level in ["area", "kind"]:
    rows += items(C, W, "理解要求", level)
    rows += items(C, W, "理解要求", level, thr=1)
    rows += items(R, FA, "mixed内容変更(参考)", level)
D = pd.DataFrame(rows)
D.to_csv("data/derived/understanding_items.csv", index=False)
I = D[D.item]
print("項目の数(前半で同じ場所/種類に thr 以上の別セッション/コミットの印):")
print(I.groupby(["signal", "thr", "level"]).agg(items=("area", "size"), users=("user_id", "nunique"), repos=("repo_id", "nunique")).to_string())
print("\n後半での確認(後半にも編集された場所だけ):")
x = D[D.edited_second].groupby(["signal", "thr", "level", "item"]).agg(n=("area", "size"), hit=("hit_second", "mean")).reset_index()
print(x.to_string(index=False))
nu = S.groupby(["user_id", "repo_id"]).size()
print("\nユーザー×リポジトリ(セッション 2 以上):", int((nu >= 2).sum()), " ユーザー:", S.user_id.nunique())
