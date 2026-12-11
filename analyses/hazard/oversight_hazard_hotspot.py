"""2026-12-10: claim #91(ファイルの種類をハザードモデルに足す)の次の問い、および claim #44(ファイルの
重要さと止める場所)のもう半分の次の問い——WWW4 の人の介入ハザードモデルに、ファイルの種類だけでなく
**履歴の上での中心さ(hotspot、そのリポジトリでよく変わるファイルか)**も特徴として足すと、人の介入と合うか。

背景
  [[ファイルの種類をハザードモデルに足す]](claim 91)は、「直前に重要の束(CI・DB・依存等)を触っていたか」
  を既存の「特徴+危なさ」模型に足し、中断では向きは残るが有意ではなく、拒否ではほぼ消えると示した。claim 44
  は種類だけでなく履歴の中心さ(hotspot、そのセッションより前の変更回数がリポジトリの上位 10%)も調べ、
  「よく変わるファイルかどうかには寄らない」(+0.04pt、ほぼ 0)という素の比べの結果を得ていたが、これも
  ハザードモデルの中(行為の種類・危なさをそろえた上)では確かめていなかった。

何をしたか
  1. claim 91 と同じやり方(oversight_hazard.py の冒頭を `exec` で複製実行、GBM 危なさ模型の交差予測まで)で
     `calls`・既存の道具(design・fe_logit・boot・fit_report・model_data)を再利用した(既存スクリプトは変更しない)。
  2. claim 44 で既に計算済みの data/derived/file_importance_calls.parquet(action='file_edit' の呼び出しごとに
     種類(kind)・hotspot(そのリポジトリで変更回数が上位 10%かどうか)を持つ)を (session_id, turn_number) で
     結びつけ、claim 91 と同じ前方補完(自分自身の編集は見ない)で「直前に重要の束を触っていたか」
     (import_recent)と「直前に hotspot ファイルを触っていたか」(hotspot_recent)の両方を特徴にした。
  3. 中断・拒否(広い)それぞれで、既存の「特徴+危なさ」模型に import_recent・hotspot_recent の 2 列を足した
     模型を、既存の fe_logit・boot(人を単位の bootstrap 2000・seed 0)で学習した。

使ったデータ
  data/derived/tool_calls_cond.parquet・veto_labels.parquet・screen_infer.parquet・file_importance_calls.parquet、
  data/swe-chat/conversations.parquet・checkpoints.parquet・commits.parquet(oversight_hazard.py と同じ)

出力
  data/derived/oversight_hazard_hotspot_{coef,summary}.csv

再現手順
  docker compose run --rm -T app python analyses/hazard/oversight_hazard_hotspot.py(GBM学習+bootstrap2モデル分で約30分)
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

# ---------------------------------------------------------------- 1. 直前に触ったファイルの種類・hotspot(前方補完)
is_edit_ok = (calls.action == "file_edit").to_numpy() & (calls.outcome.to_numpy() == "ok")
file_kind = pd.Series(np.where(is_edit_ok, calls.file_path.map(kind_fn), None), index=calls.index)
file_grp = file_kind.map(lambda k: group_fn(k) if k is not None else None)

fi = pd.read_parquet("data/derived/file_importance_calls.parquet")[["session_id", "turn_number", "hotspot"]]
fi = fi.drop_duplicates(["session_id", "turn_number"])  # 1 呼び出しで複数ファイルの行があれば代表 1 行(claim44と同じ粒度の確認は未実施、以下限界に明記)
key = pd.DataFrame({"session_id": calls.session_id.to_numpy(), "turn_number": calls.turn_number.to_numpy()})
hs = key.merge(fi, on=["session_id", "turn_number"], how="left").hotspot
file_hotspot = pd.Series(np.where(is_edit_ok, hs.to_numpy(), None), index=calls.index)

assert calls.session_id.is_monotonic_increasing, "calls はセッション単位で並んでいる前提(oversight_hazard.py と同じ)"
shifted_grp = file_grp.groupby(calls.session_id.to_numpy()).shift(1)
prev_grp = shifted_grp.groupby(calls.session_id.to_numpy()).ffill()
import_recent = (prev_grp == "重要").to_numpy().astype(float)

shifted_hs = file_hotspot.groupby(calls.session_id.to_numpy()).shift(1)
prev_hs = shifted_hs.groupby(calls.session_id.to_numpy()).ffill()
hotspot_recent = (pd.to_numeric(prev_hs, errors="coerce") == 1.0).to_numpy().astype(float)

print(f"直前に重要ファイルの編集があった呼び出し {int(import_recent.sum()):,}/{len(calls):,}"
      f"({import_recent.mean() * 100:.2f}%)、直前に hotspot ファイルの編集があった呼び出し "
      f"{int(hotspot_recent.sum()):,}({hotspot_recent.mean() * 100:.2f}%)、"
      f"両方 {int(((import_recent == 1) & (hotspot_recent == 1)).sum()):,}", flush=True)

# ---------------------------------------------------------------- 2. 既存の「特徴+危なさ」模型に 2 列足す
OUT = []
for tag, mask, yname, FF_, pre, rcol in [("中断", R_INT, "ev_int", F, False, "risk_post"),
                                          ("拒否(広い)", R_REJ, "ev_rej", Fpre, True, "risk_pre")]:
    rows, y, pid, full_rows = model_data(mask, yname)
    risk = calls[rcol].to_numpy()
    zall = np.log(risk[full_rows] / (1 - risk[full_rows]))
    G["RZ_MU"], G["RZ_SD"] = zall.mean(), zall.std()
    Xb, nb = design(rows, FF_, pre, risk=risk[rows])
    Xaug = np.column_stack([Xb, import_recent[rows], hotspot_recent[rows]])
    naug = nb + ["直前に重要ファイルの編集(対 それ以外)", "直前に hotspot ファイルの編集(対 それ以外)"]
    print(f"\n== {tag}(特徴+危なさ+種類+hotspot): 行 {len(rows):,}・出来事 {int(y.sum())}・人 {pid.max() + 1} ==", flush=True)
    b, a, ll_aug = fit_report(tag + "・特徴+危なさ+種類+hotspot", Xaug, naug, y, pid, do_boot=True)
    _, _, ll_base = fe_logit(Xb, y, pid, np.ones(len(y)))
    print(f"  対数尤度: 特徴+危なさ {ll_base:.2f} → +種類+hotspot {ll_aug:.2f}(差 {ll_aug - ll_base:+.3f})", flush=True)
    OUT.append(dict(モデル=tag, 項="直前に重要ファイルの編集", OR=np.exp(b[-2]),
                     対数尤度_特徴危なさ=ll_base, 対数尤度_プラス種類hotspot=ll_aug, 対数尤度差=ll_aug - ll_base,
                     行=len(y), 出来事=int(y.sum()), 人=int(pid.max() + 1)))
    OUT.append(dict(モデル=tag, 項="直前にhotspotファイルの編集", OR=np.exp(b[-1]),
                     対数尤度_特徴危なさ=ll_base, 対数尤度_プラス種類hotspot=ll_aug, 対数尤度差=ll_aug - ll_base,
                     行=len(y), 出来事=int(y.sum()), 人=int(pid.max() + 1)))

COEFDF = pd.DataFrame(G["COEF"])
COEFDF.to_csv("data/derived/oversight_hazard_hotspot_coef.csv", index=False)
pd.DataFrame(OUT).to_csv("data/derived/oversight_hazard_hotspot_summary.csv", index=False)
print("\ndone", flush=True)
