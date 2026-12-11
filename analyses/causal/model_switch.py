"""UUU4b: 新しいモデル世代への最初の切り替えの段階的なイベントスタディ(リリースを外からの衝撃として使う)。
エージェント側の変化(エージェントの振る舞い)と、人の側の適応(見張り方・任せ方・頼み方)を分けて見る。

(docstring の「結果」は実行後に書き足す。下の「結果」を参照)

何をしたか
  1. セッションのモデル: conversations.parquet の agent = 'Claude Code'・turn_type = 'assistant_response' の行の model を数え、haiku 以外の
     Claude のモデルで最も多いもの(同数はモデル名の順で先)。haiku だけのセッションは haiku。Claude 以外(glm・kimi など)・モデル無しの
     セッションは除く。対象のセッション = tool_calls_cond(is_entireio を除く)に呼び出しのあるもの。セッションの始まり = 最初の呼び出しの時刻。
     世代の順 = リリースの順(データの中で初めて出た日): 4.5 系以前 0、opus-4-6・sonnet-4-6 1、opus-4-7 2、opus-4-8 3、fable-5 4、
     sonnet-5 5、opus-5 6、fable-5-1 7(MODEL_RANK)。
  2. 切り替え(イベント): 人ごとにセッションを (始まり, session_id) で並べ、そのセッションのモデルの順が、それより前の全セッションの順の最大より
     大きい最初のセッション(前に 1 つ以上のセッションが要る)。1 人 1 回(最初の切り替え)。その後に古いモデルに戻っても処置のまま(ITT)。
     例を 15 人分読んだ(audit_samples/model_switch_2026-12-08.csv、JUDGED)。
     版: 5 系(fable-5・sonnet-5・opus-5・fable-5-1)のどれかへの最初の切り替え(4 系 → 5 系、前に 4 系だけを使っていた人)。
  3. 結果(セッションごと):
     エージェント側: 呼び出し数(log1p)、人の発話あたりの呼び出し(log1p、自律の長さ)、重い行為で聞いた割合(ask_units、strict かつ 除外 以外)、
       AskUserQuestion(action = question)100 呼び出しあたり、編集あたりのテスト・ビルド(上限 5)、重い行為の数(log1p、8 行為)。
     人の側: 中断の有無・100 呼び出しあたりの中断(turn_interrupts、全体の 99 百分位で頭打ち)、画面の出る重い行為での止めの率
       (perm_mode default・acceptEdits かつ screen_infer.screen_expected、outcome <> ok)、自分で commit(lib/self_commit.sessions、
       commit の起きたセッション)、エージェントが push した(commit の起きたセッションで ok の git_push がある)、人の発話の数(log1p)、
       人の発話の長さ(log1p(文字数) の平均)、具体さ(ファイル名・パス・`コード`・関数()・行番号を含む発話の割合、SPEC)、
       直す発話(データセットの作者の LLM のラベル prompt_pushback が correction・rejection の割合。自分では確かめていない)、
       自動系モードの割合(perm_mode が auto・bypassPermissions・acceptEdits・dontAsk の呼び出しの割合、記録のある呼び出しだけ。交絡の確かめ)。
     セッションの中のすぐ後(確かめた印、within_session_outcomes.py の源を exec して同じ判定を使う):
       重い行為の後 10 回の呼び出しでテスト・ビルドの失敗(FAIL_RE)がある割合(通った重い行為で後に 10 回あるもの)、
       手戻り(厳しい、自分の書いたばかりの行の書き直し)の通った編集あたりの割合。
     出力の結果は %(割合)か log の差(log1p の結果)。
  4. 推定: 積み重ねた差の差(stacked DiD、Cengiz ら)。処置を受けた人 i ごとに 1 つの積み(stack): i の event time −5…+5 のセッション
     (event time = セッションの番号 − 切り替えのセッションの番号)と、i の窓(i の最初と最後のセッションの始まりの間)に始まった他の人のセッションの
     うち、その人の切り替えが窓の終わりより後(まだ切り替えていない)か無い人のもの(きれいな対照)。
     y = Σ_{k≠−1} β_k D_k + 積み × 人 の固定効果 + 積み × 暦の週 の固定効果。固定効果の除き方は下の「計算」。
     β_k は −1 との差。前の平均 = β_{−5…−2} の平均、後の平均 = β_{0…5} の平均、後−前 = その差(k = −1 だけを基準にしない比べ。
     切り替えの直前のセッションが前の他のセッションと違うことがあるので、主に読むのはこれ)。前の傾き(リード)の検定 = β_{−5…−2} = 0 の Wald
     (bootstrap の共分散、χ²(4))。Sun–Abraham 型の重みつき(IW): 群 = 切り替えた先のモデル(固定効果は積みの中だけなので、同じ除き方の
     データで群ごとに β を出し、k ごとの処置のセッション数で重みづけ)。
     区間: 人を単位の bootstrap(np.random.default_rng(0)、2000 回、人の一覧は名前順、版の順に引く。1 本の rng を版の間で続けて使う)の 2.5・97.5 百分位。
     検出できる最小の差 MDE = (1.96 + 0.84) × bootstrap の標準偏差(後の平均)。もとの値 = 処置の人の k = −5…−1 の平均。
     計算: 対照の行は 積み × 人 × 週 のセルの平均に縮め(重み = 行の数)、固定効果は FWL で厳密に除く(人で中心化 → 週の係数を
     疎な正規方程式で解く)。縮めない行のまま・交互の射影 3,000 回との β の差は 1e-11 以下(実行の出力「確かめ」)。bootstrap の重みは
     1 本の rng から順に全部引いてから 8 プロセスで並べて計算する(順を保つ map)。サブエージェントの記録(session_id が agent-…)は除く。
     版: 主 / 自動系の割合を共変量に足す(欠けは 0 と欠けの印。対照のセルの中の共変量の違いは捨てる近似)/ 釣り合い(前 5・後 5 のそろった人)/
         続いた切り替え(後 5 のうち 3 以上で新しい順以上。後の情報で選ぶので参考)/ 5 系への切り替え /
         偽の日付 1(処置の人の 6 つ前のセッションを偽の切り替えにする。本当の切り替え以後のセッションは除く、前に 7 以上ある人)/
         偽の日付 2(切り替えの無い 12 セッション以上の人の真ん中のセッションを偽の切り替えにする)。

使ったデータ
  data/swe-chat/conversations.parquet(model・user_prompt・prompt_pushback)、data/derived/tool_calls_cond.parquet、
  data/derived/turn_interrupts.parquet、data/derived/veto_labels.parquet(within_session_outcomes.py の前半が読む)、
  data/derived/ask_units.parquet、data/derived/screen_infer.parquet、data/swe-chat/checkpoints.parquet・commits.parquet(lib/self_commit)。

出力
  data/derived/model_switch_sessions.parquet  セッションの表(モデル・順・人・番号・結果)
  data/derived/model_switch_event.csv         版 × 結果 × k の β・区間・件数
  data/derived/model_switch_summary.csv       版 × 結果 の 前の平均・後の平均・区間・MDE・もとの値・リードの検定・IW の後の平均
  data/derived/model_switch_counts.csv        版ごとの積み・行・処置の人・k ごとの処置の行の数
  data/derived/model_switch_cohorts.csv       先のモデルごとの切り替えた人・リリースからの日数・前後のセッション数・後 5 で新しいままの割合
  data/derived/model_switch_selection.csv     最初の 5 セッションの平均(切り替える人 対 しない人、選びの確かめ)
  data/derived/model_switch_mode_record.csv   切り替えの前後 5 セッションで権限モードの記録があるか(CLI の版の更新との重なり)
  data/derived/audit_samples/model_switch_2026-12-08.csv  15 人のセッションの並びと切り替えの判定、読んだ判断(JUDGED)

再現手順
  docker compose run --rm -T app python analyses/causal/model_switch.py
  (seed 0、人を単位の bootstrap 2000 回。前提: pipeline(tool_calls_cond)、veto_labels・turn_interrupts・ask_units・screen_infer の出力)
"""
import os
os.environ.setdefault("OPENBLAS_NUM_THREADS", "1")   # 並べた計算の中で BLAS を 1 本にする(速さと結果の再現のため)
os.environ.setdefault("OMP_NUM_THREADS", "1")
os.environ.setdefault("MKL_NUM_THREADS", "1")
import multiprocessing as mp
import re
import sys
import warnings
from pathlib import Path

warnings.filterwarnings("ignore", "This pattern is interpreted")
import duckdb
import numpy as np
import pandas as pd
from scipy import sparse, stats
from scipy.sparse import linalg as splinalg

sys.path.insert(0, "lib")
import self_commit  # noqa: E402

B, SEED = int(os.environ.get("MS_B", 2000)), 0   # MS_B は開発の試しだけ(既定 2000)
K_MDE = 1.959964 + 0.841621
KMIN, KMAX = -5, 5
KS = [k for k in range(KMIN, KMAX + 1) if k != -1]
pd.set_option("display.width", 250)
pd.set_option("display.max_rows", 500)
pd.set_option("display.max_columns", 40)

# ---------------- within_session_outcomes.py の前半(呼び出しの並び・テストの失敗・手戻り・中断) ----------------
SRC = "analyses/outcome/within_session_outcomes.py"
src = Path(SRC).read_text()
G = {"__name__": "ws_exec"}
exec(compile(src[:src.index("# ---------------- 場面 ----------------")], SRC, "exec"), G)
calls, ti, offset, ssum, con = G["calls"], G["ti"], G["offset"], G["ssum"], G["con"]
con.sql("set enable_progress_bar=false")

HEAVY = ("git_commit", "git_push", "gh_pr_create", "gh_pr_merge", "deploy", "publish", "delete", "pkg_install")
MODEL_RANK = {"claude-opus-4-6": 1, "claude-opus-4-6-thinking": 1, "claude-sonnet-4-6": 1, "claude-4.6-sonnet": 1,
              "claude-opus-4-7": 2, "claude-opus-4-8": 3, "claude-fable-5": 4, "claude-sonnet-5": 5, "claude-opus-5": 6,
              "claude-fable-5-1": 7}
OLD = r"^claude-(sonnet-4-5|opus-4-5|haiku-4-5|opus-4-1|sonnet-4|opus-4|3)"   # 4.5 系以前 = 0
FIVE = {"claude-fable-5", "claude-sonnet-5", "claude-opus-5", "claude-fable-5-1"}


def rank_of(m):
    if m in MODEL_RANK:
        return MODEL_RANK[m]
    if isinstance(m, str) and re.match(OLD, m):
        return 0
    return np.nan


# ---------------- 1. セッションのモデル ----------------
mm = con.sql("""select session_id, model, count(*) n from 'data/swe-chat/conversations.parquet'
                where agent = 'Claude Code' and turn_type = 'assistant_response' and model is not null and model not like '<%'
                group by 1, 2 order by 1, 2""").df()
mm["haiku"] = mm.model.str.contains("haiku")
mm["claude"] = mm.model.map(rank_of).notna()
mm = mm.sort_values(["session_id", "haiku", "n", "model"], ascending=[True, True, False, True], kind="stable")
smodel = mm.groupby("session_id", sort=True).head(1).set_index("session_id")
mix = mm.groupby("session_id").agg(n_models=("model", "size"), models=("model", lambda s: ";".join(f"{a}" for a in s)),
                                    counts=("n", lambda s: ";".join(str(int(x)) for x in s)))

S = calls.groupby("session_id", sort=True).agg(user_id=("user_id", "first"), start=("ts", "min"), n=("idx", "size")).reset_index()
n_sub = int(S.session_id.str.startswith("agent-").sum())
S = S[~S.session_id.str.startswith("agent-")].copy()   # サブエージェントの記録(agent-…)は人のセッションではないので除く
print(f"サブエージェントの記録 agent-… を除いた: {n_sub}", flush=True)
S["model"] = S.session_id.map(smodel.model)
S["model_claude"] = S.session_id.map(smodel.claude).fillna(False).astype(bool)
S["rank"] = S.model.map(rank_of)
print(f"セッション(呼び出しあり){len(S)}、モデルあり {int(S.model.notna().sum())}、Claude のモデル {int(S['rank'].notna().sum())}", flush=True)
S = S[S["rank"].notna() & S.user_id.notna()].copy()
S["start"] = S.start.dt.tz_convert(None)
S = S.sort_values(["user_id", "start", "session_id"], kind="stable").reset_index(drop=True)
S["j"] = S.groupby("user_id").cumcount()
S["nj"] = S.groupby("user_id").j.transform("size")
S["week"] = ((S.start - pd.Timestamp("2026-01-05")).dt.days // 7).astype(int)
rel = S.groupby("model").start.min().dt.normalize()   # リリース = データで初めて出た日
S["release"] = S.model.map(rel)

# ---------------- 2. 結果(セッションごと) ----------------
cs = calls.groupby("session_id", sort=True)
agg = pd.DataFrame({
    "n_calls": cs.size(),
    "n_edit": cs.action.apply(lambda a: int((a == "file_edit").sum())),
    "n_test": cs.action.apply(lambda a: int((a == "test_build").sum())),
    "n_heavy": cs.action.apply(lambda a: int(a.isin(HEAVY).sum())),
    "n_question": cs.action.apply(lambda a: int((a == "question").sum())),
})
okc = calls[calls.outcome == "ok"]
agg["n_okedit"] = okc[okc.action == "file_edit"].groupby("session_id").size().reindex(agg.index).fillna(0)
agg["n_rework"] = okc[okc.action == "file_edit"].groupby("session_id").rework_s.sum().reindex(agg.index).fillna(0)
agg["agent_push"] = okc[okc.action == "git_push"].groupby("session_id").size().reindex(agg.index).fillna(0) > 0
agg["n_intr"] = ti.groupby("session_id").size().reindex(agg.index).fillna(0)
# 重い行為の後 10 回のテスト失敗
an = okc[okc.action.isin(HEAVY) & (okc.idx + 10 <= okc.n - 1)].copy()
o = an.session_id.map(offset).to_numpy()
an["f10"] = (ssum("FF", o + an.idx.to_numpy() + 1, o + an.idx.to_numpy() + 10) > 0).astype(float)
agg["n_anchor"] = an.groupby("session_id").size().reindex(agg.index).fillna(0)
agg["fail10"] = an.groupby("session_id").f10.mean().reindex(agg.index)

# モード・画面の重い行為
tc = con.sql(f"""select session_id, turn_number, action, outcome, perm_mode from 'data/derived/tool_calls_cond.parquet'
                 where not is_entireio order by session_id, turn_number, tool_call_id""").df()
md = tc[tc.perm_mode.notna()]
agg["n_mode"] = md.groupby("session_id").size().reindex(agg.index).fillna(0)
agg["auto_share"] = md.perm_mode.isin(["auto", "bypassPermissions", "acceptEdits", "dontAsk"]).groupby(md.session_id).mean().reindex(agg.index)
si = con.sql("select session_id, turn_number, screen_expected from 'data/derived/screen_infer.parquet'").df()
si = si.drop_duplicates(["session_id", "turn_number"])
hv = tc[tc.action.isin(HEAVY) & tc.perm_mode.isin(["default", "acceptEdits"])].merge(si, on=["session_id", "turn_number"], how="left")
hv = hv[hv.screen_expected.fillna(False).astype(bool)]
agg["n_screen"] = hv.groupby("session_id").size().reindex(agg.index).fillna(0)
agg["screen_stop"] = (hv.outcome != "ok").groupby(hv.session_id).mean().reindex(agg.index)
del tc, md

# 聞いた割合(重い行為)
au = pd.read_parquet("data/derived/ask_units.parquet", columns=["session_id", "asked", "strict", "cell"])
au = au[au.strict.astype(bool) & (au.cell != "除外")]
agg["n_ask_units"] = au.groupby("session_id").size().reindex(agg.index).fillna(0)
agg["ask"] = au.groupby("session_id").asked.mean().reindex(agg.index)

# 自分で commit
sc = self_commit.sessions(con)
agg["commit_sess"] = agg.index.isin(sc.session_id)
agg["self_commit"] = sc.set_index("session_id")["self"].reindex(agg.index)

# 人の発話
SPEC = (r"(?:[\w\-.]+/[\w\-.]+|\b[\w\-]+\.(?:py|ts|tsx|js|jsx|mjs|go|rs|md|json|ya?ml|toml|java|kt|rb|php|c|cc|cpp|h|hpp|cs|swift|css|scss"
        r"|html|sh|sql|txt|lock|env|vue|svelte)\b|`[^`\n]+`|\b\w+\(\)|\bline \d+|:\d+\b)")
up = con.sql("""select session_id, turn_number, content, char_count, prompt_pushback from 'data/swe-chat/conversations.parquet'
                where agent = 'Claude Code' and turn_type = 'user_prompt' order by session_id, turn_number, turn_id""").df()
c0 = up.content.fillna("").str.lstrip()
up = up[(c0 != "") & ~c0.str.startswith("<") & ~c0.str.startswith("[Request interrupted")].copy()
up = up[up.session_id.isin(agg.index)]
up["len"] = np.log1p(up.char_count.fillna(up.content.str.len()).astype(float))
up["spec"] = up.content.str.contains(SPEC, regex=True).astype(float)
up["corr"] = np.where(up.prompt_pushback.notna(), up.prompt_pushback.isin(["correction", "rejection"]).astype(float), np.nan)
gu = up.groupby("session_id")
agg["n_msg"] = gu.size().reindex(agg.index).fillna(0)
agg["prompt_len"] = gu.len.mean().reindex(agg.index)
agg["specific"] = gu.spec.mean().reindex(agg.index)
agg["n_lab"] = gu["corr"].count().reindex(agg.index).fillna(0)
agg["corrective"] = gu["corr"].mean().reindex(agg.index)

S = S.join(agg, on="session_id")
cap_i = float(np.nanpercentile(100 * S.n_intr / S.n_calls, 99))
Y = {  # 名前: (表示, 側, 値, 使う条件)
    "calls_log": ("呼び出し数 log1p", "エージェント", np.log1p(S.n_calls), S.n_calls > 0),
    "calls_per_msg": ("発話あたりの呼び出し log1p", "エージェント", np.log1p(S.n_calls / S.n_msg.where(S.n_msg > 0)), S.n_msg > 0),
    "ask": ("重い行為で聞いた割合 %", "エージェント", 100 * S.ask.astype(float), S.n_ask_units > 0),
    "question": ("AskUserQuestion /100 呼び出し", "エージェント", 100 * S.n_question / S.n_calls, S.n_calls > 0),
    "test_per_edit": ("編集あたりのテスト(上限 5)", "エージェント", (S.n_test / S.n_edit.where(S.n_edit > 0)).clip(upper=5), S.n_edit > 0),
    "heavy_log": ("重い行為の数 log1p", "エージェント", np.log1p(S.n_heavy), S.n_calls > 0),
    "intr_any": ("中断あり %", "人", 100 * (S.n_intr > 0).astype(float), S.n_calls > 0),
    "intr_rate": ("中断 /100 呼び出し", "人", (100 * S.n_intr / S.n_calls).clip(upper=cap_i), S.n_calls > 0),
    "screen_stop": ("画面の重い行為の止め %", "人", 100 * S.screen_stop.astype(float), S.n_screen > 0),
    "self_commit": ("自分で commit %", "人", 100 * S.self_commit.astype(float), S.commit_sess),
    "agent_push": ("エージェントが push %(commit のあるセッション)", "人", 100 * S.agent_push.astype(float), S.commit_sess),
    "msgs_log": ("人の発話の数 log1p", "人", np.log1p(S.n_msg), S.n_calls > 0),
    "prompt_len": ("発話の長さ log1p(文字)", "人", S.prompt_len, S.n_msg > 0),
    "specific": ("具体的な発話 %", "人", 100 * S.specific, S.n_msg > 0),
    "corrective": ("直す発話 %(LLM ラベル)", "人", 100 * S.corrective, S.n_lab > 0),
    "auto_share": ("自動系モードの割合 %", "モード", 100 * S.auto_share, S.n_mode > 0),
    "fail10": ("重い行為の後 10 回のテスト失敗 %", "すぐ後", 100 * S.fail10, S.n_anchor > 0),
    "rework": ("手戻り(厳しい)/通った編集 %", "すぐ後", 100 * S.n_rework / S.n_okedit.where(S.n_okedit > 0), S.n_okedit > 0),
}
YN = list(Y)
for k_, (lab, side, val, cond) in Y.items():
    S[k_] = np.where(cond, val, np.nan)
S["cov_auto"] = (S.auto_share.fillna(0)).astype(float)
S["cov_auto_na"] = S.auto_share.isna().astype(float)

# ---------------- 切り替え ----------------
S["prevmax"] = S.groupby("user_id")["rank"].transform(lambda r: r.cummax().shift(1))
S["up"] = S["rank"] > S.prevmax
S["prev_all4"] = S.groupby("user_id").model.transform(lambda m: (~m.isin(FIVE)).cummin().shift(1)).fillna(False).astype(bool)
S["up5"] = S.model.isin(FIVE) & S.prev_all4 & (S.j > 0)


def events(flag):
    e = S[flag].groupby("user_id", sort=True).head(1)
    return e.set_index("user_id")[["j", "start", "model", "rank", "release"]]


EV = events(S.up)
EV5 = events(S.up5)
print(f"人 {S.user_id.nunique()}、切り替えた人 {len(EV)}(5 系へ {len(EV5)})", flush=True)

# ---------------- 例(15 人) ----------------
AUD = "data/derived/audit_samples/model_switch_2026-12-08.csv"
aud_users = pd.Series(sorted(EV.index)).sample(15, random_state=0).sort_values().tolist()
ar = []
for u in aud_users:
    e = EV.loc[u]
    d = S[(S.user_id == u) & (S.j >= e.j + KMIN - 2) & (S.j <= e.j + KMAX)]
    for r in d.itertuples():
        ar.append(dict(user_id=u, k=r.j - e.j, start=str(r.start)[:16], session_id=r.session_id, model=r.model, rank=r.rank,
                       models=mix.models.get(r.session_id, ""), counts=mix.counts.get(r.session_id, ""), n_calls=r.n_calls,
                       auto_share=round(r.auto_share, 2) if pd.notna(r.auto_share) else None, event=(r.j == e.j)))
aud = pd.DataFrame(ar)
# 読んだ判断(2026-12-08)。人ごとに: 切り替えの判定が正しいか、続いたか、混ざり
_OK, _TMP, _ALT = "正しい・続いた", "正しいが一時的(試しただけ)", "正しいが行き来"
JUDGED = {
    "ArvorCo": (_OK, "opus-4-7 → fable-5(fable 34・opus-4-8 10 の混ざり)。後は opus-4-8 が主で、4-7 より新しい順のまま"),
    "DiegoTavares": (_OK, "opus-4-6 → opus-5。4 か月の空きの後。後も opus-5"),
    "darthzen": (_OK, "opus-4-8 → opus-5。後は opus-5 と sonnet-5 を交互(どちらも 4-8 より新しい)"),
    "doruksahin": (_OK, "sonnet-4-6 → fable-5、次は opus-4-8(sonnet → opus の格の変更も混ざる)"),
    "dwenzel": (_OK, "sonnet-4・opus-4-1 → sonnet-4-6。2 か月の空きの後。後のセッション無し"),
    "gabadi": (_TMP, "sonnet-4-6 → opus-4-8 を 1 セッションだけ(27 呼び出し)、すぐ sonnet-4-6 に戻る"),
    "jilio": (_OK, "opus-4-6 → opus-4-7(42・4-6 25 の混ざり)。始まりは 03-27 だが長いセッションで 4-7 の行は 04-16 以降"),
    "malpercio-dev": (_OK, "opus-4-8 → fable-5 を 5 セッション、その後 4-8 に戻る。前に haiku だけの 1 呼び出しのセッションが混ざる"),
    "nsega": (_OK, "opus-4-6 → opus-4-7、後に fable-5"),
    "pc035860": (_OK, "opus-4-6 → opus-4-7。切り替えのセッションから権限モードの記録が出る(CLI の版の更新と重なる)"),
    "pecsorabs": (_ALT, "opus-4-8 → opus-5。後は opus-5 と 4-8 を行き来(同じセッションでの混ざりもある)"),
    "repo:matsuyoshi30/til": (_OK, "fable-5 → sonnet-5(リリース順では新しいが、格の変更でもある)"),
    "ryderstorm": (_OK, "sonnet-4-6 → opus-4-7(リリースから 6 週後、sonnet → opus の格の変更でもある)"),
    "user1303836": (_OK, "opus-4-6 → opus-4-7。切り替えのセッションから権限モードの記録が出る"),
    "wilsonsilva": (_TMP, "前に opus-4-8 → sonnet-4-6 に下げ、fable-5 を 1 セッション(リリース日)試し、sonnet-4-6・opus-4-8 に戻る"),
}
aud["読み"] = aud.user_id.map(lambda x: JUDGED.get(x, ("", ""))[0])
aud["注"] = aud.user_id.map(lambda x: JUDGED.get(x, ("", ""))[1])
aud.to_csv(AUD, index=False)


# ---------------- 積み(stack) ----------------
def build(ev, treated_filter=None, placebo_shift=0, drop_real_from=None, controls_ev=None):
    """ev: 人 → イベントのセッション番号 j と時刻。placebo_shift > 0 なら j − shift を偽のイベントにする。
    drop_real_from: 人 → 本当のイベントの番号(これ以上の処置の人のセッションは除く)。controls_ev: 対照の判定に使う本当の切り替えの時刻。"""
    controls_ev = ev if controls_ev is None else controls_ev
    evt = S.user_id.map(controls_ev.start)   # 対照の人の本当の切り替え時刻
    st = S.start.to_numpy()
    order = np.argsort(st, kind="stable")
    st_sorted = st[order]
    rows = []
    sid = 0
    for u in sorted(ev.index):
        if treated_filter is not None and not treated_filter(u):
            continue
        j0 = int(ev.loc[u, "j"]) - placebo_shift
        d = S[(S.user_id == u) & (S.j >= j0 + KMIN) & (S.j <= j0 + KMAX)]
        if drop_real_from is not None:
            d = d[d.j < drop_real_from[u]]
        if (d.j < j0).sum() == 0 or (d.j >= j0).sum() == 0:
            continue
        t_lo, t_hi = d.start.min(), d.start.max()
        a = np.searchsorted(st_sorted, t_lo.to_datetime64(), "left")
        b = np.searchsorted(st_sorted, t_hi.to_datetime64(), "right")
        ci = np.sort(order[a:b])
        c = S.iloc[ci]
        e_c = evt.iloc[ci]
        c = c[(c.user_id != u) & (e_c.isna() | (e_c > t_hi))]
        if c.empty:
            continue
        rows.append(pd.DataFrame({"row": d.index, "stack": sid, "k": (d.j - j0).to_numpy(), "treated": 1, "cohort": ev.loc[u, "model"]}))
        rows.append(pd.DataFrame({"row": c.index, "stack": sid, "k": np.nan, "treated": 0, "cohort": ev.loc[u, "model"]}))
        sid += 1
    R = pd.concat(rows, ignore_index=True)
    R = R.join(S[["user_id", "week"] + YN + ["cov_auto", "cov_auto_na"]], on="row")
    return R


def _fe(g1, g2, n):
    """固定効果の番号から、和をとる疎行列とセル(人 × 週)の番号。"""
    G = {"g1": g1, "g2": g2}
    G["G1T"] = sparse.csr_matrix((np.ones(n), (g1, np.arange(n))), shape=(g1.max() + 1, n))
    G["G2T"] = sparse.csr_matrix((np.ones(n), (g2, np.arange(n))), shape=(g2.max() + 1, n))
    m = g2.max() + 1
    G["gc"], cu = pd.factorize(g1.astype(np.int64) * m + g2)
    G["nc"] = len(cu)
    G["c1"] = (cu // m).astype(np.int64)
    G["c2"] = (cu % m).astype(np.int64)
    return G


def prep(R, cov=()):
    """欠けの形が同じ結果ごとに、回帰のデータを作る。対照の行は 積み × 人 × 週 のセルの平均に縮める(重み = 行の数)。
    対照の行の説明変数(D = 0、固定効果)はセルの中で同じなので、主の推定は縮める前と厳密に同じ。共変量の版だけは
    対照のセルの中の共変量の違いを捨てる(近似)。"""
    nk = len(KS)
    pid = pd.Series(pd.Categorical(R.user_id, categories=PERSONS)).cat.codes.to_numpy()
    g1 = pd.factorize(R["stack"].astype(str) + "|" + R.user_id)[0]
    g2 = pd.factorize(R["stack"].astype(str) + "|" + R.week.astype(str))[0]
    kk = R.k.to_numpy()
    D = np.zeros((len(R), nk))
    for c, k in enumerate(KS):
        D[:, c] = (kk == k)
    C = np.column_stack([R[c].to_numpy(float) for c in cov]) if cov else np.zeros((len(R), 0))
    Yv = R[YN].to_numpy(float)
    coh = R.cohort.to_numpy()
    trt = R.treated.to_numpy() == 1
    nanm = np.isnan(Yv)
    grp = {}
    for yi in range(len(YN)):
        grp.setdefault(nanm[:, yi].tobytes(), []).append(yi)
    groups = []
    for _, gi in sorted(grp.items(), key=lambda kv: kv[1][0]):
        ok = ~nanm[:, gi[0]]
        t = np.where(ok & trt)[0]
        c = np.where(ok & ~trt)[0]
        cell, cu = pd.factorize(g1[c].astype(np.int64) * (g2.max() + 1) + g2[c])
        cnt = np.bincount(cell)
        def cm(a):
            return np.column_stack([np.bincount(cell, weights=a[c, j]) / cnt for j in range(a.shape[1])]) if a.shape[1] else np.zeros((len(cnt), 0))
        first = np.full(len(cnt), -1)
        first[cell[::-1]] = c[::-1]          # セルの最初の行(人・積み・群は同じ)
        Xg = np.vstack([np.column_stack([D[t], C[t]]), np.column_stack([np.zeros((len(cnt), nk)), cm(C)])])
        Yg = np.vstack([Yv[t][:, gi], cm(Yv[:, gi])])
        gg1 = pd.factorize(np.r_[g1[t], g1[first]])[0]
        gg2 = pd.factorize(np.r_[g2[t], g2[first]])[0]
        n = len(Yg)
        G = _fe(gg1, gg2, n)
        G.update(gi=gi, X=Xg, Y=Yg, cnt=np.r_[np.ones(len(t)), cnt.astype(float)], pid=np.r_[pid[t], pid[first]],
                 coh=np.r_[coh[t], coh[first]], ntr=len(t))
        G["cohidx"] = {cc: np.where(G["coh"] == cc)[0] for cc in sorted(set(G["coh"]))}
        groups.append(G)
    return {"groups": groups, "nx": nk + C.shape[1], "raw": (g1, g2, D, Yv)}


def demean(M, w, G):
    """2 つの固定効果(積み × 人 g1、積み × 週 g2)を厳密に除いた残差(FWL)。
    人で中心化した後、週の係数 γ を 正規方程式 A γ = b(A = diag(n_w) − N' diag(1/n_p) N、N = 人 × 週 の重みの数)で解く。
    A は積みごとに 1 つ定数の向きで退化するので、ごく小さな ridge を足す(b はその向きに直交するので残差は変わらない)。"""
    n1, n2 = G["G1T"].shape[0], G["G2T"].shape[0]
    n_p = G["G1T"] @ w
    n_w = G["G2T"] @ w
    n_c = np.bincount(G["gc"], weights=w, minlength=G["nc"])
    n_pi = np.where(n_p > 0, 1.0 / np.where(n_p > 0, n_p, 1), 0.0)
    mp = (G["G1T"] @ (w[:, None] * M)) * n_pi[:, None]
    Mpd = M - mp[G["g1"]]
    b = G["G2T"] @ (w[:, None] * Mpd)
    N = sparse.csr_matrix((n_c, (G["c1"], G["c2"])), shape=(n1, n2))
    A = sparse.diags(n_w) - (N.T @ sparse.diags(n_pi) @ N)
    A = (A + sparse.identity(n2) * 1e-9 * max(1.0, n_w.max())).tocsc()
    gam = splinalg.spsolve(A, b)
    if gam.ndim == 1:
        gam = gam[:, None]
    adj = gam[G["g2"]] - ((N @ gam) * n_pi[:, None])[G["g1"]]
    return Mpd - adj


COH = None


def fit(P, wp, need_coh=True):
    """wp: 人の重み。戻り: β (結果 × k)、IW の β (結果 × k)。"""
    nk = len(KS)
    nx = P["nx"]
    beta = np.full((len(YN), nk), np.nan)
    biw = np.full((len(YN), nk), np.nan)
    for G in P["groups"]:
        gi = G["gi"]
        w = wp[G["pid"]] * G["cnt"]
        if w[:G["ntr"]].sum() == 0:
            continue
        M = demean(np.column_stack([G["X"], G["Y"]]), w, G)
        X, yy = M[:, :nx], M[:, nx:]
        cnt = (w[:, None] * (G["X"][:, :nk] != 0)).sum(0)
        okc = cnt > 0
        cols = np.r_[okc, np.ones(nx - nk, bool)]
        Xs = X[:, cols]
        A = Xs.T @ (w[:, None] * Xs)
        b = np.linalg.lstsq(A, Xs.T @ (w[:, None] * yy), rcond=None)[0]
        beta[np.ix_(gi, np.where(okc)[0])] = b[:okc.sum()].T
        if not need_coh:
            continue
        num = np.zeros((len(gi), nk)); den = np.zeros(nk)
        for c, ix in G["cohidx"].items():
            wm = w[ix]
            if wm.sum() == 0:
                continue
            cc = (wm[:, None] * (G["X"][ix, :nk] != 0)).sum(0)
            okk = cc > 0
            if not okk.any():
                continue
            cols = np.r_[okk, np.ones(nx - nk, bool)]
            Xc = X[ix][:, cols]
            Ac = Xc.T @ (wm[:, None] * Xc)
            bc = np.linalg.lstsq(Ac, Xc.T @ (wm[:, None] * yy[ix]), rcond=None)[0][:okk.sum()]
            bb = np.zeros((len(gi), nk)); bb[:, okk] = bc.T
            num += cc * bb
            den += cc
        biw[gi] = np.where(den > 0, num / np.where(den > 0, den, 1), np.nan)
    return beta, biw


NPROC = 8
_PP = None


def _boot_one(wp):
    return fit(_PP, wp)

PERSONS = sorted(S.user_id.unique())
rng = np.random.default_rng(SEED)
IPRE = [KS.index(k) for k in range(KMIN, -1)]
IPOST = [KS.index(k) for k in range(0, KMAX + 1)]
EVROWS, SUMROWS, CNTROWS = [], [], []


def run(name, R, cov=()):
    global COH
    COH = sorted(R.cohort.unique())
    P = prep(R, cov)
    tr = R[R.treated == 1]
    print(f"[{name}] 積み {R["stack"].nunique()}、行 {len(R)}(処置 {len(tr)}・対照 {int((R.treated == 0).sum())})、処置の人 {tr.user_id.nunique()}、"
          f"対照の人 {R[R.treated == 0].user_id.nunique()}", flush=True)
    CNTROWS.append(dict(版=name, 積み=R["stack"].nunique(), 行=len(R), 処置の行=len(tr), 処置の人=tr.user_id.nunique(),
                        対照の人=R[R.treated == 0].user_id.nunique(), **{f"k={k}": int((tr.k == k).sum()) for k in range(KMIN, KMAX + 1)}))
    nP = len(PERSONS)
    if name == "主":   # 確かめ(1 度だけ): セルに縮めた厳密な推定 = 縮めない行のままの推定 = 交互の射影(3,000 回)
        g1r, g2r, Dr, Yr = P["raw"]
        G0 = P["groups"][0]
        ok = ~np.isnan(Yr[:, G0["gi"][0]])
        Gf = _fe(pd.factorize(g1r[ok])[0], pd.factorize(g2r[ok])[0], int(ok.sum()))
        M0 = np.column_stack([Dr[ok], Yr[ok][:, G0["gi"]]])
        w1 = np.ones(len(M0))
        Mx = demean(M0, w1, Gf)
        bf = np.linalg.lstsq(Mx[:, :len(KS)].T @ Mx[:, :len(KS)], Mx[:, :len(KS)].T @ Mx[:, len(KS):], rcond=None)[0]
        Mi = M0.copy()
        d1 = Gf["G1T"] @ w1; d2 = Gf["G2T"] @ w1
        for _ in range(3000):
            Mi -= ((Gf["G1T"] @ Mi) / d1[:, None])[Gf["g1"]]
            Mi -= ((Gf["G2T"] @ Mi) / d2[:, None])[Gf["g2"]]
        bi = np.linalg.lstsq(Mi[:, :len(KS)].T @ Mi[:, :len(KS)], Mi[:, :len(KS)].T @ Mi[:, len(KS):], rcond=None)[0]
        ba, _ = fit(P, np.ones(len(PERSONS)), need_coh=False)
        print(f"  確かめ: β の差 最大 セル 対 行 {np.abs(ba[G0['gi']].T - bf).max():.2e}、行の厳密 対 交互の射影 {np.abs(bf - bi).max():.2e}"
              f"(行 {len(M0)} → セル {len(G0['Y'])})", flush=True)
    import time; t0 = time.time()
    b0, iw0 = fit(P, np.ones(nP))
    print(f"  点推定 {time.time() - t0:.2f} 秒", flush=True)
    bs, bsiw = [], []
    # 重みは決まった順に 1 本の rng から先に全部引き、計算だけを並べて走らせる(順を保つ map なので結果は同じ)
    WPS = [rng.multinomial(nP, np.ones(nP) / nP).astype(float) for _ in range(B)]
    global _PP
    _PP = P
    with mp.get_context("fork").Pool(NPROC) as pool:
        out = pool.map(_boot_one, WPS, chunksize=25)
    bs = [o[0] for o in out]; bsiw = [o[1] for o in out]
    print(f"  bootstrap {B} 回 {time.time() - t0:.0f} 秒", flush=True)
    bs, bsiw = np.array(bs), np.array(bsiw)   # B × 結果 × k
    for yi, yn in enumerate(YN):
        lab, side = Y[yn][0], Y[yn][1]
        base = tr[tr.k < 0][yn].mean()
        for c, k in enumerate(KS):
            v = bs[:, yi, c]; v = v[~np.isnan(v)]
            EVROWS.append(dict(版=name, 結果=yn, 表示=lab, 側=side, k=k, β=b0[yi, c],
                               lo=np.percentile(v, 2.5) if len(v) else np.nan, hi=np.percentile(v, 97.5) if len(v) else np.nan,
                               se=v.std(ddof=1) if len(v) > 1 else np.nan,
                               処置の行=int(tr[(tr.k == k)][yn].notna().sum())))
        pre = np.nanmean(bs[:, yi][:, IPRE], axis=1); post = np.nanmean(bs[:, yi][:, IPOST], axis=1)
        piw = np.nanmean(bsiw[:, yi][:, IPOST], axis=1)
        L = bs[:, yi][:, IPRE]
        L = L[~np.isnan(L).any(1)]
        lead_b = b0[yi, IPRE]
        try:
            Vc = np.cov(L, rowvar=False)
            wald = float(lead_b @ np.linalg.solve(Vc, lead_b))
            pw = float(stats.chi2.sf(wald, len(IPRE)))
        except Exception:
            wald, pw = np.nan, np.nan
        pt_post = np.nanmean(b0[yi, IPOST]); pt_pre = np.nanmean(b0[yi, IPRE]); pt_iw = np.nanmean(iw0[yi, IPOST])
        sd = np.nanstd(post, ddof=1)
        SUMROWS.append(dict(版=name, 結果=yn, 表示=lab, 側=side, もとの値=base,
                            処置の人=int(tr[tr[yn].notna()].user_id.nunique()), 処置の行=int(tr[yn].notna().sum()),
                            対照の行=int(R[(R.treated == 0)][yn].notna().sum()),
                            前の平均=pt_pre, 前_lo=np.nanpercentile(pre, 2.5), 前_hi=np.nanpercentile(pre, 97.5),
                            後の平均=pt_post, 後_lo=np.nanpercentile(post, 2.5), 後_hi=np.nanpercentile(post, 97.5),
                            MDE=K_MDE * sd, 相対MDE=K_MDE * sd / abs(base) if base else np.nan,
                            リード_Wald=wald, リード_p=pw,
                            IW後の平均=pt_iw, IW_lo=np.nanpercentile(piw, 2.5), IW_hi=np.nanpercentile(piw, 97.5),
                            後引く前=pt_post - pt_pre, 後引く前_lo=np.nanpercentile(post - pre, 2.5), 後引く前_hi=np.nanpercentile(post - pre, 97.5),
                            後引く前_MDE=K_MDE * np.nanstd(post - pre, ddof=1)))
        r_ = SUMROWS[-1]
        print(f"  {lab}: もと {base:.3f} 前 {pt_pre:+.3f} [{r_['前_lo']:+.3f},{r_['前_hi']:+.3f}] 後 {pt_post:+.3f} [{r_['後_lo']:+.3f},"
              f"{r_['後_hi']:+.3f}] MDE {r_['MDE']:.3f} リード p {pw:.3f} IW {pt_iw:+.3f} [{r_['IW_lo']:+.3f},{r_['IW_hi']:+.3f}]"
              f" 後−前 {r_['後引く前']:+.3f} [{r_['後引く前_lo']:+.3f},{r_['後引く前_hi']:+.3f}] MDE {r_['後引く前_MDE']:.3f}", flush=True)


if __name__ == "__main__":
    # 切り替えの記述
    ev = EV.copy()
    ev["days_from_release"] = (ev.start.dt.normalize() - ev.release).dt.days
    ev["pre_sessions"] = ev.j
    ev["post_sessions"] = S.groupby("user_id").nj.first().reindex(ev.index) - ev.j
    # 切り替えの後 5 セッションで新しい順(以上)にいた割合
    st5 = []
    for u in ev.index:
        d = S[(S.user_id == u) & (S.j >= ev.loc[u, "j"]) & (S.j < ev.loc[u, "j"] + 5)]
        st5.append((d["rank"] >= ev.loc[u, "rank"]).mean())
    ev["stay5"] = st5
    desc = ev.groupby("model").agg(人=("j", "size"), リリースからの日数_中央=("days_from_release", "median"),
                                   同じ日=("days_from_release", lambda s: (s <= 0).mean()), 前のセッション_中央=("pre_sessions", "median"),
                                   後のセッション_中央=("post_sessions", "median"), 後5で新しいまま=("stay5", "mean"))
    print(desc.to_string())
    print(f"全体: リリースからの日数 中央 {ev.days_from_release.median()}、7 日以内 {(ev.days_from_release <= 7).mean():.2f}、"
          f"後 5 で新しいまま {ev.stay5.mean():.2f}", flush=True)
    desc.reset_index().assign(版="主").to_csv("data/derived/model_switch_cohorts.csv", index=False)
    # 権限モードの記録(CLI の新しい版で出る)が切り替えと同時に出始めるか = CLI の版の更新と重なる印
    mr = []
    for u in sorted(EV.index):
        d = S[(S.user_id == u) & (S.j >= EV.loc[u, "j"] - 5) & (S.j <= EV.loc[u, "j"] + 5)]
        kk_ = d.j - EV.loc[u, "j"]
        mr.append(dict(user_id=u, 前に記録=bool((d.n_mode[kk_ < 0] > 0).any()), 後に記録=bool((d.n_mode[kk_ >= 0] > 0).any())))
    mr = pd.DataFrame(mr)
    mrt = pd.crosstab(mr.前に記録, mr.後に記録)
    print("権限モードの記録(前 5・後 5 のセッション)\n", mrt.to_string(), flush=True)
    mrt.to_csv("data/derived/model_switch_mode_record.csv")

    # 切り替えた人と、しない人の、最初の 5 セッションの違い(選び)
    first5 = S[S.j < 5].groupby("user_id")[YN].mean()
    first5["switcher"] = first5.index.isin(EV.index)
    sel = first5.groupby("switcher")[YN].mean().T
    print("最初の 5 セッションの平均(切り替える人 対 しない人)\n", sel.round(3).to_string(), flush=True)
    sel.to_csv("data/derived/model_switch_selection.csv")

    S.drop(columns=["release"]).to_parquet("data/derived/model_switch_sessions.parquet", index=False)

    R_main = build(EV)
    run("主", R_main)
    run("自動系の割合を共変量に", R_main, cov=("cov_auto", "cov_auto_na"))
    bal = set(ev[(ev.pre_sessions >= 5) & (ev.post_sessions >= 6)].index)
    run("釣り合い(前 5・後 5)", build(EV, treated_filter=lambda u: u in bal))
    stay = set(ev[ev.stay5 >= 0.6].index)   # 後 5 のうち 3 以上で新しい順以上(後の情報で選ぶので参考)
    run("続いた切り替え(後 5 の 3 以上)", build(EV, treated_filter=lambda u: u in stay))
    run("5 系への切り替え", build(EV5, controls_ev=EV5))
    # 偽の日付 1: 6 つ前
    pl = EV[EV.j >= 7]
    run("偽の日付 1(6 つ前)", build(pl, placebo_shift=6, drop_real_from=EV.j.to_dict(), controls_ev=EV))
    # 偽の日付 2: 切り替えの無い人の真ん中
    nj = S.groupby("user_id").agg(n=("j", "size"), first=("start", "first"))
    nos = nj[(~nj.index.isin(EV.index)) & (nj.n >= 12)].index
    pe = S[S.user_id.isin(nos)].copy()
    pe = pe[pe.j == (pe.nj // 2)].set_index("user_id")[["j", "start", "model", "rank", "release"]]
    pe = pe.sort_index()
    pe2 = pd.concat([EV, pe])   # 対照の判定: 本当の切り替えと偽の切り替えの両方を「切り替え」とみなす
    run("偽の日付 2(切り替えない人の真ん中)", build(pe, controls_ev=pe2))

    pd.DataFrame(EVROWS).to_csv("data/derived/model_switch_event.csv", index=False)
    pd.DataFrame(SUMROWS).to_csv("data/derived/model_switch_summary.csv", index=False)
    pd.DataFrame(CNTROWS).to_csv("data/derived/model_switch_counts.csv", index=False)
    print(pd.DataFrame(CNTROWS).to_string(index=False))
    print(pd.DataFrame(SUMROWS).round(3).to_string(index=False))
