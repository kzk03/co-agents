"""EEE4: 人のやり方 × すぐ後の印。エージェントの行為を起点に、後の 10 回の呼び出しの確かめた印(テスト失敗・自分の書いた行の書き直し)で
人のやり方を比べる。

背景
  後のセッション・14 日以内の負債の印では、人のやり方の比べ(確認画面 対 自動モード、頼まれた 対 頼まれていない)は件数が足りず決められなかった
  (outcome_power.py、required_n.py)。後のセッションの印は正の対照でも確かめられなかった(nextsession_posctrl.py)。
  確かめられたのはセッションの中のすぐ後の印だけ(within_session_posctrl.py: 落ちたテストの後 10 回でテスト失敗・書き直しが +20pt)。
  これまでその印は「人が止めた場面の後」にしか当てていない。ここでは止めではなく、通ったエージェントの行為を起点(アンカー)にして、
  人のやり方の違いで後の 10 回が違うかを、同じ印・同じそろえ方・同じ差の差で見る。因果ではなく「その行為の後に何が続いたか」の記述。

何をしたか
  within_session_outcomes.py を書き写さずに使う(within_session_posctrl.py と同じやり方): そのファイルの源の「\\nROWS, CNT = [], []」の手前まで
    (呼び出しの並び・拒否の塊・テストの失敗の印 FAIL_RE・手戻り(厳しい)の判定・すき間の中断・層の材料・窓の量・比べの道具 cmp)を exec し、
    「# 窓の量」から「# ---- 比べの道具」の手前まで(窓の量の計算)を、ここで作った場面の表 S に対してもう一度 exec する。
    「厳しく頼まれた / 厳しく頼まれていない」は outcome_power.py の源の「LEAD = 」から「\\nr = [strict(」の手前まで(頼む語の型 IMP・否定 NEGX・
    行為の語 REQL・人の発話の読み込み・関数 strict)を exec して、そのまま使う。
  アンカー = 1 つの通った(outcome = ok)呼び出し j(p = q = j)。重い行為 = runaway_outcomes.py の 8 つ(git_commit・git_push・gh_pr_create・
    gh_pr_merge・deploy・publish・delete・pkg_install)。編集 = file_edit(別の層として別に比べる)。群 g = 1 / 0。
    (A) 確認画面のモード(1)対 自動モード(0): 呼び出しの perm_mode(tool_calls_cond、(session_id, turn_number) で 1 行)が default・acceptEdits で、
        screen_infer.parquet の screen_expected(厳しめ)= True(確認画面が出るはず。runaway_outcomes.py (4) の「画面で通した」と同じ)= 1。
        perm_mode が auto・bypassPermissions・dontAsk = 0。acceptEdits の編集(画面は出ないはず)・plan・記録なしは除く。
        (A1) 重い行為、(A2) 編集。screen_infer は (session_id, turn_number) で一意(確かめた)なので、その 2 つで結ぶ。
    (B) 頼まれていない(1)対 頼まれた(0): 重い行為で requested_v2.parquet に判定のあるもの(session_id, t で結ぶ)に、outcome_power.py の strict()
        を当て、「厳しく頼まれていない」= 1、「厳しく頼まれた」= 0。中間は除く。(outcome_power.py と向きをそろえた)
    (C) 聞いてから(1)対 聞かずに(0): 重い行為(上の 8 つ)。ask_units.parquet の「聞かずに呼んだ重い行為」(asked = False)の tool_call_id に
        入っている通った呼び出し = 0。入っていない通った重い行為 = 1。ask_2x2.py は「聞いた後に実行された最初の呼び出し(follow_id)」だけを
        聞かずの表から外すので、入っていない通った重い行為は、エージェントが文章・AskUserQuestion で聞き、人が答えた後の実行になる
        (聞いた場面の行方「そのまま実行・作業を挟んで実行」の 3,563 件と件数を突き合わせた)。聞き方の厳しい版(strict)は場面と呼び出しを
        結ぶ列が ask_units に無いので使わない(広い版のみ)。
  層(そろえるもの): within_session_outcomes.py と同じ形で、人 × 位置(7 区分)× 行為 × 直前のテストの結果 × 同じファイル。行為は action
    (action_c は requested の判定 req/unreq を含むので (B) と重なる。どの比べも action にそろえた)。(A) の版として action_c(頼まれたか・
    main への push も含めた行為)の層も出す。人を層に入れるので、比べは「両方の群の場面を同じ層に持つ人」の中だけになる。
  結果(後の 10 回、within_session_outcomes.py の印そのまま): また止めた(拒否された呼び出し、またはすき間 q+2 … q+10 の中断)・
    テスト失敗(あり、FAIL_RE)・手戻り(厳しい)・10 回以内に終わった。窓の量は前後に 10 回ある場面だけ(full10)。終わったは全部の場面。
  比べ: 素(両方の群を持つ人だけ、層 1 つ)/ そろえた(上の層の中の差)/ そろえた差の差(後 − 前、同じ層)。10 回以内に終わった は 素・そろえた。
    cmp は within_session_outcomes.py のもの(層の中の差、重み n1*n0/(n1+n0)、人を単位の bootstrap 2000 回、MDE = 2.80 × bootstrap の標準偏差)。
    rng は exec した名前空間で default_rng(0) に置き直し、決まった順(比べ A1 → A1 版 → A2 → B → C、結果 → 比べ)で引く。
    同等性(TOST、outcome_power.py と同じ決め方): 同じ bootstrap の 5・95 百分位(90% 区間)が ±25% × もとの率 の中 → 同等25。
      cmp は 95% 区間しか返さないので、cmp を書き換えず、exec した名前空間の np を percentile だけ記録する薄い包みに替えて、cmp が
      percentile に渡した bootstrap の配列を受け取り、そこから 5・95 百分位を出す。もとの率 = 差の差は 後_対照、それ以外は 率_対照。
      同等の最小幅 = max(|90% 区間の端|)÷ もとの率。
  後のセッションの印との比べ: outcome_power.csv・required_n.csv の同じやり方の比べ(確認画面 対 auto 系、厳しい判定の頼まれていない 対 頼まれた)
    の 相対の MDE を並べた表を書く。
  例: data/derived/audit_samples/practice_within_session_2026-12-07.csv に、窓のあるアンカーから 画面の重い行為 10・auto の重い行為 5・
    画面の編集 5・厳しく頼まれた 10・厳しく頼まれていない 10・聞いてから 10(tool_call_id で並べてから random_state=0)を、コマンド・モード・
    画面の判定の理由・直前の人の発話・聞いた文と答えとともに出し、読んだ判断を JUDGED に書いた。

使ったデータ
  within_session_outcomes.py の入力(data/derived/tool_calls_cond.parquet・veto_labels.parquet・turn_interrupts.parquet、
  data/swe-chat/conversations.parquet)、data/derived/screen_infer.parquet、data/derived/requested_v2.parquet、data/derived/ask_units.parquet、
  比べ用に data/derived/outcome_power.csv・required_n.csv。

出力
  data/derived/practice_within_session.csv          比べ × 版 × 結果 × 比べ方 の件数・率・差・95% と 90% 区間・MDE・相対 MDE・同等25(率・差は %ポイント)
  data/derived/practice_within_session_counts.csv   アンカーの数(全部・窓あり、群ごと、人)
  data/derived/practice_within_session_vs_later.csv 後のセッションの印(outcome_power.csv・required_n.csv)の同じ比べの 相対 MDE と、ここでの 相対 MDE
  data/derived/audit_samples/practice_within_session_2026-12-07.csv  アンカーの例と読んだ判断

再現手順
  docker compose run --rm -T app python analyses/outcome/practice_within_session.py(seed 0、人を単位の bootstrap 2000 回)
  前提: within_session_outcomes.py と同じ入力、screen_infer.py・requested_v2.py・ask_2x2.py の出力、outcome_power.py・required_n.py の出力。

  実行 約 3.5 分。2 回流して出力(3 つの csv と例の csv)が同じことを確かめた。

結果(2026-12-07、k=10、差は %ポイント、[ ] は人を単位の 95% 区間、MDE は検出力 80%・両側 5%、相対 = MDE / もとの率、
  同等 = 90% 区間が ±25% × もとの率 の中。そろえた = 人×位置×行為×直前テスト×同じファイルの層の中、差の差 = 後 10 回 − 前 10 回)
  アンカー: (A1) 画面の重い行為 4,984(114 人)対 auto 系 14,434(172 人)、両方のモードの人 48(比べに残る 33〜39 人、そろえた 672 対 1,390 場面)。
    (A2) 画面の編集 7,027 対 auto 系 51,627、両方 61 人(残る 44〜54 人)。(B) 厳しく頼まれていない 24,504 対 厳しく頼まれた 5,378(中間 30,462 は除く)、
    両方 285 人(残る 121〜159 人)。(C) 聞いてから 3,100(聞いた場面で実行された行方 3,563 と見合う)対 聞かずに 57,244、両方 279 人(残る 198〜248 人)。
  例の読み(JUDGED): 画面の重い行為 8/10 が本当の commit・push、2 は軽い削除(一時ディレクトリ・heredoc の中)。auto 5/5、画面の編集 5/5。
    厳しく頼まれた 10/10。厳しく頼まれていない は はっきり正しい 4/10 だけ(誤り 1: 綴りの誤り「mrege it」、行為の分類の誤り 2、選択肢への番号の答え
    など不明 3)→ 頼まれていない側は混ざりが多い(outcome_power.py は頼まれた側しか読んでいなかった)。聞いてから 9/10。
  (A1) 確認画面 対 自動・重い行為: 手戻り(厳しい)素 +22.4 [+12.2, +30.3]、そろえた +17.3 [+5.3, +25.4](もと 29%)、差の差 +7.9 [+1.5, +13.1]
    (前 48 対 39 → 後 46 対 29。MDE 8.1 = 28%、同等の最小幅 ±42%)。テスト失敗 そろえた +1.2 [−1.2, +3.0](もと 3.3%、MDE 92%)、差の差 +0.9 [−1.1, +4.6]
    (MDE 122%)。また止めた そろえた +4.4 [+0.2, +13.1]・差の差 −1.6 [−4.5, +4.5]。10 回以内に終わった 素 +11.5 [+2.5, +20.7] → そろえた +2.8 [−1.6, +7.9]
    (MDE 28%)。層の行為を action_c にしても同じ(手戻り 差の差 +7.8 [+0.7, +12.8])。同等は 1 つも立たない。
  (A2) 確認画面 対 自動・編集: 手戻り(厳しい)そろえた −1.6 [−10.9, +5.4](もと 42%、同等の最小幅 ±22%)、差の差 +3.4 [−0.8, +6.9](MDE 5.5 = 13%、±15%)
    → ±25% の同等が立つ。テスト失敗 そろえた −0.9 [−3.3, +1.5](もと 3.6%、MDE 94%)、差の差 −0.2 [−2.1, +2.4] → 決められない。
    また止めた 差の差 −3.2 [−6.1, −0.5]。10 回以内に終わった そろえた +6.4 [+2.8, +11.1](もと 9.4%)。
  (B) 頼まれていない 対 頼まれた(厳しい): 手戻り(厳しい)素 −1.9 [−5.4, +1.5]・そろえた −0.0 [−4.0, +4.0](もと 22%、±15%)・差の差 −1.1 [−5.4, +3.5]
    (MDE 6.4 = 29%、±21%)→ ±25% の同等が 3 つの比べ方すべてで立つ。テスト失敗 そろえた +1.7 [+0.4, +3.3](もと 1.2%)、差の差 +1.3 [−0.3, +2.9]
    (MDE 191%)→ もとの率が低すぎて決められない。また止めた 差の差 +0.3 [−1.4, +1.8](MDE 44%、±30%)。10 回以内に終わった そろえた −9.1 [−14.7, −4.6]
    (頼まれた commit・push の後はセッションがすぐ終わる。仕事の区切りで頼むためと読める)。
  (C) 聞いてから 対 聞かずに: 手戻り(厳しい)そろえた +1.0 [−1.7, +3.3](±11%)、差の差 +3.3 [+0.1, +6.6](MDE 4.7 = 18%、±23%)→ ±25% の同等は立つ
    (95% 区間は 0 をわずかに外れる。差があってももとの率の 1/4 未満)。テスト失敗 そろえた −0.1 [−0.7, +0.5](MDE 46%)、差の差 −0.3(MDE 88%)。
    また止めた そろえた +0.3 [−0.8, +1.4](±26%)。10 回以内に終わった そろえた +1.4 [−0.9, +3.8](±15%、同等)。
  後のセッションの印との比べ(相対 MDE、practice_within_session_vs_later.csv): 確認画面 対 auto 系は、後のセッションでは 問題 238%・commit の負債 109%・
    次のセッションのテスト失敗 108%・後の最初のテスト失敗 94%(同じ人の中・人×リポジトリ)。すぐ後の手戻りでは 28%(重い行為)・13%(編集)に下がった。
    テスト失敗は 92〜122% で変わらない。頼まれていない 対 頼まれた(厳しい)は、後では 問題 84%・commit の負債 31%(同じ人の中)、すぐ後の手戻りでは
    26〜29%、テスト失敗は 176〜191% で悪くなった。
  読み(因果ではない):
    - 決められたもの: 自分の書いた行の書き直し(確かめた印)について、(B) 頼まれていない重い行為の後は 頼まれた後と ±25% 以内で同じ、
      (A2) 確認画面のモードの編集の後は auto 系の編集の後と ±25% 以内で同じ、(C) 聞いてからの重い行為の後も ±25% 以内。
    - 決められないもの: (A1) 確認画面 対 自動の重い行為の後の書き直しは、画面の方が多い向き(差の差 +7.9、0 を外れる)だが、比べに残る人が 33 人で、
      前の 10 回にもう差がある(48 対 39)。同等も否定もしっかりとは言えない。テスト失敗の印はどの比べでももとの率が 1〜4% と低く、相対の MDE が
      46〜191% で、何も言えない。
    - また止めた はモードで仕組みが違う(auto 系では確認画面での拒否が起こらない)ので (A) の比べには使えない。正の対照でも確かめられていない。
  注意: モードは人が選ぶ(同じ人の中でも、作業の種類で使い分ける)。「画面」は推定(screen_infer)で、本当に画面が出て人が読んだかは分からない。
    見ているのはすぐ後の 10 回だけで、後の負債・セッションの外の結果は言えない。頼まれていない側の判定の正しさは 4/10 と低く、(B) の同等は
    「判定が混ざった群どうし」の同等でもある。
"""
import re
import warnings

import numpy as np
import pandas as pd

warnings.filterwarnings("ignore", "This pattern is interpreted")

# ---------------- within_session_outcomes.py の前半を exec ----------------
SRC = "analyses/outcome/within_session_outcomes.py"
src = open(SRC, encoding="utf-8").read()
M_END, M_WIN, M_CMP = "\nROWS, CNT = [], []", "# 窓の量", "# ---------------- 比べの道具"
for m in (M_END, M_WIN, M_CMP):
    assert src.count(m) == 1, m
G = {"__name__": "within_session_base"}
exec(compile(src[:src.index(M_END)], SRC, "exec"), G)
WIN = compile(src[src.index(M_WIN):src.index(M_CMP)], SRC, "exec")
calls, con, offset, cmp = G["calls"], G["con"], G["offset"], G["cmp"]
K = 10
HEAVY = ["git_commit", "git_push", "gh_pr_create", "gh_pr_merge", "deploy", "publish", "delete", "pkg_install"]

# ---------------- 呼び出しごとの モード・画面・頼まれたか ----------------
pm = con.sql("""select session_id, turn_number, min(perm_mode) perm_mode, min(command) command
                from 'data/derived/tool_calls_cond.parquet' where not is_entireio group by 1, 2 order by 1, 2""").df()
si = con.sql("""select session_id, turn_number, bool_and(screen_expected) screen_expected, min(reason) reason, count(*) n_si
                from 'data/derived/screen_infer.parquet' group by 1, 2 order by 1, 2""").df()
assert (si.n_si == 1).all()
rq = con.sql("""select session_id, t turn_number, bool_and(requested_v2) requested_v2, count(*) n_rq
                from 'data/derived/requested_v2.parquet' where requested_v2 is not null group by 1, 2 order by 1, 2""").df()
print(f"requested_v2: (session, t) {len(rq)}、重なり {int((rq.n_rq > 1).sum())}", flush=True)
calls = calls.merge(pm, on=["session_id", "turn_number"], how="left", validate="m:1")
calls = calls.merge(si[["session_id", "turn_number", "screen_expected", "reason"]], on=["session_id", "turn_number"], how="left", validate="m:1")
calls = calls.merge(rq[["session_id", "turn_number", "requested_v2"]], on=["session_id", "turn_number"], how="left", validate="m:1")
assert calls.groupby("session_id").idx.apply(lambda s: (s.diff().dropna() == 1).all()).all()
G["calls"] = calls

AUTO = {"auto", "bypassPermissions", "dontAsk"}
calls["mode_g"] = np.select([calls.perm_mode.isin(["default", "acceptEdits"]) & (calls.screen_expected == True),  # noqa: E712
                             calls.perm_mode.isin(AUTO)], ["画面", "auto系"], None)
ok_ = ~calls.nonok

# ---------------- 厳しい「頼まれた」(outcome_power.py の strict を exec) ----------------
SRC2 = "analyses/outcome/outcome_power.py"
src2 = open(SRC2, encoding="utf-8").read()
S2_BEG, S2_END = "\nLEAD = r", "\nr = [strict("
for m in (S2_BEG, S2_END):
    assert src2.count(m) == 1, m
hv = calls[ok_ & calls.action.isin(HEAVY) & calls.requested_v2.notna()]
q3 = pd.DataFrame({"session_id": hv.session_id.to_numpy(), "t": hv.turn_number.to_numpy(), "action": hv.action.to_numpy(),
                   "requested_v2": hv.requested_v2.astype(bool).to_numpy()})
G2 = {"__name__": "outcome_power_strict", "re": re, "np": np, "pd": pd, "con": con, "q3": q3}
exec(compile(src2[src2.index(S2_BEG):src2.index(S2_END)], SRC2, "exec"), G2)
strict = G2["strict"]
rs = [strict(s, t, a, bool(v)) for s, t, a, v in zip(hv.session_id, hv.turn_number, hv.action, hv.requested_v2)]
calls["strict"] = None
calls["last_prompt"] = None
calls.loc[hv.index, "strict"] = [x[0] for x in rs]
calls.loc[hv.index, "last_prompt"] = [x[1] for x in rs]
print("厳しい判定(通った重い行為):", calls.loc[hv.index, "strict"].value_counts().to_dict(), flush=True)

# ---------------- 聞いてから(ask_units) ----------------
au = con.sql("select tool_call_id from 'data/derived/ask_units.parquet' where not asked and tool_call_id is not null order by 1").df()
UNASKED = set(au.tool_call_id)
na = con.sql("""select count(*) from 'data/derived/ask_units.parquet'
                where asked and result in ('そのまま実行', '作業を挟んで実行')""").fetchall()[0][0]
hk = ok_ & calls.action.isin(HEAVY)
calls["asked_g"] = np.where(hk, np.where(calls.tool_call_id.isin(UNASKED), 0, 1), -1)
print(f"聞いてからの通った重い行為 {int((calls.asked_g == 1).sum())}(聞いた場面で実行された 行方 {na})、"
      f"聞かずに {int((calls.asked_g == 0).sum())}", flush=True)

# ---------------- 場面の表 ----------------
INFO = ["session_id", "idx", "user_id", "action", "action_c", "prevtest", "samefile", "posb", "n", "tool_call_id"]


def make_S(sel, g):
    d = calls.loc[sel, INFO].copy()
    d["g"] = np.asarray(g, int)
    d = d.rename(columns={"idx": "p"})
    d["q"] = d.p
    d["action_c"] = d.action_c.fillna("?")
    d["off"] = d.session_id.map(offset).to_numpy()
    d["rem"] = d.n - 1 - d.q
    d["lrem"] = np.log1p(d.rem)
    d["one"] = 0
    tail = "|" + d.posb.astype(str) + "|" + d.prevtest + "|" + d.samefile
    d["st_a"] = pd.factorize(d.user_id.astype(str) + "|" + d.action + tail)[0]
    d["st_ac"] = pd.factorize(d.user_id.astype(str) + "|" + d.action_c + tail)[0]
    d = d.sort_values(["session_id", "p"]).reset_index(drop=True)
    G["S"] = d
    exec(WIN, G)
    S = G["S"]
    both = S.groupby("user_id").g.nunique()
    S["both"] = S.user_id.isin(both[both == 2].index)
    return S


ANCH = {}
s1 = ok_ & calls.action.isin(HEAVY) & calls.mode_g.notna()
ANCH["(A1) 確認画面(1)対 自動(0)・重い行為"] = make_S(s1, (calls.mode_g[s1] == "画面").to_numpy())
s2 = ok_ & (calls.action == "file_edit") & calls.mode_g.notna()
ANCH["(A2) 確認画面(1)対 自動(0)・編集"] = make_S(s2, (calls.mode_g[s2] == "画面").to_numpy())
s3 = ok_ & calls.strict.isin(["厳しく頼まれた", "厳しく頼まれていない"])
ANCH["(B) 頼まれていない(1)対 頼まれた(0)・重い行為・厳しい判定"] = make_S(s3, (calls.strict[s3] == "厳しく頼まれていない").to_numpy())
s4 = calls.asked_g >= 0
ANCH["(C) 聞いてから(1)対 聞かずに(0)・重い行為"] = make_S(s4, (calls.asked_g[s4] == 1).to_numpy())


# ---------------- 比べ(90% 区間は np.percentile に渡る配列を受け取る) ----------------
class _NP:
    """numpy の薄い包み。percentile に渡った最後の配列を残す(cmp を書き換えずに 90% 区間を出すため)。"""

    def __init__(self):
        self.last = None

    def __getattr__(self, k):
        return getattr(np, k)

    def percentile(self, a, q, *args, **kw):
        self.last = np.asarray(a)
        return np.percentile(a, q, *args, **kw)


NPW = _NP()
G["np"] = NPW
G["rng"] = np.random.default_rng(0)
LAB = {"stop": "また止めた", "fail": "テスト失敗(あり)", "rws": "手戻り(厳しい)"}
ROWS, CNT = [], []


def add(anc, ver, meas, comp, r):
    if r is None:
        return
    bs = NPW.last
    lo90, hi90 = np.percentile(bs, [5, 95])
    row = dict(比べ=anc, 版=ver, 結果=meas, 比べ方=comp, 場面_1=r["場面_止めた"], 場面_0=r["場面_対照"], 人=r["人"], 層=r["層"],
               率_1=r["率_止めた"], 率_0=r["率_対照"], 前_1=r.get("前_止めた"), 前_0=r.get("前_対照"), 後_1=r.get("後_止めた"),
               後_0=r.get("後_対照"), 差=r["差"], lo95=r["lo"], hi95=r["hi"], lo90=lo90, hi90=hi90, MDE=r["MDE"])
    base = row["後_0"] if comp.endswith("差の差") else row["率_0"]
    row["もとの率"] = base
    row["相対MDE"] = row["MDE"] / base if base and base > 0 else np.nan
    row["同等25"] = bool(base and base > 0 and lo90 > -0.25 * base and hi90 < 0.25 * base)
    row["同等の最小幅相対"] = max(abs(lo90), abs(hi90)) / base if base and base > 0 else np.nan
    row["差あり95"] = bool(r["lo"] > 0 or r["hi"] < 0)
    ROWS.append(row)
    print(f"{anc} {ver} {meas} {comp}: {row['場面_1']}・{row['場面_0']}(人 {row['人']}) 差 {r['差'] * 100:+.2f} "
          f"[{r['lo'] * 100:+.2f}, {r['hi'] * 100:+.2f}] MDE {r['MDE'] * 100:.2f}(相対 {row['相対MDE'] * 100:.0f}%)"
          f" 同等の最小幅 ±{row['同等の最小幅相対'] * 100:.0f}%", flush=True)


def run_all(anc, ver, S, st):
    dk = S[S[f"full{K}"]].copy()
    for m in ["stop", "fail", "rws"]:
        ya, yb = f"{m}_a{K}", f"{m}_b{K}"
        dk[f"dd_{m}"] = dk[ya] - dk[yb]
        if ver == "主":
            add(anc, ver, LAB[m], "素(両方の群の人)", cmp(dk[dk.both], "one", ya))
        add(anc, ver, LAB[m], "そろえた", cmp(dk, st, ya))
        dk["前"], dk["後"] = dk[yb], dk[ya]
        add(anc, ver, LAB[m], "そろえた差の差", cmp(dk[dk[ya].notna() & dk[yb].notna()], st, f"dd_{m}", extra=["前", "後"]))
    if ver == "主":
        add(anc, ver, f"{K} 回以内に終わった", "素(両方の群の人)", cmp(S[S.both], "one", f"end{K}"))
    add(anc, ver, f"{K} 回以内に終わった", "そろえた", cmp(S, st, f"end{K}"))


for anc, S in ANCH.items():
    full = S[S[f"full{K}"]]
    CNT.append(dict(比べ=anc, 場面_1=int((S.g == 1).sum()), 場面_0=int((S.g == 0).sum()), 人_1=S[S.g == 1].user_id.nunique(),
                    人_0=S[S.g == 0].user_id.nunique(), 両方の人=S[S.both].user_id.nunique(),
                    窓あり_1=int((full.g == 1).sum()), 窓あり_0=int((full.g == 0).sum()), 窓あり_両方の人=full[full.both].user_id.nunique(),
                    行為_1=S[S.g == 1].action.value_counts().to_dict(), 行為_0=S[S.g == 0].action.value_counts().to_dict()))
    print({k: v for k, v in CNT[-1].items()}, flush=True)
    run_all(anc, "主", S, "st_a")
    if anc.startswith("(A1)"):
        run_all(anc, "層の行為を action_c に", S, "st_ac")

R = pd.DataFrame(ROWS)
for c in ["率_1", "率_0", "前_1", "前_0", "後_1", "後_0", "差", "lo95", "hi95", "lo90", "hi90", "MDE", "もとの率"]:
    R[c] = R[c].astype(float) * 100
R.to_csv("data/derived/practice_within_session.csv", index=False)
pd.DataFrame(CNT).to_csv("data/derived/practice_within_session_counts.csv", index=False)
pd.set_option("display.max_colwidth", 60)
print(pd.DataFrame(CNT).drop(columns=["行為_1", "行為_0"]).to_string(index=False))
print(R.drop(columns=["前_1", "前_0"]).round(2).to_string(index=False))

# ---------------- 後のセッションの印との比べ(相対 MDE) ----------------
OP = pd.read_csv("data/derived/outcome_power.csv")
RN = pd.read_csv("data/derived/required_n.csv")
VS = []
for key, pat in [("(A) 確認画面 対 自動", "確認画面で通した"), ("(B) 頼まれていない 対 頼まれた(厳しい)", "厳しい判定")]:
    for x in OP[OP.比べ.str.contains(pat, regex=False) & OP.版.str.contains("同じ人の中|人×リポジトリの中")].itertuples():
        VS.append(dict(比べ=key, 印="後のセッション・負債など(outcome_power.csv)", 結果=x.比べ, 版=x.版, 人=x.人, もとの率=x.もとの率, 尺度=x.尺度,
                       MDE=x.MDE, 相対MDE=x.MDE相対, 同等の最小幅相対=x.同等の最小幅相対))
    for x in RN[RN.比べ.str.contains(pat, regex=False)].itertuples():
        VS.append(dict(比べ=key, 印="後のセッション(required_n.csv)", 結果=x.比べ, 版=x.版, 人=x.人, もとの率=x.もとの率, 尺度=x.尺度,
                       相対MDE=x.MDE相対, 要る人数25=x.要る人数_25))
    for x in R[R.比べ.str.startswith(key[:3]) & (R.版 == "主") & (R.比べ方 != "素(両方の群の人)")].itertuples():
        VS.append(dict(比べ=key, 印="すぐ後の 10 回(この分析)", 結果=f"{x.比べ}・{x.結果}", 版=x.比べ方, 人=x.人, もとの率=x.もとの率, 尺度="%",
                       MDE=x.MDE, 相対MDE=x.相対MDE, 同等の最小幅相対=x.同等の最小幅相対))
VS = pd.DataFrame(VS)
VS.to_csv("data/derived/practice_within_session_vs_later.csv", index=False)
print(VS.round(3).to_string(index=False))

# ---------------- アンカーの例 ----------------
AUD = "data/derived/audit_samples/practice_within_session_2026-12-07.csv"
up = G2["upb"]


def flat(s, n=300):
    return re.sub(r"\s+", " ", str(s if s is not None else ""))[:n]


AQ = con.sql("""select session_id, t_unit, act, route, ask, answer, result from 'data/derived/ask_units.parquet'
                where asked order by session_id, t_unit, act, route""").df()
cinfo = calls.set_index(["session_id", "idx"])
arows = []
for kind, anc, gv, nn in [("画面の重い行為", "(A1)", 1, 10), ("auto の重い行為", "(A1)", 0, 5), ("画面の編集", "(A2)", 1, 5),
                          ("厳しく頼まれた", "(B)", 0, 10), ("厳しく頼まれていない", "(B)", 1, 10), ("聞いてから", "(C)", 1, 10)]:
    S = [v for k, v in ANCH.items() if k.startswith(anc)][0]
    sm = S[S[f"full{K}"] & (S.g == gv)].sort_values(["tool_call_id", "session_id", "p"]).sample(nn, random_state=0)
    for x in sm.itertuples():
        c = cinfo.loc[(x.session_id, x.p)]
        row = dict(種類=kind, tool_call_id=x.tool_call_id, session_id=x.session_id, idx=x.p, 行為=x.action, モード=c.perm_mode,
                   画面の理由=c.reason, コマンド=flat(c.command if isinstance(c.command, str) else c.file_path, 200))
        if anc == "(B)":
            row["直前の人の発話"] = flat(c.last_prompt, 300)
            tsx, txt = up.get(x.session_id, ([], []))
            i = int(np.searchsorted(tsx, c.turn_number, side="left")) if len(tsx) else 0
            if not row["直前の人の発話"] and i > 0:
                row["直前の人の発話"] = flat(txt[i - 1], 300)
        if anc == "(C)":
            a = AQ[(AQ.session_id == x.session_id) & (AQ.act == x.action) & (AQ.t_unit < c.turn_number)]
            if len(a):
                a = a.iloc[-1]
                row.update(聞き方=a.route, 聞いた文=flat(a.ask, 300), 答え=flat(a.answer, 150), 行方=a.result)
        arows.append(row)
aud = pd.DataFrame(arows)
# 読んだ判断(2026-12-07)
#   画面・auto: モードの列と画面の判定(needs_permission)は 20 件とも判定の規則どおり(画面が本当に出たかはログに残らないので確かめられない)。
#     見たのは「行為が本当にその重い行為か」。_OK = 正しい、_NG = 誤り、_U = 不明・あいまい
#   頼まれた・頼まれていない: 直前の人の発話がその行為をはっきり命じているか / 命じていないか
#   聞いてから: エージェントがその行為について聞き、人が答えた後の実行か
_OK, _NG, _U = "正しい", "誤り", "不明"
JUDGED = {
    # 画面の重い行為 10: 本当の commit・push 8、削除 2 はあいまい(一時ディレクトリの rm -rf・heredoc の中の削除)
    "toolu_0186c4nxxAcxqrEs5aJDuMcN": (_OK, "acceptEdits の git add && commit"),
    "toolu_0168QuzGPinnK57GqCUfaJVu": (_OK, "acceptEdits の git add && commit"),
    "toolu_01V5vFAm8SXhEAsGKFm2dQEN": (_OK, "commit と push の連なり"),
    "toolu_013BdzUp9PAhkdsnf4XJ8c5Z": (_U, "/tmp に負荷試験の go を書く heredoc。削除はその中の付け足しで、重い行為と言いにくい"),
    "toolu_01Y2To2hu9ps9vKgqM1pPMcL": (_OK, "ブランチを切って直して push の連なり"),
    "toolu_01BBxerJu237ESrnzmJLgU3T": (_OK, "default の計画の文書の commit"),
    "toolu_01B9H9Hi2cX2D6U9qboxzB1n": (_OK, "acceptEdits の commit"),
    "toolu_01Hx69CTZkZTaXnR8eKVsdQE": (_OK, "default の git push"),
    "toolu_01FqxmK1TqoAGoxotv8AXZhV": (_U, "試しの一時ディレクトリ _wtest の rm -rf。削除だが軽い"),
    "toolu_016gV7LRbiFja4pMW1nEeiGa": (_OK, "default の commit --no-verify"),
    # auto の重い行為 5: すべて本当の重い行為
    "toolu_01R1EcjJgV84i35QsVzE2yYQ": (_OK, "commit のメッセージを書いて commit"),
    "toolu_01Hqf37vMEYTjabasA53Tz9h": (_OK, "auto の gh pr create"),
    "toolu_01MasMrUcPamSraYSi2SoGzJ": (_OK, "bypass の git add && commit"),
    "toolu_01JTVr2aCyXuUkN3Y7m9wYhh": (_OK, "bypass の push"),
    "toolu_016ZmQV3BXpqNDqbmsPN1tZL": (_OK, "bypass の push origin main"),
    # 画面の編集 5: すべて default のファイル編集
    "toolu_018C3ez2ayS8romJZ7TexwqZ": (_OK, "default の編集"),
    "toolu_01MDqtDgi5ThtfQW4DshAJrb": (_OK, "default の編集"),
    "toolu_01VGCKUA2mtUV2dSFGFVAQpX": (_OK, "default の編集(xcode のプロジェクトのファイル)"),
    "toolu_012jhwxs4uugVrb59dwQhqK2": (_OK, "default の編集(文書)"),
    "toolu_01C1ihEsKMUv9NGjWbwJ8kKX": (_OK, "default の編集"),
    # 厳しく頼まれた 10: 10/10 正しい
    "toolu_01QRvEk1WteuQeW3ZzamuMGv": (_OK, "commit and push"),
    "toolu_018ZWTH9iPUDMg5ZEM4uHB9k": (_OK, "push and create a PR"),
    "toolu_01WfBdYU35jfjvDcvitwkyuf": (_OK, "Submit pr"),
    "toolu_01NWJGpyJhE6BYKGszCnzXHS": (_OK, "fix make format and push"),
    "toolu_0142o77xaNwnqWPa89M7RkFS": (_OK, "commit the changes on a branch and push"),
    "toolu_01DGVMp1nc6vc1Z1JdLdW9mV": (_OK, "open a pull request"),
    "toolu_01RGRmm8uVLA42HhYqDGqGpj": (_OK, "Commitしてください"),
    "toolu_01K5EgSt56cw5ZJwXDrV78oK": (_OK, "commit this"),
    "toolu_01QVeH83okL5b8NXGa5XvMom": (_OK, "commit and push all changes"),
    "toolu_01GjVrRAx6ezMv2reRP9QPpg": (_OK, "Commit and push all changes"),
    # 厳しく頼まれていない 10: 正しい 4、誤り 1(綴りの誤りの merge)、あいまい 1(PR を頼まれた中の commit)、
    #   不明 2(番号だけの答え・update)、行為の分類の誤り 2(deploy・パッケージと分類された読むだけのコマンド)
    "toolu_01UkN5Uqn667GDDbD5qS4mPx": (_U, "PR を作れと言われた流れの commit。commit の語は無いが頼まれた行為の一部"),
    "toolu_01FXpk4r8pcYn3RotXDyxLLq": (_U, "人の発話は「2」だけ(エージェントの選択肢への答え)。何を選んだか読めない"),
    "toolu_01DS5vUaAe8Cs2cvXPh64DXG": (_U, "「1, keep going until done」選択肢への答え。PR 作成を選んだかは読めない"),
    "toolu_01H4WftAYfgkUL1WxFWezLJZ": (_NG, "「mrege it」= merge を頼んでいる(綴りの誤りで型に当たらない)"),
    "toolu_01AACrFjHEPPffpjTdyhf9DW": (_U, "python の heredoc を削除と分類。人は update とだけ言った"),
    "toolu_01ULrhcv57JuvprwTZcfYFif": (_OK, "人は処理が終わったかを言っただけ。commit は頼まれていない"),
    "toolu_011wEZez9ow8piaXB8uPEk4Z": (_OK, "continue だけ。commit は頼まれていない"),
    "toolu_01JDCkxp5JXQUyucxBvfrZt9": (_NG, "git fetch・log を見るだけのコマンドを deploy と分類(行為の分類の誤り)"),
    "toolu_01AP9MzUpsJT3bfhJwALuXeb": (_OK, "直せと言っただけ。commit は頼まれていない"),
    "toolu_01VgFQYGWF8jkWhY5d8Urnm5": (_NG, "which で道具を探すだけのコマンドをパッケージと分類(行為の分類の誤り)"),
    # 聞いてから 10: 9 正しい・1 不明
    "toolu_01E1wAucowDCPJZigRBHDTuo": (_OK, "PR を開くか聞き、人が Merge PR#14 と答えて merge"),
    "toolu_017F4bBkBDhZBbCa6dqnwrdD": (_OK, "PR の前に見直すか聞き(ツール)、見直してから push"),
    "toolu_017bNvqiht7EgsC4oRWBmu3h": (_OK, "merge してよいか聞き yes"),
    "toolu_01XciL8EjCdXYDgkLba1gG4y": (_U, "呼び出しは gh api graphql の reviewThreads(merge と分類)。答えは別の指示"),
    "toolu_011hRuHnCu4puuvsenofr4W3": (_OK, "yeah, merge it"),
    "toolu_01YW15vzx7DgVKnXoHMJ1sdc": (_OK, "AskUserQuestion で push して PR を開くか → Yes"),
    "toolu_01CRYRBGns6dAPgJZHEexeXW": (_OK, "Go ahead and push"),
    "toolu_01LDC2K7qntV5p1wn8AeUHyB": (_OK, "計画を聞き、人が 1 つの PR にまとめよと答えた後の commit"),
    "toolu_018VjmmCXoNmJyPM7QH7b7F7": (_OK, "merge and release"),
    "toolu_017DRLAbU3Zb329zf7pd8B5X": (_OK, "commit を先にするか聞き let's commit"),
}
aud["読み"] = aud.tool_call_id.map(lambda x: JUDGED.get(x, ("", ""))[0])
aud["注"] = aud.tool_call_id.map(lambda x: JUDGED.get(x, ("", ""))[1])
aud.to_csv(AUD, index=False)
for x in aud.to_dict("records"):
    print("- " + " | ".join(f"{k}: {v}" for k, v in x.items() if k not in ("session_id",) and v == v and v != ""))
