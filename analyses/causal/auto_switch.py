"""VVV4: 自動系モード(確認画面の出ないモード)へ切り替えた人の、同じ人の中の段階的なイベントスタディ。

問い: 確認画面の出ないモードに移ると、人の見張りは「消える」(人が盲目になる)のか、「場所を移す」(ターンの途中の中断・会話での直し・
  重い行為を自分でやる・merge を持つ)のか。

何をしたか
  1. セッションのモード: tool_calls_cond(is_entireio を除く)の、モードが記録された呼び出し(2026-04 から)のうち
     自動系 = auto・bypassPermissions・dontAsk(確認画面が出ない)/ 画面系 = default・acceptEdits(論文の「確認画面の出るモード」)。
     plan は数えない。自動系の割合 ≥ 0.5 のセッションを A、< 0.5 を s。モードの分かる呼び出しが 5 未満のセッションは使わない。
     感度: acceptEdits も自動系に入れる(論文の月ごとの図の「自動系」の定義)。
  2. 切り替え: 人ごとにセッションを (最初の呼び出しの時刻, session_id) で並べ、最初に次を満たすセッション k を切り替えとする。
       前: k より前に 3 セッション以上あり、直前の 3 つがすべて s、k より前の s の割合 ≥ 0.75。
       k が A、後: k から最大 5 セッション(k を含め 3 以上ある)で A の割合 ≥ 0.6(移ったまま、ほぼ戻らない)。
     主(厳しい): 後を「k 以降すべてのセッションで A の割合 ≥ 0.8」にする。上の「k から 5 で ≥ 0.6」はゆるい定義(感度)。
     ゆるい定義の 17 人の並びを読むと 5 人が行き来(mixed)だったので、厳しい方を主にした(読んでから決めた)。acceptEdits の感度も厳しい定義。
     切り替えない人(対照): 切り替えが無く、A の割合 ≤ 0.1、セッション 2 以上。ずっと A の人・行き来する人は使わない。
     例を読む: ゆるい・厳しい定義で切り替えた 18 人全員の並び(s/A)と前後のセッションの日付・割合を audit_samples に書き、読んで JUDGED に判断を書いた。
  3. 結果(セッションごと。率は 100 呼び出しあたり。question・plan_approval の呼び出しは止めに数えない)
     画面での拒否     : outcome = rejected で、画面系モードで screen_infer.screen_expected(画面が出たはず)が真 → 自動系では仕組みとして 0。
     画面によらない止め : それ以外の rejected・interrupted(実行中の Esc など。自動系モードでも起きる)
     ターンの途中の中断 : turn_interrupts(「[Request interrupted by user]」)の数
     中断(計)        : 画面によらない止め + ターンの途中の中断。あり/なし(1 回以上)も見る。
     中断して指示      : ターンの途中の中断で、後の発話が 対象/場所/文面/やり方の指定・誤りの指摘・不要・待って・自分で(within_session_outcomes.py と同じ)
     人の発話         : 人の文(< で始まる差し込み・中断の印を除く user_prompt)の数
     直しの発話(DS)   : エージェントが呼び出しをした後(前の人の発話との間に呼び出しが 1 つ以上)の人の発話で、SWE-chat の prompt_pushback が
                       correction・rejection のもの(データセットの作者が LLM で付けたラベル。モードによらず同じ付け方なので比べには使える)
     直しの発話(語)   : 同じ場面で lib/reason_words の 誤りの指摘 の語に当たるもの
     重い行為         : エージェントの重い行為(commit・push・PR 作成・merge・git merge・deploy・publish・削除・依存の追加)の呼び出しの数
     聞いた割合        : ask_units(ask_2x2.py)の重い行為の場面のうちエージェントが先に聞いた(A 文章・B ツール)割合(場面のあるセッションだけ)
     自分で commit    : lib/self_commit.sessions の self(commit が起きたセッションだけ)
     自分で push      : analyses/humanmd/self_push.py と同じ判定を写した self(push が起きたセッションだけ)
     自分で merge     : self_merge_prs.csv の human_merged の PR に、commits.parquet の 1 行目(subj)と checkpoint で結びつくセッションで、
                       そのセッションにエージェントの merge(gh pr merge・pulls/N/merge・MCP の merge_pull_request・auto merge が通った)が無い
                       (merge が起きたセッションだけ。self_merge.py の判定の近似: リポジトリ名をまとめる・番号不明の merge の扱いはしない)
     重い行為の後のテスト失敗 : 通った重い行為の呼び出しの後 10 回の呼び出しに、通ったテスト・ビルドの失敗の印(within_session_outcomes.py の FAIL_RE を写した)が
                       1 つ以上ある割合(後に 10 回あるもの、それがあるセッションだけ)
     書き直し(厳しい)  : 通った Edit・MultiEdit のうち、同じセッションで前にエージェントが同じファイルに足した 8 字以上の行を old_string に含む割合
                       (within_session_outcomes.py の判定を写した。精度 約 70〜75%。通った編集が 5 以上のセッションだけ)
  4. 推定(重ねた差の差、stacked DiD)
     切り替えた人 i ごとに 1 つの積み重ね(stack)を作る: i のイベント時間 e = −5…+5(モードの分かるセッションの番号の差)のセッションと、
     その期間(e の最初と最後のセッションの日時の間)に始まった対照のセッション(切り替えない人、と i より後(期間の後)に切り替える人の
     切り替えより前のセッション)。y = (stack × 人)の固定効果 + (stack × 暦の月)の固定効果 + Σ_e β_e 1[i かつ イベント時間 e]
     (e = −1 を基準)。まとめた版: β_後 = 1[e ≥ 0]、β_前 = 1[e ≤ −3](基準 e ∈ {−2, −1})。β_前 が先行の傾き(placebo の先行)。
     固定効果は重み付きの交互の demean(収束 1e−10)で除き、残りを最小二乗で解く。
     区間: 人を単位の bootstrap(2000 回、numpy default_rng(0)、人を名前で並べてから引く。重みを引いた回数にする = 同じ人を複写したのと同じ)
     の 2.5・97.5 百分位。検出できる最小の差 MDE = 2.80 × bootstrap の標準偏差(検出力 80%・両側 5%)。
     偽の切り替え(placebo): 切り替えない人のうちセッションが 7 以上の人に、3 番目から n−3 番目の間で偽の切り替えを 1 つ引き(default_rng(0)、
     人を名前で並べる)、ほかの切り替えない人を対照に同じ推定をする。
     感度: acceptEdits を自動系に入れる / 切り替えの厳しい定義。
     参考(力を足す): 同じ人の中のセッションの比べ。モードの分かる全セッションで y = 人の固定効果 + 月の固定効果 + β・1[A]
     (行き来する人もずっと同じ人も入る。セッションごとのモードの選択は作業の中身と絡むので、イベントスタディより弱い)。

使ったデータ
  data/derived/tool_calls_cond.parquet(呼び出し、モード、outcome、行為)、data/derived/screen_infer.parquet(screen_expected)、
  data/derived/turn_interrupts.parquet、data/derived/ask_units.parquet、data/derived/self_merge_prs.csv、
  data/swe-chat/conversations.parquet(user_prompt と prompt_pushback、テスト・ビルドの結果、編集の中身)、
  data/swe-chat/commits.parquet・checkpoints.parquet(自分で commit・push・merge)、lib/self_commit.py、lib/reason_words.py
出力
  data/derived/auto_switch.csv           推定(版 × 結果 × 係数 [e=−5…+5 / 後 / 前 / A]):点・区間・MDE・人数・セッション数
  data/derived/auto_switch_sessions.csv  セッションの表(モード、結果、切り替えのイベント時間)
  data/derived/auto_switch_people.csv    人の数え(型ごと)と切り替えた人の並び
  data/derived/audit_samples/auto_switch_2026-12-08.csv  切り替えた人の並びを読んだ判断(JUDGED)
再現手順
  前提: pipeline(tool_calls_cond)、analyses/settings/screen_infer.py、analyses/interrupts/turn_interrupts.py、analyses/ask/ask_2x2.py、
        analyses/humanmd/self_merge.py の出力。
  実行: リポジトリ直下で docker compose run --rm -T app python analyses/causal/auto_switch.py(約 4 分)
  乱数: bootstrap・偽の切り替えは numpy default_rng(0)。入力は決まった列で並べ、min で 1 つに選ぶ。2 回流して出力が同じことを確かめた。
結果(2026-12-08。2 回流して 4 つの出力の md5 が一致。約 4 分。[ ] は人を単位の bootstrap 95% 区間、MDE は検出力 80%)
  人数: モードの分かる呼び出しが 5 以上のセッション 2,542(250 人)。主の定義で 切り替えた 11 人・切り替えない 42 人・ずっと自動系 143 人・
    行き来 54 人。ゆるい定義では 17 人(+ hutusi の 18 人の並びを読むと clean 9・弱い前 1・ほぼ clean 2・mixed 5。厳しい定義の 11 人は clean 9 + 弱い前 1 + hutusi(ほぼ clean、直後に行き来。ゆるい定義には入らない)、
    mixed 0)。acceptEdits を自動系に入れると 7 人。切り替えの月 4 月 3・5 月 2・7 月 4・8 月 2。対照の人(重ねた中)51。
  主(11 人、後 = e≥0 − 基準 e∈{−2,−1}。前の平均は切り替えた人の e<0):
    画面での拒否 /100      −1.25 [−3.49, +0.33](前 1.13。e≥0 の各係数は e=−1 比で ≈ −0.1、e=−3・−2 は +2.3・+2.8 → 仕組みどおり消える)
    画面によらない止め /100 +0.11 [−0.01, +0.26](前 0.00。ゆるい +0.10 [+0.02, +0.20])→ 消えた画面の拒否の 1 割ほど
    ターンの途中の中断 /100 −0.31 [−1.06, +0.15]、中断(計)/人の発話 +0.05 [−0.01, +0.13](前 0.03)、中断 1 回以上 +0.17 [−0.05, +0.33]
      ゆるい: 中断/人の発話 +0.049 [+0.008, +0.104]、中断 1 回以上 +0.14 [+0.00, +0.23]、log1p 中断の数 +0.14 [+0.01, +0.24]
    人の発話 /100 −17.1 [−37.5, −3.1](前 23.3)、ただし log1p 人の発話の数 +0.30 [−0.19, +0.75]、log 呼び出し数 +1.16 [+0.41, +1.90]
      → 1 セッションの人の発話の数は変わらず、エージェントが 1 回の発話で長く動く(呼び出しが約 3 倍)
    呼び出し後の発話のうち直し(DS)−0.02 [−0.20, +0.16](前 0.44、MDE 0.25)、直し(DS)/100 −1.3 [−5.8, +2.1]
    聞いた割合 −0.21 [−0.43, −0.03](前 0.26。前 −0.14 [−0.34, +0.02])
    自分で commit −0.00 [−0.10, +0.09](MDE 0.14)、自分で push −0.26 [−0.69, +0.06](前 −0.18、MDE 0.56)、
      自分で merge −0.05 [−0.54, 0.00](処置 4 人 9 セッション、測れない)
    重い行為の後 10 回のテスト失敗 +0.043 [+0.010, +0.100](前も +0.045 [−0.002, +0.117] → 先行の傾き、効果とは読めない)
    書き直し(厳しい)+0.08 [−0.03, +0.20](偽の切り替えでも +0.12 [+0.04, +0.19] が出る → この推定では使えない)
  イベント時間: e=−1(基準)のセッションは短く(log 呼び出し数 e=−2 −0.42、ほかの前 +0.5〜+0.7)中断の率が高い → /100 の率は前の e も
    すべて負で、後と前の差は小さい(中断(計)/100 前 −0.6〜−0.9・後 −0.4〜−0.9)。基準の 1 点が外れ値で、まとめ(基準 2 点)で見る。
  偽の切り替え(13 人): 中断/人の発話 +0.005、中断 1 回以上 +0.02、聞いた割合 +0.04、自分で push −0.07、人の発話/100 +0.7 で 0 の近く。
  参考(同じ人の中 A 対 s、183 人・1,853 セッション): 画面での拒否 −0.83 [−1.28, −0.44]、中断/100 −0.19 [−0.50, +0.03]、
    中断/人の発話 +0.01 [−0.02, +0.04]、直しの割合 +0.03 [−0.03, +0.10]、聞いた割合 −0.06 [−0.11, −0.01]、自分で push −0.10 [−0.20, +0.02]、
    自分で merge −0.07 [−0.21, +0.04]、自分で commit −0.01 [−0.06, +0.06]、log1p 重い行為の数 +0.35 [+0.08, +0.57]、log 呼び出し数 +0.71。
  読み(因果は弱い。切り替えた人は 11 人):
    - 「見る場所が移る」のうち支えがあるのは、人のターンあたりの中断がわずかに増える向き(ゆるい定義では区間が 0 を外れる、主ではかかる)と、
      道具の実行中の止め(Esc)が少し出ること。その量は消えた画面の拒否(100 呼び出しあたり約 1.1)の 1 割ほど。
    - 会話での直しの割合は変わらない(± 0.25 より大きな変化は無い)。人の発話の数も 1 セッションでは変わらない。
    - 重い行為を自分でやる方へは移らない: commit は ± 0.14 で変化なし、push はむしろエージェントへ(区間は 0 にかかる)、merge は測れない。
    - 「見なくなる」側の印: 呼び出しあたりの人の止め(画面 + 中断)は減り、エージェントの聞く割合も下がり(−0.21、同じ人の中でも −0.06)、
      1 回の人の発話でエージェントが動く量が約 3 倍になる。人の会話の関わり(発話・直しの割合)は保たれるが、行為 1 つあたりの見張りは薄まる。
    - 選択: 切り替えの直前のセッション(e=−1・−2)は短く、テスト失敗も前から高い向き。「良い流れの後に切り替える」形は見えないが、
      直前が特殊なので、基準の取り方で /100 の率は動く。
"""
import json
import os
import sys
import warnings

warnings.filterwarnings("ignore", "This pattern is interpreted")
sys.path.insert(0, "lib")

import duckdb  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

from reason_words import RX  # noqa: E402
from self_commit import sessions as commit_sessions  # noqa: E402

B, SEED = int(os.environ.get("AS_B", 2000)), 0  # AS_B は試しの実行だけ(本番は 2000)
K_MDE = 1.959964 + 0.841621
AUTO = ("auto", "bypassPermissions", "dontAsk")
HEAVY = ("git_commit", "git_push", "gh_pr_create", "gh_pr_merge", "git_merge", "deploy", "publish", "delete", "pkg_install")
NOSTOP = ("question", "plan_approval")
MIN_KNOWN = 5
EW = 5
AUD = "data/derived/audit_samples/auto_switch_2026-12-08.csv"
# within_session_outcomes.py と同じ失敗の印(写し。変えていない)
FAIL_RE = (r"(?m)^\s*Exit code [1-9]|\bFAIL(ED|URE)?\b|\b[1-9]\d* (failed|failing|failures?|errors?)\b|error TS\d+|^\s*error(\[\w+\])?:"
           r"|npm ERR!|ERR_PNPM|Traceback \(most recent|BUILD FAILED|_exit=[1-9]|exit (code|status):? [1-9]|^\s*panic:|ERROR task failed")
pd.set_option("display.width", 250)
pd.set_option("display.max_rows", 500)
pd.set_option("display.max_columns", 40)
con = duckdb.connect()
con.sql("set enable_progress_bar=false")
TC = "'data/derived/tool_calls_cond.parquet'"
CONV = "'data/swe-chat/conversations.parquet'"

# =============== 1. セッションのモード ===============
S = con.sql(f"""select session_id, min(user_id) user_id, min(timestamp) st, count(*) n_calls,
                       sum((perm_mode in {AUTO})::int) n_auto, sum((perm_mode = 'acceptEdits')::int) n_ae,
                       sum((perm_mode = 'default')::int) n_def
                from {TC} where not is_entireio group by 1 order by 1""").df()
S["known"] = S.n_auto + S.n_ae + S.n_def
S = S[(S.known >= MIN_KNOWN) & S.user_id.notna()].copy()
S["a_main"] = S.n_auto / S.known
S["a_ae"] = (S.n_auto + S.n_ae) / S.known
S["month"] = S.st.dt.strftime("%Y-%m")
S = S.sort_values(["user_id", "st", "session_id"], kind="stable").reset_index(drop=True)
S["pos"] = S.groupby("user_id").cumcount()
print(f"モードの分かる呼び出しが {MIN_KNOWN} 以上のセッション {len(S)}、人 {S.user_id.nunique()}", flush=True)
con.register("sess", S[["session_id"]])


def find_switch(flags, strict=False):
    """flags: A なら True の並び。切り替えのセッションの番号(無ければ None)。"""
    n = len(flags)
    for k in range(3, n):
        if not flags[k] or any(flags[k - 3:k]):
            continue
        if 1 - np.mean(flags[:k]) < 0.75:
            continue
        post = flags[k:k + 5] if not strict else flags[k:]
        if n - k < 3:
            continue
        if np.mean(post) >= (0.8 if strict else 0.6):
            return k
    return None


def people(col, strict=False):
    """人ごとの型と切り替えのセッション番号。"""
    rows = []
    for u, g in S.groupby("user_id", sort=True):
        fl = list(g[col].to_numpy() >= 0.5)
        k = find_switch(fl, strict)
        share = float(np.mean(fl))
        typ = "切り替えた" if k is not None else ("切り替えない" if share <= 0.1 and len(fl) >= 2 else
                                                 ("ずっと自動系" if share >= 0.9 else "行き来・その他"))
        rows.append(dict(user_id=u, typ=typ, k=k, n=len(fl), share_A=share, seq="".join("A" if f else "s" for f in fl),
                         sw_st=g.st.iloc[k] if k is not None else pd.NaT))
    return pd.DataFrame(rows)


# 主は厳しい定義(k 以降すべてで A ≥ 0.8)。ゆるい定義(k から 5 セッションで ≥ 0.6)で拾った 17 人の並びを読むと 5 人が行き来だった(audit の JUDGED)ため
P = {"main": people("a_main", strict=True), "acceptEdits": people("a_ae", strict=True), "loose": people("a_main")}
for nm, p in P.items():
    print(f"[{nm}] 人の型:", p.typ.value_counts().to_dict(), flush=True)

# =============== 2. 結果 ===============
calls = con.sql(f"""select c.session_id, c.turn_number, c.timestamp ts, c.tool_call_id, c.tool_name, c.action, c.outcome, c.perm_mode,
                           c.file_path, coalesce(si.screen_expected, false) screen_expected
                    from {TC} c left join (select session_id, turn_number, bool_or(screen_expected) screen_expected from 'data/derived/screen_infer.parquet' group by 1, 2) si using (session_id, turn_number)
                    where not c.is_entireio and c.session_id in (select session_id from sess)
                    order by c.session_id, c.timestamp, c.turn_number, c.tool_call_id""").df()
calls = calls.sort_values(["session_id", "ts", "turn_number", "tool_call_id"], kind="stable").reset_index(drop=True)
calls["idx"] = calls.groupby("session_id").cumcount()
calls["n"] = calls.groupby("session_id").idx.transform("size")
stopc = ~calls.action.isin(NOSTOP) & calls.outcome.isin(["rejected", "interrupted"])
calls["rej_screen"] = (stopc & (calls.outcome == "rejected") & calls.perm_mode.isin(["default", "acceptEdits"]) & calls.screen_expected).astype(int)
calls["stop_other"] = (stopc & (calls.rej_screen == 0)).astype(int)
calls["heavy"] = (calls.action.isin(HEAVY) & ~calls.action.isin(NOSTOP)).astype(int)
print(f"呼び出し {len(calls)}、画面での拒否 {calls.rej_screen.sum()}、画面によらない止め {calls.stop_other.sum()}", flush=True)
print("モード × 止め(参考):")
print(calls[stopc].groupby(["perm_mode", "outcome"], dropna=False).size().to_string())

agg = calls.groupby("session_id").agg(rej_screen=("rej_screen", "sum"), stop_other=("stop_other", "sum"), heavy=("heavy", "sum"))
S = S.join(agg, on="session_id")

# ターンの途中の中断
ti = con.sql("select * from 'data/derived/turn_interrupts.parquet' where session_id in (select session_id from sess)").df()
INSTR = ["対象の指定", "場所の指定", "文面の指定", "やり方の指定", "誤りの指摘", "不要", "待って・自分で"]
ti["instr"] = ti[INSTR].fillna(False).astype(bool).any(axis=1)
S["turn_int"] = S.session_id.map(ti.groupby("session_id").size()).fillna(0)
S["int_instr"] = S.session_id.map(ti.groupby("session_id").instr.sum()).fillna(0)

# 人の発話と直し
up = con.sql(f"""select session_id, turn_number t, left(content, 1500) content, prompt_pushback pb from {CONV}
                 where agent = 'Claude Code' and turn_type = 'user_prompt' and session_id in (select session_id from sess)
                   and content is not null and not starts_with(ltrim(content), '<') and content not like '[Request interrupted%'
                 order by session_id, turn_number""").df()
ct = {s: g.turn_number.to_numpy() for s, g in calls.groupby("session_id")}
after = []
for s, g in up.groupby("session_id", sort=False):
    tt = ct.get(s, np.array([]))
    tv = g.t.to_numpy()
    c_before = np.searchsorted(np.sort(tt), tv, "left")
    prev = np.concatenate([[0], c_before[:-1]])
    after.append(pd.Series(c_before - prev > 0, index=g.index))
up["after"] = pd.concat(after).reindex(up.index).fillna(False).astype(bool)
up["corr_ds"] = up.after & up.pb.isin(["correction", "rejection"])
up["corr_rx"] = up.after & up.content.map(lambda x: bool(RX["誤りの指摘"].search(x)))
pg = up.groupby("session_id").agg(prompts=("t", "size"), after_n=("after", "sum"), corr_ds=("corr_ds", "sum"), corr_rx=("corr_rx", "sum"))
S = S.join(pg, on="session_id")
S[["prompts", "after_n", "corr_ds", "corr_rx"]] = S[["prompts", "after_n", "corr_ds", "corr_rx"]].fillna(0)
print(f"人の発話 {len(up)}、呼び出しの後 {int(up.after.sum())}、直し DS {int(up.corr_ds.sum())}、語 {int(up.corr_rx.sum())}", flush=True)

# 聞いた割合
au = con.sql("select session_id, asked from 'data/derived/ask_units.parquet' where session_id in (select session_id from sess)").df()
aa = au.groupby("session_id").agg(scenes=("asked", "size"), asked=("asked", "sum"))
S = S.join(aa, on="session_id")

# 自分で commit
sc = commit_sessions(con)
S["self_commit"] = S.session_id.map(sc.set_index("session_id").self.astype(float))
# 自分で push(self_push.py と同じ判定の写し)
sp = con.sql(f"""select session_id, sum((action = 'git_push' and outcome = 'ok')::int) ok from {TC} where not is_entireio group by 1 order by 1""").df()
pushed = set(con.sql("select distinct checkpoint_pk from 'data/swe-chat/commits.parquet' where status = 'ok'").df().checkpoint_pk)
cp = con.sql("""select checkpoint_pk, unnest(from_json(session_pks, '["VARCHAR"]')) session_id from 'data/swe-chat/checkpoints.parquet'
                where commit_count > 0 order by 1, 2""").df()
cpp = cp[cp.checkpoint_pk.isin(pushed)].merge(sp, on="session_id", how="left")
g = cpp.groupby("checkpoint_pk").agg(unknown=("ok", lambda x: x.isna().any()), agent=("ok", lambda x: (x.fillna(0) > 0).any()))
hs = set(cpp[cpp.checkpoint_pk.isin(g[~g.unknown & ~g.agent].index)].session_id)
sp["human_cp"] = sp.session_id.isin(hs)
sp = sp[sp.human_cp | (sp.ok > 0)]
S["self_push"] = S.session_id.map(pd.Series((sp.human_cp & (sp.ok == 0)).astype(float).to_numpy(), index=sp.session_id))
# 自分で merge(self_merge.py の近似)
pr = pd.read_csv("data/derived/self_merge_prs.csv")
pr = pr[~pr.unknown]
hsubj = set(pr[pr.human_merged].subj)
cm = con.sql("""select distinct split_part(commit_message, chr(10), 1) subj, checkpoint_pk from 'data/swe-chat/commits.parquet'
                where status = 'ok' order by 1, 2""").df()
cm = cm[cm.subj.isin(hsubj)]
hm_sess = set(cm.merge(cp, on="checkpoint_pk").session_id)
am = con.sql(f"""select distinct session_id from {TC} where not is_entireio and outcome = 'ok' and
                 (action = 'gh_pr_merge' or regexp_matches(coalesce(command, ''), 'gh pr merge|pulls/[0-9]+/merge')
                  or regexp_matches(lower(tool_name), 'merge_pull_request|enable_pr_auto_merge')) order by 1""").df()
am_sess = set(am.session_id)
mdef = S.session_id.isin(hm_sess | am_sess)
S["self_merge"] = np.where(mdef, (S.session_id.isin(hm_sess) & ~S.session_id.isin(am_sess)).astype(float), np.nan)
print(f"commit のセッション {S.self_commit.notna().sum()}、push {S.self_push.notna().sum()}、merge {int(mdef.sum())}", flush=True)

# 重い行為の後のテスト失敗
tb = con.sql(f"""select t.tool_call_id, min(r.content) content
                 from {TC} t join {CONV} r on r.tool_call_id = t.tool_call_id and r.turn_type = 'tool_result'
                 where t.action = 'test_build' and not t.is_entireio and t.outcome = 'ok' and t.session_id in (select session_id from sess)
                 group by 1 order by 1""").df()
fset = set(tb[tb.content.fillna("").str.contains(FAIL_RE, regex=True)].tool_call_id)
calls["fail"] = calls.tool_call_id.isin(fset).astype(int)
cs = calls.groupby("session_id").fail.cumsum()  # idx まで(含む)の失敗の数
calls["cs"] = cs
hv = calls[(calls.heavy == 1) & (calls.outcome == "ok") & (calls.idx + 10 <= calls.n - 1)].copy()
key = calls.set_index(["session_id", "idx"]).cs
hv["f10"] = (key.reindex(list(zip(hv.session_id, hv.idx + 10))).to_numpy() - hv.cs.to_numpy() > 0).astype(float)
S["fail10"] = S.session_id.map(hv.groupby("session_id").f10.mean())
S["n_heavy10"] = S.session_id.map(hv.groupby("session_id").size()).fillna(0)

# 書き直し(厳しい)
ej = con.sql(f"""select t.tool_call_id, min(r.tool_input_json) j
                 from {TC} t join {CONV} r on r.tool_call_id = t.tool_call_id and r.turn_type = 'tool_use' and r.tool_input_json is not null
                 where t.action = 'file_edit' and t.outcome = 'ok' and not t.is_entireio and t.session_id in (select session_id from sess)
                 group by 1 order by 1""").df()
EJ = dict(zip(ej.tool_call_id, ej.j))
del ej


def lines(s):
    return {x.strip() for x in (s or "").splitlines() if len(x.strip()) >= 8}


def parse(tool, j):
    """within_session_outcomes.py の写し: (old の行の集合, 足した行の集合, old が分かるか)"""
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
rw = np.zeros(len(E))
added = {}
for i, (s, path, tool, tcid) in enumerate(zip(E.session_id, E.file_path, E.tool_name, E.tool_call_id)):
    old, add, ok_old = parse(tool, EJ.get(tcid))
    prev = added.get((s, path))
    if prev and ok_old and (old & prev):
        rw[i] = 1
    if add:
        added.setdefault((s, path), set()).update(add)
E = E.assign(rw=rw)
re_ = E.groupby("session_id").rw.agg(["mean", "size"])
S["rewrite"] = S.session_id.map(re_["mean"].where(re_["size"] >= 5))
del EJ, added

# 率(100 呼び出しあたり)
S["mid"] = S.stop_other + S.turn_int
for c in ["rej_screen", "stop_other", "turn_int", "mid", "int_instr", "prompts", "corr_ds", "corr_rx", "heavy"]:
    S[c + "_100"] = 100 * S[c] / S.n_calls
S["any_mid"] = (S.mid > 0).astype(float)
S["corr_share"] = np.where(S.after_n > 0, S.corr_ds / S.after_n.clip(lower=1), np.nan)
S["ask_rate"] = np.where(S.scenes > 0, S.asked / S.scenes.clip(lower=1), np.nan)
S["log_calls"] = np.log(S.n_calls)
S["mid_pp"] = np.where(S.prompts > 0, S.mid / S.prompts.clip(lower=1), np.nan)
for c in ["mid", "corr_ds", "heavy", "prompts"]:
    S["l1_" + c] = np.log1p(S[c])
OUT = [("rej_screen_100", "画面での拒否 /100呼び出し(仕組みで消える)"), ("stop_other_100", "画面によらない道具の止め /100"),
       ("turn_int_100", "ターンの途中の中断 /100"), ("mid_100", "中断(計) /100"), ("any_mid", "中断が 1 回以上(割合)"),
       ("int_instr_100", "中断して指示 /100"), ("prompts_100", "人の発話 /100"), ("corr_ds_100", "直しの発話(DS) /100"),
       ("corr_rx_100", "直しの発話(語) /100"), ("corr_share", "呼び出し後の発話のうち直し(DS)"), ("heavy_100", "エージェントの重い行為 /100"),
       ("ask_rate", "重い行為の場面で聞いた割合"), ("self_commit", "自分で commit(commit のセッション)"),
       ("self_push", "自分で push(push のセッション)"), ("self_merge", "自分で merge(merge のセッション)"),
       ("fail10", "重い行為の後 10 回のテスト失敗"), ("rewrite", "書き直し(厳しい)/通った編集"), ("log_calls", "log 呼び出し数"),
       ("mid_pp", "中断(計) / 人の発話"), ("l1_mid", "log1p 中断(計)の数"), ("l1_corr_ds", "log1p 直しの発話(DS)の数"),
       ("l1_heavy", "log1p 重い行為の数"), ("l1_prompts", "log1p 人の発話の数")]
YC = [c for c, _ in OUT]
LAB = dict(OUT)

# =============== 3. 推定 ===============


def stack_data(p, col):
    """重ねた差の差の行。p は people() の表。"""
    ss = S.merge(p[["user_id", "typ", "k", "sw_st"]], on="user_id")
    ss["A"] = ss[col] >= 0.5
    ctrl_never = ss[ss.typ == "切り替えない"]
    sw = ss[ss.typ == "切り替えた"]
    rows = []
    for u, g in sw.groupby("user_id", sort=True):
        k = int(g.k.iloc[0])
        w = g[(g.pos >= k - EW) & (g.pos <= k + EW)].copy()
        w["e"] = w.pos - k
        lo, hi = w.st.min(), w.st.max()
        w["treat"] = 1
        nyt = sw[(sw.user_id != u) & (sw.sw_st > hi) & (sw.st >= lo) & (sw.st <= hi)]
        cn = ctrl_never[(ctrl_never.st >= lo) & (ctrl_never.st <= hi)]
        c = pd.concat([nyt, cn]).assign(e=np.nan, treat=0)
        rows.append(pd.concat([w, c]).assign(stack=u))
    return pd.concat(rows, ignore_index=True)


def placebo_data(p, rng):
    ss = S.merge(p[["user_id", "typ"]], on="user_id")
    nv = ss[ss.typ == "切り替えない"]
    cnt = nv.groupby("user_id").size()
    cand = sorted(cnt[cnt >= 7].index)
    fake = {u: int(rng.integers(3, cnt[u] - 2)) for u in cand}
    rows = []
    for u in cand:
        g = nv[nv.user_id == u]
        k = fake[u]
        w = g[(g.pos >= k - EW) & (g.pos <= k + EW)].copy()
        w["e"] = w.pos - k
        lo, hi = w.st.min(), w.st.max()
        c = nv[(nv.user_id != u) & (nv.st >= lo) & (nv.st <= hi)].assign(e=np.nan, treat=0)
        rows.append(pd.concat([w.assign(treat=1), c]).assign(stack=u))
    return pd.concat(rows, ignore_index=True), len(cand)


def within(Z, G, gi, w):
    """重み w で、群 gi(G は群 × 行の疎行列)の重み付き平均を引く(1 つ目の固定効果を正確に除く)。"""
    sw = G @ w
    sw = np.where(sw > 0, sw, 1.0)
    M = (G @ (w[:, None] * Z)) / sw[:, None]
    return Z - M[gi]


def ols_multi(Zy, Zx, Zc, w):
    """Zy(行 × 結果)を [Zx, Zc] に重み付き最小二乗で回帰し、Zx の係数(結果 × 列)を返す。Zc は 2 つ目の固定効果のダミー(残差化済み)。"""
    keep = (w[:, None] * Zx ** 2).sum(0) > 1e-12
    b = np.full((Zy.shape[1], Zx.shape[1]), np.nan)
    if keep.any():
        sw = np.sqrt(w)[:, None]
        A = np.column_stack([Zx[:, keep], Zc]) * sw
        coef = np.linalg.lstsq(A, Zy * sw, rcond=1e-10)[0]
        b[:, keep] = coef[:keep.sum()].T
    return b


ES = [e for e in range(-EW, EW + 1) if e != -1]


def design(d, kind):
    if kind == "a":
        return d.A.to_numpy(float)[:, None], ["A のセッション"]
    e = d.e.to_numpy()
    t = d.treat.to_numpy() == 1
    if kind == "es":
        return np.column_stack([(t & (e == k)).astype(float) for k in ES]), [f"e={k:+d}" for k in ES]
    if kind == "pool":
        return np.column_stack([(t & (e >= 0)).astype(float), (t & (e <= -3)).astype(float)]), ["後(e≥0)", "前(e≤−3)"]
    return d.A.to_numpy(float)[:, None], ["A のセッション"]


def estimate(d, kinds, ycols, fe, tag, nb=B):
    """d: 行。fe: 固定効果の列名(2 つ)。人を単位の bootstrap。"""
    d = d.sort_values(["stack", "user_id", "st", "session_id"] if "stack" in d else ["user_id", "st", "session_id"], kind="stable").reset_index(drop=True)
    groups = []
    for f in fe:
        gi = pd.factorize(d[f].astype(str) if not isinstance(f, tuple) else d[list(f)].astype(str).agg("|".join, axis=1))[0]
        groups.append((gi, gi.max() + 1))
    from scipy.sparse import csr_matrix
    g1, n1 = groups[0]
    G1 = csr_matrix((np.ones(len(d)), (g1, np.arange(len(d)))), shape=(n1, len(d)))
    g2, n2 = groups[1]
    D2 = np.zeros((len(d), n2))
    D2[np.arange(len(d)), g2] = 1.0
    D2 = D2[:, 1:]  # 1 列は 1 つ目の固定効果と重なるので落とす
    users = sorted(d.user_id.unique())
    ui = pd.Series(range(len(users)), index=users)[d.user_id].to_numpy()
    rng = np.random.default_rng(SEED)
    draws = [np.bincount(rng.integers(0, len(users), len(users)), minlength=len(users)).astype(float) for _ in range(nb)]
    Xs, names = [], []
    for kd in kinds:
        X, nm = design(d, kd)
        Xs.append(X)
        names.append(nm)
    Xall = np.column_stack(Xs)
    out = []
    allnames = [n for nm in names for n in nm]
    tr = d.treat.to_numpy() == 1 if "treat" in d else d.A.to_numpy()
    ev = d.e.to_numpy() if "e" in d else np.zeros(len(d))
    # 定義される行(マスク)が同じ結果をまとめて demean する(同じ答えで速い)
    masks = {}
    for y in ycols:
        okm = ~np.isnan(d[y].to_numpy(float))
        masks.setdefault(okm.tobytes(), (okm, []))[1].append(y)
    for okm, ys in masks.values():
        Y = np.column_stack([np.where(okm, d[y].to_numpy(float), 0.0) for y in ys])
        ny = Y.shape[1]

        def fit(wp):
            w = wp[ui] * okm
            Z = within(np.column_stack([Y, Xall, D2]), G1, g1, w)
            Zy, Zx, Zc = Z[:, :ny], Z[:, ny:ny + Xall.shape[1]], Z[:, ny + Xall.shape[1]:]
            res = np.full((ny, Xall.shape[1]), np.nan)
            c = 0
            for X in Xs:
                res[:, c:c + X.shape[1]] = ols_multi(Zy, Zx[:, c:c + X.shape[1]], Zc, w)
                c += X.shape[1]
            return res

        pt = fit(np.ones(len(users)))
        bs = np.array([fit(wd) for wd in draws])  # (nb, ny, ncoef)
        for yi, y in enumerate(ys):
            yv = d[y].to_numpy(float)
            base = float(np.nanmean(yv[okm & tr & (ev < 0)])) if "e" in d else float(np.nanmean(yv[okm & ~tr]))
            for j, nm in enumerate(allnames):
                col = bs[:, yi, j]
                col = col[~np.isnan(col)]
                if nm.startswith("e="):
                    m = okm & tr & (ev == int(nm[2:]))
                elif nm.startswith("後"):
                    m = okm & tr & (ev >= 0)
                elif nm.startswith("前"):
                    m = okm & tr & (ev <= -3)
                else:
                    m = okm & tr
                out.append(dict(版=tag, 結果=y, 名前=LAB.get(y, y), 係数=nm, 点=pt[yi, j],
                                下=np.percentile(col, 2.5) if len(col) else np.nan, 上=np.percentile(col, 97.5) if len(col) else np.nan,
                                MDE=K_MDE * col.std(ddof=1) if len(col) > 1 else np.nan,
                                処置の人=int(d.user_id[m].nunique()), 処置のセッション=int(m.sum()),
                                全体の人=int(d.user_id[okm].nunique()), 全体の行=int(okm.sum()), 前の平均=base))
        print(f"  [{tag}] {ys} 済み", flush=True)
    out.sort(key=lambda r: (ycols.index(r["結果"]), allnames.index(r["係数"])))
    return out


results = []
# 主: 重ねた差の差(イベント時間と まとめ)
D = stack_data(P["main"], "a_main")
sw_ids = sorted(P["main"][P["main"].typ == "切り替えた"].user_id)
print(f"\n主: 切り替えた {len(sw_ids)} 人、重ねた行 {len(D)}、対照の人 {D[D.treat == 0].user_id.nunique()}", flush=True)
results += estimate(D, ["es", "pool"], YC, [("stack", "user_id"), ("stack", "month")], "主")
# 感度
for nm, col in [("acceptEdits", "a_ae"), ("loose", "a_main")]:
    Dk = stack_data(P[nm], col)
    print(f"\n感度 {nm}: 切り替えた {int((P[nm].typ == '切り替えた').sum())} 人、行 {len(Dk)}", flush=True)
    results += estimate(Dk, ["pool"], YC, [("stack", "user_id"), ("stack", "month")], f"感度:{nm}")
# 偽の切り替え
Dp, npl = placebo_data(P["main"], np.random.default_rng(SEED))
print(f"\n偽の切り替え: {npl} 人、行 {len(Dp)}", flush=True)
results += estimate(Dp, ["pool"], YC, [("stack", "user_id"), ("stack", "month")], "偽の切り替え")
# 参考: 同じ人の中のセッションの比べ
Sw = S.assign(A=S.a_main >= 0.5)
results += estimate(Sw, ["a"], YC, ["user_id", "month"], "参考:人の中のA対s")

R = pd.DataFrame(results)
for c in ["点", "下", "上", "MDE", "前の平均"]:
    R[c] = R[c].astype(float).round(4)
R.to_csv("data/derived/auto_switch.csv", index=False)

# =============== 4. 出力と例 ===============
evt = P["main"].set_index("user_id")
S["typ"] = S.user_id.map(evt.typ)
S["e"] = np.where(S.typ == "切り替えた", S.pos - S.user_id.map(evt.k).fillna(0), np.nan)
S.drop(columns=[]).to_csv("data/derived/auto_switch_sessions.csv", index=False)
pp = []
for nm, p in P.items():
    pp.append(p.assign(版=nm))
pd.concat(pp).to_csv("data/derived/auto_switch_people.csv", index=False)

# 切り替えた人の並び(読む用): ゆるい定義で拾った人全員。前後のセッションの e:日付:自動系の割合:呼び出し数
# JUDGED は 2026-12-08 に並び(seq と window)を読んだ判断。clean = 画面系から自動系へ移り戻らない、mixed = 行き来していて切り替えとは言えない
JUDGED = {
    "3py9": "clean: 8 セッション s の後 4 セッションすべて A(0.92〜1.00)",
    "ChetanReddyC": "clean: 5 s → 5 A(0.59〜0.98。+2・+4 は 0.6 前後で混ぜるが過半は自動系)",
    "Diogenesoftoronto": "clean: 7 s → 31 A(1 回だけ s)",
    "Soph": "clean: 20 s → 5 A(すべて 1.00)。直前の s は 7 月で、切り替えまで 1 か月あく",
    "ababushkin": "mixed: 同じ日(05-25)に A と s が交互。切り替えではなくセッションごとにモードを選ぶ人",
    "armelhbobdad": "clean: 4 s → 108 A(以後すべて 1.00)",
    "bertrandvidal": "clean(弱い前): 前に A 1 回・半分 1 回の後 10 A。切り替えの日に試してから移った形",
    "bgauduch": "clean: 前に A 1 回(06-24)、07-01 から 9 A",
    "ebridges": "mixed: 切り替えの後も A と s が半々(AsAAAsAAss…)",
    "fdelbrayelle": "clean: 8 s → 7 A(呼び出しが 5〜23 と短いセッション)",
    "hutusi": "ほぼ clean: 3 s → A s A s s の後 26 A(切り替えの直後 4 セッションは行き来、その後は戻らない。厳しい定義にだけ入る)",
    "heath0xFF": "ほぼ clean: 5 s → AAAA の後 +4・+5 が s(06-16 に戻る)、最後は A",
    "manojbajaj95": "mixed: 切り替えの直前にも A、後は A s s A A",
    "nsega": "ほぼ clean: 5 s → A A s A(s は呼び出し 5 の短いセッション)",
    "panesofglass": "clean: 5 s(4 月)→ 3 か月あいて 4 A(7 月)。あいだの変化(モデル・時期)と重なる",
    "pjbgf": "clean: 3 s(4〜6 月)→ 3 A(7〜9 月)",
    "s4lly": "mixed: 切り替えの後も A と s が混ざる(後の A の割合 75%)",
    "wichai.p@dti.or.th": "mixed: 切り替えの後 A と s が交互",
}
pl = P["loose"].set_index("user_id")
strict_ids = set(sw_ids)
aud = []
for u in sorted(set(pl[pl.typ == "切り替えた"].index) | strict_ids):  # ゆるい定義の 17 人 + 厳しい定義にだけ入る人
    src = pl if pl.typ.get(u) == "切り替えた" else evt
    g = S[S.user_id == u]
    k = int(src.k[u])
    seq = src.seq[u]
    w = g[(g.pos >= k - EW) & (g.pos <= k + EW)]
    det = " / ".join(f"{int(r.pos - k):+d}:{r.st:%m-%d}:{r.a_main:.2f}:{int(r.n_calls)}" for r in w.itertuples())
    aud.append(dict(user_id=u, n=len(g), k=k, seq=seq[:k] + "|" + seq[k:], switch_date=f"{src.sw_st[u]:%Y-%m-%d}",
                    window=det, 厳しい定義に入る=u in strict_ids, judged=JUDGED.get(u, "")))
aud = pd.DataFrame(aud)
aud.to_csv(AUD, index=False)
print("\n== 読んだ並びの判断 × 厳しい定義(主)")
print(pd.crosstab(aud.judged.str.split(":").str[0], aud.厳しい定義に入る).to_string())

# =============== 5. 表示 ===============
print("\n== 人の型(主)")
print(P["main"].typ.value_counts().to_string())
print("\n== 切り替えの月(主)")
print(P["main"][P["main"].typ == "切り替えた"].sw_st.dt.strftime("%Y-%m").value_counts().sort_index().to_string())
print("\n== まとめ(後 = e≥0 − 基準 e∈{−2,−1}、前 = e≤−3 − 基準)")
show = R[R.係数.isin(["後(e≥0)", "前(e≤−3)", "A のセッション"])]
print(show[["版", "名前", "係数", "点", "下", "上", "MDE", "処置の人", "処置のセッション", "前の平均"]].to_string(index=False))
print("\n== イベント時間(主)")
es = R[(R.版 == "主") & R.係数.str.startswith("e=")]
print(es.pivot_table(index="名前", columns="係数", values="点", sort=False).round(3).to_string())
print(es.groupby("係数", sort=False).処置の人.first().to_string())
