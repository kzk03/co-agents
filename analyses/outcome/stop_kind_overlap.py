"""KKK4(査読 F4 処置の後の量): 止めた後の区分を決める窓と、結果の 10 手の窓の重なりを測り、重ならない 2 つの版で比べ直す。

背景
  within_session_outcomes.py(主張 39)と within_session_by_kind.py(ZZZ3)は、止めた後の 10 回の呼び出しの結果(また止めた・テスト失敗・
  自分の書いた行の書き直し)を、止めなかった似た場面と比べる。ところが止めた後の区分(やめさせた・直させた・別の作業に変えさせた・
  確認してから通した)は veto_labels.py・split_stop.py で「止めた後の人の返事から 3 往復(3 回目の人の発話まで)」の行動で決めており、
  この窓は結果の 10 手と重なる。処置の後の行動で場面を選んでいる(直させた → 定義上書き直しが入る、止めたまま → すぐ終わる)疑い。

何をしたか
  within_session_outcomes.py の源を、印の文字列で切って exec する(書き写さない): 「場面」の節の手前まで(partA)、場面の節(主張 39 の止めた場面
    = 直させた or 中断して指示、partS)、「# 対照: 通った呼び出し」から「ROWS, CNT = [], []」の手前まで(partB = 対照・層・窓・cmp)。
    within_session_by_kind.py の源から rows_for・push(区分ごとの比べ)と contrast(区分の間の差)の定義だけを exec する。
  区分を決める窓の終わり E(人の発話の turn_number): veto_labels.py と同じ人の発話(Claude Code の user_prompt、'[Request interrupted'・'<' で
    始まるものを除く)で、E = t_ans の後の 3 回目の人の発話(veto_labels.py の nth_prompt_after(t_ans, 3)。無ければ ∞)。窓 = turn ≤ E の呼び出し。
    場面(拒否の塊)に拒否が複数あれば E の最大。中断して指示の場面は E = 呼び出し q の turn の後の 4 回目の人の発話(中断の後の指示の発話 = t_ans に
    当たり、その後 3 回)。対照は E = 呼び出しの turn の後の 4 回目(理由の文の無い止め = 9 割の場合と同じ形)。感度: 対照を 3 回目に。
  (1) 重なり: 窓の量のある場面(前後に 10 回)で、結果の呼び出し q+1 … q+10 のうち turn ≤ E のものの数。区分ごと(区分は既存の 4 区分)。
  (2) 版 A(区分を止めた直後の人の 1 発話だけで決める): veto_labels の reason_text(拒否の理由の文、無ければ次の人の発話)に、順に
      確認(続けて・go ahead などだけの発話)→ 直させた(instead・should・use・just・only・actually・ではなく・違う・使って など)→
      やめさせた(no・stop・wait・don't・不要・待って など、または問いだけの発話)→ 残り = 別の作業に変えさせた、を当てた(rule_kind)。
      止めた場面の集まりは label_k3 が 除外 でないもの(= 返事の発話がある)で、後の行動を使わない。場面の区分は塊の最初の拒否(tool_call_id 順)の区分、
      区分の混ざった塊は除く。比べは within_session_by_kind.py と同じ(区分ごと × 素・そろえた・そろえた差の差 × また止めた・テスト失敗・
      手戻り(厳しい)、10 回以内に終わった は素・そろえた)と、直させた − ほかの区分の差(同じ人の重み)。
  (3) 版 B(結果の窓を区分の窓の後から始める): 結果の呼び出し = s … s+9、s = (turn ≤ E の最後の呼び出し)+ 1(q より前にはしない)。
      また止めた = 窓の呼び出しの拒否 + 窓の呼び出しの間のすき間(s+1 … s+9)の中断(もとと同じ形)。窓の量は s+9 ≤ n−1 かつ p ≥ 10 の場面だけ。
      前の窓(差の差)はもとと同じ p−10 … p−1。対照も同じ規則で E を決めてずらす。10 回以内に終わった は出さない(窓の始まりが後の行動で決まるため)。
      主張 39 の場面(直させた or 中断して指示)と、区分ごと(既存の 4 区分)と、区分ごとの間の差。
  乱数: 各ブロック(B 全体・B 全体の対照の感度・A 区分ごと・A の区分の間・B 区分ごと・B の区分の間)の前に default_rng(0) に置き直す。人を単位の bootstrap 2000 回。
  前(before)の数字は within_session_outcomes.csv・within_session_by_kind.csv・within_session_by_kind_contrast.csv をそのまま読む(再計算しない)。
  例: 版 A の区分と既存の区分を、既存の区分ごとに 5 件(tool_call_id で並べて random_state=0)読み、発話に対して A の区分が合うかを判断した(JUDGED)。

使ったデータ
  data/derived/tool_calls_cond.parquet、veto_labels.parquet、stop_split.parquet、turn_interrupts.parquet、data/swe-chat/conversations.parquet、
  data/derived/within_session_outcomes.csv・within_session_by_kind.csv・within_session_by_kind_contrast.csv(前の数字)

出力
  data/derived/stop_kind_overlap_overlap.csv   区分ごとの重なり(結果の 10 手のうち区分の窓の中の数)
  data/derived/stop_kind_overlap_kindA.csv     既存の区分 × 版 A の区分 の件数(veto_labels の単位)
  data/derived/stop_kind_overlap.csv           版(前・A・B)× 場面の集まり × 結果 × 比べ の件数・率・差・区間・MDE
  data/derived/stop_kind_overlap_contrast.csv  直させた − ほかの区分(前・A・B)
  data/derived/audit_samples/stop_kind_overlap_2026-12-07.csv  版 A の区分の例と読み

再現手順
  docker compose run --rm -T app python analyses/outcome/stop_kind_overlap.py(seed 0、人を単位の bootstrap 2000 回)
  前提: within_session_outcomes.py・within_session_by_kind.py の出力と入力、split_stop.py の stop_split.parquet。

結果(2026-12-07、k=10、差は %ポイント、[ ] は人を単位の 95% 区間。実行 約 8 分。2 回流して 5 つの出力の md5 が一致)
  (1) 重なり(前後に 10 回ある止めた場面、区分は既存): 区分の窓(返事の後 3 往復)は止めた後の呼び出し 中央値 20 回。
      結果の 10 手のうち窓の中: 平均 8.8、1 つ以上 98%、10 手すべて 78%(直させた 9.4・すべて 85%、別の作業 8.8・75%、確認 8.7・76%、
      止めたまま 2.0・8%(後に作業が無い))。主張 39 の場面でも 平均 8.9・すべて 79%(中断して指示も 8.2・72%)。
      → 結果の 10 手は、ほぼ「区分を決めた窓の中」を数えていた。
  (2) 版 A(直後の 1 発話の規則): 既存の区分との一致 38.8%(1,874 件)。直させた 985 のうち A でも直させた 387、別の作業 366、やめさせた 185。
      例 40 件を読んだ(組 1 は規則を直すのに使った 20、組 2 は直した規則の確かめ 20): 組 2 で発話の読みに合う 11・合わない 5・不明 4
      (読める 16 件で 69%)。外れは手がかりの語の無い直し(韓国語・「〜も commit して」・「param として持っている」)と、? の無い質問。
      区分ごと(そろえた差の差): 手戻り(厳しい) 直させた +4.9 [+1.1, +8.3] → A +0.3 [−5.3, +5.4]、やめさせた全体 +0.3 → A +5.5 [+1.5, +9.3]、
      別の作業 +0.2 → A +6.8 [+1.5, +12.0]。直させた − やめさせた全体 +4.6 [−2.1, +11.3] → A −5.3 [−13.1, +1.6]。全部の区分 +3.1 → A +3.3 [+0.5, +5.9]。
      また止めた・テスト失敗はどの区分も 0 を挟むか小さい(A 別の作業 テスト失敗 そろえた −1.9 [−3.5, −0.5] は前と同じ向き)。
      10 回以内に終わった 止めたまま +22.5 [+13.8, +33.3] → A +1.1 [−2.9, +5.3](定義上の帰結だった)。
  (3) 版 B(結果の窓を区分の窓の後から): 窓のある止めた場面は 1,394 → 1,087(192 人)。主張 39 の数字(そろえた / 差の差、MDE):
      また止めた   前 +0.9 [−2.0, +3.6] / −0.8 [−2.7, +1.1] → B +4.4 [+1.7, +6.8](3.7)/ +2.8 [−0.9, +6.4](5.2)
                   (対照を 20 回ずらす: +7.1 [+4.4, +9.4] / +4.7 [+1.4, +8.2]、対照を 3 回目の発話で: +2.8 [−0.0, +5.1] / +1.4 [−1.7, +4.9])
      テスト失敗   前 −1.3 [−2.3, −0.3] / −0.8 [−2.1, +0.4] → B +0.3 [−1.0, +1.6](1.9)/ +1.0 [−0.5, +2.5](2.2)
                   (20 回ずらす: −1.6 [−3.0, −0.3] / −1.0 [−2.7, +0.5]、3 回目: +0.2 / +0.9)
      手戻り(厳しい) 前 +3.8 [+1.2, +6.3] / +2.9 [−0.0, +5.8] → B +0.9 [−2.4, +4.0](4.7)/ +0.3 [−3.2, +4.2](5.2)
                   (20 回ずらす: −2.1 [−5.6, +1.1] / −3.3 [−7.2, +0.2]、3 回目: +1.6 / +1.0)
      区分ごと(B、そろえた差の差): 直させた 手戻り +4.9 → −0.4 [−4.9, +4.5](20 回ずらす −5.2 [−10.3, −0.3])、また止めた −2.4 → +3.9 [−1.6, +9.5]、
      やめさせた全体 手戻り +0.3 → +1.6、また止めた +3.0 → −2.0。直させた − やめさせた全体 手戻り +4.6 → B −2.0 [−9.8, +5.9]。
  読み:
    - 「書き直しの増えは 直させた に寄る」は残らない。A では寄りが逆向き(やめさせた・別の作業 の方が多い)になり、B では 直させた の増えが消える。
      全体の書き直しの増え(+3.8)も B では +0.9(差の差 +0.3)で、区分を決めた窓の中(指示に沿ったやり直し)の書き直しを数えていた読みに合う。
    - 「テスト失敗に差は無い」は残る(B で +0.3・差の差 +1.0、MDE 約 2pt)。
    - 「また止めた に差は無い」は窓の始め方に左右される: B では そろえた +2.8〜+7.1(対照のずらし方による)、差の差 +1.4〜+4.7 で、
      対照のずらし方が呼び出しの数(20 回)のときだけ差の差の区間が 0 を外れる。窓を後ろにすると、止めた場面の後にまた止めが少し多い向き。
  注意:
    - 版 B の対照のずらし方は決めきれない: 発話 4 回の後(主)では対照は中央値 49 回後ろへ、止めた場面は 21 回。20 回の一律ずらしでは
      呼び出しの数は合うが、発話の区切りは合わない。3 通りを並べた。
    - 版 B は区分の窓の中でセッションが終わった場面(E = ∞、13〜15%)が抜ける(窓の量は後に 10 回ある場面だけ)。止めたまま はほぼ全部が抜けない
      (区分の窓が短い)が、32 人で何も言えない。10 回以内に終わった は B では出していない。
    - 版 A の規則は読める例で 7 割ほどしか合わず、既存の区分との一致は 39%。A の区分の差は、区分の取り違えで薄まる(差が 0 に寄る)方向の誤りを含む。
      A は「人が何と言ったか」の区分で、既存の区分(エージェントが後に何をしたか)とは別のものを測っている。
    - 前の数字は within_session_outcomes.csv・within_session_by_kind.csv をそのまま読んだ(この実行の乱数とは別)。
"""
import re
import sys

import numpy as np
import pandas as pd

sys.path.insert(0, "lib")

SRC = "analyses/outcome/within_session_outcomes.py"
SRC2 = "analyses/outcome/within_session_by_kind.py"
src = open(SRC, encoding="utf-8").read()
src2 = open(SRC2, encoding="utf-8").read()
M1, M2, M3 = "cidx = calls.set_index", "# 対照: 通った呼び出し", "\nROWS, CNT = [], []"
F1, F2, F3, F4 = "def rows_for(", "\nOUT = []", "def contrast(", "\nrng2 = np.random"
for s_, ms in [(src, (M1, M2, M3)), (src2, (F1, F2, F3, F4))]:
    for m in ms:
        assert s_.count(m) == 1, m
partA = src[:src.index(M1)]
partS = src[src.index(M1):src.index(M2)]
partB = src[src.index(M2):src.index(M3)]
defs1 = src2[src2.index(F1):src2.index(F2)]
defs2 = src2[src2.index(F3):src2.index(F4)]
G = {"__name__": "within_session_base"}
exec(compile(partA, SRC, "exec"), G)
calls, con = G["calls"], G["con"]
K = 10
pd.set_option("display.width", 250)
pd.set_option("display.max_rows", 500)
pd.set_option("display.max_colwidth", 120)

# ---------------- 人の発話と窓の終わり ----------------
con.register("sess", pd.DataFrame({"session_id": np.sort(calls.session_id.unique())}))
up = con.sql("""select session_id, turn_number t from 'data/swe-chat/conversations.parquet' join sess using (session_id)
                where agent = 'Claude Code' and turn_type = 'user_prompt'
                  and content not like '[Request interrupted%' and content not like '<%'
                order by session_id, t""").df()
UP = {s: g.t.to_numpy(float) for s, g in up.groupby("session_id")}
# 呼び出しの turn(並びの順で単調にするため cummax)
calls["tcm"] = calls.groupby("session_id").turn_number.cummax()
CT_ = {s: g.tcm.to_numpy(float) for s, g in calls.groupby("session_id")}


def nth_after(sid, t, k):
    """セッションごとに、turn t の後の k 回目の人の発話の turn(無ければ inf)。veto_labels.py の nth_prompt_after と同じ。"""
    out = np.full(len(t), np.inf)
    df = pd.DataFrame({"s": np.asarray(sid), "t": np.asarray(t, float)})
    for s, g in df.groupby("s", sort=False):
        arr = UP.get(s)
        if arr is None:
            continue
        tt = g.t.to_numpy()
        fin = np.isfinite(tt)
        i = np.searchsorted(arr, np.where(fin, tt, 0), side="right") + k - 1
        ok = fin & (i < len(arr))
        r = np.full(len(tt), np.inf)
        r[ok] = arr[i[ok]]
        out[g.index.to_numpy()] = r
    return out


def last_call_le(sid, E):
    """turn ≤ E の最後の呼び出しの idx(E = inf ならセッションの最後)。"""
    out = np.full(len(E), -1, int)
    df = pd.DataFrame({"s": np.asarray(sid), "E": np.asarray(E, float)})
    for s, g in df.groupby("s", sort=False):
        arr = CT_[s]
        out[g.index.to_numpy()] = np.searchsorted(arr, g.E.to_numpy(), side="right") - 1
    return out


# ---------------- 版 A の規則 ----------------
APPROVE = re.compile(r"(?i)^\W*(sorry[^a-z]*(i\s+)?(mis\w*|typo)\w*[\s,.]*)?(ok(ay)?|yes|yep|y|sure|go|go ahead|go on|proceed|continue|carry on|"
                     r"keep going|resume|do it|try again|again|retry|go for it|lgtm|looks good|approved?|you can continue|please continue|"
                     r"pick up where you left off|続けて(ください)?|進めて(ください)?|どうぞ|はい|いいよ|ok です|お願いします?|계속(해|해줘)?|진행(해|해줘)?)\W*(please)?\W*$")
CORR = re.compile(r"(?i)\binstead\b|\brather\b|\bwrong\b|\bincorrect\b|\bshould\b|\bshouldn'?t\b|\buse\b|\bnot\s+\S+(\s+\S+)?\s*,?\s*but\b|"
                  r"\bactually\b|\bfix\b|\bchange\b|\brename\b|\bremove\b|\bexclude\b|\bmake (it|sure|the)\b|\bkeep\b|\bjust\b|\bonly\b|"
                  r"\brephrase\b|\bwithout\b|\bdon'?t (add|use|include|change|modify|touch|create|put)\b|"
                  r"\bdo not (add|use|include|change|modify|touch|create|put)\b|\bas well\b|\balso\b|"
                  r"ではなく|じゃなく|代わりに|違う|ちがう|使って|直して|変えて|にして|だけ|아니|말고|대신|pas ça|не так")
STOP = re.compile(r"(?i)^\W*(no\b|non\b|nein\b|nope|stop|wait|hold on|hold up|never ?mind|nvm|cancel|abort|skip|don'?t\b|do not\b|not now|no need|not needed)|"
                  r"\bno need\b|\bnot needed\b|\bdon'?t need\b|\bdont need\b|\bstop\b|\bdon'?t (do|run|push|commit)\b|"
                  r"やめ|不要|いらない|要らない|しないで|待って|ストップ|하지 ?마|멈춰|그만")
QUES = re.compile(r"(?i)[?？]\s*$|^\W*(why|what|how|which|where|is|are|does|do|did|can|could|would|will|should)\b|なぜ|なんで|どうして|ですか|ますか")
# 2 版目(初めの 20 件を読んで足した): 続けて系で始まる短い発話(「but」なし)・「I meant yes」も確認
APPROVE2 = re.compile(r"(?i)^\W*(okay,? |ok,? |sorry,? )?(i'?m back[:,.]?\s*)?(i meant yes|continue|proceed|go ahead|carry on|keep going|resume|"
                      r"pick up (from )?where you left off)\b")


def rule_kind(text):
    """止めた直後の人の 1 発話だけから 4 区分を決める(上から順に当てる)。"""
    t = " ".join(str(text or "").split())
    if not t:
        return "やめさせた"
    if APPROVE.search(t) or (APPROVE2.search(t) and len(t) <= 80 and not re.search(r"(?i)\bbut\b", t)):
        return "確認してから通した"
    if CORR.search(t):
        return "直させた"
    if STOP.search(t):
        return "やめさせた"
    if QUES.search(t) and len(t) <= 300:
        return "やめさせた"
    return "別の作業に変えさせた"


# ---------------- 止めた(区分つき)の単位 ----------------
v = con.sql("""select session_id, tool_call_id, t, t_ans, has_fb, label_k3, act, reason_text from 'data/derived/veto_labels.parquet'
               where not coalesce(is_entireio, false) and label_k3 in ('やめさせた', '直させた', '確認してから通した')
               order by session_id, tool_call_id""").df()
ss = pd.read_parquet("data/derived/stop_split.parquet", columns=["tool_call_id", "stop_kind"]).sort_values("tool_call_id")
ss = ss.drop_duplicates("tool_call_id")
v = v.merge(ss, on="tool_call_id", how="left")
v["kind"] = v.label_k3.where(v.label_k3 != "やめさせた", v.stop_kind.map({"別の作業に移った": "別の作業に変えさせた"}).fillna("やめさせた"))
v["kindA"] = [rule_kind(x) for x in v.reason_text]
v["E"] = nth_after(v.session_id.to_numpy(), v.t_ans.to_numpy(float), 3)
XT = pd.crosstab(v.kind, v.kindA, margins=True)
XT.to_csv("data/derived/stop_kind_overlap_kindA.csv")
print("既存の区分 × 版 A の区分:\n", XT, "\n一致", round((v.kind == v.kindA).mean() * 100, 1), "%  理由の文あり", round(v.has_fb.mean() * 100, 1), "%",
      "  E = ∞", round((~np.isfinite(v.E)).mean() * 100, 1), "%", flush=True)

vv = v.merge(calls[["tool_call_id", "session_id", "idx", "rs", "re"]], on=["tool_call_id", "session_id"], how="left")
vv = vv[vv.idx.notna() & vv.rs.notna()].copy()
vv["p"], vv["q"] = vv.rs.astype(int), vv.re.astype(int)
agg = (vv.sort_values(["session_id", "p", "tool_call_id"]).groupby(["session_id", "p"])
       .agg(q=("q", "max"), nk=("kind", "nunique"), nkA=("kindA", "nunique"), kind=("kind", "first"), kindA=("kindA", "first"),
            E=("E", "max"), stop_tcid=("tool_call_id", "first"), reason=("reason_text", "first")).reset_index())
print(f"場面 {len(agg)}、既存の区分の混ざり {int((agg.nk > 1).sum())}、A の区分の混ざり {int((agg.nkA > 1).sum())}", flush=True)
SCk = agg.copy()
SCk["g"] = 1
SCk["kind0"] = SCk.kind
SCk["kind"] = SCk.kind0.where(SCk.nk == 1)  # partB は kind 列を通すだけ

# ---------------- 主張 39 の場面(直させた or 中断して指示)----------------
exec(compile(partS, SRC, "exec"), G)
SC39 = G["SC"].copy()
Ev = vv[vv.label_k3 == "直させた"].groupby(["session_id", "p"]).E.max()
SC39["E_v"] = [Ev.get((s, p_), np.nan) for s, p_ in zip(SC39.session_id, SC39.p)]
tq = calls.set_index(["session_id", "idx"]).turn_number
SC39["tq"] = tq.loc[list(zip(SC39.session_id, SC39.q))].to_numpy(float)
SC39["E_i"] = np.where(SC39.kind.str.contains("中断して指示"), nth_after(SC39.session_id.to_numpy(), SC39.tq.to_numpy(), 4), np.nan)
SC39["E"] = np.fmax(SC39.E_v.to_numpy(float), SC39.E_i.to_numpy(float))
print("主張 39 の場面", len(SC39), SC39.kind.value_counts().to_dict(), "E = ∞", int((~np.isfinite(SC39.E)).sum()), flush=True)


def build(SC):
    G["SC"] = SC.drop(columns=[c for c in ["E_v", "E_i", "tq"] if c in SC.columns])
    exec(compile(partB, SRC, "exec"), G)
    S = G["S"]
    ct = S.g == 0
    tp = calls.set_index(["session_id", "idx"]).turn_number.loc[list(zip(S.session_id[ct], S.p[ct]))].to_numpy(float)
    S["E4"] = S.E.astype(float)
    S["E3"] = S.E.astype(float)
    S.loc[ct, "E4"] = nth_after(S.session_id[ct].to_numpy(), tp, 4)
    S.loc[ct, "E3"] = nth_after(S.session_id[ct].to_numpy(), tp, 3)
    for c in ["E4", "E3"]:
        lc = last_call_le(S.session_id.to_numpy(), S[c].to_numpy())
        S[f"s_{c}"] = np.maximum(lc, S.q.to_numpy()) + 1
    # 感度: 対照を呼び出しの数で一律にずらす(止めた場面の区分の窓の呼び出しの中央値 約 20 に合わせる)。止めた場面は E4 と同じ
    S["s_D20"] = np.where(ct, np.minimum(S.q.to_numpy() + 1 + 20, S.n.to_numpy()), S.s_E4.to_numpy())
    return S.reset_index(drop=True)


ssum = G["ssum"]


def b_window(S, ecol):
    """版 B の結果の窓(s … s+K−1)を、もとの列名(stop_a10 ほか)に入れた S の写しを返す。"""
    d = S.copy()
    off, s_, n_, p_ = d.off.to_numpy(), d[f"s_{ecol}"].to_numpy(), d.n.to_numpy(), d.p.to_numpy()
    a1, b1 = off + s_, off + np.minimum(s_ + K - 1, n_ - 1)
    a2, b2 = off + s_ + 1, off + np.minimum(s_ + K - 1, n_)
    d[f"full{K}"] = (s_ + K - 1 <= n_ - 1) & (p_ >= K)
    d[f"stop_a{K}"] = ((ssum("HC", a1, b1) + ssum("HI", a2, b2)) > 0).astype(float)
    for nm, arr in [("fail", "FF"), ("rws", "RS")]:
        d[f"{nm}_a{K}"] = (ssum(arr, a1, b1) > 0).astype(float)
    d[f"end{K}"] = np.nan
    for m in ["stop", "fail", "rws"]:
        d[f"dd_{m}"] = d[f"{m}_a{K}"] - d[f"{m}_b{K}"]
    return d


S39 = build(SC39)
Sk = build(SCk)
cmp = G["cmp"]
for S_ in (S39, Sk):
    for m in ["stop", "fail", "rws"]:
        S_[f"dd_{m}"] = S_[f"{m}_a{K}"] - S_[f"{m}_b{K}"]

# ---------------- (1) 重なり ----------------
ORD = ["直させた", "別の作業に変えさせた", "やめさせた", "確認してから通した"]


def overlap(S, label_col, name):
    d = S[(S.g == 1) & S[f"full{K}"]].copy()
    lc = last_call_le(d.session_id.to_numpy(), d.E.to_numpy(float))
    d["ov"] = np.clip(lc - d.q.to_numpy(), 0, K)
    d["gap"] = np.maximum(lc, d.q.to_numpy()) - d.q.to_numpy()
    rows = []
    for k_, g in [("全部", d)] + [(k_, d[d[label_col] == k_]) for k_ in ORD + ["中断して指示", "中断して指示+直させた"] if (d[label_col] == k_).any()]:
        rows.append(dict(場面=name, 区分=k_, 場面数=len(g), 人=g.user_id.nunique(), 重なり_平均=g.ov.mean(), 重なり_中央値=g.ov.median(),
                         重なり1以上=(g.ov >= 1).mean() * 100, 重なり10=(g.ov == K).mean() * 100, E無限=(~np.isfinite(g.E)).mean() * 100,
                         区分の窓の呼び出し_中央値=g.gap.median()))
    return rows


OV = pd.DataFrame(overlap(Sk[Sk.kind.notna() | (Sk.g == 0)], "kind", "区分ごと(既存の区分)") + overlap(S39, "kind", "主張 39(直させた or 中断して指示)"))
OV.to_csv("data/derived/stop_kind_overlap_overlap.csv", index=False)
print("\n重なり(結果の 10 手のうち区分の窓の中):\n", OV.round(2).to_string(index=False), flush=True)
# 対照のずれ(参考)
for nm, S_ in [("区分ごと", Sk)]:
    c = S_[(S_.g == 0) & S_[f"full{K}"]]
    print(f"{nm} 対照の窓のずれ(呼び出しの数、中央値): E4 {np.median(c.s_E4 - c.q - 1):.0f}・E3 {np.median(c.s_E3 - c.q - 1):.0f}; "
          f"止めた {np.median((S_.s_E4 - S_.q - 1)[(S_.g == 1) & S_[f'full{K}']]):.0f}", flush=True)

# ---------------- 比べ ----------------
G.update(K=K, LAB={"stop": "また止めた", "fail": "テスト失敗(あり)", "rws": "手戻り(厳しい)", "end": "10 回以内に終わった"}, MIN_PEOPLE=30, G=G)
exec(compile(defs1, SRC2, "exec"), G)
exec(compile(defs2, SRC2, "exec"), G)
rows_for, contrast = G["rows_for"], G["contrast"]
KINDS = ORD
KSET = {"やめさせた(止めたまま)": ["やめさせた"], "別の作業に変えさせた": ["別の作業に変えさせた"],
        "やめさせた全体(止めたまま+別の作業)": ["やめさせた", "別の作業に変えさせた"], "直させた": ["直させた"],
        "確認してから通した": ["確認してから通した"], "全部の区分": KINDS}
G["KSET"] = KSET
OUT = []


def run_block(ver, scene_set, S, sets):
    G["rng"] = np.random.default_rng(0)
    CT = S[S.g == 0]
    for kn, ks in sets.items():
        tmp = []
        sel = (S.g == 1) if ks is None else ((S.g == 1) & S.kind.isin(ks))
        rows_for(pd.concat([S[sel], CT]), kn, "全部", tmp)
        for r in tmp:
            OUT.append(dict(版=ver, 場面の集まり=scene_set, **r))


# 版 B 全体(主張 39 の場面)。対照は E4(主)と E3(感度)
run_block("B(区分の窓の後から)", "主張 39(直させた or 中断して指示)", b_window(S39, "E4"), {"全体": None})
run_block("B(区分の窓の後から、対照 20 回ずらす)", "主張 39(直させた or 中断して指示)", b_window(S39, "D20"), {"全体": None})
run_block("B(区分の窓の後から、対照 3 回目)", "主張 39(直させた or 中断して指示)", b_window(S39, "E3"), {"全体": None})
# 版 A 区分ごと
SA = Sk.copy()
SA = SA[(SA.g == 0) | (SA.nkA == 1)].copy()
SA["kind"] = SA.kindA
run_block("A(直後の 1 発話)", "区分ごと", SA, KSET)
# 版 B 区分ごと(既存の区分)
SB = b_window(Sk[(Sk.g == 0) | Sk.kind.notna()], "E4")
run_block("B(区分の窓の後から)", "区分ごと", SB, KSET)
run_block("B(区分の窓の後から、対照 20 回ずらす)", "区分ごと", b_window(Sk[(Sk.g == 0) | Sk.kind.notna()], "D20"),
          {k_: KSET[k_] for k_ in ["直させた", "やめさせた全体(止めたまま+別の作業)", "全部の区分"]})
R = pd.DataFrame(OUT)

# 区分の間の差(直させた − ほか)
CR = []
for ver, S_ in [("A(直後の 1 発話)", SA), ("B(区分の窓の後から)", SB)]:
    G["rng2"] = np.random.default_rng(0)
    kinds = ["直させた"] + [x for x in KSET if x not in ("直させた", "全部の区分")]
    dfull = S_[S_[f"full{K}"]].copy()
    for m in ["stop", "fail", "rws"]:
        for comp, y, d in [("そろえた", f"{m}_a{K}", dfull),
                           ("そろえた差の差", f"dd_{m}", dfull[dfull[f"{m}_a{K}"].notna() & dfull[f"{m}_b{K}"].notna()])]:
            for r in contrast(d, y, "st_u", kinds):
                CR.append(dict(版=ver, 基準の区分="直させた", 結果=G["LAB"][m], 比べ=comp, **r))
                print(f"{ver} 直させた − {r['比べる区分']} {G['LAB'][m]} {comp}: {r['差']:+.2f} [{r['lo']:+.2f}, {r['hi']:+.2f}]", flush=True)
CR = pd.DataFrame(CR)

# ---------------- 前の数字(既存の出力)を並べる ----------------
w0 = pd.read_csv("data/derived/within_session_outcomes.csv")
w0 = w0[(w0.版 == "直させた or 中断して指示") & (w0.k.astype(str) == "10") & w0.結果.isin(["また止めた", "テスト失敗(あり)", "手戻り(厳しい)", "10 回以内に終わった"])
        & w0.比べ.isin(["素", "そろえた", "そろえた差の差"])]
pre39 = w0.assign(版="前(もと)", 場面の集まり="主張 39(直させた or 中断して指示)", 区分="全体", 行為="全部")
k0 = pd.read_csv("data/derived/within_session_by_kind.csv")
prek = k0[k0.行為 == "全部"].assign(版="前(もと)", 場面の集まり="区分ごと")
ALL = pd.concat([pre39, prek, R], ignore_index=True)
cols = ["版", "場面の集まり", "区分", "結果", "比べ", "場面_止めた", "場面_対照", "人", "率_止めた", "率_対照", "前_止めた", "前_対照", "後_止めた",
        "後_対照", "差", "lo", "hi", "MDE", "もとの率", "相対MDE", "注"]
ALL = ALL[[c for c in cols if c in ALL.columns]]
ALL.to_csv("data/derived/stop_kind_overlap.csv", index=False)
c0 = pd.read_csv("data/derived/within_session_by_kind_contrast.csv").assign(版="前(もと)")
CRA = pd.concat([c0, CR], ignore_index=True)
CRA.to_csv("data/derived/stop_kind_overlap_contrast.csv", index=False)

show = ALL[ALL.比べ.isin(["そろえた", "そろえた差の差"])][["版", "場面の集まり", "区分", "結果", "比べ", "場面_止めた", "人", "差", "lo", "hi", "MDE"]]
print("\n前 → 後:\n", show.sort_values(["場面の集まり", "区分", "結果", "比べ", "版"], kind="stable").round(2).to_string(index=False))
print("\n区分の間の差:\n", CRA[["版", "結果", "比べ", "比べる区分", "差", "lo", "hi", "MDE"]].round(2).to_string(index=False))

# ---------------- 例(版 A の区分) ----------------
AUD = "data/derived/audit_samples/stop_kind_overlap_2026-12-07.csv"
arows = []
# 組 1(random_state=0): 規則の 1 版目で読み、規則を直した(APPROVE2・non)。組 2(random_state=1、組 1 と重なるものを除く): 直した規則の確かめ
seen = set()
for grp, rs_ in [("組1(規則を直すのに使った)", 0), ("組2(確かめ)", 1)]:
    for kd in ORD:
        cand = v[(v.kind == kd) & ~v.tool_call_id.isin(seen)].sort_values("tool_call_id")
        for r in cand.sample(5, random_state=rs_).itertuples():
            seen.add(r.tool_call_id)
            arows.append(dict(組=grp, 既存の区分=kd, 版Aの区分=r.kindA, tool_call_id=r.tool_call_id, session_id=r.session_id, 止めた行為=r.act,
                              理由の文あり=bool(r.has_fb), 直後の発話=" ".join(str(r.reason_text or "").split())[:400]))
aud = pd.DataFrame(arows)
# 読んだ判断(2026-12-07): 版 A の区分が、直後の発話の読みに合うか(合う / 合わない / 不明)。既存の区分との一致は別の列
_O, _X, _U = "合う", "合わない", "不明"
JUDGED = {
    # 組 1(規則の 1 版目で読み、APPROVE2・non を足した。下は 2 版目の区分への読み)
    "toolu_017RK1YKDQoninrovSAQThHy": (_O, "「Read を使えば?」→ 直させた"),
    "toolu_01Gs88PKZn7GMn2nHPVt7MMq": (_U, "「fable stats?」意味が読めない"),
    "toolu_011DaQ38HNiMA5U5UWb5jFKG": (_O, "「ルーティングを確かめて、tanstack router を使って」→ 直させた"),
    "toolu_01LZuDC1pF1BL2xsexjd5FMs": (_X, "脇の質問(how do i update beads)。should に当たって 直させた になった"),
    "toolu_01XFEPXk9bsRBXtbaywRRKce": (_X, "広げる提案の質問。should に当たって 直させた になった"),
    "toolu_01USks11PjByrW5dJkcjv1zN": (_O, "「instance_of? を代わりに」→ 直させた"),
    "toolu_01Fs2g4WbdNU9CWhK54tQ6tt": (_O, "ブラウザのエラーを貼った → 別の作業(新しい問題)"),
    "call_toolu_bdrk_01XY6PGvUxLyDCc9xG7ZDNTh": (_O, "止めて会話の確かめ(質問)→ やめさせた"),
    "toolu_01T2RNqHkeAMqKJAgKYs513G": (_X, "JAVA_HOME の指定 = やり方の直し。手がかりの語が無く 別の作業 になった"),
    "toolu_014A2s4vAyJyRpXo8RpwFrA3": (_O, "continue → 確認してから通した"),
    "toolu_01RUbrrfvKZEnPUGyHhqUV4z": (_U, "「guide me」"),
    "toolu_01RRCPc4HQyQFk4LzSkZBoCZ": (_O, "「なぜ消す? commit すべきでない」→ 直させた"),
    "toolu_01TEx78EYREWKyoBbnSMgrx9": (_O, "「Non、ここで止める」→ やめさせた(2 版目で non を足した)"),
    "toolu_01392KobwrZVuXo6xW9xGGxx": (_O, "共通の処理を別のモジュールへ、の指示 → 直させた"),
    "toolu_01Rzw1reTNVx5PeKFmLVMbiP": (_O, "「重大なバグを見つけた」→ 別の作業"),
    "toolu_0198HN5fiexkZLdYiojkdSPx": (_O, "「Sorry, I meant yes」→ 確認(2 版目で足した)"),
    "toolu_01MY13TP8gNup6aHR1mEvNNE": (_X, "「continue but double check ...」= 条件つきで通す。but で 別の作業 になった"),
    "toolu_0121BeFc36dSav4bQDAiwUVe": (_O, "「wait, do not push」→ やめさせた"),
    "toolu_01MyLM4uXdA8PXXJ3r6A8bjh": (_X, "フランス語の問いと直しの指示(revert の前に確かめて)。手がかりの語が無く 別の作業 になった"),
    "toolu_01RxZq5AyUV1jigkN7yVmZMd": (_O, "「I'm back: pick up from where you left off」→ 確認(2 版目で足した)"),
    # 組 2(2 版目の確かめ)
    "toolu_01NSKMYYMTYNzt63W1V6y8xR": (_X, "韓国語「ハイパーリンクは外そう」= 直させた。語が無く 別の作業 になった"),
    "toolu_01QRzDuAZAeQ36wj28MRkeHg": (_O, "「まず簡単なリファクタだけ」→ 直させた"),
    "toolu_01XPv3FQCHzANKef1UB1ytzJ": (_U, "長い前提の説明(docker image の場所)。直させた とも 別の作業 とも読める"),
    "Bash:343": (_U, "「parity?」"),
    "toolu_01YAtEs4p6TRKgD7LnvysFN3": (_O, "「issue を閉じると書かず、触れるだけ」→ 直させた"),
    "toolu_01TTDfh95NmHyKm51AYTD7yG": (_O, "「wrapper は要らない、agent-browser を使う」→ 直させた"),
    "toolu_01JRbCVUdhufZHFmWE9stYQz": (_O, "止めて質問 → やめさせた"),
    "toolu_01R1mamQVRKJFUuUiEHVjn99": (_O, "「VM につないで」→ 別の作業"),
    "toolu_019EadkbohKbjWFKtc5d5erW": (_X, "「param として持っている」= 編集の直し。語が無く 別の作業 になった"),
    "toolu_01CgXaR9nhg75ZHwmefgfhXX": (_U, "「hooks の読み込みに再起動が要る」の説明"),
    "toolu_01TLRXucPaZHhgorELkrJtz4": (_X, "「動いた、でもこの手順は何?」= 質問。? が無く 別の作業 になった"),
    "toolu_01CYtkr74JGdRceedcsN7tgT": (_U, "出力の貼り付け"),
    "toolu_01HUyci1Fbg9DyWVT6zEeJtc": (_O, "「Non、ここで止める」→ やめさせた"),
    "toolu_01QTG6pbLfWZNx71toxLwRNc": (_O, "止めて質問 → やめさせた"),
    "toolu_01Md3y3nEMqBQfeo4gmQr1jm": (_O, "「Non、ここで止める」→ やめさせた(上と同じ発話)"),
    "toolu_01WFLjPjSpMDH49S3ah4PzVp": (_X, "「.gitignore も commit して」= 直させた。too が語に無く 別の作業 になった"),
    "toolu_01Tc8cmSYJ3pzbgRbemyVZCa": (_X, "「では actor の handle を使っては?」= 別のやり方の提案(直させた)。? で やめさせた になった"),
    "toolu_01AtWFuUNTjSFAnuGsDSbyQD": (_O, "「Continue from where you left off」→ 確認"),
    "toolu_01RvodzX785jaaJHsAL9x6an": (_O, "「なぜいつも聞く?」→ やめさせた(質問)"),
    "toolu_01RPVaGTZdMQBLVerWMjNvc7": (_O, "「Wait, その前にこれは何?」→ やめさせた"),
}
aud["既存と一致"] = aud.既存の区分 == aud.版Aの区分
aud["読み"] = aud.tool_call_id.map(lambda x: JUDGED.get(x, ("", ""))[0])
aud["注"] = aud.tool_call_id.map(lambda x: JUDGED.get(x, ("", ""))[1])
aud.to_csv(AUD, index=False)
print(aud.to_string(index=False))
