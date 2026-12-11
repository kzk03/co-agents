"""2026-12-10: claim #44(ファイルの重要さと止める場所)の次の問い——WWW4 の人の介入ハザードモデル
(analyses/hazard/oversight_hazard.py)に、直前に触ったファイルの種類(依存・ビルド・設定・DB等)を特徴として
足すと、人の介入(中断・拒否)と合うか(エージェントだけから測れる危なさ・行為の種類を抑えた上でも、ファイル
の種類が介入を追加で説明するか)。

背景
  [[ファイルの重要さと止める場所]](claim 44)は、素の比べ・同じ人の中の比べで「重要の束(CI・DB・依存・
  ビルド・設定・認証)を触っている編集は止められやすい(+0.22pt、約2倍)」と示した。しかし、これは行為の
  種類(edit・heavy 等)・エージェントだけから測れる危なさ(WWW4 の危なさ模型)をそろえていない素朴な比べで、
  「ファイルの種類は、行為の見た目や危なさ模型が既に拾っている情報の言い換えに過ぎないのでは」という疑いが
  残っていた([[人の介入は危なさに向いているか]]ノードの次の問い: 「ファイルの種類を危なさに足すと、人の
  介入と合うか」)。

何をしたか
  1. 既存の oversight_hazard.py の冒頭(データ読み込み・GBM 危なさ模型の交差予測 risk_post/risk_pre まで、
     重い人固定効果ロジット+2000回bootstrapの本体ループより前)を `exec` でそのまま複製実行し、既存の道具
     (design・fe_logit・boot・fit_report・model_data、危険集合 R_INT・R_REJ)をそのまま再利用した
     (既存スクリプトは変更しない)。このやり方で、GBM の危なさ模型の再学習だけは行うが、730行の本体が
     持つ 2000回bootstrapの重いループ(80〜105分の大半を占める)は実行しない。
  2. analyses/files/file_kind.py の `kind()`(パスの規則でファイルを CI・DB・依存・ビルド・設定・インフラ・
     認証・テスト・文書・ソース等に分ける、既存の分類をそのまま再利用)で、action='file_edit' かつ outcome='ok'
     の呼び出しごとにファイルの種類を決めた。
  3. セッションの中で、各呼び出しより**前**の直近の編集の種類を前方補完(forward-fill、現在の呼び出し自身の
     編集は見ない)し、「直前に重要の束(CI・DB・依存・ビルド・設定・認証)を触っていたか」(import_recent)を
     呼び出しごとの新しい特徴にした。
  4. 中断(R_INT)・拒否 広い(R_REJ)それぞれで、既存の「特徴+危なさ」モデル(design の出力 Xb)に
     import_recent を 1 列足した模型を、既存の fe_logit・boot(人を単位の bootstrap 2000・seed 0)でそのまま
     学習し、import_recent の OR を見た。既存の「特徴+危なさ」モデル(oversight_hazard_coef.csv)の対数尤度
     とも比べ、足して説明力が増えるかも見た。

使ったデータ
  data/derived/tool_calls_cond.parquet・veto_labels.parquet・screen_infer.parquet、
  data/swe-chat/conversations.parquet・checkpoints.parquet・commits.parquet(oversight_hazard.py と同じ)

出力
  data/derived/oversight_hazard_filekind_coef.csv

再現手順
  docker compose run --rm -T app python analyses/hazard/oversight_hazard_filekind.py
  (GBM の危なさ模型の学習だけで数分、2000回bootstrapは中断・拒否の2モデル分のみなので全体で15〜30分程度の見込み)
"""
import numpy as np
import pandas as pd

src = open("analyses/hazard/oversight_hazard.py", encoding="utf-8").read()
CUT = "\nMODELS = ["
assert src.count(CUT) == 1
G = {"__name__": "oversight_hazard_base"}
exec(compile(src[:src.index(CUT)], "analyses/hazard/oversight_hazard.py", "exec"), G)  # noqa: S102  既存スクリプトは変更しない
calls, design, fe_logit, boot, fit_report, model_data = G["calls"], G["design"], G["fe_logit"], G["boot"], G["fit_report"], G["model_data"]
R_INT, R_REJ, F, Fpre, SEED, B = G["R_INT"], G["R_REJ"], G["F"], G["Fpre"], G["SEED"], G["B"]
print(f"複製実行完了。呼び出し {len(calls):,}、危険集合 中断 {int(R_INT.sum()):,}・拒否(広い) {int(R_REJ.sum()):,}", flush=True)

fk_src = open("analyses/files/file_kind.py", encoding="utf-8").read()
FK = {}
exec(compile(fk_src, "analyses/files/file_kind.py", "exec"), FK)  # noqa: S102  既存の分類をそのまま再利用
kind_fn, group_fn = FK["kind"], FK["group"]

# ---------------------------------------------------------------- 1. 直前に触った重要ファイルの種類(前方補完)
is_edit_ok = (calls.action == "file_edit").to_numpy() & (calls.outcome.to_numpy() == "ok")
file_kind = pd.Series(np.where(is_edit_ok, calls.file_path.map(kind_fn), None), index=calls.index)
file_grp = file_kind.map(lambda k: group_fn(k) if k is not None else None)
assert calls.session_id.is_monotonic_increasing, "calls はセッション単位で並んでいる前提(oversight_hazard.py と同じ)"
# セッション内で、現在の呼び出しより前(自分自身を含まない)の直近の編集の種類を前方補完する。
# shift(1) で 1 つ前の行にずらし、その後 ffill で直近の非 null を引き延ばす(どちらもセッション内だけで行う)。
shifted = file_grp.groupby(calls.session_id.to_numpy()).shift(1)
prev_grp = shifted.groupby(calls.session_id.to_numpy()).ffill()
import_recent = (prev_grp == "重要").to_numpy().astype(float)
print(f"直前に重要ファイルの編集があった呼び出し {int(import_recent.sum()):,}/{len(calls):,}"
      f"({import_recent.mean() * 100:.2f}%)", flush=True)

# ---------------------------------------------------------------- 2. 既存の「特徴+危なさ」模型に import_recent を足す
OUT = []
for tag, mask, yname, FF_, pre, rcol in [("中断", R_INT, "ev_int", F, False, "risk_post"),
                                          ("拒否(広い)", R_REJ, "ev_rej", Fpre, True, "risk_pre")]:
    rows, y, pid, full_rows = model_data(mask, yname)
    risk = calls[rcol].to_numpy()
    # design() は RZ_MU・RZ_SD(危なさの logit 変換の正規化)をモジュールの global から読む(元のスクリプトでは
    # 本体ループの中で risk 列ごとに決めている)。exec した G の中に同じ値を入れてから design を呼ぶ。
    zall = np.log(risk[full_rows] / (1 - risk[full_rows]))
    G["RZ_MU"], G["RZ_SD"] = zall.mean(), zall.std()
    Xb, nb = design(rows, FF_, pre, risk=risk[rows])
    Xaug = np.column_stack([Xb, import_recent[rows]])
    naug = nb + ["直前に重要ファイルの編集(対 それ以外)"]
    print(f"\n== {tag}(特徴+危なさ+ファイルの種類): 行 {len(rows):,}・出来事 {int(y.sum())}・人 {pid.max() + 1} ==", flush=True)
    b, a, ll_aug = fit_report(tag + "・特徴+危なさ+ファイルの種類", Xaug, naug, y, pid, do_boot=True)
    # 比べる相手: import_recent を足さない「特徴+危なさ」だけの対数尤度(説明力が増えるか)
    _, _, ll_base = fe_logit(Xb, y, pid, np.ones(len(y)))
    print(f"  対数尤度: 特徴+危なさ {ll_base:.2f} → +ファイルの種類 {ll_aug:.2f}(差 {ll_aug - ll_base:+.3f})", flush=True)
    OUT.append(dict(モデル=tag, 項="直前に重要ファイルの編集", OR=np.exp(b[-1]),
                     対数尤度_特徴危なさ=ll_base, 対数尤度_プラスファイル種類=ll_aug, 対数尤度差=ll_aug - ll_base,
                     行=len(y), 出来事=int(y.sum()), 人=int(pid.max() + 1)))

COEFDF = pd.DataFrame(G["COEF"])
COEFDF.to_csv("data/derived/oversight_hazard_filekind_coef.csv", index=False)
pd.DataFrame(OUT).to_csv("data/derived/oversight_hazard_filekind_summary.csv", index=False)
print("\ndone", flush=True)
