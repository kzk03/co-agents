"""ZZZ3: セッションの中のすぐ後の結果(within_session_outcomes.py)を、止めた後の区分ごとに分ける。

問い
  止めた後の 4 区分(やめさせた = 止めたまま / 直させた / 別の作業に変えさせた / 確認してから通した)で、次の 10 回の呼び出しの中の
  また止めた・テスト失敗・自分の書いた行の書き直し(手戻り 厳しい)・10 回以内に終わった が違うか。
  とくに やめさせた と 直させた は違うか。書き直しの増え(全体 そろえた +3.8)は 直させた だけか(= 定義上の帰結か)。

何をしたか
  within_session_outcomes.py を書き写さずに使う: そのファイルの源を読み、「場面」の節の手前まで(呼び出しの並び・拒否の塊・テストの失敗・
    手戻りの判定・すき間の中断)と、「# 対照: 通った呼び出し」から「ROWS, CNT = [], []」の手前まで(対照・層・窓の量・比べの道具 cmp)を
    そのまま exec する。間の止めた場面(SC)だけをここで作り直す。印(文字列)が見つからなければ止まる。
  止めた場面: veto_labels.parquet(is_entireio を除く、label_k3 が やめさせた・直させた・確認してから通した)の拒否の呼び出しを
    within_session_outcomes.py と同じく拒否の塊(続いた nonok)の最初 p・最後 q にした。区分は既存の 4 区分
    (split_mix.py・repeat_kind.py ほかと同じ: label_k3 = やめさせた を stop_split.parquet の stop_kind で
    「別の作業に移った」→ 別の作業に変えさせた、それ以外(何もせず止まった・質問で返した)→ やめさせた(lab4 の「止めたまま」))。
    同じ (セッション, p) に区分の違う拒否があれば「混ざり」として除く(件数は表示)。
    中断して指示(turn_interrupts)は区分が無いので入れない(それだけの版は within_session_outcomes.csv にある)。
  止めた行為: 塊の中の拒否の act を lib/plotstyle.group で分け、どれかが HEAVY_GROUPS(commit・push・PR・merge・deploy・公開・削除・
    依存の追加・GitHub 書き込み・git 履歴の操作)なら「重い」、そうでなくどれかが file_edit なら「ファイル編集」、ほかは「その他」。
  対照・層・窓・比べは within_session_outcomes.py と同じ(人 × 位置 × 行為 × 直前のテスト × 同じファイル の層の中の差、重み n1*n0/(n1+n0)、
    人を単位の bootstrap 2000 回、MDE = 2.80 × bootstrap の標準偏差、相対 MDE = MDE / もとの率(そろえた = 対照の率、差の差 = 対照の後の率))。
    k = 10 だけ。窓の量は前後に 10 回ある場面だけ、10 回以内に終わった は全部の場面。
  比べ: 区分ごと × {素・そろえた・そろえた差の差} × {また止めた・テスト失敗(あり)・手戻り(厳しい)}、10 回以内に終わった は {素・そろえた}。
    区分の間の差(やめさせた − 直させた ほか): 区分ごとのそろえた差(または差の差)を、同じ人の重み(人の和集合から引いた multinomial)で
    同時に出し、その差の 2.5・97.5 百分位(rng は default_rng(0) を新しく作る)。
    止めた行為ごと: 区分 × {重い・ファイル編集・その他} と 全部の区分 × 行為。窓のある止めた場面の人が 30 人未満の組は「件数不足」として数字を出さない。
  乱数: 区分ごとの cmp は exec した名前空間の rng を default_rng(0) に置き直してから、決まった順(区分 → 結果 → 比べ)で引く。
  例: 区分ごとに 5 場面(tool_call_id で並べて random_state=0)、止めた理由の文と、止めた後の 10 回の呼び出しの行為・結果を
    data/derived/audit_samples/within_session_by_kind_2026-12-07.csv に出し、区分が後の並びと合うかを読んだ(下の JUDGED)。

使ったデータ
  data/derived/tool_calls_cond.parquet、veto_labels.parquet、stop_split.parquet、turn_interrupts.parquet、
  data/swe-chat/conversations.parquet(within_session_outcomes.py の前半がそのまま読む)

出力
  data/derived/within_session_by_kind.csv           区分 × 行為 × 結果 × 比べ の件数・率・差・区間・MDE(件数不足の組は 注 = 件数不足)
  data/derived/within_session_by_kind_contrast.csv  区分の間の差(同じ人の重みの bootstrap)
  data/derived/audit_samples/within_session_by_kind_2026-12-07.csv  区分ごとの例と読み

再現手順
  docker compose run --rm -T app python analyses/outcome/within_session_by_kind.py(seed 0、人を単位の bootstrap 2000 回)
  前提: within_session_outcomes.py が読む入力と、split_stop.py の stop_split.parquet。

結果(2026-12-07、k=10、差は %ポイント、[ ] は人を単位の 95% 区間、MDE は検出力 80%・両側 5%、( ) は相対 MDE。実行 約 20 分)
  区分の割合(veto_labels 1,874 件): 直させた 52.6・別の作業に変えさせた 35.6・やめさせた(止めたまま)6.3・確認してから通した 5.5%。
  止めた場面 1,686(区分の混ざった 78 を除く): 直させた 906・別の作業 593・止めたまま 96・確認してから通した 91。行為は その他 1,095・重い 366・
    ファイル編集 225。前後に 10 回ある場面(人): 直させた 749(184)・別の作業 400(123)・止めたまま 49(32)・確認 64(43)・全部 1,262(220)。
  全部の区分(主の作り直し): また止めた そろえた +0.8 [−2.5, +4.1]、手戻り そろえた +3.9 [+1.0, +6.6]・差の差 +3.1 [+0.1, +5.8]、
    テスト失敗 そろえた −1.6 [−3.0, −0.3] で within_session_outcomes.py(+0.9・+3.8・−1.3)とほぼ同じ。
  直させた: また止めた そろえた −2.7 [−6.1, +0.9]・差の差 −2.4 [−5.7, +0.9](MDE 4.7 = 27%)、テスト失敗 −1.1 [−2.6, +0.6]、
    手戻り そろえた +5.3 [+1.8, +8.5]・差の差 +4.9 [+1.1, +8.3](MDE 5.1 = 18%)、10 回以内に終わった −2.6 [−4.7, −0.5]。
  別の作業に変えさせた: また止めた そろえた +8.8 [+3.1, +14.6]・差の差 +4.1 [−2.2, +10.3](MDE 9.3 = 44%)、テスト失敗 −2.6 [−4.5, −0.9]・
    差の差 −1.5 [−3.7, +0.5]、手戻り +2.3 [−4.1, +9.6]・差の差 +0.2 [−5.5, +5.9]、終わった −1.1 [−4.0, +2.2]。
  やめさせた(止めたまま、32 人): どれも区間が広い(MDE 20pt 以上)。10 回以内に終わった +22.5 [+13.8, +33.3](35.4 対 12.8%)。
  やめさせた全体(止めたまま+別の作業、129 人): また止めた +7.9 [+2.0, +13.5]・差の差 +3.0 [−3.3, +9.5]、手戻り +2.0 [−4.4, +8.6]・差の差 +0.3
    [−5.7, +6.1]、テスト失敗 −2.3 [−4.1, −0.8]、終わった +2.5 [−0.5, +5.9]。
  確認してから通した(43 人): どれも 0 を挟み、MDE は 13〜21pt。
  区分の間の差(直させた − ほか、同じ人の重み): また止めた そろえた 対 別の作業 −11.6 [−17.6, −5.6]・対 やめさせた全体 −10.7 [−16.4, −5.0]、
    差の差では −6.5 [−14.4, +1.4]・−5.4 [−13.3, +2.8]。手戻り 差の差 対 やめさせた全体 +4.6 [−2.1, +11.3]・対 別の作業 +4.7 [−2.2, +11.5]。
    テスト失敗 差の差 対 やめさせた全体 +0.6 [−2.2, +3.0]。10 回以内に終わった 対 止めたまま −25.1 [−35.4, −15.8]・対 やめさせた全体 −5.1 [−9.1, −1.5]。
  止めた行為ごと(30 人以上の組だけ。止めたまま の 3 組・確認してから通した の 重い・ファイル編集 は件数不足):
    全部の区分: 手戻り そろえた 重い +9.5 [−0.4, +17.5]・ファイル編集 −8.8 [−15.4, −1.9]・その他 +4.8 [+2.1, +7.5](差の差 +4.8 [+1.4, +8.1])。
    直させた その他(160 人)手戻り 差の差 +5.4 [+1.7, +9.3]、終わった −3.4 [−5.4, −1.6]。別の作業 重い(39 人)終わった −12.4 [−19.6, −0.3]。
    ファイル編集を止めた場面の手戻りが低い(やめさせた全体 −24.5)のは、拒否された編集の行が書かれず、後で書き直す元が無いためと読める。
  例(20 件、audit_samples/within_session_by_kind_2026-12-07.csv): 合う 16・合わない 2・不明 2。合わない 2 はどちらも やめさせた(止めたまま)で、
    後の 10 回に止めた行為や作業が続いていた(3 往復の窓の外か)。直させた の不明 2 は理由が「ls」「Continue」で、確認してから通した に近い。
  読み(因果ではない):
    - やめさせた と 直させた の違い: また止めた は そろえた で 直させた の方が 約 11pt 低いが、前の 10 回でも 別の作業 の場面は止めが多く、
      差の差では 0 を挟む(−6.5 [−14.4, +1.4])。止めた後に「別の作業に変えさせた」場面は止めが続く局面にある、の方がよく合う。
      テスト失敗は区分で差が無い。セッションがすぐ終わるのは 止めたまま(定義上、止めた後に作業が無い)。
    - 書き直しの増え(全体 +3.9)は 直させた に寄っている(+5.3、差の差 +4.9。やめさせた全体 +2.0・差の差 +0.3、確認 +1.3)。
      直させた は定義上その後に同じものを別のやり方でやり直すので、増えは定義上の帰結とする読みに合う。ただし区分の間の差(+4.6 [−2.1, +11.3])は
      0 を挟み、「直させた だけ」と言い切るだけの幅は無い。
    - 止めたまま・確認してから通した は人が 30〜40 人で、MDE が 13〜30pt あり、ほぼ何も言えない。
"""
import sys

import numpy as np
import pandas as pd

sys.path.insert(0, "lib")
from plotstyle import HEAVY_GROUPS, group  # noqa: E402

SRC = "analyses/outcome/within_session_outcomes.py"
src = open(SRC, encoding="utf-8").read()
M1, M2, M3 = "cidx = calls.set_index", "# 対照: 通った呼び出し", "\nROWS, CNT = [], []"
for m in (M1, M2, M3):
    assert src.count(m) == 1, m
partA = src[:src.index(M1)]
partB = src[src.index(M2):src.index(M3)]
G = {"__name__": "within_session_base"}
exec(compile(partA, SRC, "exec"), G)
calls, con = G["calls"], G["con"]

# ---------------- 止めた場面(区分つき) ----------------
v = con.sql("""select session_id, tool_call_id, label_k3, act, reason_text from 'data/derived/veto_labels.parquet'
               where not coalesce(is_entireio, false) and label_k3 in ('やめさせた', '直させた', '確認してから通した')
               order by session_id, tool_call_id""").df()
ss = pd.read_parquet("data/derived/stop_split.parquet", columns=["tool_call_id", "stop_kind"]).sort_values("tool_call_id")
ss = ss.drop_duplicates("tool_call_id")
v = v.merge(ss, on="tool_call_id", how="left")
v["kind"] = v.label_k3.where(v.label_k3 != "やめさせた",
                             v.stop_kind.map({"別の作業に移った": "別の作業に変えさせた"}).fillna("やめさせた"))
print("区分(veto_labels、%):", (v.kind.value_counts(normalize=True) * 100).round(1).to_dict(), len(v), flush=True)
vv = v.merge(calls[["tool_call_id", "session_id", "idx", "rs", "re"]], on=["tool_call_id", "session_id"], how="left")
vv = vv[vv.idx.notna() & vv.rs.notna()].copy()
vv["grp"] = vv.act.map(group)
vv["heavy"] = vv.grp.isin(HEAVY_GROUPS)
vv["edit"] = vv.act.eq("file_edit")
vv["p"], vv["q"] = vv.rs.astype(int), vv.re.astype(int)
print("呼び出しに結びついた:", (vv.kind.value_counts(normalize=True) * 100).round(1).to_dict(), len(vv), flush=True)
agg = (vv.sort_values(["session_id", "p", "tool_call_id"])
       .groupby(["session_id", "p"])
       .agg(q=("q", "max"), nk=("kind", "nunique"), kind=("kind", "first"), heavy=("heavy", "any"), edit=("edit", "any"),
            stop_tcid=("tool_call_id", "first"), reason=("reason_text", "first"))
       .reset_index())
print(f"場面 {len(agg)}、区分の混ざった場面(除く){int((agg.nk > 1).sum())}", flush=True)
agg = agg[agg.nk == 1].copy()
agg["actg"] = np.where(agg.heavy, "重い", np.where(agg.edit, "ファイル編集", "その他"))
SC = agg[["session_id", "p", "q", "kind"]].copy()
SC["g"] = 1
G["SC"] = SC
exec(compile(partB, SRC, "exec"), G)
S, cmp = G["S"], G["cmp"]
S = S.merge(agg[["session_id", "p", "actg", "stop_tcid", "reason"]].assign(g=1), on=["session_id", "p", "g"], how="left")
S["actg"] = S.actg.fillna("対照")
K = 10
KINDS = ["やめさせた", "直させた", "別の作業に変えさせた", "確認してから通した"]
# 区分の組: 4 区分と、label_k3 の「やめさせた」全体(止めたまま + 別の作業に変えさせた)
KSET = {"やめさせた(止めたまま)": ["やめさせた"], "別の作業に変えさせた": ["別の作業に変えさせた"],
        "やめさせた全体(止めたまま+別の作業)": ["やめさせた", "別の作業に変えさせた"], "直させた": ["直させた"],
        "確認してから通した": ["確認してから通した"], "全部の区分": KINDS}
st = S[S.g == 1]
print("場面(区分 × 行為):\n", pd.crosstab(st.kind, st.actg, margins=True), flush=True)
print("窓のある場面の人(区分 × 行為):\n",
      st[st[f"full{K}"]].groupby(["kind", "actg"]).user_id.nunique().unstack(), flush=True)

for m in ["stop", "fail", "rws"]:
    S[f"dd_{m}"] = S[f"{m}_a{K}"] - S[f"{m}_b{K}"]
LAB = {"stop": "また止めた", "fail": "テスト失敗(あり)", "rws": "手戻り(厳しい)", "end": "10 回以内に終わった"}
MIN_PEOPLE = 30


def rows_for(dv, kind, actg, out, min_people=0):
    """1 つの組(区分 × 行為)の比べを out に足す。"""
    dk = dv[dv[f"full{K}"]].copy()
    ppl_w = dk[dk.g == 1].user_id.nunique()
    ppl_all = dv[dv.g == 1].user_id.nunique()
    base = dict(区分=kind, 行為=actg, 場面_止めた_全部=int((dv.g == 1).sum()), 人_全部=ppl_all,
                場面_止めた_窓あり=int((dk.g == 1).sum()), 人_窓あり=ppl_w)
    if ppl_w < min_people:
        out.append(dict(base, 結果="-", 比べ="-", 注="件数不足"))
        print(kind, actg, "件数不足", ppl_w, flush=True)
        return
    dk["前"], dk["後"] = np.nan, np.nan
    for m in ["stop", "fail", "rws"]:
        ya, yb = f"{m}_a{K}", f"{m}_b{K}"
        comps = [("素", "one", ya, dk), ("そろえた", "st_u", ya, dk)]
        for comp, stt, y, d in comps:
            r = cmp(d, stt, y)
            push(out, base, LAB[m], comp, r)
        d2 = dk[dk[ya].notna() & dk[yb].notna()].copy()
        d2["前"], d2["後"] = d2[yb], d2[ya]
        push(out, base, LAB[m], "そろえた差の差", cmp(d2, "st_u", f"dd_{m}", extra=["前", "後"]))
    for comp, stt in [("素", "one"), ("そろえた", "st_u")]:
        push(out, base, LAB["end"], comp, cmp(dv, stt, f"end{K}"))


def push(out, base, meas, comp, r):
    if r is None:
        return
    b = r.get("後_対照", np.nan) if comp.endswith("差の差") else r["率_対照"]
    row = dict(base, 結果=meas, 比べ=comp, 場面_止めた=r["場面_止めた"], 場面_対照=r["場面_対照"], 人=r["人"], 層=r["層"],
               率_止めた=r["率_止めた"] * 100, 率_対照=r["率_対照"] * 100,
               前_止めた=r.get("前_止めた", np.nan) * 100, 前_対照=r.get("前_対照", np.nan) * 100,
               後_止めた=r.get("後_止めた", np.nan) * 100, 後_対照=r.get("後_対照", np.nan) * 100,
               差=r["差"] * 100, lo=r["lo"] * 100, hi=r["hi"] * 100, MDE=r["MDE"] * 100, もとの率=b * 100,
               相対MDE=r["MDE"] / b if b and b > 0 else np.nan, 注="")
    out.append(row)
    print(f"{base['区分']}・{base['行為']} {meas} {comp}: 止めた {row['場面_止めた']}(人 {row['人']})"
          f" 差 {row['差']:+.2f} [{row['lo']:+.2f}, {row['hi']:+.2f}] MDE {row['MDE']:.2f}", flush=True)


OUT = []
G["rng"] = np.random.default_rng(0)
CT = S[S.g == 0]
for kn, ks in KSET.items():
    rows_for(pd.concat([S[(S.g == 1) & S.kind.isin(ks)], CT]), kn, "全部", OUT)
for kn, ks in KSET.items():
    for actg in ["重い", "ファイル編集", "その他"]:
        sel = (S.g == 1) & (S.actg == actg) & S.kind.isin(ks)
        rows_for(pd.concat([S[sel], CT]), kn, actg, OUT, min_people=MIN_PEOPLE)
R = pd.DataFrame(OUT)
R.to_csv("data/derived/within_session_by_kind.csv", index=False)


# ---------------- 区分の間の差(同じ人の重み) ----------------
def contrast(d, y, stratum, kinds, B=2000):
    """区分ごとのそろえた差を同じ人の重みで出し、kinds[0] − kinds[i] の差と区間。"""
    d = d[d[y].notna()]
    parts = []
    for kd in kinds:
        dd = d[(d.g == 0) | d.kind.isin(KSET[kd])]
        a = dd.groupby(["user_id", stratum, "g"])[y].agg(["size", "sum"]).reset_index()
        both = a.groupby(stratum).g.nunique()
        a = a[a[stratum].isin(both[both == 2].index)].copy()
        a["si"] = pd.factorize(a[stratum])[0]
        parts.append(a)
    # 人の和集合(対照だけの人も重みを引く。cmp と同じく人を単位)
    users = np.sort(pd.concat([a_.user_id.astype(str) for a_ in parts]).unique())
    uix = {u: i for i, u in enumerate(users)}
    for a_ in parts:
        a_["ui"] = a_.user_id.astype(str).map(uix).astype(int)
    nU = len(users)

    def est(a, w):
        ww = w[a.ui.to_numpy(int)]
        si = a.si.to_numpy()
        res = []
        for kk in (1, 0):
            m = a.g.to_numpy() == kk
            res.append(np.bincount(si[m], weights=(a["size"].to_numpy(float) * ww)[m], minlength=si.max() + 1))
            res.append(np.bincount(si[m], weights=(a["sum"].to_numpy(float) * ww)[m], minlength=si.max() + 1))
        n1, s1, n0, s0 = res
        ok = (n1 > 0) & (n0 > 0)
        if not ok.any():
            return np.nan
        wt = n1[ok] * n0[ok] / (n1[ok] + n0[ok])
        return ((s1[ok] / n1[ok] - s0[ok] / n0[ok]) * wt).sum() / wt.sum()

    pt = [est(a, np.ones(nU)) for a in parts]
    bs = np.array([[est(a, w) for a in parts] for w in (rng2.multinomial(nU, np.ones(nU) / nU).astype(float) for _ in range(B))])
    out = []
    for i in range(1, len(kinds)):
        dlt = bs[:, 0] - bs[:, i]
        dlt = dlt[~np.isnan(dlt)]
        out.append(dict(差=(pt[0] - pt[i]) * 100, lo=np.percentile(dlt, 2.5) * 100, hi=np.percentile(dlt, 97.5) * 100,
                        MDE=G["K_MDE"] * dlt.std(ddof=1) * 100, 比べる区分=kinds[i], 差_基準の区分=pt[0] * 100, 差_比べる区分=pt[i] * 100))
    return out


rng2 = np.random.default_rng(0)
CR = []
dfull = S[S[f"full{K}"]].copy()
for ref in ["直させた"]:
    kinds = [ref] + [x for x in KSET if x not in (ref, "全部の区分")]
    for m in ["stop", "fail", "rws"]:
        for comp, y, d in [("そろえた", f"{m}_a{K}", dfull), ("そろえた差の差", f"dd_{m}", dfull[dfull[f"{m}_a{K}"].notna() & dfull[f"{m}_b{K}"].notna()])]:
            for r in contrast(d, y, "st_u", kinds):
                CR.append(dict(基準の区分=ref, 結果=LAB[m], 比べ=comp, **r))
                print(f"{ref} − {r['比べる区分']} {LAB[m]} {comp}: {r['差']:+.2f} [{r['lo']:+.2f}, {r['hi']:+.2f}]", flush=True)
    for r in contrast(S, f"end{K}", "st_u", kinds):
        CR.append(dict(基準の区分=ref, 結果=LAB["end"], 比べ="そろえた", **r))
        print(f"{ref} − {r['比べる区分']} 10 回以内に終わった: {r['差']:+.2f} [{r['lo']:+.2f}, {r['hi']:+.2f}]", flush=True)
pd.DataFrame(CR).to_csv("data/derived/within_session_by_kind_contrast.csv", index=False)

pd.set_option("display.width", 250)
pd.set_option("display.max_rows", 500)
print(R[R.行為 == "全部"].round(2).to_string(index=False))
print(R[R.行為 != "全部"][["区分", "行為", "結果", "比べ", "人_窓あり", "人", "差", "lo", "hi", "MDE", "注"]].round(2).to_string(index=False))
print(pd.DataFrame(CR).round(2).to_string(index=False))

# ---------------- 例(区分が後の並びと合うか) ----------------
AUD = "data/derived/audit_samples/within_session_by_kind_2026-12-07.csv"
cidx = calls.set_index(["session_id", "idx"])
arows = []
for kind in KINDS:
    cand = S[(S.g == 1) & (S.kind == kind)].sort_values("stop_tcid")
    for r in cand.sample(5, random_state=0).itertuples():
        nxt = calls[(calls.session_id == r.session_id) & (calls.idx > r.q) & (calls.idx <= r.q + K)]
        stopped = calls[(calls.session_id == r.session_id) & (calls.idx >= r.p) & (calls.idx <= r.q)]
        arows.append(dict(区分=kind, 行為=r.actg, tool_call_id=r.stop_tcid, session_id=r.session_id, p=r.p, q=r.q,
                          止めた呼び出し=" | ".join(f"{a}:{fp}" for a, fp in zip(stopped.action, stopped.file_path.fillna(""))),
                          理由=str(r.reason or "")[:300],
                          後の10回=" | ".join(f"{a}/{o}:{str(fp or '')[-40:]}" for a, o, fp in zip(nxt.action, nxt.outcome, nxt.file_path)),
                          また止めた=r.stop_a10, 書き直し=r.rws_a10, 終わった=r.end10))
aud = pd.DataFrame(arows)
# 読んだ判断(2026-12-07): 区分が、止めた後の 10 回の並びと理由の文に合うか(合う / 合わない / 不明)
_O, _X, _U = "合う", "合わない", "不明"
JUDGED = {
    "toolu_017BgCCycjXK7PUP1mLkXdQG": (_X, "やめさせた: 「簡単な質問だった」で subagent を止めたが、後の 10 回で subagent・web を通して計画を書いた(3 往復の窓の外か)"),
    "toolu_01VBZg3R4QmJJUnELTWNJDJS": (_O, "やめさせた: テストの実行を止め出力を貼った。後は読み取りだけ"),
    "toolu_011C67YGSeo51xPPYYieFaN2": (_X, "やめさせた: 3 つの編集を止めて質問。後の 3 回で同じ 3 ファイルの編集を通した(確認してから通した に近い)"),
    "toolu_01LwMKXCNJeGTeas75qmRoQx": (_O, "やめさせた: 実行を止めて別の質問。セッションはそこで終わる"),
    "toolu_01QTG6pbLfWZNx71toxLwRNc": (_O, "やめさせた: subagent を止めて質問。セッションはそこで終わる"),
    "toolu_018cVPdgdh948SXz5W8JFC52": (_O, "直させた: 「違う、RayClient を見て try/except に」→ 同じファイルを直した(書き直しの印 1)"),
    "toolu_01FtAKv4KXEWqtspU4KxzTEM": (_O, "直させた: README の誤りの指摘 → README・.env.example を直した"),
    "toolu_01HdbQK9sZ1DuaH5dW8xK8sA": (_U, "直させた: push を止めた理由が「ls」。後に commit・push を通した(何を直させたか読めない)"),
    "toolu_01H3dMER66kh8UwxMhgusub2": (_U, "直させた: 理由が「Continue」。後に同じファイルの編集を通した(確認してから通した に近い)"),
    "toolu_015i14voCVqUHhSouFjs7Ktx": (_O, "直させた: テストを止めて「新しい driver に替えて」→ 調べて依存を入れた"),
    "toolu_01DnEhyzQrHrZGNXzxFJeHA1": (_O, "別の作業: 画像の読み取りを止め、xlsx の分析を頼んだ → 別の作業"),
    "toolu_018Nmh7AWHuMiSAjWLm6qkCU": (_O, "別の作業: gradle.properties の編集を止め「pipeline に env を」→ workflow を編集(直させた とも読める)"),
    "toolu_01Xz1RSMw6VRKitwSLyRFAMC": (_O, "別の作業: 「要らない、cn だけ直せば」→ push"),
    "toolu_0168Tzn3D1wtS6TEwyJYC2on": (_O, "別の作業: subagent を止めて URL を渡した → web で読み、タスクを作った"),
    "toolu_01AhxySaVPTydBCTv9PMrgu7": (_O, "別の作業: 「ポーリングしてる?」と聞いた → git を見てテストを編集"),
    "toolu_0121BeFc36dSav4bQDAiwUVe": (_O, "確認してから通した: 「待って、push しないで」→ commit を通した"),
    "toolu_015eq2ZZ4guCmyhLTM7oEhUg": (_O, "確認してから通した: 「../commands に何がある?」→ delete を通した"),
    "toolu_01NBdLMa1iGrG6o4LpiE15Zx": (_O, "確認してから通した: 「PR で issue も閉じて」→ 実行・push・PR(指示つき)"),
    "toolu_01FV7qtzjYHT3n9etVwo4kwT": (_O, "確認してから通した: 「continue」→ gh の書き込みを通した"),
    "toolu_01XRmNZKYVcB4D2DrMMg8UJK": (_O, "確認してから通した: 「continue」→ 実行・push を通した"),
}
aud["読み"] = aud.tool_call_id.map(lambda x: JUDGED.get(x, ("", ""))[0])
aud["注"] = aud.tool_call_id.map(lambda x: JUDGED.get(x, ("", ""))[1])
aud.to_csv(AUD, index=False)
print(aud.to_string(index=False))
