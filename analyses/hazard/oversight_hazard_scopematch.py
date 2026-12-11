"""2026-12-10: 仮説を直接検証する新しい特徴――「安全網モデル」(人は測れる危なさを捕まえる)対「意図ずれ
モデル」(人は意図とのずれに反応する、これはコード・実行の記録には跡を残さず言葉にしか残らない)。

WWW4(claim46)・claims91・96は「測れる危なさ・ファイルの種類・中心さは人の介入を予測しない」という**否定**
の形でしか意図ずれモデルを支持していなかった(安全網モデルが崩れただけ)。ここでは意図ずれモデルの**肯定**の
形を直接検証する: 「エージェントの直前の発言(何をしようとしているか)」が「人の直前の指示(何を頼んだか)」
から言葉の上でどれだけずれているかを数値化し、既存の危なさ・行為の種類をそろえた上でも、このずれが人の
介入を予測するかを確かめる。これは claims91・96 と同じ枠組みに、初めて「何を見て判断しているか」を直接
操作的に定義した特徴を足す試み。今の結果・主張を棄却する可能性も十分にある(ユーザー了承済み)。

何をしたか
  1. WWW4のoversight_hazard.pyの冒頭(データ読み込み・GBM危なさ模型の交差予測まで)をexecで複製実行し、
     既存の道具(calls・design・fe_logit・boot・fit_report・model_data、危険集合R_INT・R_REJ)を再利用した
     (既存スクリプトは変更しない)。calls には既に人の直前の発話(ptext、600字まで)が入っている。
  2. conversations.parquetから、エージェントの発言(assistant_response・assistant_thinking)を取り、
     各呼び出しより前の直近の発言(600字まで)を pandas の merge_asof(セッション内、turn_numberで)で
     結びつけた(「直前のエージェントの発言」agent_text)。
  3. 人の直前の指示(ptext)とエージェントの直前の発言(agent_text)を、ごく単純な語の重なり(小文字化・
     3文字以上の語・簡単な英語ストップワードを除く・Jaccard係数)で比べた。低いほど「エージェントが今やって
     いることが、人が最後に頼んだことと言葉の上でかけ離れている」(scope_mismatch = 1 − Jaccard)。
  4. 中断・拒否(広い)それぞれで、既存の「特徴+危なさ」模型(claim91・96と同じXb)にscope_mismatchを1列
     足した模型を、既存のfe_logit・boot(人を単位のbootstrap 2000・seed0)で学習した。

使ったデータ
  data/derived/tool_calls_cond.parquet・veto_labels.parquet・screen_infer.parquet、
  data/swe-chat/conversations.parquet・checkpoints.parquet・commits.parquet

出力
  data/derived/oversight_hazard_scopematch_{coef,summary}.csv
  data/derived/audit_samples/scopematch_examples_2026-12-10.csv(高・低scope_mismatchの実例、目で読んで確認用)

再現手順
  docker compose run --rm -T app python analyses/hazard/oversight_hazard_scopematch.py(GBM学習+bootstrap2モデル分で約30分)
"""
import re

import numpy as np
import pandas as pd

src = open("analyses/hazard/oversight_hazard.py", encoding="utf-8").read()
CUT = "\nMODELS = ["
assert src.count(CUT) == 1
G = {"__name__": "oversight_hazard_base"}
exec(compile(src[:src.index(CUT)], "analyses/hazard/oversight_hazard.py", "exec"), G)  # noqa: S102  既存スクリプトは変更しない
calls, design, fe_logit, boot, fit_report, model_data = G["calls"], G["design"], G["fe_logit"], G["boot"], G["fit_report"], G["model_data"]
R_INT, R_REJ, F, Fpre, SEED, B, con = G["R_INT"], G["R_REJ"], G["F"], G["Fpre"], G["SEED"], G["B"], G["con"]
print(f"複製実行完了。呼び出し {len(calls):,}、危険集合 中断 {int(R_INT.sum()):,}・拒否(広い) {int(R_REJ.sum()):,}", flush=True)

# ---------------------------------------------------------------- 1. エージェントの直前の発言(merge_asof)
at = con.sql("""select session_id, turn_number, left(content, 600) agent_text
                from 'data/swe-chat/conversations.parquet'
                where agent = 'Claude Code' and turn_type in ('assistant_response', 'assistant_thinking')
                  and content is not null""").df()
left = calls[["session_id", "turn_number"]].reset_index(drop=True)
left["__row"] = np.arange(len(left))
left = left.sort_values("turn_number", kind="stable")
at = at.sort_values("turn_number", kind="stable")
m = pd.merge_asof(left, at, on="turn_number", by="session_id", direction="backward", allow_exact_matches=False)
m = m.sort_values("__row")
agent_text = m.agent_text.to_numpy()
print(f"エージェントの直前の発言が取れた呼び出し {pd.notna(agent_text).sum():,}/{len(calls):,}", flush=True)

# ---------------------------------------------------------------- 2. 語の重なり(Jaccard)
STOP = set("the a an to of and or is are was were be been being this that these those it its i you your we our "
           "for in on at with from by as if then than so but not no yes do does did can could should would will "
           "shall may might must have has had just also please let's lets ok okay now here there what when where "
           "which who how why thanks thank you're i'm it's don't doesn't didn't".split())
WORD = re.compile(r"[a-z0-9]{3,}")


def tok(s):
    if not isinstance(s, str) or not s:
        return None
    ws = set(WORD.findall(s.lower())) - STOP
    return ws if ws else None


ptext_tok = [tok(s) for s in calls.ptext.to_numpy()]
agent_tok = [tok(s) for s in agent_text]


def jacc(a, b):
    if a is None or b is None:
        return np.nan
    u = a | b
    if not u:
        return np.nan
    return len(a & b) / len(u)


jac = np.array([jacc(a, b) for a, b in zip(ptext_tok, agent_tok)])
scope_mismatch = 1 - jac
print(f"scope_mismatch が計算できた呼び出し {int(np.isfinite(scope_mismatch).sum()):,}/{len(calls):,}"
      f"(平均 {np.nanmean(scope_mismatch):.3f})", flush=True)

# 読んだ確認用: 高い(ずれている)・低い(そろっている) scope_mismatch の実例を抜く
ok = np.isfinite(scope_mismatch)
samp_rows = []
rng = np.random.default_rng(0)
for lo, hi, lab in [(0.95, 1.01, "高(ずれ大)"), (-0.01, 0.05, "低(そろう)")]:
    idx = np.where(ok & (scope_mismatch >= lo) & (scope_mismatch < hi))[0]
    pick = rng.choice(idx, size=min(10, len(idx)), replace=False)
    for i in pick:
        samp_rows.append(dict(区分=lab, scope_mismatch=scope_mismatch[i], 人の直前の指示=str(calls.ptext.iloc[i])[:300],
                               エージェントの直前の発言=str(agent_text[i])[:300]))
pd.DataFrame(samp_rows).to_csv("data/derived/audit_samples/scopematch_examples_2026-12-10.csv", index=False)
print(f"読む用の実例 {len(samp_rows)} 件を data/derived/audit_samples/scopematch_examples_2026-12-10.csv に書き出した", flush=True)

# ---------------------------------------------------------------- 3. 既存の「特徴+危なさ」模型に1列足す
OUT = []
for tag, mask, yname, FF_, pre, rcol in [("中断", R_INT, "ev_int", F, False, "risk_post"),
                                          ("拒否(広い)", R_REJ, "ev_rej", Fpre, True, "risk_pre")]:
    rows, y, pid, full_rows = model_data(mask, yname)
    rows = rows[np.isfinite(scope_mismatch[rows])]
    y = calls[yname].to_numpy()[rows].astype(float)
    pid = pd.factorize(calls.user_id.to_numpy()[rows], sort=True)[0]
    risk = calls[rcol].to_numpy()
    zall = np.log(risk[full_rows] / (1 - risk[full_rows]))
    G["RZ_MU"], G["RZ_SD"] = zall.mean(), zall.std()
    Xb, nb = design(rows, FF_, pre, risk=risk[rows])
    Xaug = np.column_stack([Xb, scope_mismatch[rows]])
    naug = nb + ["scope_mismatch(人の直前の指示とエージェントの直前の発言のずれ、0-1)"]
    print(f"\n== {tag}(特徴+危なさ+scope_mismatch): 行 {len(rows):,}・出来事 {int(y.sum())}・人 {pid.max() + 1} ==", flush=True)
    b, a, ll_aug = fit_report(tag + "・特徴+危なさ+scope_mismatch", Xaug, naug, y, pid, do_boot=True)
    _, _, ll_base = fe_logit(Xb, y, pid, np.ones(len(y)))
    print(f"  対数尤度: 特徴+危なさ {ll_base:.2f} → +scope_mismatch {ll_aug:.2f}(差 {ll_aug - ll_base:+.3f})", flush=True)
    OUT.append(dict(モデル=tag, 項="scope_mismatch", OR=np.exp(b[-1]),
                     対数尤度_特徴危なさ=ll_base, 対数尤度_プラスscope=ll_aug, 対数尤度差=ll_aug - ll_base,
                     行=len(y), 出来事=int(y.sum()), 人=int(pid.max() + 1)))

COEFDF = pd.DataFrame(G["COEF"])
COEFDF.to_csv("data/derived/oversight_hazard_scopematch_coef.csv", index=False)
pd.DataFrame(OUT).to_csv("data/derived/oversight_hazard_scopematch_summary.csv", index=False)
print("\ndone", flush=True)
