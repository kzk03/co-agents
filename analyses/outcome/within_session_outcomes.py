"""VVV3: セッションの中のすぐ後の結果。人が止めて直させた場面の後と、黙って通した場面の後で、次の k 回の呼び出しの中の結果を比べる。

背景
  人のやり方と後の結果(後のセッション・14 日以内の負債)の比べは件数が足りず「決められない」だった(主張 34〜37、outcome_power.py:
  直させた 対 黙って通した の検出できる最小の差 = 次のセッションのテスト失敗 7.4pt(もとの率の 35%)、負債 3.5pt(72%))。
  同じセッションの中のすぐ後なら件数が多く、差が測れるかを見る。因果ではなく「止めた場面の後に何が続いたか」の記述。

何をしたか
  呼び出しの順番: tool_calls_cond(is_entireio を除く)をセッションごとに (timestamp, turn_number, tool_call_id) で並べた番号 idx
    (testfail_outcomes.py と同じ)。outcome<>'ok'(rejected・interrupted)が「拒否された呼び出し」。続いた拒否の呼び出しは 1 つの塊とする
    (同時に出した呼び出しがまとめて拒否される n_batch のため)。
  中断の位置: turn_interrupts の各行の ts を、そのセッションの呼び出しの ts に searchsorted(left)した位置 p_lo
    (呼び出し p_lo−1 と p_lo の間の「すき間」)。最後の呼び出しの後の中断は末尾のすき間に置く。
  止めた場面(介入): (a) veto_labels.label_k3='直させた' の拒否の呼び出し → その塊の最初 p・最後 q。
    (b) turn_interrupts で中断の後の発話が 対象/場所/文面/やり方の指定・誤りの指摘・不要・待って・自分で のどれか(「中断して指示」、
        practice_vs_debt.py (2) と同じ)→ q = 中断の直前の呼び出し(p_lo−1。それが拒否の塊ならその塊の最初を p)。呼び出しより前の中断は除く。
    (セッション, p) で重複を除く。主は (a) か (b)。版: 直させたのみ・中断して指示のみ。
  黙って通した場面(対照): 通った(ok)呼び出し j(p = q = j)で、その直後のすき間に中断が無いもの。同じ人の、同じセッションか別のセッションの場面。
  場面の状態(そろえるもの): 人 × 位置(p の 7 区分: 0-4・5-19・20-49・50-99・100-199・200-499・500+)× 呼び出し p の行為(action_c)×
    直前のテスト・ビルドの結果(p より前の最後の通ったテスト: 無し・通った・失敗)× 同じファイル(呼び出し p の file_path が直前 5 回の呼び出しに
    出ていた: 同じ・新しい・パス無し)。
  結果(呼び出し q+1 … q+k の中。k = 5・10・20):
    また止めた : 拒否された呼び出し、または中断(すき間 q+2 … q+k。q+1 のすき間 = その場面の止めそのものは数えない)が 1 つ以上
    テスト失敗(あり): 通ったテスト・ビルドの結果に失敗の印(practice_vs_debt.py の FAIL_RE を写した)が 1 つ以上(テストが無ければ 0)
    テスト失敗(率): 窓の中のテストの失敗の割合(窓にテストがある場面だけ)
    手戻り(厳しい): 通った Edit・MultiEdit の old_string に、同じセッションでそれより前にエージェントが同じファイルに足した行
      (前の通った Edit・MultiEdit の new_string にあって old_string に無い行、Write の content の行。前後の空白を除いて 8 字以上)が入っている
      = エージェントが自分の書いたばかりの行を書き直した、が 1 つ以上。新しい判定(下の精度)。
    手戻り(ゆるい): 同じセッションでそれより前に通った編集のあるファイルをまた編集した、が 1 つ以上。新しい判定(下の精度)。
    残りの呼び出し: セッションが終わるまでの呼び出しの数 n − 1 − q(log1p の平均)と、k 回以内に終わった(残り ≤ k)の率。
  窓の扱い: 窓の量(また止めた・テスト・手戻り)は、後に k 回の呼び出しがあり(q + k ≤ n − 1)、前にも k 回ある(p ≥ k)場面だけ
    (窓の長さをそろえる。セッションの終わり近くの場面は除く)。残りの呼び出しは全部の場面。
  差の差: 前の窓 = 呼び出し p−k … p−1(すき間 p−k+1 … p−1)の同じ量。y = 後 − 前。
  比べ: 素(層 1 つ)/ そろえた(人 × 位置 × 行為 × 直前テスト × 同じファイル の層の中の差)/ そろえた差の差(同じ層で 後−前)/
    同じセッションの差の差(層の「人」を「セッション」に)。層の差の重みは n1*n0/(n1+n0)(practice_vs_debt.py と同じ)。
    もとの率 = 同じ重みでの対照の率。区間は人を単位の bootstrap 2000 回(numpy default_rng(0)、比べごとに順に引く)の 2.5・97.5 百分位。
    検出できる最小の差(MDE)= (1.96 + 0.84) × bootstrap の標準偏差(検出力 80%・両側 5%)。相対の MDE = MDE / もとの率。

使ったデータ
  data/derived/tool_calls_cond.parquet、data/derived/veto_labels.parquet、data/derived/turn_interrupts.parquet、
  data/swe-chat/conversations.parquet(tool_result の中身 = テストの結果、tool_use の tool_input_json = 編集の中身)

出力
  data/derived/within_session_outcomes.csv         版 × k × 結果 × 比べ ごとの件数・率・差・区間・MDE
  data/derived/within_session_outcomes_counts.csv  場面の数(版・k・窓の条件)
  data/derived/audit_samples/within_session_outcomes_2026-12-07.csv  手戻りの判定の例(厳しい 20・ゆるいだけ 10)と読んだ判断(JUDGED)

再現手順
  docker compose run --rm -T app python analyses/outcome/within_session_outcomes.py(seed 0、約 15 分。入力は決まった列で並べ、min で 1 つに選ぶので 2 回の実行で出力が同じことを確かめた)
  前提: pipeline(tool_calls_cond)、veto_labels・turn_interrupts の出力。例の抽出は tool_call_id で並べてから random_state=0。

結果(2026-12-07、差は %ポイント、[ ] は人を単位の 95% 区間、MDE は検出力 80%・両側 5%、相対 = MDE / もとの率。実行 約 15 分)
  呼び出し 1,148,140(9,864 セッション)。止めた場面 1,711(直させた 964・中断して指示 734・両方 13、278 人)、対照の場面 1,141,738。
  前後に k 回ある場面: k=5 1,576(265 人)、k=10 1,439(245 人)、k=20 1,214(215 人)。そろえた層に入る対照 約 9〜12 万。
  手戻りの判定の精度(例 audit_samples/within_session_outcomes_2026-12-07.csv。判断はこのファイルの JUDGED):
    厳しい 20 件: 自分の書いた行を直した・書き直した・消した 15、続きの作業(自分の書いた行を目印に足した・TODO の消し込み)5 → 75%。
      (入力の並びを決める前の実行で引いた別の 20 件では 12・続き 5・不明 3 で、合わせて 約 70%。)
    ゆるいだけ 10 件: 直しらしい 1(自分の書いた行ではない)、続きの作業 9 → ゆるい方は手戻りの印としてほぼ使えない。
  k=10(主。素 → そろえた → そろえた差の差 → 同じセッションの差の差):
    また止めた : 素 17.4% 対 3.8%(+13.7 [+11.1, +16.0])→ そろえた 17.0 対 16.1(+0.9 [−2.0, +3.6]、MDE 4.1 = 26%)
                → 差の差 −0.8 [−2.7, +1.1](MDE 2.7 = 17%)→ 同じセッション −0.8 [−3.6, +1.9](MDE 3.9)。
                素の大きな差は、止めの要る場面(同じ人・位置・行為・状態)では対照でも同じくらい止めが続くことでほぼ消える。
    テスト失敗(あり): 素 3.4 対 5.1(−1.7 [−3.2, −0.3])、そろえた 3.0 対 4.3(−1.3 [−2.3, −0.3]、MDE 1.5 = 35%)、
                差の差 −0.8 [−2.1, +0.4](MDE 1.7 = 41%)。率(窓にテストのある場面だけ)では そろえた 14.9 対 14.7(+0.2 [−3.9, +4.6]、
                156 場面、MDE 6.0 = 41%)、差の差 +2.7 [−3.5, +8.1](95 場面、MDE 8.4 = 54%)で差は無く、止めた後はテストのある窓が少ないためと読める。
    手戻り(厳しい): 素 32.3 対 30.1(+2.2 [−1.5, +5.9])、そろえた 32.1 対 28.3(+3.8 [+1.2, +6.3]、MDE 3.7 = 13%)、差の差 +2.9 [−0.0, +5.8]
                (MDE 4.2 = 15%)、同じセッション +1.6 [−1.6, +4.6]。止めた後に自分の書いた行を書き直すことが少し多い向き。
                ただし「直させた」は定義上その後に同じことを別のやり方でやらせるので、書き直しが入りやすい(下の読み)。
    手戻り(ゆるい): 素 −4.4 [−8.3, −0.6]、そろえた +1.9 [−0.7, +4.5]、差の差 +3.1 [−0.9, +6.8]。
    10 回以内に終わった: 素 9.6 対 8.9(+0.8 [−1.0, +2.8])、そろえた 8.7 対 10.7(−2.0 [−3.6, −0.4]、MDE 2.2 = 21%)、同じセッション −2.2
                [−3.3, −1.3]。残りの呼び出し(log1p)そろえた +0.04 [−0.02, +0.11]、同じセッション +0.05 [+0.02, +0.08](約 5% 多い)。
                素の中央値は 止めた 86・対照 101。止めた後はセッションがすぐには終わらない(止めて指示した分の作業が続く)向き。
  k=5・20 も同じ形: また止めた 差の差 −1.6 [−3.4, +0.4]・−1.1 [−3.8, +1.9]、テスト失敗(あり)差の差 −0.4 [−1.5, +0.5]・+0.1 [−1.9, +2.1]、
    手戻り(厳しい)差の差 +2.9 [+0.4, +5.4]・+0.1 [−3.5, +3.6]、k 回以内に終わった そろえた −2.1 [−3.3, −1.0]・−2.0 [−3.6, −0.2]。
  版(k=10): 直させたのみ(825 場面)また止めた そろえた −2.7 [−6.1, +0.6]・差の差 −2.1 [−4.7, +1.0]、手戻り(厳しい)差の差 +4.2 [+0.4, +7.8]、
    手戻り(ゆるい)差の差 +6.3 [+2.2, +10.0]。中断して指示のみ(625 場面)また止めた そろえた +5.5 [+0.9, +9.3]・差の差 +0.8 [−3.2, +4.6]、
    テスト失敗(あり)そろえた −1.4 [−2.7, −0.2]・差の差 −1.2 [−3.2, +0.8]。
  検出力: 後のセッションの比べ(outcome_power.py: 直させた 対 黙って通した の次のセッションのテスト失敗 MDE 7.4pt = 35%、負債 3.5pt = 72%)より、
    また止めた(差の差 MDE 2.7pt = 17%)・手戻り(厳しい、15%)・早く終わった(21%)で相対の MDE が半分ほどになった。テスト失敗は
    もとの率が低い(窓の中で 4%)ので相対の MDE は 35〜41% で後のセッションと変わらず、窓にテストのある場面だけの率では 54% と悪くなった。
  読み(因果ではない):
    - 素の「止めた後にまた止める率が高い」(+14pt)は、止めの要る場面が続いているだけ、で説明がつく(そろえると +0.9、差の差 −0.8)。
      止めが次の止めを減らす・増やすとは言えない(±3pt 程度より大きな差は無さそう)。
    - 止めた後にテストの失敗が少ないのは、率にすると差が無いので、テストのある窓が少ないためと読める。止めた後の作業は前と別のもの(人の指示した
      やり直し)でありうる。
    - 手戻り(厳しい)の小さな増えは、直させた の定義(その後に同じことを別のやり方でやらせる)と、判定に続きの作業が混ざることから、止めた結果の
      「出来の悪さ」とは読めない(精度 約 70〜75%)。指示に沿った書き直しそのものを数えている読みと区別できない。
    - 対照の場面には止めの直前の場面も入る(その後の窓に、比べている止めそのものが入りうる)。そろえた層で対照の「また止めた」が 16%(素では 4%)
      と高いのはこのため。差の差でこの分をそろえている。
"""
import json
import warnings
warnings.filterwarnings("ignore", "This pattern is interpreted")

import duckdb
import numpy as np
import pandas as pd

B, SEED = 2000, 0
K_MDE = 1.959964 + 0.841621
KS = [5, 10, 20]
rng = np.random.default_rng(SEED)
pd.set_option("display.width", 250)
pd.set_option("display.max_rows", 500)
pd.set_option("display.max_columns", 40)
con = duckdb.connect()
con.sql("set enable_progress_bar=false")

# practice_vs_debt.py と同じ失敗の印(写し。変えていない)
FAIL_RE = (r"(?m)^\s*Exit code [1-9]|\bFAIL(ED|URE)?\b|\b[1-9]\d* (failed|failing|failures?|errors?)\b|error TS\d+|^\s*error(\[\w+\])?:"
           r"|npm ERR!|ERR_PNPM|Traceback \(most recent|BUILD FAILED|_exit=[1-9]|exit (code|status):? [1-9]|^\s*panic:|ERROR task failed")

# ---------------- 呼び出し ----------------
calls = con.sql("""select session_id, user_id, timestamp ts, turn_number, tool_call_id, tool_name, action, action_c, outcome, file_path
                   from 'data/derived/tool_calls_cond.parquet' where not is_entireio
                   order by session_id, timestamp, turn_number, tool_call_id, action, outcome, file_path, tool_name""").df()
calls = calls.sort_values(["session_id", "ts", "turn_number", "tool_call_id"], kind="stable").reset_index(drop=True)
calls["idx"] = calls.groupby("session_id").cumcount()
calls["n"] = calls.groupby("session_id").idx.transform("size")
calls["nonok"] = (calls.outcome != "ok")
print(f"呼び出し {len(calls)}、セッション {calls.session_id.nunique()}、拒否・中断された呼び出し {int(calls.nonok.sum())}", flush=True)

# 拒否の塊(続いた nonok)の最初・最後
sid_change = calls.session_id.ne(calls.session_id.shift())
start = calls.nonok & (sid_change | ~calls.nonok.shift(fill_value=False))
calls["run"] = start.cumsum().where(calls.nonok)
rr = calls[calls.nonok].groupby("run").idx.agg(["min", "max"])
calls["rs"] = calls.run.map(rr["min"])
calls["re"] = calls.run.map(rr["max"])

# テスト・ビルドの結果
tb = con.sql("""select t.tool_call_id, min(r.content) content
                from 'data/derived/tool_calls_cond.parquet' t join 'data/swe-chat/conversations.parquet' r
                  on r.tool_call_id = t.tool_call_id and r.turn_type = 'tool_result'
                where t.action = 'test_build' and not t.is_entireio and t.outcome = 'ok' group by 1""").df()
tb["fail"] = tb.content.fillna("").str.contains(FAIL_RE, regex=True)
fmap = dict(zip(tb.tool_call_id, tb.fail))
istest = (calls.action == "test_build") & (calls.outcome == "ok") & calls.tool_call_id.isin(fmap.keys())
calls["test"] = istest.astype(int)
calls["fail"] = (istest & calls.tool_call_id.map(fmap).fillna(False).astype(bool)).astype(int)
print(f"テスト・ビルド(通った・結果あり){int(calls.test.sum())}、失敗の印 {calls.fail.sum() / calls.test.sum() * 100:.1f}%", flush=True)

# 直前のテストの結果(p より前の最後の通ったテスト)
st = pd.Series(np.where(calls.test == 1, np.where(calls.fail == 1, "失敗", "通った"), None), index=calls.index)
calls["prevtest"] = st.groupby(calls.session_id).shift(1)
calls["prevtest"] = calls.groupby("session_id").prevtest.ffill().fillna("無し")
# 同じファイル(直前 5 回に同じ file_path)
prev_same = calls[calls.file_path.notna()].groupby(["session_id", "file_path"]).idx.shift(1)
calls["samefile"] = "パス無し"
fp = calls.file_path.notna()
calls.loc[fp, "samefile"] = np.where((calls.idx[fp] - prev_same.reindex(calls.index[fp])) <= 5, "同じ", "新しい")
calls["posb"] = pd.cut(calls.idx, [-1, 4, 19, 49, 99, 199, 499, 10 ** 9], labels=False)

# ---------------- 手戻り(新しい判定) ----------------
ej = con.sql("""select t.tool_call_id, min(r.tool_input_json) j
                from 'data/derived/tool_calls_cond.parquet' t join 'data/swe-chat/conversations.parquet' r
                  on r.tool_call_id = t.tool_call_id and r.turn_type = 'tool_use' and r.tool_input_json is not null
                where t.action = 'file_edit' and t.outcome = 'ok' and not t.is_entireio group by 1""").df()
EJ = dict(zip(ej.tool_call_id, ej.j))
del ej


def lines(s):
    return {x.strip() for x in (s or "").splitlines() if len(x.strip()) >= 8}


def parse(tool, j):
    """(old の行の集合, 足した行の集合, old が分かるか)"""
    try:
        d = json.loads(j)
    except Exception:
        return set(), set(), False
    if tool == "Write":
        return set(), lines(d.get("content")), False
    eds = d.get("edits") if tool == "MultiEdit" else [d]
    old, add = set(), set()
    for e in eds or []:
        if not isinstance(e, dict):
            continue
        o, nw = lines(e.get("old_string")), lines(e.get("new_string"))
        old |= o
        add |= nw - o
    return old, add, True


E = calls[(calls.action == "file_edit") & (calls.outcome == "ok")]
rs_flag = np.zeros(len(calls), int)
rl_flag = np.zeros(len(calls), int)
hit_line = {}
added = {}   # (session, path) -> {行: 足した呼び出し}
seen = set()
for i, s, path, tool, tcid in zip(E.index, E.session_id, E.file_path, E.tool_name, E.tool_call_id):
    key = (s, path)
    if key in seen:
        rl_flag[i] = 1
    seen.add(key)
    old, add, ok_old = parse(tool, EJ.get(tcid))
    prev = added.get(key)
    if prev and ok_old:
        inter = old & prev.keys()
        if inter:
            rs_flag[i] = 1
            x = sorted(inter)[0]
            hit_line[i] = (x, prev[x])
    if add:
        d = added.setdefault(key, {})
        for x in add:
            d.setdefault(x, tcid)
calls["rework_s"] = rs_flag
calls["rework_l"] = rl_flag
print(f"通った編集 {len(E)}(中身あり {int(E.tool_call_id.isin(EJ.keys()).sum())})、手戻り 厳しい {rs_flag.sum()}・ゆるい {rl_flag.sum()}", flush=True)

# ---------------- すき間の中断 ----------------
ti = con.sql("select * from 'data/derived/turn_interrupts.parquet'").df()
INSTR = ["対象の指定", "場所の指定", "文面の指定", "やり方の指定", "誤りの指摘", "不要", "待って・自分で"]
ti["instr"] = ti[INSTR].fillna(False).any(axis=1)
ti["ts"] = pd.to_datetime(ti.ts, utc=True)
g0 = calls.groupby("session_id")
off_call = g0.idx.size()
sids = off_call.index.to_numpy()
nS = off_call.to_numpy()
offset = pd.Series(np.concatenate([[0], np.cumsum(nS + 1)[:-1]]), index=sids)  # 各セッション n+1 個のすき間/呼び出しの枠
NSLOT = int((nS + 1).sum())
cts = {s: g.ts.dt.tz_convert(None).to_numpy() for s, g in calls.groupby("session_id")}
ti = ti[ti.session_id.isin(cts.keys())].copy()
ti["p_lo"] = [int(np.searchsorted(cts[s], t.tz_convert(None).to_datetime64(), "left")) for s, t in zip(ti.session_id, ti.ts)]
print(f"中断 {len(ti)}(呼び出しのあるセッション)、うち 中断して指示 {int(ti.instr.sum())}", flush=True)

calls["slot"] = calls.session_id.map(offset).to_numpy() + calls.idx.to_numpy()
HC = np.zeros(NSLOT); HI = np.zeros(NSLOT); TT = np.zeros(NSLOT); FF = np.zeros(NSLOT); RS = np.zeros(NSLOT); RL = np.zeros(NSLOT)
sl = calls.slot.to_numpy()
HC[sl] = calls.nonok.to_numpy(float)
TT[sl] = calls.test.to_numpy(float)
FF[sl] = calls.fail.to_numpy(float)
RS[sl] = calls.rework_s.to_numpy(float)
RL[sl] = calls.rework_l.to_numpy(float)
np.add.at(HI, (ti.session_id.map(offset) + ti.p_lo).to_numpy(), 1.0)
CS = {nm: np.concatenate([[0.0], np.cumsum(a)]) for nm, a in [("HC", HC), ("HI", HI), ("TT", TT), ("FF", FF), ("RS", RS), ("RL", RL)]}


def ssum(nm, a, b):
    """枠 a … b(両端含む)の和。a > b なら 0。"""
    c = CS[nm]
    return np.where(b >= a, c[np.maximum(b, a - 1) + 1] - c[a], 0.0)


# ---------------- 場面 ----------------
cidx = calls.set_index(["session_id", "idx"])
v = con.sql("select session_id, tool_call_id from 'data/derived/veto_labels.parquet' where not is_entireio and label_k3 = '直させた'").df()
vv = v.merge(calls[["tool_call_id", "session_id", "idx", "rs", "re"]], on=["tool_call_id", "session_id"], how="left")
print(f"直させた {len(v)}、呼び出しに結びついた {int(vv.idx.notna().sum())}", flush=True)
vv = vv[vv.idx.notna()]
sc_v = pd.DataFrame({"session_id": vv.session_id, "p": vv.rs.astype(int), "q": vv.re.astype(int), "kind": "直させた"})
tiI = ti[ti.instr & (ti.p_lo > 0)].copy()
tiI["q"] = tiI.p_lo - 1
qq = calls.set_index(["session_id", "idx"]).loc[list(zip(tiI.session_id, tiI.q)), ["nonok", "rs"]].reset_index(drop=True)
tiI["p"] = np.where(qq.nonok.to_numpy(), qq.rs.to_numpy(), tiI.q.to_numpy()).astype(int)
print(f"中断して指示 {int(ti.instr.sum())}、呼び出しの後のもの {len(tiI)}(直前が拒否の塊 {int(qq.nonok.sum())})", flush=True)
sc_i = pd.DataFrame({"session_id": tiI.session_id.to_numpy(), "p": tiI.p.to_numpy(), "q": tiI.q.to_numpy().astype(int), "kind": "中断して指示"})
SC = pd.concat([sc_v, sc_i]).sort_values(["session_id", "p", "q", "kind"])
SC = SC.groupby(["session_id", "p"]).agg(q=("q", "max"), kind=("kind", lambda s: "+".join(sorted(set(s))))).reset_index()
SC["g"] = 1
# 対照: 通った呼び出しで直後のすき間に中断が無い
ok_ = calls[~calls.nonok].copy()
ok_ = ok_[HI[ok_.slot.to_numpy() + 1] == 0]
CT = pd.DataFrame({"session_id": ok_.session_id.to_numpy(), "p": ok_.idx.to_numpy(), "q": ok_.idx.to_numpy(), "kind": "対照", "g": 0})
S = pd.concat([SC, CT], ignore_index=True)
info = calls.set_index(["session_id", "idx"])[["user_id", "action_c", "prevtest", "samefile", "posb", "n", "tool_call_id"]]
S = S.join(info, on=["session_id", "p"])
S = S[S.user_id.notna()].reset_index(drop=True)
S["action_c"] = S.action_c.fillna("?")
S["off"] = S.session_id.map(offset).to_numpy()
S["rem"] = S.n - 1 - S.q
S["lrem"] = np.log1p(S.rem)
print(f"場面: 止めた {int(S.g.sum())}({S[S.g == 1].kind.value_counts().to_dict()})、対照 {int((S.g == 0).sum())}、人 {S.user_id.nunique()}", flush=True)

# 層
S["st_u"] = pd.factorize(S.user_id.astype(str) + "|" + S.posb.astype(str) + "|" + S.action_c + "|" + S.prevtest + "|" + S.samefile)[0]
S["st_s"] = pd.factorize(S.session_id + "|" + S.posb.astype(str) + "|" + S.action_c + "|" + S.prevtest + "|" + S.samefile)[0]
S["one"] = 0

# 窓の量
off = S.off.to_numpy(); p = S.p.to_numpy(); q = S.q.to_numpy(); n = S.n.to_numpy()
for k in KS:
    a1, b1 = off + q + 1, off + np.minimum(q + k, n - 1)
    a2, b2 = off + q + 2, off + np.minimum(q + k, n)
    c1, d1 = off + np.maximum(p - k, 0), off + p - 1
    c2, d2 = off + np.maximum(p - k + 1, 0), off + p - 1
    S[f"full{k}"] = (q + k <= n - 1) & (p >= k)
    S[f"stop_a{k}"] = ((ssum("HC", a1, b1) + ssum("HI", a2, b2)) > 0).astype(float)
    S[f"stop_b{k}"] = ((ssum("HC", c1, d1) + ssum("HI", c2, d2)) > 0).astype(float)
    for nm, arr in [("fail", "FF"), ("rws", "RS"), ("rwl", "RL")]:
        S[f"{nm}_a{k}"] = (ssum(arr, a1, b1) > 0).astype(float)
        S[f"{nm}_b{k}"] = (ssum(arr, c1, d1) > 0).astype(float)
    ta, tb_ = ssum("TT", a1, b1), ssum("TT", c1, d1)
    S[f"fr_a{k}"] = np.where(ta > 0, ssum("FF", a1, b1) / np.maximum(ta, 1), np.nan)
    S[f"fr_b{k}"] = np.where(tb_ > 0, ssum("FF", c1, d1) / np.maximum(tb_, 1), np.nan)
    S[f"end{k}"] = (S.rem <= k).astype(float)

# ---------------- 比べの道具 ----------------
def cmp(d, stratum, y, extra=()):
    """層の中の差(重み n1*n0/(n1+n0))と人を単位の bootstrap。extra は同じ重みでの群ごとの平均を出す列。"""
    d = d[d[y].notna()]
    cols = [y] + [c for c in extra if c != y]
    a = d.groupby(["user_id", stratum, "g"])[cols].agg(["size", "sum"])
    a.columns = [f"{c}_{f}" for c, f in a.columns]
    a = a.reset_index()
    both = a.groupby(stratum).g.nunique()
    a = a[a[stratum].isin(both[both == 2].index)]
    if a.empty:
        return None
    ci = pd.factorize(a.user_id)[0]
    si = pd.factorize(a[stratum])[0]
    gi = a.g.to_numpy(int)
    nC, nSt = ci.max() + 1, si.max() + 1
    nn = a[f"{y}_size"].to_numpy(float)

    def agg(wc, col):
        w = wc[ci]
        r = []
        for kk in (1, 0):
            m = gi == kk
            r.append(np.bincount(si[m], weights=(nn * w)[m], minlength=nSt))
            r.append(np.bincount(si[m], weights=(a[col].to_numpy(float) * w)[m], minlength=nSt))
        return r

    def est(wc, col=f"{y}_sum", full=False):
        n1, s1, n0, s0 = agg(wc, col)
        ok = (n1 > 0) & (n0 > 0)
        if not ok.any():
            return (np.nan,) * 3 if full else np.nan
        w = n1[ok] * n0[ok] / (n1[ok] + n0[ok])
        r1 = (s1[ok] / n1[ok] * w).sum() / w.sum()
        r0 = (s0[ok] / n0[ok] * w).sum() / w.sum()
        return (r1 - r0, r1, r0) if full else r1 - r0

    pt, r1, r0 = est(np.ones(nC), full=True)
    bs = np.array([est(rng.multinomial(nC, np.ones(nC) / nC).astype(float)) for _ in range(B)])
    bs = bs[~np.isnan(bs)]
    out = dict(差=pt, lo=np.percentile(bs, 2.5), hi=np.percentile(bs, 97.5), MDE=K_MDE * bs.std(ddof=1), 率_止めた=r1, 率_対照=r0,
               場面_止めた=int(a[gi == 1][f"{y}_size"].sum()), 場面_対照=int(a[gi == 0][f"{y}_size"].sum()),
               人=int(a[gi == 1].user_id.nunique()), 層=int(nSt))
    for c in extra:
        _, e1, e0 = est(np.ones(nC), f"{c}_sum", full=True)
        out[f"{c}_止めた"], out[f"{c}_対照"] = e1, e0
    return out


ROWS, CNT = [], []
LAB = {"stop": "また止めた", "fail": "テスト失敗(あり)", "fr": "テスト失敗(率、窓にテストあり)", "rws": "手戻り(厳しい)", "rwl": "手戻り(ゆるい)"}


def add(ver, k, meas, comp, r, note=""):
    if r is None:
        return
    base = r["率_対照"] if not comp.endswith("差の差") else r.get("後_対照", np.nan)
    row = dict(版=ver, k=k, 結果=meas, 比べ=comp, **{c: r[c] for c in ["場面_止めた", "場面_対照", "人", "層"]},
               率_止めた=r["率_止めた"], 率_対照=r["率_対照"], 前_止めた=r.get("前_止めた"), 前_対照=r.get("前_対照"),
               後_止めた=r.get("後_止めた"), 後_対照=r.get("後_対照"), 差=r["差"], lo=r["lo"], hi=r["hi"], MDE=r["MDE"],
               もとの率=base, 相対MDE=r["MDE"] / base if base and base > 0 else np.nan, 注=note)
    ROWS.append(row)
    print(f"{ver} k={k} {meas} {comp}: 止めた {row['場面_止めた']}・対照 {row['場面_対照']}(人 {row['人']})"
          f" 差 {r['差'] * 100:+.2f} [{r['lo'] * 100:+.2f}, {r['hi'] * 100:+.2f}] MDE {r['MDE'] * 100:.2f}", flush=True)


VERS = [("直させた or 中断して指示", None), ("直させたのみ", "直させた"), ("中断して指示のみ", "中断して指示")]
for ver, kk in VERS:
    if kk is None:
        dv = S
    else:
        dv = S[(S.g == 0) | S.kind.str.contains(kk, regex=False)]
    for k in KS:
        if ver != VERS[0][0] and k != 10:
            continue
        dk = dv[dv[f"full{k}"]].copy()
        CNT.append(dict(版=ver, k=k, 場面_止めた_全部=int((dv.g == 1).sum()), 場面_止めた_窓あり=int((dk.g == 1).sum()),
                        場面_対照_窓あり=int((dk.g == 0).sum()), 人_止めた=dk[dk.g == 1].user_id.nunique()))
        for m in ["stop", "fail", "fr", "rws", "rwl"]:
            ya, yb = f"{m}_a{k}", f"{m}_b{k}"
            dk[f"dd_{m}"] = dk[ya] - dk[yb]
            add(ver, k, LAB[m], "素", cmp(dk, "one", ya))
            add(ver, k, LAB[m], "そろえた", cmp(dk, "st_u", ya))
            dk["前"], dk["後"] = dk[yb], dk[ya]
            r = cmp(dk[dk[ya].notna() & dk[yb].notna()], "st_u", f"dd_{m}", extra=["前", "後"])
            add(ver, k, LAB[m], "そろえた差の差", r)
            if ver == VERS[0][0]:
                r = cmp(dk[dk[ya].notna() & dk[yb].notna()], "st_s", f"dd_{m}", extra=["前", "後"])
                add(ver, k, LAB[m], "同じセッションの差の差", r)
        # 残りの呼び出し(全部の場面)
        dall = dv.copy()
        add(ver, k, f"{k} 回以内に終わった", "素", cmp(dall, "one", f"end{k}"))
        add(ver, k, f"{k} 回以内に終わった", "そろえた", cmp(dall, "st_u", f"end{k}"))
        if ver == VERS[0][0]:
            add(ver, k, f"{k} 回以内に終わった", "同じセッションのそろえた", cmp(dall, "st_s", f"end{k}"))
    if True:
        dall = dv.copy()
        for comp, stt in [("素", "one"), ("そろえた", "st_u")] + ([("同じセッションのそろえた", "st_s")] if ver == VERS[0][0] else []):
            add(ver, "-", "残りの呼び出し log1p", comp, cmp(dall, stt, "lrem"), "差は log1p の差(×100 で表示しない)")

R = pd.DataFrame(ROWS)
for c in ["率_止めた", "率_対照", "前_止めた", "前_対照", "後_止めた", "後_対照", "差", "lo", "hi", "MDE", "もとの率"]:
    R[c] = np.where(R.結果 == "残りの呼び出し log1p", R[c], R[c].astype(float) * 100)
R.to_csv("data/derived/within_session_outcomes.csv", index=False)
pd.DataFrame(CNT).to_csv("data/derived/within_session_outcomes_counts.csv", index=False)
print(pd.DataFrame(CNT).to_string(index=False))
print(R.round(2).to_string(index=False))
# 残りの呼び出しの素の中央値
for g, nm in [(1, "止めた"), (0, "対照")]:
    print(f"残りの呼び出し 中央値 {nm}: {S[S.g == g].rem.median():.0f}")

# ---------------- 手戻りの判定の例 ----------------
AUD = "data/derived/audit_samples/within_session_outcomes_2026-12-07.csv"
cand = calls[(calls.rework_s == 1)].sort_values("tool_call_id")
smp_s = cand.sample(20, random_state=0)
cand2 = calls[(calls.rework_l == 1) & (calls.rework_s == 0)].sort_values("tool_call_id")
smp_l = cand2.sample(10, random_state=0)


def snip(tcid, key):
    try:
        d = json.loads(EJ.get(tcid) or "{}")
    except Exception:
        return ""
    if "edits" in d and isinstance(d["edits"], list):
        return " || ".join(str(e.get(key, ""))[:300] for e in d["edits"][:2] if isinstance(e, dict))
    return str(d.get(key, d.get("content", "") if key == "new_string" else ""))[:400]


arows = []
for kind, sm in [("手戻り(厳しい)", smp_s), ("手戻り(ゆるいだけ)", smp_l)]:
    for i, r in sm.iterrows():
        hl = hit_line.get(i, ("", ""))
        arows.append(dict(種類=kind, tool_call_id=r.tool_call_id, session_id=r.session_id, idx=r.idx, file_path=r.file_path,
                          当たった行=hl[0][:200], 前に足した呼び出し=hl[1],
                          前に足した呼び出しの位置=(calls.loc[calls.tool_call_id == hl[1], "idx"].min() if hl[1] else np.nan),
                          old_string=snip(r.tool_call_id, "old_string"), new_string=snip(r.tool_call_id, "new_string")))
aud = pd.DataFrame(arows)
# 読んだ判断(2026-12-07): 手戻り = エージェントが同じセッションで書いた行を書き直した(直し・やり直し)。続きの作業 = 書いた行を足場に先へ進めた
_R, _C, _U = "手戻り", "続きの作業", "不明"
JUDGED = {
    "toolu_01QmrVtBjDTiFsi48tv7V2ww": (_C, "自分の書いた mock に項目を足しただけ"),
    "toolu_01HHCrfwBDHxrFP2ndUMhdYL": (_R, "3 呼び出し前に書いた関数に空文字の場合の処理を足した(直し)"),
    "toolu_01UP3PAMVDUsuroy9XYfeeS1": (_C, "自分の書いた TODO の消し込み(進み具合の更新)"),
    "toolu_014sLcFaimXnWBYQgW5rYbfd": (_R, "自分の書いたモデル名を変えた"),
    "toolu_01GinFLGp5nDvqkUdM5KeLUU": (_R, "自分の書いた説明の行を書き直した(文書)"),
    "toolu_01XEZ2pUnHrcwBwwPWH6QJyD": (_R, "自分の書いた README のコマンドのパスを直した"),
    "toolu_01P1mg8j7KSWs4M5gfBDMsjz": (_C, "自分の書いた行の前に別の処理を差し込んだ"),
    "toolu_01CXbTo71SFtiVSFiqtsdjAn": (_R, "自分の書いた文言を直した"),
    "toolu_vrtx_01TJM5u7kEtGnC2ZNZzTy1uh": (_R, "自分の書いた watch にデバッグの出力を足した(動かない所の調べ)"),
    "toolu_01WuCp477rN39dvKEwQ9m5YS": (_R, "自分の書いたクラスを消した"),
    "toolu_01BfMqoiXj5r38zrmCNG4D5Y": (_R, "自分の書いた引数を別のものに替えた"),
    "toolu_01PzYTrSqeJBA9XZXuTHzjmX": (_R, "自分の書いた画面の組み立てを作り直した"),
    "toolu_01KNN5XRaYYkLoJHr1maDzEH": (_R, "自分の書いた workflow から bridge を外した"),
    "toolu_01UxAM8KzKwRggZm2jUNa8Rt": (_R, "自分の書いた処理を async に書き直した"),
    "toolu_016KRvA9g2AeKx9R5EKj3MBt": (_C, "自分の書いた行を目印に、後に処理を足した"),
    "toolu_01SiBqusB8X9GfSPiQCkwst5": (_R, "自分の書いたテストの並べ方とコメントを書き直した"),
    "toolu_019BvdF5HL7mxiTMxKnwHiTE": (_R, "自分の書いた文書の行を直した"),
    "toolu_01PSff6YBkx7Ufge9nHKPz9Q": (_R, "自分の書いた項目名を分けて付け直した"),
    "toolu_017rASjzy3EwHTBzVGhqm3Du": (_R, "自分の書いたテストの区分を変えた(機能の追加に合わせた直し)"),
    "toolu_01DR5SVDvD85UNiCCSimvC1k": (_C, "進み具合の文書の状態の行を更新した"),
    # ゆるいだけ(同じファイルの再編集で、自分の足した行には触れていない)
    "toolu_013Cj9zdEnEhneZo1fRbTPM4": (_C, "元からあるテストの数を追加に合わせて更新した"),
    "toolu_01Kde8X1r7Jm2XRxPRcEtczK": (_C, "元からある処理に説明と処理を足した"),
    "toolu_01WxWxs2bKs7HsMSdUfvXwP7": (_C, "元からある処理の動きを変えた(機能の変更)"),
    "toolu_012GeyskG22UeMC1S8A7abYj": (_C, "TODO を本文に置き換えた"),
    "toolu_017BVH1YrmjqAQNxyUzvsams": (_C, "CSS を足した"),
    "toolu_01S6M3cCHQdscaSrAyACvbSY": (_C, "処理を足した"),
    "call_188c0c0175f642dda58fe8d7": (_C, "元からある関数の判定を変えた(機能の変更)"),
    "toolu_01G3hu64p4HSMBcpVfhBxga4": (_C, "Write で書き直し(前の版との差は見えない)"),
    "toolu_01W9eKLPFergeHrrVUGQDJ6J": (_C, "メモの行を新しい内容に置き換えた"),
    "toolu_01WcU5Goc5efHqo4tveM8uZK": (_R, "記事の言い過ぎの文を直した(元の文は自分の書いたものではない)"),
}
aud["読み"] = aud.tool_call_id.map(lambda x: JUDGED.get(x, ("", ""))[0])
aud["注"] = aud.tool_call_id.map(lambda x: JUDGED.get(x, ("", ""))[1])
aud.to_csv(AUD, index=False)
print(aud.drop(columns=["old_string", "new_string"]).to_string(index=False))
