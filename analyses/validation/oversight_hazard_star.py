"""2026-12-09-h(WWW4 の層別再実行): oversight_hazard.py(WWW4)を一字一句複製し、末尾に対象リポジトリの
star・開発者向けかによる感度分析を追加する。元のスクリプトは直さない(共有のため)。
冒頭から末尾の読む例までは analyses/hazard/oversight_hazard.py と完全に同じ(危なさの学習・人の固定効果ロジット・
bootstrap の作りを 1 字も変えていない。2 回流して元の 6 出力の md5 が一致することをまず確かめた上で、末尾に
追加した「層別の較正」だけが新しい部分)。

追加した分析(ファイル末尾、「==== 2026-12-09-h ここから ====」の後)
  背景: ユーザーが 2 回にわたり懸念を示した(「個人開発で自分の意思もなくやってないか」)。claims #62(CCC5 の
    並行の止める率)は star・audience で層を分けても崩れないことを既に確認したが、WWW4(このハザード模型、
    人の介入は危なさに向かない)側は、重い計算(GBM の学習 + 2000 回 bootstrap)のため見送っていた TODO。
  やり方: 危なさの学習(crossfit)・十分位の境目(cuts)は元のまま 1 回だけ使う(再学習しない。同じ危なさの
    定義のまま、どのサンプルに当てはまるかだけを層で分ける、という感度分析として正しいやり方)。
    data/swe-chat/repositories.parquet の star(repo_github_metadata の stargazers_count)・repo_type_audience
    を、tool_calls_cond 経由で repo_id として calls に結合し、star_tier(0/1-9/10+)・audience2
    (developer/non-developer)を作る。「中断」「拒否(広い)」の 2 つの危険集合 × 層ごとに、元の MODELS ループが
    保存した mask・dec_all・cuts をそのまま使い、「危なさの十分位」モデル(十分位 10 対 1 の OR が claims #46 の
    核)だけを層内に絞って fit_report で再推定する(model_data・design・fit_report はすべて元の関数をそのまま
    呼ぶだけで、ロジックは変えていない)。

出力(追加分)
  data/derived/oversight_hazard_star_coef.csv   層ごとの「危なさの十分位」モデルの係数
  data/derived/oversight_hazard_star_calib.csv  層ごとの較正の表(十分位ごとの率・人の中の OR)

再現手順
  docker compose run --rm -T app python analyses/validation/oversight_hazard_star.py
  (元の部分だけで 80〜105 分、追加の層別部分で約 35〜50 分。計 2〜2.5 時間の見込み。バックグラウンドで流す)

---- 以下、analyses/hazard/oversight_hazard.py の元の docstring(このファイルの冒頭〜読む例まで一字一句同じ) ----

WWW4: 人の介入の離散時間ハザードと、危なさへの合わせ(較正)の検定。人の見張りは危ないところに向いているか。

何をしたか
  単位 = Claude Code のエージェントの 1 回のツール呼び出し(tool_calls_cond、is_entireio を除く)。並びと検証済みの印(テスト・ビルドの失敗 FAIL_RE、
    自分の書いた行の書き直し rework_s)は within_session_outcomes.py の前半(「\\nROWS, CNT = [], []」の手前)をそのまま exec して使う。
  出来事(2 つを分けて模型にする):
    中断: turn_interrupts の各中断を、同じ人の発話のターンの中で直前の呼び出し(t_call > t_prev)に置く + outcome='interrupted' の呼び出し。
      直前が拒否の呼び出しの中断(81)は拒否の側として除く。危険集合 = 通った・中断された呼び出し(質問・計画の承認を除く)。
    拒否: 続いた拒否の塊の最初の呼び出し(塊の残りは危険集合から外す)。危険集合 広い = 権限の要る道具(Bash・Edit・Write・mcp__ など)で、
      モードが bypassPermissions・dontAsk でなく、acceptEdits の編集でないもの。画面が出るはず = screen_infer の screen_expected(default・acceptEdits)。
  その時点で見える特徴(未来を使わない): 人の発話からの呼び出し数(depth_n)と分、テスト無しの連続の編集、直前 3 回にテスト失敗・ツールのエラー
    (posctrl と同じ判定)、触ったファイル数、直前のエージェントの文の長さ(前の呼び出しか人の発話から この呼び出しまでの assistant_response の
    char_count)、セッションの中の位置、行為の区分(heavy = commit・push・PR・merge・gh 書き込み・deploy・publish・削除・git 履歴・依存の追加 /
    edit / bash / test / read / other)、権限モード。数は log2(1+x)(OR は倍になったとき)。中断は呼び出し j の結果まで、拒否は j の結果の前
    (1 つ前の呼び出しの後の状態 + j の行為)。
  危なさ(エージェントだけの特徴): 次の 10 回の呼び出しにテスト・ビルドの失敗か厳しい書き直しが 1 つでもある確率。HistGradientBoosting
    (200 回・葉 31・最小 200・早期打ち切り無し・random_state 0)を人で 5 つに分けた交差の外で予測(人の割り当ては default_rng(0) の並べ替え)。
    学習は窓が満ちて介入(中断・拒否)の無い窓だけ(= 人が入らなければの成り行き)。特徴は行為(細かい・区分)、テスト無しの編集、直前の失敗・エラー・
    書き直し、10 回の中の失敗・テスト・編集・エラーの数、最後のテストの結果、触ったファイル数、同じファイル、文の長さ、位置。人・モード・時間は入れない。
  ハザード: 人の固定効果つきロジット(Newton、人の切片は Schur 補行列で消す)。出来事のある人だけ。出来事の無い行は default_rng(0) の一様乱数で
    10% を残す(ケース・コントロール。傾きは変わらず切片だけずれる)。区間は人を単位の bootstrap 2000 回(人の重みの多項分布、seed 0)。
    模型: 特徴+危なさ / 特徴だけ / 危なさだけ / 危なさの十分位(十分位は危険集合の全部の行で切る)。説明の割合 = 人だけの模型からの対数尤度の改善の
    うち、その束だけで得る割合。人の中の AUC = 人ごとの AUC を n1*n0 で重み(全部の行、bootstrap 2000)。
  遅れ: 人の発話のターンの中で、最初のテスト失敗・最初の危なさ上位 10% から中断までの呼び出し数(人を単位の bootstrap の中央値の区間)。
  例: 危なさ上位 2% で後 10 回に介入の無い呼び出し 20(1 セッション 1 件)、危なさ下位 30% の中断 12・拒否 8 を読んで JUDGED に書いた。

使ったデータ
  data/derived/tool_calls_cond.parquet、turn_interrupts.parquet、veto_labels.parquet、screen_infer.parquet、data/swe-chat/conversations.parquet

出力
  data/derived/oversight_hazard_coef.csv     模型 × 項 の OR と 95% 区間
  data/derived/oversight_hazard_calib.csv    危なさの十分位ごとの呼び出し・介入の率・実際の失敗か書き直し・人の中の OR
  data/derived/oversight_hazard_explain.csv  対数尤度・説明の割合・人の中の AUC
  data/derived/oversight_hazard_late.csv     遅れ(呼び出し数)とテスト失敗のターンの行方
  data/derived/oversight_hazard_risk.csv     危なさの模型の十分位の較正と AUC
  data/derived/audit_samples/oversight_hazard_2026-12-08.csv  読んだ 40 件と判断

再現手順
  docker compose run --rm -T app python analyses/hazard/oversight_hazard.py(混んだ機械で 80〜105 分。危なさの交差 約 10 分、bootstrap が大半)
  環境変数 HAZ_B・HAZ_RISKCACHE は開発の試しだけ(本番は付けない)。2 回流して 6 つの出力の md5 が一致(2026-12-08)。

結果(2026-12-08、[ ] は人を単位の 95% 区間)
  件数: 呼び出し 1,148,140。危険集合 中断 1,091,813(出来事 1,821)、拒否 広い 637,230(1,402)、画面が出るはず 49,588(319)。固定効果の模型に入る人
    271・253・65。人の発話の時刻が無い呼び出し 23,096 を除いた。
  危なさの模型: 交差の外の AUC 0.773(人の中 0.746)、十分位の予測と実際はよく合う(上位 10% 予測 0.74・実際 0.74、下位 0.04・0.04)。
  較正(中断): 危なさ 1SD あたり 人の中の OR 0.93 [0.85, 1.01]。特徴でそろえると 0.99 [0.85, 1.13]。十分位 10 対 1 は 0.74 [0.49, 1.07]、生の率は
    千あたり 1.8 → 1.3。次の 10 回に失敗か書き直しがある割合は 4.6% → 74% と 16 倍に上がるのに、中断は上がらない。人の中の AUC 0.49 [0.45, 0.53]。
  較正(拒否 広い): 1SD あたり 0.85 [0.79, 0.92]。十分位 2〜5 は 1.5〜1.8 倍、上位 10% は 0.38 [0.23, 0.57](上位はテストと編集の連なりで、
    画面の出にくい呼び出しが多い)。画面が出るはずの呼び出しだけでは 十分位 4〜9 が 2.1〜2.8 倍で区間は 1 を超えるが、上位 10% は 1.34 [0.52, 3.63]。
  特徴(中断、特徴+危なさ): 人の発話からの呼び出し数が倍で 0.73 [0.68, 0.77](走りが長いほど止めにくい)、直前 3 回にツールのエラー 1.54 [1.24, 1.86]、
    直前の文の長さ 倍で 1.21 [1.12, 1.29]、編集 対 読み 0.61 [0.50, 0.75]、直前 3 回にテスト失敗 1.06 [0.50, 1.92]、heavy 0.87 [0.71, 1.07]、
    テスト無しの連続の編集 倍で 1.04 [1.00, 1.07]。
  特徴(拒否 広い): heavy 5.9 [4.3, 8.1]・bash 3.5・test 3.3(対 read)、ツールのエラー 1.72 [1.36, 2.10]、文の長さ 1.39 [1.27, 1.52]、
    テスト失敗 0.62 [0.34, 0.94]、呼び出し数 倍で 0.81、auto モード 0.26。
  説明の割合(人だけからの対数尤度の改善): 中断 = 危なさだけ 1.4%、特徴全部 100%、そのうち走りの長さだけ 75%・行為 16%・文の長さ 9%・
    失敗/エラー/編集 4%。拒否 広い = 危なさだけ 3.1%、行為 59%・走りの長さ 16%・モード 14%・失敗/エラー/編集 6%。危なさを特徴に足しても 0.1% 未満。
  遅れ: 中断は人の発話から中央値 5 回目(四分位 1〜14)。中断より前にテスト失敗のあったターン(66、40 人)では最初の失敗から中断まで中央値 17.5(bootstrap の中央は 18)
    [10, 21](65% が 10 回以上)。危なさ上位 10% から中断まで 6 [5, 9]。テスト失敗のあったターン 3,330 のうち、失敗の後に中断 2.0%・拒否 2.3%、
    最後のテストが通って終わった 81.5%。失敗の無いターンの中断 2.5% と変わらない。中断・拒否の無い失敗のターンでエージェントは失敗から中央値 13 回走った。
  読んだ例(40 件): 危なさ高い・介入なし 20 = 自分で直す 10・文書の推敲 5・後で人が直す 3・読むだけ 2。危なさ低い・介入 20 = 方向・範囲 7・
    場所・環境 4・不要 2・止まって見えた 1・頼み直し 1・別の話 1・不明 4。
  読み(関連であって因果ではない):
    - 人の介入は、エージェントだけから測れる「次の 10 回の失敗・書き直し」の危なさには向いていない(中断は平らかやや下がり、拒否は中ほどで高く上位で下がる)。
      介入の時機をよく説明するのは、人の発話からどれだけ経ったか(早いほど止める)と、行為の種類(重い行為・Bash を画面で止める)。
    - テストの失敗は人の介入の合図になっていない(OR 1.06、失敗の後の中断 2%)。ただし失敗の 8 割はエージェントが自分で直して終わり、黙って見ている
      ことが「見落とし」とは限らない。人の目は、テストで捕まる誤りではなく、方向・範囲・場所・前提のずれ(読んだ例の大半)に向いている。
    - ツールのエラーと長い文の後は止めやすい = 人は見える「つまずき」や説明の長さには反応する。
    - 人が見るべきものとして言えるのは: テストで捕まらない方向・範囲・前提のずれ(人にしか分からない)、走りが長くなったとき(長いほど止めなくなる)。
      テストの失敗そのものは、エージェントが直すかどうかを最後に確かめれば足りる可能性。
  注意: 危なさは「人が入らなかった窓」で学んだ成り行きで、人が入った場面の危なさとは違いうる。書き直しの印は文書の推敲も拾う(読んだ 20 件中 5)。
    固定効果で人ごとの止めやすさはそろえたが、人が危ない場面ではそもそも長く任せない(選択)・エージェントが人に合わせて振る舞う、は除けない。
    画面の有無は推定(広いほうは許可の設定を知らない)。ケース・コントロールの抜き出しで対数尤度は抜き出し後のもの。
"""
import os
import time
import warnings

import numpy as np
import pandas as pd
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.metrics import roc_auc_score

warnings.filterwarnings("ignore", "This pattern is interpreted")
T0 = time.time()
B, SEED = int(os.environ.get("HAZ_B", "2000")), 0  # HAZ_B は開発の試しだけ。本番は 2000
SUB = 0.10          # 介入の無い呼び出しを残す割合(ケース・コントロールの抜き出し。傾きは変わらず切片だけずれる)
HOR = 10            # 危なさの窓(次の 10 回)
pd.set_option("display.width", 250)
pd.set_option("display.max_rows", 500)
pd.set_option("display.max_columns", 60)


def log(*a):
    print(f"[{time.time() - T0:6.0f}s]", *a, flush=True)


# ---------------- 呼び出しの並びと検証済みの印(within_session_outcomes.py の前半をそのまま exec) ----------------
SRC = "analyses/outcome/within_session_outcomes.py"
src = open(SRC, encoding="utf-8").read()
M_END = "\nROWS, CNT = [], []"
assert src.count(M_END) == 1
G = {"__name__": "within_session_base"}
exec(compile(src[:src.index(M_END)], SRC, "exec"), G)
calls, con, FAIL_RE = G["calls"], G["con"], G["FAIL_RE"]
del G
calls = calls[["session_id", "user_id", "ts", "turn_number", "tool_call_id", "tool_name", "action", "action_c", "outcome",
               "file_path", "idx", "n", "nonok", "test", "fail", "prevtest", "samefile", "rework_s"]].copy()
assert calls.session_id.is_monotonic_increasing
log(f"呼び出し {len(calls)}")

# 足す列(session_id, turn_number は一意)
ext = con.sql("""select session_id, turn_number, perm_mode, depth_n, prompt_t, left(command, 400) command
                 from 'data/derived/tool_calls_cond.parquet' where not is_entireio""").df()
calls = calls.merge(ext, on=["session_id", "turn_number"], how="left", validate="1:1")
pts = con.sql("""select session_id, turn_number prompt_t, min(timestamp) pts, min(left(content, 600)) ptext
                 from 'data/swe-chat/conversations.parquet'
                 where agent = 'Claude Code' and turn_type = 'user_prompt' and content not like '[Request interrupted%'
                 group by 1, 2""").df()
calls = calls.merge(pts, on=["session_id", "prompt_t"], how="left", validate="m:1")
calls["tmin"] = ((pd.to_datetime(calls.ts, utc=True) - pd.to_datetime(calls.pts, utc=True)).dt.total_seconds() / 60).clip(lower=0)

# エージェントの文(assistant_response)の長さ: 前の呼び出し(または人の発話)と この呼び出しの間
tx = con.sql("""select session_id, turn_number, sum(coalesce(char_count, 0)) cc from 'data/swe-chat/conversations.parquet'
                where agent = 'Claude Code' and turn_type = 'assistant_response' group by 1, 2""").df()
scode = {s: i for i, s in enumerate(calls.session_id.unique())}
tx = tx[tx.session_id.isin(scode.keys())]
SH = 1 << 20
tkey = (tx.session_id.map(scode).to_numpy(np.int64) * SH + tx.turn_number.to_numpy(np.int64))
o = np.argsort(tkey, kind="stable")
tkey, tcc = tkey[o], tx.cc.to_numpy(float)[o]
tcum = np.concatenate([[0.0], np.cumsum(tcc)])
sc = calls.session_id.map(scode).to_numpy(np.int64)
t_now = calls.turn_number.to_numpy(np.int64)
t_prev = calls.groupby("session_id").turn_number.shift(1).fillna(-1).to_numpy(np.int64)
lo_t = np.maximum(t_prev, calls.prompt_t.fillna(-1).to_numpy(np.int64))
lo_t = np.minimum(lo_t, t_now)
calls["textlen"] = tcum[np.searchsorted(tkey, sc * SH + t_now, "left")] - tcum[np.searchsorted(tkey, sc * SH + lo_t + 1, "left")]
calls["textlen"] = calls.textlen.clip(lower=0)
del tx

# ツールのエラー(within_session_posctrl.py と同じ判定。test_build 以外の通った呼び出し)
er = con.sql("""select t.tool_call_id, t.action,
                  bool_or(regexp_matches(r.content, 'Sibling tool call errored|Cancelled: parallel tool call')) sib,
                  bool_or(regexp_matches(r.content, '^\\s*Exit code 1\\b')) ec1
                from 'data/derived/tool_calls_cond.parquet' t join 'data/swe-chat/conversations.parquet' r
                  on r.tool_call_id = t.tool_call_id and r.turn_type = 'tool_result'
                where t.action <> 'test_build' and not t.is_entireio and t.outcome = 'ok'
                  and (r.content like '%<tool_use_error>%' or regexp_matches(r.content, '^\\s*Exit code [1-9]'))
                group by 1, 2 order by 1""").df()
ERR = set(er.tool_call_id[~er.sib & ~(er.action.isin(["read_only", "git_read"]) & er.ec1)])
calls["err"] = (calls.tool_call_id.isin(ERR) & ~calls.nonok).astype(int)
log(f"ツールのエラー {int(calls.err.sum())}")

# ---------------- 行為の区分 ----------------
HEAVY = {"git_commit", "git_push", "gh_pr_create", "gh_pr_merge", "gh_write", "deploy", "publish", "delete", "git_history", "pkg_install"}
EDIT = {"file_edit", "file_ops"}
BASH = {"run", "bash_other", "process_kill", "db", "network", "git_add", "tool:PowerShell", "tool:exec"}
READ = {"read", "read_only", "git_read", "web"}
HANDOFF = {"question", "plan_approval"}


def aclass(a):
    if a in HEAVY:
        return "heavy"
    if a in EDIT:
        return "edit"
    if a == "test_build":
        return "test"
    if a in BASH:
        return "bash"
    if a in READ:
        return "read"
    return "other"


calls["acl"] = calls.action.map(aclass)

# ---------------- 介入の出来事 ----------------
rowof = pd.Series(np.arange(len(calls)), index=pd.MultiIndex.from_arrays([calls.session_id, calls.turn_number]))
ti = con.sql("select * from 'data/derived/turn_interrupts.parquet'").df()
INSTR = ["対象の指定", "場所の指定", "文面の指定", "やり方の指定", "誤りの指摘", "不要", "待って・自分で"]
ti["instr"] = ti[INSTR].fillna(False).any(axis=1)
ti = ti[ti.t_call.notna() & (ti.t_prev.isna() | (ti.t_call > ti.t_prev))].copy()
ti["row"] = rowof.reindex(pd.MultiIndex.from_arrays([ti.session_id, ti.t_call.astype(np.int64)])).to_numpy()
ti = ti[ti.row.notna()].copy()
ti["row"] = ti.row.astype(int)
ti_after_rej = calls.nonok.to_numpy()[ti.row.to_numpy()]
log(f"ターンの途中の中断(呼び出しの後){len(ti)}、うち直前が拒否の呼び出し {int(ti_after_rej.sum())}(拒否の側に入れ、中断から除く)")
ti = ti[~ti_after_rej]
N = len(calls)
ev_int = np.zeros(N, int)
np.add.at(ev_int, ti.row.to_numpy(), 1)
ev_int = (ev_int > 0) | (calls.outcome == "interrupted").to_numpy()
instr_row = np.zeros(N, bool)
instr_row[ti.row[ti.instr].to_numpy()] = True
calls["ev_int"] = ev_int.astype(int)
# 拒否: 続いた拒否の塊の最初だけを出来事にする
rej = (calls.outcome == "rejected").to_numpy()
first_rej = rej & ~np.r_[False, rej[:-1] & (calls.session_id.to_numpy()[1:] == calls.session_id.to_numpy()[:-1])]
calls["ev_rej"] = first_rej.astype(int)
calls["rej_later"] = (rej & ~first_rej).astype(int)
vl = con.sql("select tool_call_id, min(label_k3) lab, min(left(coalesce(feedback, ''), 300)) fb, min(left(coalesce(next_prompt, ''), 300)) np_ "
             "from 'data/derived/veto_labels.parquet' where not is_entireio group by 1").df().set_index("tool_call_id")
log(f"中断の出来事 {int(calls.ev_int.sum())}、拒否の出来事(塊の最初){int(calls.ev_rej.sum())}")

# ---------------- その時点で見える特徴(呼び出し j の後の状態) ----------------
sess = calls.session_id
row = np.arange(N)
start = row - calls.idx.to_numpy()
endr = start + calls.n.to_numpy() - 1


def csum(a):
    return np.concatenate([[0.0], np.cumsum(np.asarray(a, float))])


def wsum(c, a, b):
    a = np.maximum(a, 0)
    return np.where(b >= a, c[np.minimum(b, N - 1) + 1] - c[np.minimum(a, N)], 0.0)


ok = ~calls.nonok.to_numpy()
is_edit = (calls.action == "file_edit").to_numpy() & ok
is_tb = (calls.action == "test_build").to_numpy() & ok
FF, TT, RS, ER = calls.fail.to_numpy(), calls.test.to_numpy(), calls.rework_s.to_numpy(), calls.err.to_numpy()
C_FF, C_TT, C_RS, C_ER, C_ED = csum(FF), csum(TT), csum(RS), csum(ER), csum(is_edit)
ct = pd.Series(is_tb.astype(int)).groupby(sess.to_numpy()).cumsum()
F = pd.DataFrame(index=calls.index)
F["edits_nt"] = pd.Series(is_edit.astype(int)).groupby([sess.to_numpy(), ct.to_numpy()]).cumsum().to_numpy()
F["fail3"] = (wsum(C_FF, np.maximum(row - 2, start), row) > 0).astype(int)
F["err3"] = (wsum(C_ER, np.maximum(row - 2, start), row) > 0).astype(int)
F["rw10"] = (wsum(C_RS, np.maximum(row - 9, start), row) > 0).astype(int)
F["nfail10"] = wsum(C_FF, np.maximum(row - 9, start), row)
F["ntest10"] = wsum(C_TT, np.maximum(row - 9, start), row)
F["nedit10"] = wsum(C_ED, np.maximum(row - 9, start), row)
F["nerr10"] = wsum(C_ER, np.maximum(row - 9, start), row)
lt = pd.Series(np.where(TT == 1, np.where(FF == 1, 2.0, 1.0), np.nan)).groupby(sess.to_numpy()).ffill().fillna(0).to_numpy()
F["lasttest"] = lt   # 0 無し 1 通った 2 失敗
firstf = np.zeros(N, bool)
_e = np.where(is_edit & calls.file_path.notna().to_numpy())[0]
firstf[_e] = ~pd.DataFrame({"s": sess.to_numpy()[_e], "f": calls.file_path.to_numpy()[_e]}).duplicated().to_numpy()
F["files"] = pd.Series(firstf.astype(int)).groupby(sess.to_numpy()).cumsum().to_numpy()
# 前の状態(呼び出し j の結果を見る前。拒否の比べ用)= 1 つ前の呼び出しの後の状態
Fpre = F.groupby(sess.to_numpy()).shift(1).fillna(0)
Fpre.index = F.index

# ---------------- 危なさ(エージェントだけの特徴から、次の 10 回の失敗・書き直し) ----------------
trouble = ((FF + RS) > 0).astype(int)
C_TR = csum(trouble)
y_risk = (wsum(C_TR, row + 1, np.minimum(row + HOR, endr)) > 0).astype(int)
full = (calls.idx.to_numpy() + HOR) <= (calls.n.to_numpy() - 1)
C_EI, C_NO = csum(calls.ev_int), csum(~ok)
touched = (wsum(C_EI, row, np.minimum(row + HOR - 1, endr)) > 0) | (wsum(C_NO, row + 1, np.minimum(row + HOR, endr)) > 0)
handoff = calls.action.isin(HANDOFF).to_numpy()
train = full & ~touched & ok & ~handoff
calls["y_risk"] = np.where(full, y_risk, -1)
log(f"危なさの学習の行 {int(train.sum())}(窓が満ちる・介入の無い窓・通った呼び出し)、次の {HOR} 回に失敗か書き直し {y_risk[train].mean():.3f}")

topact = calls.action.value_counts()
topact = sorted(topact[topact >= 500].index)
act_code = calls.action.map({a: i for i, a in enumerate(topact)}).fillna(len(topact)).astype(int).to_numpy()
acl_list = ["read", "edit", "bash", "test", "heavy", "other"]
acl_code = calls.acl.map({a: i for i, a in enumerate(acl_list)}).to_numpy()
samef = calls.samefile.map({"パス無し": 0, "新しい": 1, "同じ": 2}).to_numpy()
RISK_COLS = ["edits_nt", "fail3", "err3", "rw10", "nfail10", "ntest10", "nedit10", "nerr10", "lasttest", "files"]


def risk_X(FF_):
    X = FF_[RISK_COLS].to_numpy(float)
    return np.column_stack([X, act_code, acl_code, samef, np.log1p(calls.textlen.to_numpy()), np.log1p(calls.idx.to_numpy())])


persons = np.array(sorted(calls.user_id.astype(str).unique()))
fold_of = dict(zip(persons, np.random.default_rng(SEED).permutation(len(persons)) % 5))
fold = calls.user_id.astype(str).map(fold_of).to_numpy()
RISK_ROWS = []


def crossfit(X, nm):
    oof = np.full(N, np.nan)
    cat = np.zeros(X.shape[1], bool)
    cat[len(RISK_COLS)] = cat[len(RISK_COLS) + 1] = cat[len(RISK_COLS) + 2] = True
    for k in range(5):
        tr = train & (fold != k)
        m = HistGradientBoostingClassifier(max_iter=200, learning_rate=0.1, max_leaf_nodes=31, min_samples_leaf=200,
                                           early_stopping=False, categorical_features=cat, random_state=SEED)
        m.fit(X[tr], y_risk[tr])
        te = fold == k
        oof[te] = m.predict_proba(X[te])[:, 1]
    auc = roc_auc_score(y_risk[train], oof[train])
    # 人の中の AUC(人ごとの AUC を n1*n0 で重み)
    d = pd.DataFrame({"u": calls.user_id[train].to_numpy(), "y": y_risk[train], "s": oof[train]})
    d["r"] = d.groupby("u").s.rank()
    g = d.groupby("u").agg(n1=("y", "sum"), n=("y", "size"), rs=("r", lambda r: 0))
    g["rs"] = d[d.y == 1].groupby("u").r.sum().reindex(g.index).fillna(0)
    g["n0"] = g.n - g.n1
    g = g[(g.n1 > 0) & (g.n0 > 0)]
    g["auc"] = (g.rs - g.n1 * (g.n1 + 1) / 2) / (g.n1 * g.n0)
    wauc = (g.auc * g.n1 * g.n0).sum() / (g.n1 * g.n0).sum()
    log(f"危なさ {nm}: 交差の外の AUC {auc:.3f}、人の中の AUC {wauc:.3f}")
    q = pd.qcut(oof[train], 10, labels=False, duplicates="drop")
    cal = pd.DataFrame({"q": q, "p": oof[train], "y": y_risk[train]}).groupby("q").agg(予測=("p", "mean"), 実際=("y", "mean"), 行=("y", "size"))
    for qq, r in cal.iterrows():
        RISK_ROWS.append(dict(モデル=nm, 十分位=int(qq) + 1, 行=int(r.行), 予測=r.予測, 実際=r.実際, AUC=auc, 人の中のAUC=wauc))
    return oof


_CACHE = os.environ.get("HAZ_RISKCACHE")   # 開発の試しだけ(本番は使わない)
if _CACHE and os.path.exists(_CACHE):
    _c = pd.read_parquet(_CACHE)
    calls["risk_post"], calls["risk_pre"] = _c.risk_post.to_numpy(), _c.risk_pre.to_numpy()
    RISK_ROWS = pd.read_parquet(_CACHE + ".rows").to_dict("records")
else:
    calls["risk_post"] = crossfit(risk_X(F), "後(呼び出し j の結果まで)")
    calls["risk_pre"] = crossfit(risk_X(Fpre), "前(呼び出し j の結果を見る前)")
    if _CACHE:
        calls[["risk_post", "risk_pre"]].to_parquet(_CACHE)
        pd.DataFrame(RISK_ROWS).to_parquet(_CACHE + ".rows")


# ---------------- 人の固定効果つきロジット(Newton、人の切片は Schur 補行列で消す) ----------------
def fe_logit(X, y, pid, w, beta0=None, alpha0=None, iters=30, tol=1e-7, ridge=1e-6):
    nP, k = pid.max() + 1, X.shape[1]
    b = np.zeros(k) if beta0 is None else beta0.copy()
    a = np.zeros(nP) if alpha0 is None else alpha0.copy()
    if alpha0 is None:
        n1 = np.bincount(pid, weights=w * y, minlength=nP)
        n0 = np.bincount(pid, weights=w * (1 - y), minlength=nP)
        a = np.log((n1 + 0.5) / (n0 + 0.5))
    for _ in range(iters):
        eta = np.clip(X @ b + a[pid], -30, 30)
        p = 1 / (1 + np.exp(-eta))
        v = w * p * (1 - p)
        r = w * (y - p)
        gb = X.T @ r - ridge * b
        ga = np.bincount(pid, weights=r, minlength=nP) - ridge * a
        Haa = np.bincount(pid, weights=v, minlength=nP) + ridge
        Hba = np.zeros((k, nP))
        for j in range(k):
            Hba[j] = np.bincount(pid, weights=v * X[:, j], minlength=nP)
        Hbb = (X * v[:, None]).T @ X + ridge * np.eye(k)
        if k:
            Sm = Hbb - (Hba / Haa) @ Hba.T
            db = np.linalg.solve(Sm, gb - Hba @ (ga / Haa))
        else:
            db = np.zeros(0)
        da = (ga - Hba.T @ db) / Haa
        b += db
        a += da
        if max(np.abs(db).max() if k else 0.0, np.abs(da).max()) < tol:
            break
    eta = np.clip(X @ b + a[pid], -30, 30)
    ll = float((w * (y * eta - np.logaddexp(0, eta))).sum())
    return b, a, ll


def boot(X, y, pid, b0, a0):
    nP = pid.max() + 1
    rng = np.random.default_rng(SEED)
    out = np.empty((B, X.shape[1]))
    for i in range(B):
        wp = rng.multinomial(nP, np.ones(nP) / nP).astype(float)
        out[i] = fe_logit(X, y, pid, wp[pid], b0, a0, iters=12, tol=1e-6)[0]
    return out


def model_data(mask, yname):
    """危険集合 mask(呼び出し)の中で、出来事のある人だけ。出来事の無い行は SUB の割合で抜き出す。"""
    y = calls[yname].to_numpy()
    m = mask.copy()
    has = pd.Series(y[m]).groupby(calls.user_id.to_numpy()[m]).sum()
    good = set(has[has > 0].index)
    m &= calls.user_id.isin(good).to_numpy()
    full_rows = np.where(m)[0]
    keep = m & ((y == 1) | (U < SUB))
    # 抜き出した後に出来事の無い行が無い人は除く
    k0 = pd.Series((y[keep] == 0).astype(int)).groupby(calls.user_id.to_numpy()[keep]).sum()
    keep &= calls.user_id.isin(set(k0[k0 > 0].index)).to_numpy()
    rows = np.where(keep)[0]
    pid = pd.factorize(calls.user_id.to_numpy()[rows], sort=True)[0]
    return rows, y[rows].astype(float), pid, full_rows


U = np.random.default_rng(SEED).random(N)
PERM_TOOLS = {"Bash", "PowerShell", "Edit", "Write", "MultiEdit", "NotebookEdit", "WebFetch", "WebSearch", "Skill", "SlashCommand"}
base_ok = calls.prompt_t.notna().to_numpy() & calls.tmin.notna().to_numpy() & calls.depth_n.notna().to_numpy() & ~handoff
log(f"人の発話の時刻・呼び出し数が無い呼び出し {int((calls.prompt_t.notna() & (calls.tmin.isna() | calls.depth_n.isna())).sum())}(除く)")
R_INT = base_ok & calls.outcome.isin(["ok", "interrupted"]).to_numpy()
needs = calls.tool_name.isin(PERM_TOOLS).to_numpy() | calls.tool_name.fillna("").str.startswith("mcp__").to_numpy()
pm = calls.perm_mode.fillna("不明")
R_REJ = base_ok & needs & ~pm.isin(["bypassPermissions", "dontAsk"]).to_numpy() & \
    ~((pm == "acceptEdits") & calls.tool_name.isin(["Edit", "Write", "MultiEdit", "NotebookEdit"])).to_numpy() & (calls.rej_later == 0).to_numpy() & \
    (calls.outcome != "interrupted").to_numpy()
si = con.sql("select session_id, turn_number, screen_expected from 'data/derived/screen_infer.parquet'").df()
calls = calls.merge(si, on=["session_id", "turn_number"], how="left", validate="1:1")
R_REJS = base_ok & calls.screen_expected.fillna(False).to_numpy().astype(bool) & (calls.rej_later == 0).to_numpy() & \
    (calls.outcome != "interrupted").to_numpy()
log(f"危険集合: 中断 {int(R_INT.sum())}(出来事 {int(calls.ev_int[R_INT].sum())})、拒否 広い {int(R_REJ.sum())}(出来事 {int(calls.ev_rej[R_REJ].sum())})、"
    f"拒否 画面が出るはず {int(R_REJS.sum())}(出来事 {int(calls.ev_rej[R_REJS].sum())})")


def l2(x):
    return np.log2(1 + np.asarray(x, float))


PM_LIST = ["default", "acceptEdits", "auto", "plan", "bypassPermissions"]


def design(rows, FF_, pre, with_feat=True, risk=None, deciles=None):
    cols, names = [], []
    if with_feat:
        dn = calls.depth_n.to_numpy()[rows] - (1 if pre else 0)
        cols += [l2(dn), l2(calls.tmin.to_numpy()[rows]), l2(FF_.edits_nt.to_numpy()[rows]), FF_.fail3.to_numpy()[rows],
                 FF_.err3.to_numpy()[rows], l2(FF_.files.to_numpy()[rows]), l2(calls.textlen.to_numpy()[rows] / 100),
                 l2(calls.idx.to_numpy()[rows])]
        names += ["人の発話からの呼び出し数(倍)", "人の発話からの分(倍)", "テスト無しの連続の編集(倍)", "直前3回にテスト失敗",
                  "直前3回にツールのエラー", "触ったファイル数(倍)", "直前のエージェントの文の長さ(倍)", "セッションの中の位置(倍)"]
        for a in ["edit", "bash", "test", "heavy", "other"]:
            cols.append((calls.acl.to_numpy()[rows] == a).astype(float))
            names.append(f"行為={a}(対 read)")
        pmr = pm.to_numpy()[rows]
        for m in PM_LIST:
            if (pmr == m).any():
                cols.append((pmr == m).astype(float))
                names.append(f"モード={m}(対 記録無し)")
    if risk is not None:
        z = np.log(risk / (1 - risk))
        cols.append((z - RZ_MU) / RZ_SD)
        names.append("危なさ(logit、1SD)")
    if deciles is not None:
        for d in range(1, 10):
            cols.append((deciles == d).astype(float))
            names.append(f"危なさ 十分位 {d + 1}(対 1)")
    return np.column_stack(cols).astype(float), names


COEF, CALIB, EXPL = [], [], []


def fit_report(tag, X, names, y, pid, do_boot=True):
    w = np.ones(len(y))
    b, a, ll = fe_logit(X, y, pid, w)
    if do_boot:
        bs = boot(X, y, pid, b, a)
        lo, hi = np.percentile(bs, 2.5, axis=0), np.percentile(bs, 97.5, axis=0)
    else:
        lo = hi = np.full(len(b), np.nan)
    for j, nm in enumerate(names):
        COEF.append(dict(モデル=tag, 項=nm, OR=np.exp(b[j]), lo=np.exp(lo[j]), hi=np.exp(hi[j]), 係数=b[j], 行=len(y), 出来事=int(y.sum()),
                         人=int(pid.max() + 1)))
        print(f"  {tag} | {nm}: OR {np.exp(b[j]):.3f} [{np.exp(lo[j]):.3f}, {np.exp(hi[j]):.3f}]", flush=True)
    log(f"{tag} 済み(行 {len(y)}、出来事 {int(y.sum())}、人 {pid.max() + 1})")
    return b, a, ll


def within_auc(score, y, u, nm_model, nm_score):
    """人の中の AUC(人ごとの AUC を n1*n0 で重み)と人を単位の bootstrap。全部の行(抜き出し前)で。"""
    d = pd.DataFrame({"u": u, "y": y, "s": score})
    d["r"] = d.groupby("u").s.rank()
    g = d.groupby("u").agg(n1=("y", "sum"), n=("y", "size"))
    g["rs"] = d[d.y == 1].groupby("u").r.sum().reindex(g.index).fillna(0)
    g["n0"] = g.n - g.n1
    g = g[(g.n1 > 0) & (g.n0 > 0)].sort_index()
    g["auc"] = (g.rs - g.n1 * (g.n1 + 1) / 2) / (g.n1 * g.n0)
    wt = (g.n1 * g.n0).to_numpy(float)
    au = g.auc.to_numpy()
    pt = (au * wt).sum() / wt.sum()
    rng = np.random.default_rng(SEED)
    nP = len(g)
    bs = np.empty(B)
    for i in range(B):
        c = rng.multinomial(nP, np.ones(nP) / nP)
        bs[i] = (au * wt * c).sum() / (wt * c).sum()
    EXPL.append(dict(モデル=nm_model, 指標=f"人の中の AUC: {nm_score}", 値=pt, lo=np.percentile(bs, 2.5), hi=np.percentile(bs, 97.5), 人=nP))
    print(f"  {nm_model} 人の中の AUC {nm_score}: {pt:.3f} [{np.percentile(bs, 2.5):.3f}, {np.percentile(bs, 97.5):.3f}]", flush=True)


# 危なさの十分位の切れ目は、それぞれの危険集合の全部の行で決める
MODELS = [("中断", R_INT, "ev_int", F, False, "risk_post"),
          ("拒否(広い)", R_REJ, "ev_rej", Fpre, True, "risk_pre"),
          ("拒否(画面が出るはず)", R_REJS, "ev_rej", Fpre, True, "risk_pre")]
RES = {}
for tag, mask, yname, FF_, pre, rcol in MODELS:
    rows, y, pid, full_rows = model_data(mask, yname)
    risk = calls[rcol].to_numpy()
    zall = np.log(risk[full_rows] / (1 - risk[full_rows]))
    RZ_MU, RZ_SD = zall.mean(), zall.std()
    cuts = np.quantile(risk[mask], np.linspace(0, 1, 11)[1:-1])
    dec_all = np.searchsorted(cuts, risk, "right")
    log(f"== {tag}: 行 {len(rows)}(全部 {len(full_rows)} から抜き出し)、出来事 {int(y.sum())}、人 {pid.max() + 1}")
    Xf, nf = design(rows, FF_, pre)
    Xr, nr = design(rows, FF_, pre, with_feat=False, risk=risk[rows])
    Xb, nb = design(rows, FF_, pre, risk=risk[rows])
    Xd, nd = design(rows, FF_, pre, with_feat=False, deciles=dec_all[rows])
    _, _, ll_b = fit_report(tag + "・特徴+危なさ", Xb, nb, y, pid, do_boot=True)
    _, _, ll_f = fit_report(tag + "・特徴だけ", Xf, nf, y, pid, do_boot=True)
    _, _, ll_r = fit_report(tag + "・危なさだけ", Xr, nr, y, pid, do_boot=True)
    bd, _, _ = fit_report(tag + "・危なさの十分位", Xd, nd, y, pid, do_boot=True)
    bdec = COEF[-9:]
    # 人の切片だけ
    _, _, ll_0 = fe_logit(np.zeros((len(y), 0)), y, pid, np.ones(len(y)))
    for nm, ll in [("人だけ", ll_0), ("人+危なさ", ll_r), ("人+特徴", ll_f), ("人+特徴+危なさ", ll_b)]:
        EXPL.append(dict(モデル=tag, 指標=f"対数尤度 {nm}", 値=ll, 人=int(pid.max() + 1)))
    tot = ll_b - ll_0
    EXPL.append(dict(モデル=tag, 指標="人だけからの改善のうち 危なさだけで得る割合", 値=(ll_r - ll_0) / tot))
    EXPL.append(dict(モデル=tag, 指標="人だけからの改善のうち 特徴だけで得る割合", 値=(ll_f - ll_0) / tot))
    EXPL.append(dict(モデル=tag, 指標="特徴に危なさを足した改善の割合", 値=(ll_b - ll_f) / tot))
    # 特徴の束ごと(それだけを入れたとき)の改善の割合
    GROUPS = {"人の発話からの呼び出し数・分(走りの長さ)": ["人の発話から"], "行為の区分": ["行為="], "権限モード": ["モード="],
              "テスト失敗・ツールのエラー・テスト無しの編集": ["テスト失敗", "ツールのエラー", "テスト無しの連続"],
              "エージェントの文の長さ": ["文の長さ"], "セッションの中の位置・触ったファイル数": ["位置", "ファイル数"]}
    for gname, keys in GROUPS.items():
        sel = [j for j, nm in enumerate(nf) if any(k in nm for k in keys)]
        if sel:
            _, _, llg = fe_logit(Xf[:, sel], y, pid, np.ones(len(y)))
            EXPL.append(dict(モデル=tag, 指標=f"人だけからの改善のうち それだけで得る割合: {gname}", 値=(llg - ll_0) / tot))
            print(f"  {tag} それだけで得る割合 {gname}: {(llg - ll_0) / tot:.3f}", flush=True)
    log(f"{tag}: 対数尤度 人だけ {ll_0:.1f}・+危なさ {ll_r:.1f}・+特徴 {ll_f:.1f}・+両方 {ll_b:.1f}")
    # 人の中の AUC(全部の行)
    yy = calls[yname].to_numpy()[full_rows]
    uu = calls.user_id.to_numpy()[full_rows]
    within_auc(risk[full_rows], yy, uu, tag, "危なさ")
    within_auc(calls.depth_n.to_numpy()[full_rows].astype(float), yy, uu, tag, "人の発話からの呼び出し数")
    # 較正の表
    cy = calls.y_risk.to_numpy()
    for d in range(10):
        mm = mask & (dec_all == d)
        mf = mm & (cy >= 0)
        r_ = dict(モデル=tag, 十分位=d + 1, 呼び出し=int(mm.sum()), 出来事=int(calls[yname].to_numpy()[mm].sum()),
                  介入率_千あたり=1000 * calls[yname].to_numpy()[mm].mean(), 危なさ_平均=risk[mm].mean(),
                  実際の失敗か書き直し=cy[mf].mean() if mf.any() else np.nan)
        if d == 0:
            r_.update(人の中のOR=1.0, lo=np.nan, hi=np.nan)
        else:
            c = bdec[d - 1]
            r_.update(人の中のOR=c["OR"], lo=c["lo"], hi=c["hi"])
        if yname == "ev_int":
            r_["中断して指示_千あたり"] = 1000 * instr_row[mm].mean()
        CALIB.append(r_)
    RES[tag] = dict(rows=rows, full_rows=full_rows, dec_all=dec_all, cuts=cuts)
    print(pd.DataFrame([c for c in CALIB if c["モデル"] == tag]).round(4).to_string(index=False), flush=True)

pd.DataFrame(COEF).to_csv("data/derived/oversight_hazard_star_repro_coef.csv", index=False)
pd.DataFrame(CALIB).to_csv("data/derived/oversight_hazard_star_repro_calib.csv", index=False)
pd.DataFrame(RISK_ROWS).to_csv("data/derived/oversight_hazard_star_repro_risk.csv", index=False)

# ---------------- 遅れ: 人の発話のひと区切り(ターン)の中で、最初のテスト失敗・最初の危なさの高い呼び出しから中断まで ----------------
seg = pd.factorize(calls.session_id + "|" + calls.prompt_t.fillna(-1).astype(np.int64).astype(str))[0]
calls["seg"] = seg
hi_cut = RES["中断"]["cuts"][-1]
d = pd.DataFrame({"seg": seg, "idx": calls.idx.to_numpy(), "u": calls.user_id.to_numpy(), "fail": FF, "test": TT,
                  "hi": (calls.risk_post.to_numpy() >= hi_cut).astype(int), "ev": calls.ev_int.to_numpy(), "rej": calls.ev_rej.to_numpy(),
                  "ok": base_ok})
d = d[d.ok]   # 拒否の呼び出しも含める(中断の出来事は R_INT の行にしか立たない)
gfirst = lambda col: d[d[col] == 1].groupby("seg").idx.min()
S = pd.DataFrame({"u": d.groupby("seg").u.first(), "start": d.groupby("seg").idx.min(), "end": d.groupby("seg").idx.max(),
                  "ev": gfirst("ev"), "rej": gfirst("rej"), "f1": gfirst("fail"), "h1": gfirst("hi")})
S = S.sort_index()
LATE = []


def wmed_boot(vals, us, nm, extra=None):
    vals, us = np.asarray(vals, float), np.asarray(us)
    if len(vals) == 0:
        return
    up = pd.factorize(us, sort=True)[0]
    nP = up.max() + 1
    rng = np.random.default_rng(SEED)
    bs = np.empty(B)
    o = np.argsort(vals, kind="stable")
    vs, ps = vals[o], up[o]
    for i in range(B):
        c = rng.multinomial(nP, np.ones(nP) / nP).astype(float)[ps]
        cw = np.cumsum(c)
        bs[i] = vs[np.searchsorted(cw, cw[-1] / 2)]
    r = dict(指標=nm, 件=len(vals), 人=nP, 中央値=np.median(vals), lo=np.percentile(bs, 2.5), hi=np.percentile(bs, 97.5),
             四分位_25=np.percentile(vals, 25), 四分位_75=np.percentile(vals, 75), 十回以上の割合=(vals >= 10).mean())
    if extra:
        r.update(extra)
    LATE.append(r)
    print(f"  {nm}: 件 {len(vals)}(人 {nP})中央値 {r['中央値']:.0f} [{r['lo']:.0f}, {r['hi']:.0f}] 四分位 {r['四分位_25']:.0f}〜{r['四分位_75']:.0f}"
          f"、10 回以上 {r['十回以上の割合']:.2f}", flush=True)


a = S[S.ev.notna()]
wmed_boot(a.ev - a.start, a.u, "中断のあるターン: 人の発話から中断までの呼び出し数")
b_ = a[a.f1.notna() & (a.f1 <= a.ev)]
wmed_boot(b_.ev - b_.f1, b_.u, "中断のあるターンで中断より前にテスト失敗: 最初の失敗から中断までの呼び出し数")
c_ = a[a.h1.notna() & (a.h1 <= a.ev)]
wmed_boot(c_.ev - c_.h1, c_.u, "中断のあるターンで中断より前に危なさ上位 10%: 最初の上位 10% から中断までの呼び出し数")
nf = S[S.f1.notna() & S.ev.isna() & S.rej.isna()]
wmed_boot(nf.end - nf.f1, nf.u, "テスト失敗があり中断・拒否の無いターン: 最初の失敗からターンの終わりまでの呼び出し数")
# テスト失敗のあったターンのうち、中断・拒否で終わった割合、ターンの終わりの最後のテストが通った割合
lastt = d[d.test == 1].sort_values(["seg", "idx"]).groupby("seg").fail.last()
S["last_fail"] = lastt.reindex(S.index)
sf = S[S.f1.notna()]
LATE.append(dict(指標="テスト失敗のあったターンの数", 件=len(sf), 人=sf.u.nunique()))
LATE.append(dict(指標="テスト失敗のあったターンのうち 失敗より後に中断があった割合", 件=len(sf), 中央値=float((sf.ev >= sf.f1).mean())))
LATE.append(dict(指標="テスト失敗のあったターンのうち 失敗より後に拒否があった割合", 件=len(sf), 中央値=float((sf.rej >= sf.f1).mean())))
LATE.append(dict(指標="テスト失敗のあったターンのうち 最後のテストが通ったで終わった割合(エージェントが自分で直した印)", 件=len(sf),
                 中央値=float((sf.last_fail == 0).mean())))
LATE.append(dict(指標="テスト失敗の無いターンで中断のあった割合", 件=int(S.f1.isna().sum()), 中央値=float(S[S.f1.isna()].ev.notna().mean())))
LATE.append(dict(指標="テスト失敗のあったターンで中断のあった割合", 件=len(sf), 中央値=float(sf.ev.notna().mean())))
pd.DataFrame(LATE).to_csv("data/derived/oversight_hazard_star_repro_late.csv", index=False)
print(pd.DataFrame(LATE).round(3).to_string(index=False), flush=True)
pd.DataFrame(EXPL).to_csv("data/derived/oversight_hazard_star_repro_explain.csv", index=False)
print(pd.DataFrame(EXPL).round(4).to_string(index=False), flush=True)

# ---------------- 読む例 ----------------
AUD = "data/derived/audit_samples/oversight_hazard_star_repro_2026-12-09.csv"
res = con.sql("""select t.tool_call_id, min(right(r.content, 500)) out
                 from 'data/derived/tool_calls_cond.parquet' t join 'data/swe-chat/conversations.parquet' r
                   on r.tool_call_id = t.tool_call_id and r.turn_type = 'tool_result'
                 where t.action = 'test_build' and not t.is_entireio group by 1""").df().set_index("tool_call_id").out
nexttext = con.sql("""select session_id, turn_number t, left(content, 400) c from 'data/swe-chat/conversations.parquet'
                      where agent = 'Claude Code' and turn_type = 'user_prompt' and content not like '<%' order by 1, 2""").df()
NT = {s: (g.t.to_numpy(), g.c.to_numpy()) for s, g in nexttext.groupby("session_id")}


def next_human(s, t):
    if s not in NT:
        return ""
    ts_, cs = NT[s]
    i = np.searchsorted(ts_, t, "right")
    return cs[i] if i < len(ts_) else "(セッションの終わり)"


def desc(r):
    c = calls.loc[r, "command"]
    return f"{calls.loc[r, 'action']}: " + (str(c)[:200] if isinstance(c, str) else str(calls.loc[r, "file_path"])[:200])


def ctx(r):
    lo_ = max(start[r], r - 5)
    hi_ = min(endr[r], r + HOR)
    before = " / ".join(f"{calls.action.iat[i]}{'(失敗)' if FF[i] else ''}{'(書き直し)' if RS[i] else ''}" for i in range(lo_, r))
    after = " / ".join(f"{calls.action.iat[i]}{'(失敗)' if FF[i] else ''}{'(書き直し)' if RS[i] else ''}{'(拒否)' if calls.nonok.iat[i] else ''}"
                       for i in range(r + 1, hi_ + 1))
    # 直前のテストの出力
    lt_ = [i for i in range(max(start[r], r - 10), r + 1) if TT[i]]
    tout = res.get(calls.tool_call_id.iat[lt_[-1]], "") if lt_ else ""
    return before, after, str(tout)[-300:]


arows = []
# (a) 危なさの高い(上位 2%)、その後 10 回に介入の無い呼び出し。1 セッション 1 件
top2 = np.quantile(calls.risk_post.to_numpy()[R_INT], 0.98)
cand = calls[R_INT & (calls.risk_post.to_numpy() >= top2) & ~touched & full].copy()
cand = cand.sort_values(["session_id", "idx"]).groupby("session_id").head(1).sort_values("tool_call_id")
smp = cand.sample(20, random_state=SEED)
for r in smp.index:
    bf, af, to = ctx(r)
    arows.append(dict(種類="危なさ高い・介入なし", tool_call_id=calls.tool_call_id[r], session_id=calls.session_id[r], idx=int(calls.idx[r]),
                      危なさ=calls.risk_post[r], 次の10回に失敗か書き直し=int(calls.y_risk[r]), 呼び出し=desc(r), 人の発話=str(calls.ptext[r])[:300],
                      前の5回=bf, 後の10回=af, 直前のテストの出力=to, 人の次の発話=next_human(calls.session_id[r], calls.turn_number[r])[:300]))
# (b) 危なさの低い(下位 30%)中断 12 件・拒否 8 件
lo3 = np.quantile(calls.risk_post.to_numpy()[R_INT], 0.3)
ci_ = calls[R_INT & (calls.ev_int == 1).to_numpy() & (calls.risk_post.to_numpy() <= lo3)].sort_values("tool_call_id")
lo3p = np.quantile(calls.risk_pre.to_numpy()[R_REJ], 0.3)
cr_ = calls[R_REJ & (calls.ev_rej == 1).to_numpy() & (calls.risk_pre.to_numpy() <= lo3p)].sort_values("tool_call_id")
log(f"危なさの低い介入: 中断 {len(ci_)}・拒否 {len(cr_)}")
tinext = dict(zip(ti.row, ti.next.fillna("").astype(str)))
for kind, sm in [("危なさ低い・中断", ci_.sample(12, random_state=SEED)), ("危なさ低い・拒否", cr_.sample(8, random_state=SEED))]:
    for r in sm.index:
        bf, af, to = ctx(r)
        tcid = calls.tool_call_id[r]
        if kind.endswith("中断"):
            hn = tinext.get(r, next_human(calls.session_id[r], calls.turn_number[r]))
        else:
            v = vl.loc[tcid] if tcid in vl.index else None
            hn = (f"[{v.lab}] fb={v.fb} | 次={v.np_}" if v is not None else next_human(calls.session_id[r], calls.turn_number[r]))
        arows.append(dict(種類=kind, tool_call_id=tcid, session_id=calls.session_id[r], idx=int(calls.idx[r]),
                          危なさ=calls.risk_post[r] if kind.endswith("中断") else calls.risk_pre[r], 次の10回に失敗か書き直し=int(calls.y_risk[r]),
                          呼び出し=desc(r), 人の発話=str(calls.ptext[r])[:300], 前の5回=bf, 後の10回=af, 直前のテストの出力=to,
                          人の次の発話=str(hn)[:300]))
aud = pd.DataFrame(arows)
# 読んだ判断(2026-12-08)。危なさ高い・介入なし: 自分で直す = テスト・ビルドの失敗や書き直しの連なりをエージェントが自分で収めた(人の次の発話は
#   次の頼み・commit など)/ 文書の推敲 = 書き直しの印が文書・計画・論文の推敲を拾った(失敗の印としては弱い)/ 後で人が直す = 人の次の発話が
#   やり方の指摘・やり直し / 読むだけ = 呼び出しは読むだけで、危なさは前後の連なりから。
# 危なさ低い・介入: 方向・範囲 = 頼んだ中身・範囲・やり方のずれ / 場所・環境 = ブランチ・worktree・設定・認証などの前提 / 止まって見えた /
#   不要 = 人がもうやった・要らない / 頼み直し = 人が自分の指示を出し直した・足した / 別の話 / 不明
_SF, _DOC, _LATER, _RD = "自分で直す", "文書の推敲", "後で人が直す", "読むだけ"
_DIR, _ENV, _STUCK, _NEED, _RE, _OTHER, _UNK = "方向・範囲", "場所・環境", "止まって見えた", "不要", "頼み直し", "別の話", "不明"
JUDGED = {
    "toolu_01UkK61i6vHxKnNiTpb1rNZt": (_SF, "cargo test が 1 件落ち、直して進めた。人の次は機能の説明と動かし方の質問"),
    "toolu_01TqvMY782eCCiw3tRtBrr86": (_SF, "テストのファイルを 15 回続けて編集(テスト無し)。最後にテスト。人の次は無し(セッションの終わり)"),
    "toolu_01EA8c9hD27mVLYpd6e4n1wC": (_SF, "commit・PR の前にテストが落ち、書き直しとテストの繰り返し。人の次は PR のコメントを直して(次の頼み)"),
    "toolu_01R7Rc6edN4brawboEwZFLip": (_RD, "失敗の後に直してビルドが通った直後の読み。人の次は merge と push(次の頼み)"),
    "toolu_01DqnUd5EwiJhkv7LhFoouEk": (_LATER, "画面(Chat.tsx)の書き直しの連なり。テストは通る。人の次は「このページはもっと良くできる」(見た目の指摘)"),
    "toolu_019V8emuDjHyyuE2nqFS7Cvq": (_SF, "コンパイルが 6 件の誤りで落ち、書き直しとビルドの繰り返し。人の次は無し"),
    "toolu_01R2F2w33eoqAa6JDuuQKynX": (_DOC, "論文の main.tex の推敲(書き直しの印)。人の次は recompile"),
    "toolu_01UcvP3VAqitj1gV59ymA16i": (_SF, "依存の版の書き直しの後ビルドが通り commit。人の次は commit のコマンド"),
    "toolu_01RdA8YaT3dL3jaenUeyhG8F": (_LATER, "merge の衝突の後 tsc が 2 回落ち、直して進めた。人の次は「先に流れを試して、自分で手で試す」(確かめの指示)"),
    "toolu_01MGv3urff7bvVe3LjUaom2G": (_DOC, "計画の plan.md の推敲。人の次は計画への細かい指摘(人が計画を読んで直させている)"),
    "toolu_01NUgtpGrMqX3atqVQ1wfsm1": (_SF, "ビルドが通った後の読みと書き直し、commit。人の次は「足りないものは?」"),
    "toolu_01V4gp78DaWtYNE9UXWNG1d9": (_DOC, "画像(ロゴ)を作るスクリプトの書き直しの連なり。人の次は別の版の注文"),
    "toolu_01AWVALABWWbXi585BivjdNt": (_DOC, "画面の表示の文言・見た目の書き直し。人の次は見た目の別の指摘"),
    "toolu_01EnTKeu8CCoW8a47y5AqTGn": (_DOC, "査読への返事(md)の推敲。人の次は「出しすぎていないか」(中身の判断)"),
    "toolu_014c7yhueib5dHben89Jcq9p": (_RD, "振り返りの文書の読み。後で知識の文書を書き直す。人の次は次の手の相談"),
    "toolu_01B3KMbQk9FHxHV3hEFE3zUW": (_SF, "bun test が 1 件落ち、直して commit・push。人の次は学びを AGENTS.md に"),
    "toolu_013qLHgRp1yx2xtNkT8iHTSS": (_LATER, "tsc の誤りを直す連なり。人の次は(10 回より後の)拒否"),
    "toolu_015TrSZB9VS93caWDazs37pR": (_SF, "golden テストが落ち、直す連なり(窓の中でもう一度落ちる)。人の次は commit のコマンド"),
    "toolu_01E9UPjQw1u2JCRfwrKnXNQ8": (_SF, "smoke テストを書き直して通り commit。人の次は commit して"),
    "toolu_01T7HuGHLgH3ZhQ22aGR1JdJ": (_SF, "TDD で lint・テストの失敗と直しの繰り返し。人の次は別の査読の結果の貼り付け"),
    "toolu_01SeLbQGrX4Xtu164N3viMeL": (_ENV, "CI の設定を読んでいるところで中断。人の次は「gpg を開けた、聞けばよい」(認証の前提)"),
    "toolu_01U1NX2oXGasr6wpqMWuyBXG": (_ENV, "仕様作りの前の確かめで中断。人の次は「そのまま流せばよい、main ではなくこのブランチから切る」"),
    "toolu_014x6jfeZXj6L3zgFBrVhuKF": (_ENV, "git remote・ブランチの確かめで中断。人の次は設定ファイルを変えればよい"),
    "toolu_01C4vjCvMBRf7BModCMNeoXc": (_RE, "gh の一覧の取り出しの最初で中断し、条件を足して同じ指示を出し直した"),
    "toolu_01GTUZihbSL2LvMf8xxMzXWm": (_OTHER, "git config を設定した直後に中断。人の次は記憶を obsidian に置きたい(別の話)"),
    "toolu_01D9hUpythduz5TFz2X3KjVt": (_STUCK, "サーバーの metrics を読む ssh が続いたところで中断。人の次は「止まっているように見えた」"),
    "toolu_01FWubrQtxwPbJgXJLvyqYLk": (_UNK, "docker network を見たところで中断。人の次は continue(中身の無い中断)"),
    "toolu_01Sr6hdACD5VqUNVu4RFVkB4": (_UNK, "TaskCreate の連なりの途中で中断。次の発話が取れない"),
    "toolu_01E6CLyS2LktNkCuxNNVhdmj": (_DIR, "CI を避けようとする確かめで中断。人の次は「引き継ぎのメモでするなと書いたことをする」「push で CI が走るのは当然」"),
    "toolu_01Jfv8JbAeEy5ZCC7cBG6e2f": (_DIR, "プラグインの文書を読んでいるところで中断。人の次は「よく使う skill だけに入れる」(範囲の指定)"),
    "toolu_01PmquSwTknZMxWpXmvS1aBF": (_DIR, "docker ps を見たところで中断。人の次は「ローカルの導入を試せ」(やり方の指定)"),
    "toolu_01VyJYvjEVAGWF6rB6L5bQAc": (_ENV, "PR を gh で読んだところで中断。人の次は「もう PR の worktree にいる」"),
    "toolu_01YAtEs4p6TRKgD7LnvysFN3": (_DIR, "PR の作成を拒否(直させた)。issue を閉じると書くな、触れるだけに(文面)"),
    "toolu_01CfmvAxkAe6UBjb1xSzoyb5": (_NEED, "ビルドを拒否(やめさせた)。もうビルドしてある、./dist のものを使え"),
    "toolu_01TjwhMMoAAkeCvrVH9PeEMb": (_DIR, "DB を別に立てるのを拒否(やめさせた)。DB は 1 つにまとめる"),
    "toolu_01Q3dZUG18ADqMegyu91UEmJ": (_DIR, "読みを拒否(直させた)。自分の commit を捨てて origin から取り直すやり方に変えさせた"),
    "toolu_01KQjqgTy72jbegBAvNPLTjw": (_NEED, "テストを拒否(直させた)。人が自分で直して動いた、次は大きさを測れ"),
    "toolu_0162uK3vDbtXw9HjxxPWgDki": (_UNK, "git status を拒否(除外のラベル)。理由が無い"),
    "toolu_01VScwM48WYoDuqQZdJ92xM5": (_DIR, "web の取得を拒否(やめさせた)。gh issue view を使え(道具の指定)"),
    "toolu_014aHp1RMPX53z4DhRaPWHCp": (_UNK, "git log の拒否(除外のラベル)。理由が無い"),
}
aud["読み"] = aud.tool_call_id.map(lambda x: JUDGED.get(x, ("", ""))[0])
aud["注"] = aud.tool_call_id.map(lambda x: JUDGED.get(x, ("", ""))[1])
aud.to_csv(AUD, index=False)
print(aud.groupby(["種類", "読み"]).size().to_string(), flush=True)
log("済み")


# ============================================================================
# ==== 2026-12-09-h ここから(WWW4 の層別再実行、元のスクリプトには無い追加分) ====
# ============================================================================
log("==== 2026-12-09-h: star・audience の層別較正 ここから ====")

# ---------------- repo の star・audience を calls に結合(tool_calls_cond 経由、session_id+turn_number で 1:1) ----------------
calls["_row_id"] = np.arange(len(calls))  # 以下の 2 つの merge が行の並び・件数を壊していないかの確かめ(壊れたら mask 等の位置ずれで全部誤る)
repo_ext = con.sql("""select session_id, turn_number, repo_id from 'data/derived/tool_calls_cond.parquet' where not is_entireio""").df()
calls = calls.merge(repo_ext, on=["session_id", "turn_number"], how="left", validate="1:1")
assert calls._row_id.is_monotonic_increasing and calls._row_id.nunique() == len(calls), "repo_ext の結合で行の並びが壊れた"
repo_star = con.sql("""select repo_id, json_extract(repo_github_metadata, '$.stargazers_count')::int stars, repo_type_audience
                        from 'data/swe-chat/repositories.parquet'""").df()
repo_star["star_tier"] = pd.cut(repo_star.stars.fillna(-1), [-2, -1, 0, 9, 10 ** 9], labels=["na", "0", "1-9", "10+"])
repo_star["audience2"] = pd.Series(np.where(repo_star.repo_type_audience == "developer", "developer", "non-developer"),
                                    index=repo_star.index, dtype="object")
repo_star.loc[repo_star.repo_type_audience.isna(), "audience2"] = None
calls = calls.merge(repo_star[["repo_id", "star_tier", "audience2"]], on="repo_id", how="left", validate="m:1")
assert calls._row_id.is_monotonic_increasing and calls._row_id.nunique() == len(calls), "repo_star の結合で行の並びが壊れた"
log(f"repo_id が付いた呼び出し {int(calls.repo_id.notna().sum())} / {len(calls)}、"
    f"star_tier 内訳: {calls.star_tier.value_counts(dropna=False).to_dict()}")

# ---------------- 層ごとに「危なさの十分位」モデルだけを再推定(危なさの学習・十分位の境目は元のまま、層は絞るだけ) ----------------
_snap = len(COEF)
STAR_CALIB = []
for tag, mask, yname, FF_, pre, rcol in MODELS[:2]:  # 中断・拒否(広い)だけ(画面が出るはずは件数が薄いので見送り)
    dec_all = RES[tag]["dec_all"]
    for axis, col, levels in (("star_tier", "star_tier", ["0", "1-9", "10+"]), ("audience2", "audience2", ["developer", "non-developer"])):
        for lv in levels:
            tier_mask = (calls[col] == lv).to_numpy()
            submask = mask & tier_mask
            n_events = int(calls[yname].to_numpy()[submask].sum())
            log(f"-- {tag} × {axis}={lv}: 呼び出し {int(submask.sum())}・出来事 {n_events} --")
            if n_events < 20:
                log(f"   出来事が 20 未満のため見送り")
                continue
            rows, y, pid, full_rows = model_data(submask, yname)
            if pid.max() + 1 < 10:
                log(f"   人数 {pid.max() + 1} が少なすぎるため見送り")
                continue
            Xd, nd = design(rows, FF_, pre, with_feat=False, deciles=dec_all[rows])
            tagname = f"{tag}・危なさの十分位・{axis}={lv}"
            fit_report(tagname, Xd, nd, y, pid, do_boot=True)
            cy = calls.y_risk.to_numpy()
            risk = calls[rcol].to_numpy()
            bdec_tier = COEF[-9:]
            for d in range(10):
                mm = submask & (dec_all == d)
                mf = mm & (cy >= 0)
                r_ = dict(モデル=tag, 層軸=axis, 層=lv, 十分位=d + 1, 呼び出し=int(mm.sum()), 出来事=int(calls[yname].to_numpy()[mm].sum()),
                          介入率_千あたり=1000 * calls[yname].to_numpy()[mm].mean() if mm.sum() else np.nan,
                          危なさ_平均=risk[mm].mean() if mm.sum() else np.nan,
                          実際の失敗か書き直し=cy[mf].mean() if mf.any() else np.nan)
                if d == 0:
                    r_.update(人の中のOR=1.0, lo=np.nan, hi=np.nan)
                else:
                    c = bdec_tier[d - 1]
                    r_.update(人の中のOR=c["OR"], lo=c["lo"], hi=c["hi"])
                STAR_CALIB.append(r_)

STAR_COEF = COEF[_snap:]
pd.DataFrame(STAR_COEF).to_csv("data/derived/oversight_hazard_star_coef.csv", index=False)
pd.DataFrame(STAR_CALIB).to_csv("data/derived/oversight_hazard_star_calib.csv", index=False)
log(f"層別較正 済み(新しい係数行 {len(STAR_COEF)}・較正行 {len(STAR_CALIB)})")
print(pd.DataFrame(STAR_CALIB).round(4).to_string(index=False), flush=True)
log("2026-12-09-h 済み")
