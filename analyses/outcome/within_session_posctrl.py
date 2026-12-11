"""BBB4: セッションの中のすぐ後の印(within_session_outcomes.py)の正の対照。差があるはずの場面で、同じ印・同じ窓・同じそろえ方・同じ差の差が差を出すか。

背景
  within_session_outcomes.py(主張 39)は、人が止めた場面の後の 10 回の呼び出しで「また止めた・テスト失敗・自分の書いた行の書き直し
  (手戻り 厳しい)・10 回以内に終わった」を、止めなかった場面と比べ、前の 10 回でそろえると差が無い(MDE 15〜21%)とした。
  この印が、差があるはずの場面で差を出すか(正の対照)を確かめていなかった。出せば止めの「差なし」は意味が増え、出さなければ印が鈍い。

何をしたか
  within_session_outcomes.py を書き写さずに使う: そのファイルの源の「\\nROWS, CNT = [], []」の手前まで(呼び出しの並び・拒否の塊・テストの失敗・
    手戻りの判定・すき間の中断・止めた場面・対照・層・窓の量・比べの道具 cmp)をそのまま exec し、「# 窓の量」から「# ---- 比べの道具」の手前まで
    (窓の量の計算)を、ここで作った場面の表 S に対してもう一度 exec する。印・窓(k = 10 を主)・cmp(層の中の差、重み n1*n0/(n1+n0)、
    人を単位の bootstrap 2000 回、MDE = 2.80 × bootstrap の標準偏差)は止めの比べと同じ。rng は exec した名前空間で default_rng(0) に
    置き直してから、決まった順(対照 → 版 → 結果 → 比べ)で引く。
  場面(アンカー)= 1 つの通った(outcome = ok)呼び出し j(p = q = j)。群 g = 1(差があるはずの側)/ 0。
    (1) commit: action = git_commit の呼び出し。g = 前の最後のテスト・ビルド(within_session_outcomes の prevtest)が 失敗 / 通った。
        ゆるい版: 失敗の印は FAIL_RE(主張 39 の印と同じ)。厳しい版: 前の最後のテストが下の「厳しいテスト失敗」/「厳しいテスト成功」のもの。
        層: 人 × 位置 × 行為 × 同じファイル(直前のテストは群そのものなので層から外す)。
    (2) ツールのエラー: test_build 以外の通った呼び出しで、tool_result に <tool_use_error> がある、または先頭が「Exit code [1-9]」= 1、
        それ以外 = 0。ただし「Sibling tool call errored」「Cancelled: parallel tool call」(ほかの呼び出しの失敗の巻き添え)と、read_only・git_read の Exit code 1
        (grep の当たり無しなど)は除く(例を読んで決めた)。層: 止めの比べと同じ(人 × 位置 × 行為 × 直前のテスト × 同じファイル)。
    (3) テストの結果: test_build の通った呼び出し。厳しい版(主): コマンドがテストの実行(TESTCMD、lint の語 LINT を含まない)で、
        出力に はっきりした失敗(SFAIL: 「N failed」・--- FAIL・FAIL 行・test result: FAILED・AssertionError・panic)= 1、
        失敗の印(FAIL_RE)が無く はっきりした成功(SPASS: 「N passed」・test result: ok・PASS 行・ok 行)= 0。ゆるい版: FAIL_RE の有無
        (主張 39 のテスト失敗の印そのもの)。層: 止めの比べと同じ。
  比べ(k = 10): 素 / そろえた(上の層の中の差)/ そろえた差の差(後 − 前、同じ層)/ そろえた+前の窓(層に、その結果の前の 10 回の値を足す。
    前の窓に失敗のテストがあるかどうかまでそろえる。定義上の重なり(失敗の後には失敗が来やすい・失敗のまま commit した場面は前の窓に失敗が
    あるのが当たり前)を、差の差と別のやり方で除く)。10 回以内に終わった は全部の場面で 素・そろえた。
    同じ件数の版: g = 1 の窓のある場面を、止めの比べの件数(k=10 の 1,439 場面)まで引き下ろした版(tool_call_id で並べて random_state=0)で
    そろえた・差の差・そろえた+前の窓。止めと同じ件数で差が見えるかを見る。
    参考: 止めの場面(主の版)にも そろえた+前の窓 を出す(within_session_outcomes.csv には無い比べなので)。
  結果の印は within_session_outcomes.py のものをそのまま使う(テスト失敗の印も FAIL_RE のまま)。
  例: data/derived/audit_samples/within_session_posctrl_2026-12-07.csv に、厳しいテスト失敗 15・厳しいテスト成功 10・ツールのエラー 20・
    厳しい版で失敗のまま commit した場面 15(前の最後のテストの出力と commit のコマンド)を出し、読んだ判断を JUDGED に書いた。

使ったデータ
  data/derived/tool_calls_cond.parquet、veto_labels.parquet、turn_interrupts.parquet、data/swe-chat/conversations.parquet
  (within_session_outcomes.py の前半がそのまま読む。ここでは tool_result の中身と tool_calls_cond の command を足して読む)

出力
  data/derived/within_session_posctrl.csv         対照 × 版 × 結果 × 比べ の件数・率・差・区間・MDE(率・差は %ポイント)
  data/derived/within_session_posctrl_counts.csv  場面の数(対照・版、全部・窓あり、人)
  data/derived/audit_samples/within_session_posctrl_2026-12-07.csv  アンカーの例と読んだ判断

再現手順
  docker compose run --rm -T app python analyses/outcome/within_session_posctrl.py(seed 0、人を単位の bootstrap 2000 回)
  前提: within_session_outcomes.py と同じ入力。

  実行 約 3〜4 分。2 回流して出力(csv・例の csv)が同じことを確かめた。

結果(2026-12-07、k=10、差は %ポイント、[ ] は人を単位の 95% 区間、MDE は検出力 80%・両側 5%。後 = 後の 10 回の率 g=1 対 g=0)
  アンカーの精度(audit_samples/within_session_posctrl_2026-12-07.csv、判断は JUDGED):
    厳しいテスト失敗 15/15 正しい(3 件はテストのコードの build failed)、厳しいテスト成功 9/10(誤り 1 はテストの実行でない python の heredoc)、
    ツールのエラー 19/20(誤り 1 は並びの呼び出しの巻き添え Cancelled: parallel tool call → 判定から除いた。多くは置き換える文字列が無い・
    パスが無い・404 など小さな失敗)、厳しい版で失敗のまま commit 14/15 で前のテストは本当に失敗。ただし「落ちるコードを commit した」と
    読めるのは 7/15 で、残りは文書・計画の commit 4、TDD の RED 1、API の制限で落ちた結合テストの追加 1、別のチャートの失敗 1。
  (3) テスト失敗 対 成功・厳しい版(主。窓のある場面 1,579 対 5,691、140 人):
    テスト失敗(あり)前 42.6 対 43.1 → 後 41.6 対 21.9、そろえた +19.7 [+15.2, +23.1]、差の差 +20.2 [+16.0, +23.5](MDE 5.4)、+前の窓 +19.5。
    手戻り(厳しい)前 47.7 対 50.6 → 後 52.6 対 34.8、そろえた +17.8 [+12.7, +23.0]、差の差 +20.7 [+15.9, +25.8](MDE 7.0)、+前の窓 +17.8。
    テスト失敗(率)差の差 +10.6 [+7.4, +13.7]。また止めた 後 1.0 対 2.3、差の差 −1.6 [−2.7, −0.7]。10 回以内に終わった そろえた −4.2 [−6.2, −2.6]。
    止めと同じ件数に引き下ろしても(1,282 場面・107 人)テスト失敗 差の差 +20.6 [+16.3, +23.7]、手戻り +20.4 [+15.9, +25.3](MDE 5.4・6.7)。
  (3) ゆるい版(FAIL_RE の有無、6,799 対 26,984、285 人): テスト失敗 差の差 +17.4 [+14.9, +19.6]、手戻り +17.7 [+15.2, +20.1]、
    また止めた −1.0 [−1.6, −0.5]、10 回以内に終わった −4.7 [−6.1, −3.4]。止めと同じ件数でも +17.4・+18.0。
  (2) ツールのエラー 対 成功(22,818 対 908,394、450 人): また止めた そろえた +0.5 [+0.1, +0.9]・差の差 −0.1、テスト失敗 そろえた −0.8 [−1.2, −0.4]、
    手戻り そろえた −0.1 [−1.3, +1.1]・差の差 +1.7 [+0.7, +2.7]・+前の窓 −0.1、10 回以内に終わった −1.1 [−1.6, −0.6]。どれも 2pt 未満。
    止めと同じ件数ではすべて 0 を挟む(手戻り 差の差 +1.3 [−1.5, +3.6])。エラーの多くはすぐ次の呼び出しで直る小さな失敗で、差が出るはずという
    前提が弱い(正の対照としては決め手にならない)。
  (1) 失敗のまま commit 対 通ってから(ゆるい 573 対 7,607、88 人): テスト失敗 そろえた +1.4 [−2.2, +4.7]、差の差 −29.0 [−37.3, −21.7]
    (前の窓に失敗のテストがあるのは定義の帰結: 前 40.2 対 9.9 → 後 6.9 対 5.6)、+前の窓 −0.6 [−4.2, +2.4]。手戻り 差の差 +2.2 [−6.1, +9.9]
    (MDE 11.5)、また止めた +1.3 [−2.1, +4.4]。厳しい版は 62 場面・23 人で MDE 9〜28pt、何も言えない。
  参考 止めた場面の そろえた+前の窓: また止めた −0.9 [−4.0, +1.9]、テスト失敗 −1.4 [−2.3, −0.4]、手戻り(厳しい)+3.5 [+0.9, +6.2]
    (within_session_outcomes.py の そろえた・差の差 とほぼ同じ)。
  読み:
    - テスト失敗・手戻り(厳しい)の印は、アンカーの確かな正の対照(テストの失敗の直後)で、止めの比べと同じ層・差の差・前の窓のそろえ方の後も
      大きな差(+20pt、もとの率の約 2 倍・1.5 倍)を出す。止めと同じ件数でも出る。止めの比べの MDE(手戻り 差の差 4.2pt、テスト失敗 1.7pt)は
      この差の 1/5〜1/10 なので、「止めた後に、テストの失敗の後と同じ種類の直しの連なりが 1/5 の大きさでも続く」ことは無い、と言える。
    - また止めた には差が出るはずの正の対照が無い(どのアンカーでも ±1.6pt 以内)。この印の「差なし」の意味は確かめられていない。
    - 10 回以内に終わった は、テストの失敗の後に下がる(−4〜−5pt)向きで、直しが続くことを拾う。
    - commit の正の対照は、前のテストの失敗が commit した中身と関係の無い場面が半分あり、件数も少なく、使えない(AAA4 と同じ結論)。
  注意: この正の対照は定義に近い(落ちたテストはまた走らせて落ち、エージェントは自分の書いたばかりの行を直す)。印が「直しの連なり」を拾うことは
    示すが、止めた後に起こりうる、より小さい・別の形の質の違い(後のセッションの負債など)を拾う保証にはならない。テスト失敗の結果の印は
    FAIL_RE のまま(lint の指摘も数える)。calls には tool_call_id の重なる行があり、止めと同じ件数の版の g=1 の場面数は 1,439 より多くなる
    ことがある(エラー 1,950)。
"""
import re
import warnings

import numpy as np
import pandas as pd

warnings.filterwarnings("ignore", "This pattern is interpreted")

SRC = "analyses/outcome/within_session_outcomes.py"
src = open(SRC, encoding="utf-8").read()
M_END, M_WIN, M_CMP = "\nROWS, CNT = [], []", "# 窓の量", "# ---------------- 比べの道具"
for m in (M_END, M_WIN, M_CMP):
    assert src.count(m) == 1, m
G = {"__name__": "within_session_base"}
exec(compile(src[:src.index(M_END)], SRC, "exec"), G)
WIN = compile(src[src.index(M_WIN):src.index(M_CMP)], SRC, "exec")
calls, con, offset, cmp, FAIL_RE = G["calls"], G["con"], G["offset"], G["cmp"], G["FAIL_RE"]
S_stop = G["S"]
K = 10
N_STOP = 1439   # 止めの比べ(主の版)の k=10 の窓のある止めた場面の数(within_session_outcomes_counts.csv)

# ---------------- アンカーの判定 ----------------
TESTCMD = re.compile(r"\b(pytest|py\.test|jest|vitest|mocha|go test|cargo test|cargo nextest|(npm|pnpm|yarn|bun)( run)? test\S*|bun test|rspec|phpunit"
                     r"|unittest|ctest|mvn\S* test|gradlew? test|dotnet test|mix test|swift test|make test\S*|deno test|playwright test|node --test)\b", re.I)
# file_rework_validity.py の LINT を写した
LINT = re.compile(r"\b(ruff|eslint|flake8|pylint|mypy|pyright|tsc|prettier|biome|clippy|golangci|go vet|black|isort|stylelint|shellcheck|lint)\b", re.I)
SFAIL = re.compile(r"(?m)\b[1-9]\d* (failed|failing)\b|^\s*--- FAIL|^FAIL\b|^FAILED |Tests?:\s+[1-9]\d* failed|test result: FAILED|AssertionError|^\s*panic:")
SPASS = re.compile(r"(?m)\b[1-9]\d* pass(ed|ing)\b|Tests?:\s+[1-9]\d* passed|test result: ok|^ok\s+\S+|^PASS\b|\bOK \(\d+ tests?\)|^OK$")

tc = con.sql("""select t.tool_call_id, min(t.command) cmd, min(r.content) c
                from 'data/derived/tool_calls_cond.parquet' t join 'data/swe-chat/conversations.parquet' r
                  on r.tool_call_id = t.tool_call_id and r.turn_type = 'tool_result'
                where t.action = 'test_build' and not t.is_entireio and t.outcome = 'ok' group by 1 order by 1""").df()
tc["cmd"], tc["c"] = tc.cmd.fillna(""), tc.c.fillna("")
tc["loose"] = tc.c.str.contains(FAIL_RE, regex=True)
tc["istest"] = [bool(TESTCMD.search(x)) and not LINT.search(x) for x in tc.cmd]
tc["sfail"] = tc.istest & np.array([bool(SFAIL.search(x)) for x in tc.c])
tc["spass"] = tc.istest & ~tc.loose & np.array([bool(SPASS.search(x)) for x in tc.c])
SF, SP = set(tc.tool_call_id[tc.sfail]), set(tc.tool_call_id[tc.spass])
print(f"テスト・ビルド {len(tc)}: テストの実行 {int(tc.istest.sum())}、厳しい失敗 {len(SF)}・厳しい成功 {len(SP)}", flush=True)

er = con.sql("""select t.tool_call_id, t.action, min(r.content) c
                from 'data/derived/tool_calls_cond.parquet' t join 'data/swe-chat/conversations.parquet' r
                  on r.tool_call_id = t.tool_call_id and r.turn_type = 'tool_result'
                where t.action <> 'test_build' and not t.is_entireio and t.outcome = 'ok'
                  and (r.content like '%<tool_use_error>%' or regexp_matches(r.content, '^\\s*Exit code [1-9]'))
                group by 1, 2 order by 1""").df()
er["sib"] = er.c.str.contains("Sibling tool call errored|Cancelled: parallel tool call", regex=True)
er["miss"] = er.action.isin(["read_only", "git_read"]) & er.c.str.match(r"^\s*Exit code 1\b")
ERR_ALL = set(er.tool_call_id)
ERR = set(er.tool_call_id[~er.sib & ~er.miss])
# 例を引く集合は最初の実行の判定(巻き添えは Sibling だけを除いた)のまま。読んで Cancelled: parallel tool call を除くことにした
ERR_AUD = set(er.tool_call_id[~er.c.str.contains("Sibling tool call errored", regex=False) & ~er.miss])
print(f"エラーの呼び出し {len(er)}(巻き添え {int(er.sib.sum())}・検索の当たり無し {int(er.miss.sum())} を除いて {len(ERR)})", flush=True)

# 前の最後のテストの tool_call_id
tid = calls.tool_call_id.where(calls.test == 1)
calls["prev_tid"] = tid.groupby(calls.session_id).shift(1)
calls["prev_tid"] = calls.groupby("session_id").prev_tid.ffill()

# ---------------- 場面の表 ----------------
INFO = ["session_id", "idx", "user_id", "action_c", "prevtest", "samefile", "posb", "n", "tool_call_id", "prev_tid"]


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
    base = d.user_id.astype(str) + "|" + d.posb.astype(str) + "|" + d.action_c + "|" + d.samefile
    d["st_u"] = pd.factorize(base + "|" + d.prevtest)[0]
    d["st_np"] = pd.factorize(base)[0]
    d = d.sort_values(["session_id", "p"]).reset_index(drop=True)
    G["S"] = d
    exec(WIN, G)
    return G["S"]


ok_ = ~calls.nonok
ANCH = {}
# (1) commit
cm = ok_ & (calls.action == "git_commit")
s1 = cm & calls.prevtest.isin(["失敗", "通った"])
ANCH["(1) 失敗のまま commit・ゆるい"] = (make_S(s1, (calls.prevtest[s1] == "失敗").to_numpy()), "st_np")
s1s = cm & calls.prev_tid.isin(SF | SP)
ANCH["(1) 失敗のまま commit・厳しい"] = (make_S(s1s, calls.prev_tid[s1s].isin(SF).to_numpy()), "st_np")
# (2) ツールのエラー
s2 = ok_ & (calls.action != "test_build") & ~(calls.tool_call_id.isin(ERR_ALL - ERR))
ANCH["(2) ツールのエラー"] = (make_S(s2, calls.tool_call_id[s2].isin(ERR).to_numpy()), "st_u")
# (3) テストの結果
s3 = ok_ & (calls.test == 1)
ANCH["(3) テスト失敗・ゆるい"] = (make_S(s3, (calls.fail[s3] == 1).to_numpy()), "st_u")
s3s = s3 & calls.tool_call_id.isin(SF | SP)
ANCH["(3) テスト失敗・厳しい"] = (make_S(s3s, calls.tool_call_id[s3s].isin(SF).to_numpy()), "st_u")

# ---------------- 比べ ----------------
G["rng"] = np.random.default_rng(0)
LAB = {"stop": "また止めた", "fail": "テスト失敗(あり)", "fr": "テスト失敗(率、窓にテストあり)", "rws": "手戻り(厳しい)", "rwl": "手戻り(ゆるい)"}
ROWS, CNT = [], []


def add(anc, ver, meas, comp, r):
    if r is None:
        return
    row = dict(対照=anc, 版=ver, 結果=meas, 比べ=comp, 場面_1=r["場面_止めた"], 場面_0=r["場面_対照"], 人=r["人"], 層=r["層"],
               率_1=r["率_止めた"], 率_0=r["率_対照"], 前_1=r.get("前_止めた"), 前_0=r.get("前_対照"), 後_1=r.get("後_止めた"), 後_0=r.get("後_対照"),
               差=r["差"], lo=r["lo"], hi=r["hi"], MDE=r["MDE"])
    base = row["後_0"] if comp.endswith("差の差") else row["率_0"]
    row["もとの率"] = base
    row["相対MDE"] = row["MDE"] / base if base and base > 0 else np.nan
    ROWS.append(row)
    print(f"{anc} {ver} {meas} {comp}: {row['場面_1']}・{row['場面_0']}(人 {row['人']}) 差 {r['差'] * 100:+.2f} "
          f"[{r['lo'] * 100:+.2f}, {r['hi'] * 100:+.2f}] MDE {r['MDE'] * 100:.2f}", flush=True)


def run_all(anc, ver, S, st, measures=("stop", "fail", "fr", "rws", "rwl"), comps=("素", "そろえた", "差の差", "前の窓"), do_end=True):
    dk = S[S[f"full{K}"]].copy()
    for m in measures:
        ya, yb = f"{m}_a{K}", f"{m}_b{K}"
        dk[f"dd_{m}"] = dk[ya] - dk[yb]
        if "素" in comps:
            add(anc, ver, LAB[m], "素", cmp(dk, "one", ya))
        if "そろえた" in comps:
            add(anc, ver, LAB[m], "そろえた", cmp(dk, st, ya))
        if "差の差" in comps:
            dk["前"], dk["後"] = dk[yb], dk[ya]
            add(anc, ver, LAB[m], "そろえた差の差", cmp(dk[dk[ya].notna() & dk[yb].notna()], st, f"dd_{m}", extra=["前", "後"]))
        if "前の窓" in comps:
            dk["_stp"] = pd.factorize(dk[st].astype(str) + "|" + dk[yb].fillna(-1).round(3).astype(str))[0]
            add(anc, ver, LAB[m], "そろえた+前の窓", cmp(dk, "_stp", ya))
    if do_end:
        add(anc, ver, f"{K} 回以内に終わった", "素", cmp(S, "one", f"end{K}"))
        add(anc, ver, f"{K} 回以内に終わった", "そろえた", cmp(S, st, f"end{K}"))


for anc, (S, st) in ANCH.items():
    full = S[S[f"full{K}"]]
    CNT.append(dict(対照=anc, 場面_1=int((S.g == 1).sum()), 場面_0=int((S.g == 0).sum()), 人_1=S[S.g == 1].user_id.nunique(),
                    窓あり_1=int((full.g == 1).sum()), 窓あり_0=int((full.g == 0).sum()), 窓あり_人_1=full[full.g == 1].user_id.nunique()))
    print(CNT[-1], flush=True)
    run_all(anc, "全部", S, st)
for anc, (S, st) in ANCH.items():
    full1 = S[S[f"full{K}"] & (S.g == 1)].sort_values("tool_call_id")
    if len(full1) <= N_STOP:
        continue
    keep = set(full1.sample(N_STOP, random_state=0).tool_call_id)
    Ssub = S[(S.g == 0) | S.tool_call_id.isin(keep) | ~S[f"full{K}"]]
    Ssub = Ssub[(Ssub.g == 0) | Ssub.tool_call_id.isin(keep)]
    CNT.append(dict(対照=anc + "・止めと同じ件数", 窓あり_1=N_STOP, 窓あり_人_1=Ssub[Ssub[f"full{K}"] & (Ssub.g == 1)].user_id.nunique()))
    run_all(anc, f"止めと同じ件数({N_STOP})", Ssub, st, measures=("stop", "fail", "rws"), comps=("そろえた", "差の差", "前の窓"), do_end=False)
# 参考: 止めの場面に そろえた+前の窓
run_all("参考: 止めた(直させた or 中断して指示)", "全部", S_stop, "st_u", comps=("前の窓",), do_end=False)

R = pd.DataFrame(ROWS)
for c in ["率_1", "率_0", "前_1", "前_0", "後_1", "後_0", "差", "lo", "hi", "MDE", "もとの率"]:
    R[c] = R[c].astype(float) * 100
R.to_csv("data/derived/within_session_posctrl.csv", index=False)
pd.DataFrame(CNT).to_csv("data/derived/within_session_posctrl_counts.csv", index=False)
print(pd.DataFrame(CNT).to_string(index=False))
print(R.round(2).to_string(index=False))

# 比べやすいように止めの主の結果(within_session_outcomes.csv、k=10)を並べて出す
W = pd.read_csv("data/derived/within_session_outcomes.csv")
W = W[(W.版 == "直させた or 中断して指示") & (W.k.astype(str) == "10") & W.比べ.isin(["素", "そろえた", "そろえた差の差"])]
print(W[["結果", "比べ", "場面_止めた", "人", "率_止めた", "率_対照", "差", "lo", "hi", "MDE", "相対MDE"]].round(2).to_string(index=False))

# ---------------- アンカーの例 ----------------
AUD = "data/derived/audit_samples/within_session_posctrl_2026-12-07.csv"
cmd_all = con.sql("""select tool_call_id, min(command) cmd from 'data/derived/tool_calls_cond.parquet'
                     where not is_entireio and action in ('git_commit') group by 1""").df().set_index("tool_call_id").cmd
TC = tc.set_index("tool_call_id")
ERC = er.set_index("tool_call_id")


def flat(s, n=400):
    return re.sub(r"\s+", " ", str(s or ""))[:n]


def around(c, rx):
    m = rx.search(c)
    i = m.start() if m else 0
    return flat(c[max(0, i - 250):i + 200], 450)


arows = []
for kind, ids, rx in [("厳しいテスト失敗", sorted(SF), SFAIL), ("厳しいテスト成功", sorted(SP), SPASS)]:
    smp = pd.Series(ids).sample(15 if kind == "厳しいテスト失敗" else 10, random_state=0)
    for t in smp:
        arows.append(dict(種類=kind, tool_call_id=t, コマンド=flat(TC.cmd[t], 200), 出力=around(TC.c[t], rx)))
for t in pd.Series(sorted(ERR_AUD)).sample(20, random_state=0):
    arows.append(dict(種類="ツールのエラー", tool_call_id=t, 行為=ERC.action[t], 出力=flat(ERC.c[t], 300)))
S1s = ANCH["(1) 失敗のまま commit・厳しい"][0]
for x in S1s[S1s.g == 1].sort_values("tool_call_id").sample(15, random_state=0).itertuples():
    nxt = calls[(calls.session_id == x.session_id) & (calls.idx > x.p) & (calls.idx <= x.p + K)]
    arows.append(dict(種類="厳しい版で失敗のまま commit", tool_call_id=x.tool_call_id, 前のテスト=x.prev_tid,
                      前のテストからの呼び出し数=int(x.p - calls.idx[calls.tool_call_id == x.prev_tid].iloc[0]),
                      コマンド=flat(cmd_all.get(x.tool_call_id), 200), 前のテストのコマンド=flat(TC.cmd[x.prev_tid], 150),
                      出力=around(TC.c[x.prev_tid], SFAIL),
                      後の10回=" ".join(f"{a}{'[F]' if f else ''}" for a, f in zip(nxt.action, nxt.fail))))
aud = pd.DataFrame(arows)
# 読んだ判断(2026-12-07)。_OK = アンカーの判定が正しい、_NG = 誤り
_OK, _NG = "正しい", "誤り"
JUDGED = {
    # 厳しいテスト失敗 15 件: 15 件とも本当にテストの実行が失敗(うち 3 件はテストのコードがコンパイルできない [build failed]、2 件は外の API を叩く結合テスト)
    "toolu_01R92Z89nM9A6q8a1h6dkn2B": (_OK, "結合テストが 1 件失敗(外の API の待ち時間切れ)"),
    "toolu_017YUKrnApLStU3veSPfrS9M": (_OK, "go test で 1 パッケージ FAIL"),
    "toolu_018FwTes5eX2UrUWBEAqNDQv": (_OK, "テストのコードが未定義の名前で build failed(TDD の RED らしい)"),
    "toolu_01AfqqkuwCsystMNTYE6Vafc": (_OK, "cargo test 1 failed(期待値と違う)"),
    "toolu_01QD6tMPr6vN6mzuyhnJwWvx": (_OK, "cargo test の失敗"),
    "toolu_01PgXZrFzQSy4vc1ndq3B9mx": (_OK, "cargo test の panic"),
    "tooluse_JGND4ESiWUsEqAkH5hQpKt": (_OK, "go test --- FAIL"),
    "toolu_018sX8vWTgiMT41eW5K5rHf4": (_OK, "go test --- FAIL"),
    "toolu_01BCKKS7V96pXYa797XTCRBL": (_OK, "テストを書き換えてから cargo test、失敗"),
    "toolu_01TQLBzodXVWrQUZU9KL1aDf": (_OK, "結合テスト 7 failed"),
    "toolu_01FPfLSN85cvRQixHJiPMjHX": (_OK, "スナップショットのテストが失敗"),
    "toolu_015zmj5GPWc6BDWZHytJkg2o": (_OK, "cargo test 3 件 FAILED"),
    "toolu_01AhiLPQ7TL2tcPAdEdAfouf": (_OK, "go test --- FAIL"),
    "toolu_01Gzfws5Lgy7g3efGfKsykAs": (_OK, "cargo test 1 件 FAILED"),
    "toolu_01Amaxe3kVZektU3Drfqkbbx": (_OK, "vitest 1 failed"),
    # 厳しいテスト成功 10 件: 9 正しい・1 誤り
    "toolu_01AzfpFMBnPTWvhpGEVub2FP": (_OK, "go test ok"),
    "toolu_01FZF9NXGvSBWMgeNhY3ad8b": (_OK, "cargo test ok 113 passed"),
    "toolu_01HqVg7oGtCpzKRoJiSegABK": (_OK, "go test PASS"),
    "toolu_01SPAjVPvPa3fCVU5xKN2h6c": (_OK, "go build と go test ok"),
    "toolu_01S7pD6jSoiMQfnTitrquzLM": (_OK, "go test ok"),
    "toolu_015NW71U71BrFGVo7ZsCrq3B": (_NG, "AGENTS.md を書き換える python の heredoc。テストの実行ではない(文中の語でコマンドの型に当たり、出力の ok 行で成功とされた)"),
    "toolu_01CgSxqRULkdE7narziQhcsN": (_OK, "pytest 1497 passed"),
    "toolu_0185Hb7tNyNRftQ1XHG426sM": (_OK, "cargo test ok"),
    "toolu_01LgbMmCxF2JpwCUM1jDffC6": (_OK, "cargo test ok 201 passed"),
    "toolu_01XnVAtaCxavZQ6HvuvE6v1A": (_OK, "cargo test ok 26 passed"),
    # ツールのエラー 20 件(最初の実行の例): 呼び出しが失敗したのは 20 件とも正しいが、1 件は並びの呼び出しの巻き添え(Cancelled: parallel tool call
    #   → 判定から除いた)。多くは小さな失敗(置き換える文字列が無い・パスが無い・404 など)で、すぐ次の呼び出しで直る
    "toolu_01QJRk52Dixu9CM8uJfk3W5d": (_OK, "Edit: 置き換える文字列が無い"),
    "toolu_01RNa9skDeLQ42ZZASe4QtYh": (_OK, "TaskOutput: タスクが無い"),
    "toolu_019fnRqvVHcGAK7QnZmakpqi": (_NG, "並びの別の呼び出しの失敗の巻き添え(Cancelled: parallel tool call)。判定から除いた"),
    "toolu_01JDRGhHietBegis31XeoEQW": (_OK, "Edit: 置き換える文字列が無い"),
    "toolu_01BmLwp3TwPLkxY9UYMdDU9g": (_OK, "run に分類された pytest の失敗(テストの失敗)"),
    "toolu_0154dU5TcLkfCeLFEJCNSCR7": (_OK, "ls: ファイルが無い(Exit code 2)"),
    "toolu_01EzVkE8tVKYkDZ3EkqR7QDr": (_OK, "grep の連なりで Exit code 2(読めないファイル)"),
    "toolu_01DunSUFGgTE31B7qoMdqTNz": (_OK, "wrangler deploy の ERROR"),
    "toolu_01GWpNcatSJ5rZxwYN4hAxQt": (_OK, "python: ファイルが無い"),
    "toolu_01ESbMW6mkJucRrwrnY3hMxz": (_OK, "Edit: 置き換える文字列が無い"),
    "toolu_012aypmHaV26NoB3mz1tLHVu": (_OK, "gh api 404"),
    "toolu_01EmiMYBi2P7Fw5Sqi45cCZC": (_OK, "Exit code 1(出力なし。何かが失敗)"),
    "toolu_013DAH7huNEiEg5VYrXpZC7x": (_OK, "Edit: 置き換える文字列が無い"),
    "toolu_01KH3vvDajmX3o4H9LWHqF8i": (_OK, "Edit: 当たりが 2 つ"),
    "toolu_01ASLdXpFKZvS8dqQETisehF": (_OK, "sleep が止められた(ハーネスの拒否)"),
    "toolu_01Vjf48ed6jUp7ZukApUmqTo": (_OK, "tail の引数の誤り"),
    "toolu_01GW9B6NaSr8YdhbhZZYq5qp": (_OK, "git commit: pathspec が無い"),
    "toolu_01Ri2grfqd57WrqXqyG1pBhU": (_OK, "一部の更新が見つからず Exit code 1"),
    "toolu_01UWwjBND7eqWV2BKpWhBZBm": (_OK, "git merge: 追跡外のファイルが上書きされる"),
    "toolu_011fvHrr4uD7PEJW4nxTnz3P": (_OK, "cd: ディレクトリが無い"),
    # 厳しい版で失敗のまま commit 15 件: 前の最後のテストが本当に失敗していた 14・誤り 1。ただし「落ちるコードを commit した」と読めるのは 7 件で、
    #   残りは関係の無い文書・計画・設計の commit 4、わざと落ちるテストの commit(TDD)1、外の API の制限で落ちた結合テストの追加 1、別のチャートの失敗 1
    "toolu_01PHFiqts6jEmTJCoTvJJdwu": (_OK, "テストは失敗(別の helm チャート)。commit はテストのコメントの直しで、失敗と関係が薄い"),
    "toolu_01Q1AjtizPdVxbTQ3ZKxEWXG": (_OK, "pytest FAILED。commit は文書だけ"),
    "toolu_018rfWk25dJPpUhzea5E3tNL": (_OK, "結合テストが API の制限で失敗。commit はそのテストの追加"),
    "toolu_01Kp5M92vNud1MgUyD8LYDM4": (_OK, "E2E 1 failed のまま機能を commit(落ちるまま commit)"),
    "toolu_01AdW7qk5Y5qxev61vQKAdbc": (_OK, "受け入れテストの FAIL のまま commit(落ちるまま commit)"),
    "toolu_019osiLUuuUiym2FA8U21BiK": (_OK, "jest FAIL のまま、別のテストの直しを commit(落ちるまま commit)"),
    "toolu_01Xe9mQMetnqDzpe2BPksEXz": (_OK, "vitest 1 failed のまま機能の commit(落ちるまま commit)"),
    "toolu_01PXb6i2jWLrravygNMGf2Qy": (_OK, "E2E 1 failed のまま amend(落ちるまま commit)"),
    "toolu_01EDejQFu7zz8gRGZJeSArLF": (_OK, "わざと落ちるテストの commit(TDD の RED、件名に Add failing tests)"),
    "toolu_013Kivqc1JT1tU3ohSBBpwAM": (_OK, "E2E 1 failed のまま機能の commit(落ちるまま commit)"),
    "toolu_01KDLTbJCgWF9TS11XT9nCWq": (_OK, "go test build failed。commit は計画の文書だけ"),
    "toolu_01QLBwG37fT2Ctvkw1dEcgUN": (_OK, "cargo test 1 failed(調べのための spike)。commit は設計の文書だけ"),
    "toolu_01HG3Bm1SRFkPP2VsnnRRTJC": (_OK, "npm test 1 failed のまま機能の commit(落ちるまま commit)"),
    "toolu_01SV8ZewLZA22E5JmZiAoZXc": (_OK, "上と同じ spike の失敗。commit は設計の文書だけ"),
    "toolu_01DEfuLWYNKpikwZgn5q8R9B": (_NG, "前のテストは全部通っている(failed=0)。厳しい失敗の判定の誤り"),
}
aud["読み"] = aud.tool_call_id.map(lambda x: JUDGED.get(x, ("", ""))[0])
aud["注"] = aud.tool_call_id.map(lambda x: JUDGED.get(x, ("", ""))[1])
aud.to_csv(AUD, index=False)
pd.set_option("display.max_colwidth", 500)
for x in aud.itertuples():
    print(f"- [{x.種類}] {x.tool_call_id} | {getattr(x, '行為', '')} | CMD: {x.コマンド} | PREV: {getattr(x, '前のテストのコマンド', '')} "
          f"({getattr(x, '前のテストからの呼び出し数', '')}) | OUT: {x.出力} | NEXT: {getattr(x, '後の10回', '')}")
