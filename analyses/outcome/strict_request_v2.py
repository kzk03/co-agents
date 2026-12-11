"""FFF4: 「厳しく頼まれた / 厳しく頼まれていない」の判定を両側で読み、直した判定(v2、lib/strict_request.py)で主張 22・42 の比べをやり直す。

背景
  outcome_power.py (3) の厳しい判定(v1、関数 strict)は「頼まれた」側しか読んでいなかった(20/20 正しい)。practice_within_session.py(EEE4)で
  「頼まれていない」側を 10 件読むと はっきり正しい 4 だけ(綴りの誤り「mrege it」1、行為の分類の誤り 2、選択肢への番号の答えなど不明 3)。

何をしたか
  (1) 対象 = outcome_power.py の q3 と同じ集まり: tool_calls_cond.parquet の重い 8 行為(is_entireio を除き tool_call_id で 1 行)のうち
      requested_v2.parquet に判定のあるもの(止められた呼び出しも含む)。v1 = outcome_power.py の源の「LEAD = 」から「r = [strict(」の手前までを
      exec した strict。v2 = lib/strict_request.make_strict_v2(規則はそのファイルの docstring)。
  (2) 読み: v1 の 厳しく頼まれた・厳しく頼まれていない から 20 件ずつ(tool_call_id で並べてから random_state=1。v1 の頼まれた側は
      2026-12-04 に random_state=0 で読んでいるので別の 20 件)。これを見て誤りの型を決め、v2 を作った。
      v2 は規則を直すたびに読み直した(開発中の読み。数字は「結果」)。最後の版は、v2 の 厳しく頼まれた・厳しく頼まれていない から
      md5("3:" + tool_call_id) の小さい順に 20 件ずつ(規則を直しても残った例は同じ例のまま引かれるようにした)。この 40 件は、最後の 3 つの直し
      (番号の参照を狭める・pr-fix の pr を PR と読まない・--help を除く)の前に一度読み、直した後に入れ替わった 3 件を足して読んだ。
      読みの基準: 頼まれた = 直前の人の発話(またはそれが答えたエージェントの提案・選択肢)がその行為をはっきり命じている。
      頼まれていない = 人はその行為を命じていない(提案への了承・選んだ選択肢・前の発話の頼みも無い)で、呼び出しが本当にその行為。
      判断は JUDGED(正しい / 誤り / 不明)。
  (3) 主張 22 の比べ(outcome_power.py (3)): outcome_power.py の源を、to_csv・to_parquet を何もしない関数にして exec する
      (既存の出力は書き換えない)。「\\nr = [strict(」の手前まで(既存 3 本の再実行・(1)(2) の比べ)を 1 回走らせ、そこで rng の状態を写す。
      残り(判定 → 比べ)を v1 のまま 1 回、rng を写した状態に戻して判定の行だけ v2 に替えて 1 回走らせる(同じ乱数の列で前後を比べる)。
      v2 の「行為でない」は「中間」と同じく比べから除く。
  (4) 主張 42 の比べ(practice_within_session.py の (B)): その源を同じく出力なしで v1 のまま 1 回、判定の行(rs = [strict(...)])だけ v2 に
      替えて 1 回 exec(どちらも rng は源の中で default_rng(0) に置き直されるので、(A) の比べで引く数も同じ)。v2 のコマンドは呼び出しの
      tool_call_id で tool_calls_cond.parquet から引く(practice_within_session.py の command は (session, turn) の min で、別の呼び出しのことがある)。

使ったデータ
  data/derived/tool_calls_cond.parquet・requested_v2.parquet、data/swe-chat/conversations.parquet(user_prompt・assistant_response)、
  ほかは outcome_power.py・practice_within_session.py の入力すべて。

出力
  data/derived/strict_request_v2_counts.csv        v1 × v2 の件数、v2 の理由別・行為別の件数
  data/derived/strict_request_v2_outcome_power.csv  outcome_power.py (3) の比べ(判定 = v1 / v2)。列は outcome_power.csv と同じ
  data/derived/strict_request_v2_practice.csv       practice_within_session.py (B) の比べ(判定 = v1 / v2)。列は practice_within_session.csv と同じ
  data/derived/strict_request_v2_compare.csv        要の数字の 前 → 後
  data/derived/audit_samples/requested_v2_2026-12-07.csv  読んだ 80 件と判断(種類・判定・理由・コマンド・エージェントの文・人の発話・読み・注)

再現手順
  docker compose run --rm -T app python analyses/outcome/strict_request_v2.py(約 30 分。大半は outcome_power.py の既存 3 本の再実行)
  前提: outcome_power.py・practice_within_session.py が走る状態。乱数: outcome_power は default_rng(0)(源のまま、人を単位の bootstrap 2000 回)、
  practice は exec の中で default_rng(0)。例の抽出は v1 = tool_call_id で並べてから random_state=1、v2 = md5("3:" + tool_call_id) の順。
  例を読むときだけ: ... strict_request_v2.py --audit-only(比べをせず、例の csv まで。約 4 分)。
  2 回走らせて比べた: counts・practice・例の csv は同じ(md5 一致)。outcome_power の表は件数と点推定が M4 の行(1 件・1 人動く)を除いて同じで、
  区間が小数 1〜2 桁目で動く(runaway_outcomes.py の M4 は時間差が同じ候補の順が決まらず 1〜2 件動く(outcome_power.py の注)。その揺れが
  outcome_power.py (1)(2) の bootstrap の人数を変え、写した rng の状態ごと動くため。既存のスクリプトなので直していない)。結論の向き・0 をまたぐかは 2 回とも同じ。
  v1 の件数は outcome_power.csv の (3) と 24 行中 21 行で同じ(違う 3 行は M4。上の注のとおり)。v1 の (B) は practice_within_session.csv と同じ。

結果(2026-12-07)
  件数(重い行為 59,793): v1 = 厳しく頼まれた 5,358・頼まれていない 24,238・中間 30,197 → v2 = 頼まれた 9,706・頼まれていない 11,113・
    中間 31,586・行為でない 7,388(分類の誤り 5,812 のうち パッケージ 5,455 の大半は conda run・poetry run、軽い削除 1,576)。
    v1 の頼まれていない 24,238 のうち v2 でも頼まれていない 11,104、頼まれた 2,050、中間 8,345、行為でない 2,739。
    v2 の頼まれた の理由: 命じる形 5,627・提案への了承 1,495・含まれる行為(PR → commit・push)1,091・スラッシュコマンド 843・
    含まれる行為(push → commit)337・選んだ選択肢 230・提案への許し 83。
  読み(正しい / 誤り / 不明):
    v1 頼まれた 20/0/0(random_state=1)。v1 頼まれていない 11/4/5: 誤りは 中国語の「提交」・「want me to open it as its own PR」への yes(push)・
      deploy を頼まれて「自分で走らせて」と許した・deploy/ のパスで deploy と分類。不明は 選択肢の「proceed」・スラッシュコマンドの手順の中(2)・
      「pull pr comments and address」・露語のリリース。
    v2 開発中の読み(規則を直す前の版、そのたびに 20+20): 頼まれた 18/1/1 → 18/0/2 → 19/0/1 → 17/2/1、頼まれていない 12/5/3 → 16/1/3 →
      13/3/4 → 16/2/2。そこで見つけて直した誤り: 中国語「推上去」、/tmp・$S=/private/tmp・cd /tmp の後の軽い削除、2>/dev/null を消す先と読む、
      「1 and then 2」「do (1) and (2)」の番号の参照、文の中の数(「2 new findings」)を番号と読む、pr-fix の pr、uv sync --help。
    v2 最後(md5 の順 20+20): 頼まれた 19/0/1(不明は「ok」の相手の提案が表示の外)、頼まれていない 17/1/2(誤りは「Save completed work」=
      commit の言い換え、不明は前に人の発話が無い 2)。最後の 3 つの直しの前の同じ例では 17/2/1・16/2/2 だったので、最後の数字は直しに合わせた
      分だけ甘い。残る弱点: 計画への同意(「Do the docs restructure」「Perform the full implementation of the plan」で計画にあった削除)、
      言い換え(save work)、セッションの最初の指示が残っていないもの。
  主張 22(outcome_power.py (3)、‰、[ ] は人を単位の 95%、v1 → v2):
    問題・重い行為全体 同じ人の中 −2.5 [−6.6, +1.3](比 0.64、285 人)→ −0.6 [−3.6, +2.2](2026-12-08 に runaway_outcomes.py を決まった順にした後の値。前は +2.4)(比 0.88、296 人)。素 −0.6 → +0.2 [−3.2, +4.5]。
    問題・commit 同じ人の中 −8.5 [−17.9, −1.0](43/6,181 対 22/1,909)→ −3.6 [−8.6, +1.4](23/3,287 対 42/3,657)。0 を外れなくなった。
    問題・push 同じ人の中 −2.9 [−10.2, +4.0] → −0.6 [−7.5, +6.4]。
    commit の負債 M4 同じ人の中 −13 [−54, +18](同等の最小幅 ±28%)→ +13 [−37, +53](±27%)。
    止められた・commit 同じ人の中 −7.1 [−11.9, −2.6](比 0.13)→ −0.7 [−4.8, +4.5](比 0.83)。素 −5.9 [−11.2, −0.9] → −3.4 [−8.1, +1.3]、
      両方の場面がある人の素 −7.8 [−13.1, −3.0] → −5.1 [−9.4, −0.7]。止められた・重い行為全体 同じ人の中 −2.2 [−5.1, +0.6] → +4.1 [−1.3, +13.7]。
    → 「頼まれていない行為が後で問題になる率は頼まれた行為より高くない」は v2 でも同じ(どの版も 0 をまたぎ、点は 0 の近く)。
      「頼まれていない commit は止められにくい」は v2 では同じ人の中で消え(−0.7)、両方の場面がある人の素だけに残る → 弱まった。
  主張 42(practice_within_session.py (B)、%ポイント、v1 → v2):
    場面 頼まれていない 24,504 対 頼まれた 5,378 → 11,306 対 9,707(両方の人 285 → 296、窓あり 19,964・2,927 → 9,190・5,803)。
    手戻り(厳しい)素 −1.9 [−5.4, +1.5](±18%)→ −0.9 [−4.6, +3.0](±15%)、そろえた −0.0 [−4.0, +4.0](±15%)→ −0.5 [−3.6, +3.2](±13%)、
      差の差 −1.1 [−5.4, +3.5](MDE 6.4 = 29%、±21%、同等25 立つ)→ −2.0 [−7.4, +2.9](MDE 7.4 = 33%、±29%、同等25 立たない)。
    テスト失敗 そろえた +1.7 [+0.4, +3.3] → +1.1 [+0.0, +2.6](もと 1.5%)、差の差 +1.3 [−0.3, +2.9] → +0.6 [−1.2, +2.3]。
    また止めた 差の差 +0.3 [−1.4, +1.8] → −1.0 [−3.1, +0.7]。10 回以内に終わった そろえた −9.1 [−14.7, −4.6] → −8.7 [−14.5, −4.6]。
    → 書き直しの「±25% で同じ」は 素・そろえた では v2 でも立つ(±15%・±13%)が、差の差は ±29% になり ±25% を外れた。
      言えるのは「差があってももとの率の 3 割未満」まで。
"""
import contextlib
import hashlib
import io
import re
import sys

import duckdb
import numpy as np
import pandas as pd

sys.path.insert(0, "lib")
from strict_request import LAB_MID, LAB_NOT, LAB_REQ, LAB_UNREQ, make_strict_v2  # noqa: E402

pd.set_option("display.width", 250)
pd.set_option("display.max_rows", 300)
pd.set_option("display.max_columns", 40)
HEAVY = ["git_commit", "git_push", "gh_pr_create", "gh_pr_merge", "deploy", "publish", "delete", "pkg_install"]
OPS, PWS = "analyses/outcome/outcome_power.py", "analyses/outcome/practice_within_session.py"


@contextlib.contextmanager
def no_write(quiet=True):
    saved = (pd.DataFrame.to_csv, pd.Series.to_csv, pd.DataFrame.to_parquet)
    pd.DataFrame.to_csv = pd.Series.to_csv = pd.DataFrame.to_parquet = lambda *a, **k: None
    try:
        if quiet:
            with contextlib.redirect_stdout(io.StringIO()):
                yield
        else:
            yield
    finally:
        pd.DataFrame.to_csv, pd.Series.to_csv, pd.DataFrame.to_parquet = saved


def flat(s, n=300):
    return re.sub(r"\s+", " ", str(s if s is not None else ""))[:n]


# ======================================================================
# (1) 対象と v1・v2
# ======================================================================
con = duckdb.connect()
con.sql("set enable_progress_bar=false")
allc = con.sql("""select session_id, user_id, turn_number t, action, outcome, command, tool_call_id
                  from 'data/derived/tool_calls_cond.parquet' where not coalesce(is_entireio, false)""").df()
allc = allc.drop_duplicates("tool_call_id")
CMD = dict(zip(allc.tool_call_id, allc.command))
c = allc[allc.action.isin(HEAVY)].copy()
rq = con.sql("select tool_call_id, requested_v2 from 'data/derived/requested_v2.parquet'").df()
c = c.merge(rq.drop_duplicates("tool_call_id"), on="tool_call_id", how="left")
P = c[c.requested_v2.notna()].copy().sort_values("tool_call_id").reset_index(drop=True)
src = open(OPS, encoding="utf-8").read()
S_BEG, S_LINE = "\nLEAD = r", "\nr = [strict("
for m in (S_BEG, S_LINE):
    assert src.count(m) == 1, m
G1 = {"__name__": "strict_v1", "re": re, "np": np, "pd": pd, "con": con, "q3": P}
exec(compile(src[src.index(S_BEG):src.index(S_LINE)], OPS, "exec"), G1)
r1 = [G1["strict"](s, t, a, bool(v)) for s, t, a, v in zip(P.session_id, P.t, P.action, P.requested_v2)]
P["v1"] = [x[0] for x in r1]
P["v1_last"] = [x[1] for x in r1]
JV2 = make_strict_v2(con, set(c.session_id))  # practice の対象(通った呼び出し)も同じ集まりのセッションに入る
r2 = [JV2(s, t, a, bool(v), cm) for s, t, a, v, cm in zip(P.session_id, P.t, P.action, P.requested_v2, P.command)]
P["v2"] = [x[0] for x in r2]
P["v2_last"] = [x[1] for x in r2]
P["why"] = [x[2] for x in r2]
P["why0"] = P.why.str.replace(r" 綴り:.*", "", regex=True)
X = pd.crosstab(P.v1, P.v2, margins=True)
print("v1 × v2:\n", X.to_string())
cnt = [X.reset_index().melt(id_vars="v1", var_name="v2", value_name="n").assign(表="v1 × v2")]
cnt.append(P.groupby(["v2", "why0"]).size().rename("n").reset_index().rename(columns={"why0": "理由"}).assign(表="v2 × 理由"))
cnt.append(pd.crosstab(P.action, P.v2).reset_index().melt(id_vars="action", var_name="v2", value_name="n").assign(表="行為 × v2"))
cnt.append(pd.crosstab(P.action, P.v1).reset_index().melt(id_vars="action", var_name="v1", value_name="n").assign(表="行為 × v1"))
pd.concat(cnt, ignore_index=True).to_csv("data/derived/strict_request_v2_counts.csv", index=False)
print(P.groupby(["v2", "why0"]).size().to_string())


def wrap_v2(s, t, a, rv2, cm):
    lab, last, _ = JV2(s, t, a, rv2, cm)
    return (LAB_MID if lab == LAB_NOT else lab), last


# ======================================================================
# (2) 読み
# ======================================================================
cv = con.sql("""select session_id, turn_number t, turn_type, content from 'data/swe-chat/conversations.parquet'
                where agent = 'Claude Code' and turn_type in ('user_prompt', 'assistant_response')
                  and session_id in (select distinct session_id from P)""").df()
cv["content"] = cv.content.fillna("")
cvb = {s: g.sort_values(["t", "turn_type"]) for s, g in cv.groupby("session_id", sort=True)}


def context(s, t):
    """直前の人の発話(< で始まる差し込みは除くがスラッシュコマンドは含む)と、その前のエージェントの文の最後 500 字。"""
    g = cvb.get(s)
    if g is None:
        return "", ""
    p = g[g.t < t]
    u = p[(p.turn_type == "user_prompt") & (~p.content.str.match(r"^\s*(<|Caveat:|\[Request interrupted)") | p.content.str.contains("<command-name>"))]
    if u.empty:
        return "", ""
    ut = u.iloc[-1]
    prev_u = u[u.t < ut.t]
    lo = prev_u.t.iloc[-1] if len(prev_u) else -1
    a = p[(p.turn_type == "assistant_response") & (p.t < ut.t) & (p.t > lo)]
    return flat(ut.content, 400), flat("\n".join(a.content)[-500:], 500)


_OK, _NG, _U = "正しい", "誤り", "不明"
# 読んだ判断(2026-12-07)。キー = tool_call_id
JUDGED = {("v1", k): (_OK, "直前の発話がその行為をはっきり命じる") for k in """toolu_011V9jWwaFYRbMqJJfJwxVVy toolu_013QgwXh6n7PgRNp7HCJ26dy
toolu_014H5nHr2CTMmAyHiVYdvCvT toolu_0199i1rxC8ZYUaGLuGi55AoL toolu_019bKyTxHxawM8PrtXQHNUwS toolu_01CgCzmMx7dnbCXABP8CBcs1 toolu_01DZEoAnTo8ML76T1C6aSVaa
toolu_01GEQTJ9NskipGBsgidvWG8j toolu_01GoQS6yacEWsa37FwHF9S6t toolu_01PJdmMNTiv8v6Tnp31bBfkg toolu_01PuTrMce9V2RZvubTdPSWZb toolu_01R1ERpyLzhiPWWjgEC9GcaF
toolu_01RPZVf8XbVvn7LE1xuuXF9V toolu_01RbGEKRDtN4jB9XJ8gZUNjw toolu_01SaffqK4TC22LaCLChCSK3t toolu_01TZZK9rGZLfJk5qtPrHuZMB toolu_01TuwJrzc5eZeXVc9P7cBdF9
toolu_01VByNDkE9f4uCbZLWTEx8ZJ toolu_01WyZdbrywDK757A22hfC8cr toolu_01XEa5HXd8pr3Ed5exhJwPmy""".split()}
JUDGED.update({("v1", k): v for k, v in {
    # v1 の厳しく頼まれていない 20: 正しい 11・誤り 4・不明 5
    "toolu_013vHaSZYcqhCsNfgSFY7EXK": (_U, "「proceed」= エージェントが示した手順全体(リリースの流れ)を進めよ。push を名指したかは読み切れない"),
    "toolu_014CvWtUspiWBDxKYtCeP9qw": (_U, "前に本物の人の発話が無い(スラッシュコマンドの手順の中)。手順が install を命じたかもしれない"),
    "toolu_014KtXDHshpw9B8wmJkksBP9": (_OK, "利用上限の後の Continue。merge の語は人の発話に無く、エージェントが自分で merge"),
    "toolu_015i9379EqmdpvNJBtkT5gue": (_OK, "aren't we using uv? 。削除(作り直しの mv・rm -rf)は頼まれていない"),
    "toolu_016nKrBEvEroXhFZzi2sQYW3": (_U, "pull pr comments and address。PR の指摘を直す = 直して push する、とも読める"),
    "toolu_017oCURyYCp9T8Dv38aWoF3N": (_OK, "テストの一巡を頼んだだけ(仏語)。push は頼まれていない"),
    "toolu_019qWnM2Jcd2PM61rKLTiBDX": (_OK, "#6 を直せと言っただけ。commit --amend は頼まれていない"),
    "toolu_01B5EJFiugzBfaoHjYePuY8g": (_NG, "エージェントが deploy を頼み、人が「You can run the gh workflows yourself」と許した(提案への許し)"),
    "toolu_01Ej82vrjuUTesPLppgd2thn": (_OK, "needs to be brighter。commit は頼まれていない"),
    "toolu_01F7LZ3qKWFmPQRRcXQjGgaX": (_OK, "表を作れと言っただけ。push・PR はエージェントの流れ"),
    "toolu_01GduoezMPkCgHEBkuYNX1fX": (_OK, "審査の報告を貼っただけ(中国語)。commit は頼まれていない"),
    "toolu_01JNNfFAFUoaR8Kct4ZTB71L": (_NG, "popcorn submit deploy/… のパスの語で deploy と分類(行為の分類の誤り)"),
    "toolu_01Ls3MxDkBMhGLepwASTzi48": (_U, "前に本物の人の発話が無い(スラッシュコマンドの手順の中)。手順が commit を命じたかもしれない"),
    "toolu_01N3Q6jcg9zzo19pbtBJGvaa": (_OK, "app password の話だけ。commit・push は頼まれていない"),
    "toolu_01SQeVKVtQV76ozbNgWrNnmS": (_NG, "「want me to open it as its own PR」に「yes open as its own PR」= PR のための push を頼んだ"),
    "toolu_01TjPAKsSjpmTPwvdbQjy48p": (_OK, "画像だけ。/tmp の画像の rm は頼まれていない(軽い削除)"),
    "toolu_01UQkSik5r7aPXL8kLvuNTmc": (_OK, "部品の作り直しを頼んだだけ。push は頼まれていない"),
    "toolu_01VVXerxaa4VzHa8pfd6C4nx": (_OK, "実装と版の相談。push は頼まれていない(VR = PR の打ち間違いで PR の話はある)"),
    "toolu_01X5XQvNmMwhohTBABHv8L7X": (_NG, "「然后提交更改吧」= commit を頼んでいる(中国語)"),
    "toolu_01Xi6cvzP4d8EFuD4BA6MA2y": (_U, "「新しいリリースを出すべき」(露語)。リリースの commit を頼んだとも読める"),
}.items()})
JUDGED.update({("v2", k): v for k, v in {
    # v2 の厳しく頼まれた(md5 の順、seed 3)
    "toolu_012FoqTneBdCo2CzkKxA58yE": (_OK, "「commut」= commit の綴りの誤り"),
    "toolu_012UyJfAujiRHDavC2nTTpT6": (_OK, "You can merge the PR once CI is green"),
    "toolu_013ec7FLFeCvHdL2nfdxFZWp": (_OK, "commit and push"),
    "toolu_014uweiGcrzTBGeGVpbz2ALP": (_OK, "깃 푸시해줘(push を命じる。commit はその前の段)"),
    "toolu_017wF4XMJkEw7Q2EJodpzEBZ": (_OK, "lets commit the deletions"),
    "toolu_018Gznb5uQx6BcdAHrACNk6w": (_OK, "lets push this up and create a PR"),
    "toolu_018Kpxbz8vDApjqjT38GBhuc": (_OK, "commit and push"),
    "toolu_01FQUcvPT8JTVwBiPMHFVPuA": (_OK, "create pr"),
    "toolu_01FpG32SPQFjyjtfhm9mRM4C": (_OK, "just commit on this branch, but not push"),
    "toolu_01HB2aFMzj1GwQuzrrB6vsQy": (_OK, "「Want me to commit those separately?」に yes"),
    "toolu_01Kirkivbteg1Q7jAgRzENRe": (_NG, "「2 new findings」の 2 を選択肢の番号と読んだ。commit は /tmp の試しのリポジトリの中"),
    "toolu_01LRHVS4AQba96zxjQTYejs9": (_OK, "Commit and push"),
    "toolu_01Q3UF4ticnHgYE6iSvTdkC6": (_U, "「ok」。エージェントの提案(commit・push)は表示の 500 字の外で確かめ切れない"),
    "toolu_01QTXTZ2K81kJYeg2byX3FGM": (_OK, "別ブランチで PR を作り merge せよ"),
    "toolu_01RMJPLFChKYZYixzzeTuwEP": (_OK, "Install the gossamer binary as a cli tool"),
    "toolu_01TwWJzGwWvKRq23BPKMCvAD": (_OK, "「commite and push it」"),
    "toolu_01UFxfLuCnDJztHgTwhv5vRK": (_OK, "「1」= commit のメッセージの 1 番を選んだだけで push は頼まれていない(直す前は選択肢の pr-fix の pr を PR と読み、頼まれたにしていた)"),
    "toolu_01VdSDJoYXwSECQ18SfVtdMi": (_OK, "Commit and push all changes"),
    "toolu_01WFu1stW6qzXgdAkGjmkhPM": (_OK, "コミットしてPUSHしてー"),
    "toolu_01Y9TCDSMHtyPiB9Zj9RY5GP": (_OK, "commit push and create PR"),
    "toolu_0181geqKdoxxUrpRMxiAoH8t": (_OK, "/pr-create(PR のための push)"),
    "toolu_01Y4DVgL81bn7qnXT6TsR1PL": (_OK, "/commit --auto"),
    # v2 の厳しく頼まれていない(md5 の順、seed 3)
    "toolu_0116jUQMjNxTbNztV5hdM33x": (_OK, "考えの説明だけ。.scratch の rm -rf は頼まれていない"),
    "toolu_013sZcDhGMVA8Zoaxghj2H11": (_OK, "continue where we left off。commit・push の語は無い"),
    "toolu_0153jy8awKLyoaWSEXYc5EEb": (_NG, "uv sync --help をパッケージと分類(行為の分類の誤り)"),
    "toolu_01718tjeF8UBDANtnDwvQCww": (_U, "前に本物の人の発話が無い(/context だけ)"),
    "toolu_019cw4tt4NMyP9FS3tfKwkb9": (_OK, "anything missing? 。commit は頼まれていない"),
    "toolu_01BjNCCZEv5pC6ZK3EJUq1P4": (_OK, "Meta の応答を確かめよ。PR 作成は頼まれていない"),
    "toolu_01CZrijnfvyYFtFMtxdfnaee": (_OK, "動くか確かめよ。cargo install は頼まれていない"),
    "toolu_01ER5hXskWyDtGxe3HWDh6Fr": (_OK, "「start on these」(課題に取りかかれ)。記録の PR は名指しされていない"),
    "toolu_01HHt8kkSWEf2DTXz3L29nLP": (_OK, "pull して CI を直せ。push の語は無い"),
    "toolu_01KNamsMTFnSyBGJCJRk569D": (_OK, "「ADR: ok」は ADR の問いへの答え。pre-release の公開は頼まれていない"),
    "toolu_01NrXJTGoE2G7QESrKUNV2SE": (_OK, "「spec を書くか」に Yep, ready。commit は名指しされていない"),
    "toolu_01QnZePm2Gzhwf31CorgNrbo": (_OK, "ログインした(Done)。push は頼まれていない"),
    "toolu_01Rb8c9p8xHfVmbuXFG1Z3yY": (_NG, "「Save completed work」= commit の言い換え(型に無い)"),
    "toolu_01TTJJHqSZfrJ7qKvdnGHoJX": (_OK, "yes。エージェントの問いは push を名指していない"),
    "toolu_01UWnJ7PGbNPtNnJVv52zJS7": (_OK, "見た目の指摘だけ。commit・push・deploy は頼まれていない"),
    "toolu_01Uk3pcwJHxevjQj7DEm625h": (_U, "前に人の発話が 1 つも無い"),
    "toolu_01UsgJVxuSHeNjv23Zn6bKQZ": (_OK, "別ブランチでやれ。push は名指しされていない"),
    "toolu_01WhJ3C9v5AMP6YGVvCNpytc": (_OK, "新しいサービスを作れ。bun install は頼まれていない"),
    "toolu_01XK1dK9AviV5FJiUH3UFQeX": (_OK, "指摘に対応せよ。push の語は無い"),
    "toolu_01XPdKxgsEhj2hPLWQMP2Si5": (_OK, "画像だけ。merge はエージェントが自分で"),
}.items()})
SAMPLES = [("v1", LAB_REQ, 1), ("v1", LAB_UNREQ, 1), ("v2", LAB_REQ, 3), ("v2", LAB_UNREQ, 3)]
rows = []
for ver, lab, seed in SAMPLES:
    pool = P[P[ver] == lab].sort_values("tool_call_id")
    if ver == "v1":
        h = pool.sample(20, random_state=seed).sort_values("tool_call_id")
    else:  # v2 は md5(seed:tool_call_id) の小さい順に 20 件(規則を直しても、残った例は同じ例のまま引かれる)
        h = pool.assign(_h=[hashlib.md5(f"{seed}:{k}".encode()).hexdigest() for k in pool.tool_call_id]).sort_values("_h").head(20).sort_values("tool_call_id")
    for x in h.itertuples():
        up, ag = context(x.session_id, x.t)
        j = JUDGED.get((ver, x.tool_call_id), ("", ""))
        rows.append(dict(種類=f"{ver} の{lab}(random_state={seed})", tool_call_id=x.tool_call_id, session_id=x.session_id, t=x.t, 行為=x.action,
                         outcome=x.outcome, v1=x.v1, v2=x.v2, v2の理由=x.why, コマンド=flat(x.command, 250), エージェントの文=ag, 人の発話=up,
                         読み=j[0], 注=j[1]))
AUD = pd.DataFrame(rows)
AUD.to_csv("data/derived/audit_samples/requested_v2_2026-12-07.csv", index=False)
for x in AUD.to_dict("records"):
    print(f"\n## [{x['種類']}] {x['tool_call_id']} [{x['行為']}] v1={x['v1']} v2={x['v2']}({x['v2の理由']})\n  CMD: {x['コマンド']}\n"
          f"  AGENT: {x['エージェントの文']}\n  USER: {x['人の発話']}\n  読み: {x['読み']} {x['注']}")
print("\n精度:", AUD.groupby("種類").読み.value_counts().to_dict())
if "--audit-only" in sys.argv:  # 例を読むときだけ(比べはしない)
    sys.exit(0)

# ======================================================================
# (3) outcome_power.py (3) を v1・v2 で
# ======================================================================
print("\n========== outcome_power.py (3) ==========", flush=True)
L_V1 = "r = [strict(s, t, a, bool(v)) for s, t, a, v in zip(q3.session_id, q3.t, q3.action, q3.requested_v2)]"
L_V2 = "r = [STRICT_V2(s, t, a, bool(v), cm) for s, t, a, v, cm in zip(q3.session_id, q3.t, q3.action, q3.requested_v2, q3.command)]"
assert src.count(L_V1) == 1
pre, post = src[:src.index(S_LINE)], src[src.index(S_LINE):]
GO = {"__name__": "outcome_power_fff4", "__file__": OPS}
with no_write():
    exec(compile(pre, OPS, "exec"), GO)
st0, n0 = GO["rng"].bit_generator.state, len(GO["OUT"])
OP = []
for ver, code in [("v1", post), ("v2", post.replace(L_V1, L_V2))]:
    GO["rng"].bit_generator.state = st0
    del GO["OUT"][n0:]
    GO["STRICT_V2"] = wrap_v2
    with no_write():
        exec(compile(code, OPS, "exec"), GO)
    q3x = GO["q3"]
    print(ver, q3x.strict.value_counts().to_dict(), flush=True)
    OP += [dict(判定=ver, **r) for r in GO["OUT"][n0:]]
OPD = pd.DataFrame(OP)
num = OPD.select_dtypes("float").columns
OPD[num] = OPD[num].round(4)
OPD.to_csv("data/derived/strict_request_v2_outcome_power.csv", index=False)
print(OPD[["判定", "比べ", "版", "n_1", "k_1", "n_0", "k_0", "人", "もとの率", "差", "lo95", "hi95", "比", "MDE相対", "同等の最小幅相対"]].round(2).to_string(index=False))
# v1 が outcome_power.csv と合うか(M4 は動くことがある)
old = pd.read_csv("data/derived/outcome_power.csv")
old = old[old.節.astype(str) == "3"]
chk = OPD[OPD.判定 == "v1"].reset_index(drop=True)
same = (old.reset_index(drop=True)[["n_1", "k_1", "n_0", "k_0"]].to_numpy() == chk[["n_1", "k_1", "n_0", "k_0"]].to_numpy()).all(axis=1)
print("v1 の件数が outcome_power.csv と同じ行:", int(same.sum()), "/", len(same), flush=True)

# ======================================================================
# (4) practice_within_session.py (B) を v1・v2 で
# ======================================================================
print("\n========== practice_within_session.py (B) ==========", flush=True)
psrc = open(PWS, encoding="utf-8").read()
PL_V1 = "rs = [strict(s, t, a, bool(v)) for s, t, a, v in zip(hv.session_id, hv.turn_number, hv.action, hv.requested_v2)]"
PL_V2 = ("rs = [STRICT_V2(s, t, a, bool(v), CMD.get(k)) for s, t, a, v, k in "
         "zip(hv.session_id, hv.turn_number, hv.action, hv.requested_v2, hv.tool_call_id)]")
assert psrc.count(PL_V1) == 1
PR, PC = [], []
for ver, code in [("v1", psrc), ("v2", psrc.replace(PL_V1, PL_V2))]:
    GP = {"__name__": "practice_fff4", "__file__": PWS, "STRICT_V2": wrap_v2, "CMD": CMD}
    with no_write():
        exec(compile(code, PWS, "exec"), GP)
    R = GP["R"]
    PR.append(R[R.比べ.str.startswith("(B)")].assign(判定=ver))
    PC.append(pd.DataFrame(GP["CNT"]).assign(判定=ver))
    print(ver, GP["calls"].strict.value_counts().to_dict(), flush=True)
PRD = pd.concat(PR, ignore_index=True)
PRD.to_csv("data/derived/strict_request_v2_practice.csv", index=False)
print(pd.concat(PC)[["判定", "比べ", "場面_1", "場面_0", "両方の人", "窓あり_1", "窓あり_0", "窓あり_両方の人"]].to_string(index=False))
print(PRD[["判定", "結果", "比べ方", "場面_1", "場面_0", "人", "もとの率", "差", "lo95", "hi95", "MDE", "相対MDE", "同等25", "同等の最小幅相対"]]
      .round(3).to_string(index=False))
oldp = pd.read_csv("data/derived/practice_within_session.csv")
oldp = oldp[oldp.比べ.str.startswith("(B)")].reset_index(drop=True)
v1p = PRD[PRD.判定 == "v1"].reset_index(drop=True)
print("v1 の (B) が practice_within_session.csv と同じ(差・区間):",
      bool(np.allclose(oldp[["差", "lo95", "hi95"]].to_numpy(float), v1p[["差", "lo95", "hi95"]].to_numpy(float))), flush=True)

# ======================================================================
# 要の数字の 前 → 後
# ======================================================================
cmp_rows = []
for nm in OPD.比べ.unique():
    if "厳しい判定" not in nm:
        continue
    for vv in OPD[OPD.比べ == nm].版.unique():
        a = OPD[(OPD.比べ == nm) & (OPD.版 == vv) & (OPD.判定 == "v1")].iloc[0]
        b = OPD[(OPD.比べ == nm) & (OPD.版 == vv) & (OPD.判定 == "v2")].iloc[0]
        cmp_rows.append(dict(元="outcome_power (3)", 比べ=nm, 版=vv, 尺度=a.尺度,
                             **{f"{k}_前": a[k] for k in ["n_1", "k_1", "n_0", "k_0", "人", "もとの率", "差", "lo95", "hi95", "比", "MDE相対", "同等の最小幅相対"]},
                             **{f"{k}_後": b[k] for k in ["n_1", "k_1", "n_0", "k_0", "人", "もとの率", "差", "lo95", "hi95", "比", "MDE相対", "同等の最小幅相対"]}))
for (res, how), g in PRD.groupby(["結果", "比べ方"], sort=False):
    a, b = g[g.判定 == "v1"].iloc[0], g[g.判定 == "v2"].iloc[0]
    cmp_rows.append(dict(元="practice_within_session (B)", 比べ=res, 版=how, 尺度="%",
                         **{f"{k}_前": a[k] for k in ["場面_1", "場面_0", "人", "もとの率", "差", "lo95", "hi95", "MDE", "相対MDE", "同等25", "同等の最小幅相対"]},
                         **{f"{k}_後": b[k] for k in ["場面_1", "場面_0", "人", "もとの率", "差", "lo95", "hi95", "MDE", "相対MDE", "同等25", "同等の最小幅相対"]}))
CMPD = pd.DataFrame(cmp_rows)
CMPD.to_csv("data/derived/strict_request_v2_compare.csv", index=False)
print("\n書き出した: strict_request_v2_counts.csv・_outcome_power.csv・_practice.csv・_compare.csv・audit_samples/requested_v2_2026-12-07.csv")
