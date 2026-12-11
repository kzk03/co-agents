"""SSS1: 人がエージェントの変更を「読んで指摘した」跡(レビュー的な指摘)を、場所(dir1/dir2)・ファイルの種類に結びつける。
理解要求(QQQ1、0.22%)より広い印で「どこを人が理解し続けているか」が取れるかを見る。

何をしたか
  1. 人の発話は comprehension.py と同じ作り方(同じ INJ・除外・並び)。発話 i の編集窓 = 発話 i-1 と i の間のエージェントの file_edit
     (comprehension_windows.parquet をそのまま使う。lag 0 のみ)。
  2. レビュー的な指摘の正規表現 REV(下)。変更の中身を読んだ人にしか言えない形に絞る:
       R1 漏れ   you forgot / you missed / you didn't (update|add|change|handle|remove) / should also / also need(s) to (update|change) / 忘れ / 漏れ
       R2 余計   unnecessary / redundant / duplicat(ed|e code) / no need (to|for) / over-?engineer / 不要 / 冗長 / 重複 / やりすぎ
       R3 誤り   (this|that|it) (is|looks) wrong / (that's|this is) not (right|correct) / you (broke|removed|deleted) / 間違 / 壊し
       R4 置き方 hardcod / magic number / should (be|go) in / belongs in / move (it|this) to / ハードコード / ここじゃな
       R5 場所指定 line \\d+ / in <file.ext> you / 〜行目
     1000 字超・貼り付け(⏺, Agent:)は外す。止めに添えた文は入れない(人の発話だけ)。
  3. 率 = 指摘が来た編集窓のうち、その場所/種類を含む窓 ÷ その場所/種類を含む編集窓。全体とユーザー別。
  4. 前半・後半(items_first_half.py と同じ境目: ユーザー×リポジトリのセッション作成時刻の中央値)で、
     前半に同じ dir2 / 種類で 2 セッション以上から指摘 → 項目「<場所>: 人が読んでから」。後半にその場所が編集されたとき指摘が出たか、
     項目のない場所(後半に編集)を基準に比べる。thr=1 も出す。
  5. 精度確認用に種類ごとに 15 例(seed=0)を書き出す。読んだ結果は下の「結果」に書く。
入力: data/swe-chat/conversations.parquet, data/swe-chat/sessions.parquet, data/derived/tool_calls_cond.parquet,
      data/derived/turn_interrupts.parquet, data/derived/comprehension_windows.parquet(comprehension.py)
出力: data/derived/review_remarks.parquet(当たった発話), review_remarks_areas.csv, review_remarks_items.csv, review_remarks_samples.csv
再現: comprehension.py の後に docker compose run --rm -T app python analyses/understanding/review_remarks.py(乱数は例の抽出 seed=0 だけ)
結果(2026-12-03): 指摘 339 窓(1.24%)・103 人。精度 R1 9/15, R2 7/15, R3 3/15, R4 6/15, R5 3/15(約 37%)。
  場所・種類の差は同じ人の中で ±0.3pt 以内。前半の項目は後半の編集窓の数でそろえると当たらない(R1+R2+R4、5-19 窓 9% 対 16%)。
"""
import re
import sys

import duckdb
import pandas as pd

sys.path.insert(0, "lib")
from fine_keys import file_key  # noqa: E402

INJ = (r"^\s*(<|\[Request interrupted|Caveat:|This session is being continued|# AGENTS\.md|>>>|Planned action JSON"
       r"|Assess the exact|The following is the Codex|The Codex agent has requested|Reviewed Codex session id"
       r"|\[\d+\] |\{|Warning: The maximum|# In app browser|Some conversation entries were omitted)")
VERB = r"(update|add|change|handle|remove|delete|include|import|export|rename|test|fix|migrat\w*|register|wire|call)"
REV = {
    "R1_漏れ": (r"\byou (forgot|forget|missed|miss|overlooked|left out)\b|\byou (didn't|did not|haven't|have not|never) " + VERB + r"\w*\b"
              r"|\b(you )?should (also|have also) " + VERB + r"|\b(also|still) need(s)? to (be )?" + VERB + r"\w*"
              r"|忘れ(て|た|てる|ている)|(が|も)漏れ|抜けて(る|いる)"),
    "R2_余計": (r"\b(unnecessary|redundant|not needed|isn't needed|is not needed|overkill|over-?engineer\w*|over-?complicat\w*)\b"
              r"|\bduplicat(ed|es|e code|ing)\b|\bno need (to|for)\b|\bwhy (is|are) there (two|2|multiple)\b"
              r"|不要(な|です|では|じゃ)|冗長|重複して|やりすぎ|余計な"),
    "R3_誤り": (r"\b(this|that|it|the \w+) (is|looks|seems) (wrong|incorrect|broken)\b|\b(that's|that is|this is|it's) not (right|correct)\b"
              r"|\byou (broke|removed|deleted|reverted|changed) (the|my|a|an|it|this|that)\b|間違(って|い)|壊し(た|て)|おかしい"),
    "R4_置き方": (r"\bhard-?cod\w*|\bmagic (number|string)|\bshould (be|go|live) in (the |a )?\w|\bbelongs? in\b|\bmove (it|this|that|these) (to|into)\b"
               r"|ハードコード|ここ(じゃ|では)な"),
    "R5_場所指定": (r"\bline \d+|\bin [\w./-]+\.(py|ts|tsx|js|jsx|go|rs|java|rb|md|json|ya?ml|css|html|sql|swift|kt|c|cpp|h) (you|there|it|the)\b|\d+行目"),
}
REV_C = {k: re.compile(v, re.I) for k, v in REV.items()}


def classify(t):
    t = str(t or "")
    if len(t) > 1000 or "⏺" in t or re.search(r"(^|\n)\s*(Agent|Assistant|Claude):", t):
        return None, None
    for k, c in REV_C.items():
        m = c.search(t)
        if m:
            return k, m.start()
    return None, None


def dir2(r):
    return "/".join(r.split("/")[:2]) if r.count("/") >= 2 else (r.split("/")[0] if "/" in r else "(root)")


con = duckdb.connect()
con.sql("create table ent as select distinct session_id from 'data/derived/tool_calls_cond.parquet' where is_entireio")
P = con.sql(f"""select session_id, user_id, repo_id, turn_number t, content text from 'data/swe-chat/conversations.parquet'
  where agent='Claude Code' and turn_type='user_prompt' and coalesce(repo_id,'')<>'entireio/cli'
    and not regexp_matches(content, '{INJ}') and session_id not in (select session_id from ent)""").df()
# comprehension.py と同じ i にするため、同じ順で並べる(interrupt の印は並びに関係しない)
P = P.sort_values(["session_id", "t"]).reset_index(drop=True)
P["i"] = P.groupby("session_id").cumcount()
cl = [classify(x) for x in P.text]
P["cat"], P["pos"] = [c[0] for c in cl], [c[1] for c in cl]
W = pd.read_parquet("data/derived/comprehension_windows.parquet").drop(columns="hit")
wkeys = set(zip(W.session_id, W.i))
P["has_w"] = [(s, i) in wkeys for s, i in zip(P.session_id, P.i)]
H = P[P.cat.notna()].drop_duplicates(["session_id", "text"]).copy()
print("人の発話:", len(P), " 編集窓に続く発話:", int(P.has_w.sum()))
print("指摘に当たった発話(全体):", len(H), " うち直前に編集窓あり:", int(H.has_w.sum()))
print(H.groupby(["cat", "has_w"]).size().unstack(fill_value=0).to_string())
Hw = H[H.has_w].copy()
wf = W.groupby(["session_id", "i"]).rel.agg(lambda x: sorted(set(x))).rename("files").reset_index()
Hw = Hw.merge(wf, on=["session_id", "i"], how="left")
Hw.drop(columns=["has_w"]).to_parquet("data/derived/review_remarks.parquet", index=False)
print("直前に編集窓のある指摘:", len(Hw), "/ ユーザー", Hw.user_id.nunique(), "/ セッション", Hw.session_id.nunique())

rows = []
for c, g in Hw.groupby("cat"):
    for _, r in g.sample(min(15, len(g)), random_state=0).iterrows():
        tx = re.sub(r"\s+", " ", str(r.text))
        i = int(r.pos or 0)
        rows.append({"cat": c, "user_id": r.user_id, "session_id": r.session_id, "t": r.t,
                     "snippet": tx[max(0, i - 150): i + 200], "files": "; ".join(r.files[:4])})
pd.DataFrame(rows).to_csv("data/derived/review_remarks_samples.csv", index=False)

# ---- 率 ----
hit = set(zip(Hw.session_id, Hw.i))
W["hit"] = [(s, i) in hit for s, i in zip(W.session_id, W.i)]
nw = W.drop_duplicates(["session_id", "i"])
print(f"\n編集窓 {len(nw)} / うち指摘が来た窓 {int(nw.hit.sum())}(基準率 {nw.hit.mean():.2%})")
res = []
for lvl in ["kind", "dir1"]:
    d = W.drop_duplicates(["session_id", "i", lvl])
    g = d.groupby(lvl).agg(windows=("hit", "size"), hits=("hit", "sum"), users=("user_id", "nunique")).reset_index().rename(columns={lvl: "area"})
    g["level"], g["rate"] = lvl, g.hits / g.windows
    res.append(g)
    # 同じ人の中で: ユーザーごとの基準率との差(1 人 1 票)
    du = d.groupby(["user_id", lvl]).hit.agg(["size", "mean"]).reset_index()
    base = nw.groupby("user_id").hit.mean().rename("base")
    du = du.join(base, on="user_id")
    du = du[du["size"] >= 20]
    du["diff"] = du["mean"] - du.base
    gg = du.groupby(lvl).agg(users=("user_id", "size"), within_diff=("diff", "mean")).reset_index()
    gg = gg[gg.users >= 8].sort_values("within_diff")
    print(f"\n[{lvl}] 同じ人の中の差(その人の基準率との差の平均、窓 20 以上の人 8 人以上):")
    print(gg.to_string(index=False, float_format=lambda v: f"{v:+.3f}"))
R = pd.concat(res, ignore_index=True)
R.to_csv("data/derived/review_remarks_areas.csv", index=False)
for lvl in ["kind", "dir1"]:
    x = R[(R.level == lvl) & (R.windows >= 500)].sort_values("rate", ascending=False)
    print(f"\n[{lvl}] 窓 500 以上(全体):")
    print(x[["area", "windows", "hits", "users", "rate"]].to_string(index=False))

# ---- 前半で作った項目は後半で当たるか ----
S = con.sql("""select session_id, user_id, repo_id, created_at from 'data/swe-chat/sessions.parquet'
  where agent='Claude Code' and coalesce(repo_id,'')<>'entireio/cli'""").df()
S["created_at"] = pd.to_datetime(S.created_at, utc=True)
S = S.merge(S.groupby(["user_id", "repo_id"]).created_at.median().rename("cut").reset_index(), on=["user_id", "repo_id"])
half = S.set_index("session_id").apply(lambda r: 1 if r.created_at <= r.cut else 2, axis=1)
W["half"] = W.session_id.map(half)
W["area"] = W.rel.map(dir2)
E = Hw.explode("files").dropna(subset=["files"])
E["half"] = E.session_id.map(half)
E["area"] = E.files.map(dir2)
E["kind"] = E.files.map(lambda r: file_key("/" + r))
out = []
for level in ["area", "kind"]:
    for thr in [1, 2]:
        for (u, rp), g in E.groupby(["user_id", "repo_id"]):
            g1, g2 = g[g.half == 1], g[g.half == 2]
            e2 = set(W[(W.user_id == u) & (W.repo_id == rp) & (W.half == 2)][level])
            cnt = g1.groupby(level).session_id.nunique()
            it = set(cnt[cnt >= thr].index)
            for a in e2:
                q = g1[g1[level] == a].drop_duplicates("session_id")
                out.append({"user_id": u, "repo_id": rp, "level": level, "thr": thr, "area": a, "item": a in it,
                            "n_first": int(cnt.get(a, 0)), "hit_second": a in set(g2[level]),
                            "quotes": " || ".join(q.text.astype(str).str.replace(r"\s+", " ", regex=True).str.slice(0, 160).head(3))})
D = pd.DataFrame(out)
D.to_csv("data/derived/review_remarks_items.csv", index=False)
print("\n前半の指摘から作った項目(後半にも編集された場所だけ)と、後半に指摘が再び出た割合:")
print(D.groupby(["level", "thr", "item"]).agg(n=("area", "size"), users=("user_id", "nunique"), hit=("hit_second", "mean")).to_string())

# ---- 確かめ: 精度の高い種類(R1 漏れ・R2 余計・R4 置き方)だけ、後半の編集量でそろえて比べる ----
# 例を読んだ精度(各 15 例): R1 9/15, R2 7/15, R3 3/15(動かした結果の不具合報告が大半), R4 6/15, R5 3/15(エラーの貼り付けの line N が大半)
# 前半に指摘のあった場所は、もともと編集の多い場所かもしれない。後半の編集窓の数で 1 / 2-4 / 5-19 / 20+ に分けて比べる。
nwin2 = W[W.half == 2].drop_duplicates(["session_id", "i", "area"]).groupby(["user_id", "repo_id", "area"]).size().rename("w2")
nwin2k = W[W.half == 2].drop_duplicates(["session_id", "i", "kind"]).groupby(["user_id", "repo_id", "kind"]).size().rename("w2")
for cats, name in [(None, "全種類"), (["R1_漏れ", "R2_余計", "R4_置き方"], "R1+R2+R4")]:
    E2 = E if cats is None else E[E.cat.isin(cats)]
    out = []
    for level, nw2 in [("area", nwin2), ("kind", nwin2k)]:
        for (u, rp), g in E2.groupby(["user_id", "repo_id"]):
            g1, g2 = g[g.half == 1], g[g.half == 2]
            e2 = set(W[(W.user_id == u) & (W.repo_id == rp) & (W.half == 2)][level])
            it = set(g1[level])
            h2 = set(g2[level])
            for a in e2:
                out.append({"user_id": u, "level": level, "item": a in it, "hit": a in h2, "w2": int(nw2.get((u, rp, a), 0))})
    X = pd.DataFrame(out)
    X["w2b"] = pd.cut(X.w2, [0, 1, 4, 19, 10 ** 6], labels=["1", "2-4", "5-19", "20+"])
    print(f"\n[{name}] 前半に指摘あり(thr=1)と無しを、後半の編集窓の数でそろえて(ユーザー×リポジトリで印のある組だけ):")
    print(X.groupby(["level", "w2b", "item"], observed=True).agg(n=("hit", "size"), hit=("hit", "mean")).unstack("item").to_string(float_format=lambda v: f"{v:.3f}"))
