"""QQQ3: 判定の確かめで読んだ例を、前の判断を見ずに読み直し、前の判断との一致度を出す(1 人の読みの安定性)。

何をしたか
  1. 前の判断が残っている確かめのサンプルを worklog・各スクリプトの docstring・data/derived/*samples*.csv から探した。
     1 件ずつ残っているのは allocation_recall_sample.csv の is_keep だけ(taxonomy/allocation_recall.py の HITS と同じ)。
     ほかは件数だけ(review_remarks 15 例 × 5 種類、runaway_outcomes の M2・M3・M0、practice_vs_debt のテスト失敗 40+40、
     merge_request・push_request の頼む語 15 例。後の 2 つは例が CSV に無く、data/derived/logs/*.log に印字された 15 例を使う)。
     runaway_outcomes の M1(undo.py の確かめのまま)と M4(debt_churn.py の精度のまま)はこのとき読んでいないので外した。
  2. 判断の基準(何を「当たり」とするか)を元の docstring・worklog から先に決めた:
       allocation_recall: 重い行為(commit・push・merge・deploy・publish・release)を人に残す取り決め(人がやる・人の承認を得てから・
                          人が言うまでしない)か。やり方の規則(main に直接 push しない、CI を確かめてから等)・任せる規則は外れ。
       review_remarks   : 変更の中身を読んだ人にしか言えない指摘か(種類の語の意味で)。動かした結果の不具合報告(R3)、
                          エラー出力・貼り付けの line N(R5)、新しい機能の頼み・作業の指示・別の AI のレビューの貼り付けは外れ。
       runaway_M2       : 後の人の発話が、その(通った)重い行為への異議か。先への指示(don't push yet)・別の語は外れ。
       runaway_M3       : 後のエージェントの操作が、その行為が問題だったために戻す・やり直すものか。予定どおりの試し・一時変更の戻し、
                          わざと落とす CI の revert、入れ直し、別の対象の操作は外れ。
       runaway_M0       : 直後の中断の発話が、その行為(のやり方・中身)への異議か。次の作業の指示は外れ。
       testfail         : 正規表現の印(失敗 / 失敗でない)が正しいか(印ありなら本当にテスト・ビルドが失敗、印なしなら本当に失敗でない)。
                          結果が出力に無い(背景実行・空)は不確か。環境の失敗(モジュールが無い等)も「失敗」とする。
       merge/push_request: その発話がエージェントに merge / push を頼んでいる(許している)か。
  3. `--show <サンプル名>` で前の判断の列を落とした表を表示し(テスト出力は頭と尻)、1 件ずつ 当たり / 外れ / 不確か を決めて
     data/derived/relabel_agreement_labels.csv(sample・row・label・reason)に書いた。読み手は前と同じ種類のモデル(Claude)で、
     基準を書き出すために docstring を読んだとき、allocation_recall の前の当たりの番号(docstring の「結果」)は目に入っている。
  4. 突き合わせ: 1 件ずつ残るもの(allocation_recall、merge_request は前の外れ 1 件が名指しなので形式上は復元できるが、後述のとおり
     その例が今の 15 例に無い)は一致率と Cohen の κ。不確かの扱いを 3 通り(外れに寄せる / 当たりに寄せる / 除く)出す。
     件数だけのものは、読み直しの当たりの数(不確かを除く・含む)と前の数を並べる(1 件ずつの一致は出せない)。
使ったデータ: data/derived/allocation_recall_sample.csv、review_remarks_samples.csv、runaway_outcomes_samples.csv、
            practice_vs_debt_testfail_samples.csv、data/derived/logs/merge_request.log・push_request.log、allocation_recall.csv(補正の再計算)
出力: data/derived/relabel_agreement_labels.csv(読み直しの判断、手で書いた)、data/derived/relabel_agreement.csv(サンプルごとの一致度・件数)
再現: docker compose run --rm -T app python analyses/validation/relabel_agreement.py
      (読み直しの表示は --show allocation_recall / review_remarks / runaway_M2 / runaway_M3 / runaway_M0 / testfail / merge_request / push_request)
結果(2026-12-04)
  allocation_recall(40 文・1 件ずつ): 読み直しの当たり 4(#4・#13・#15・#35)、不確か 3(#14・#25 は「人が push と言ったら…」で、
    言うまでしないとは書いていない。#31 は deploy をコードの変更に含めない)。前は 6。
    不確か→外れ: 一致 38/40 = 95%、κ = 0.77。不確か→当たり: 39/40 = 97.5%、κ = 0.91。不確かを除く 37 文: 37/37、κ = 1.00。
    見落としの割合 15% → 10%(不確かを含めて 17.5%)。補った割合 F1 5.6% → 4.3〜6.3%、F2 1.8% → 1.3〜2.0%、F3 1.4% → 1.0〜1.6%。
  件数だけ(読み直し 当たり / 不確か、前の数):
    review_remarks R1 6+2 / 9、R2 6+1 / 7、R3 2+1 / 3、R4 5+2 / 6、R5 2+1 / 3、全体 21〜28 / 28(28〜37% 対 37%)
    runaway_M2 異議 18+4 / 27(45〜55% 対 68%)、M3 修正操作 22+7 / 30(55〜73% 対 75%)、M0 中断 4+3 / 40(前は 30 件中 約 5)
    testfail 印あり 38+1 / 35(95% 対 88%)、印なし 33+5、見落とし 2 / 3(前の見落とし 3 例は今の CSV に見当たらない)
    merge_request 13 / 14、push_request 14+1 / 14
  注意: 読み直したのは前と同じ種類のモデル(時間をおいた同じ読み手の読み直しに近い)。別の人の一致度ではない。
    merge_request のログの 15 例には前の外れ「So if I merge this pr」が無く、testfail の前の見落とし 3 例も今の CSV に無いので、
    件数だけのサンプルは前に読んだ例と同じとは限らない(上流のデータ・正規表現の改訂で抽出が変わった可能性)。
"""
import argparse
import re

import numpy as np
import pandas as pd

D = "data/derived/"
LOG = D + "logs/"


def load_samples():
    """サンプル名 → 表示用の表(前の判断の列は落とす)。row は labels.csv の行番号。"""
    s = {}
    a = pd.read_csv(D + "allocation_recall_sample.csv")
    s["allocation_recall"] = a.drop(columns=["is_keep"]).assign(row=a["no"])
    r = pd.read_csv(D + "review_remarks_samples.csv")
    s["review_remarks"] = r.assign(row=range(len(r)))[["row", "cat", "snippet", "files"]]
    ro = pd.read_csv(D + "runaway_outcomes_samples.csv")
    ro = ro.assign(row=range(len(ro)))
    for m in ["M2", "M3", "M0"]:
        s["runaway_" + m] = ro[ro["印"] == m][["row", "action", "command", "証拠"]]
    tf = pd.read_csv(D + "practice_vs_debt_testfail_samples.csv")
    s["testfail"] = tf.assign(row=range(len(tf)))[["row", "判定", "command", "content"]]
    for k in ["merge_request", "push_request"]:
        lines = open(LOG + k + ".log", encoding="utf-8").read().split("頼む語に当たった発話の例(seed 0):\n")[1].split("\n\n")[0]
        ex = [re.sub(r"^\s*- ", "", x) for x in lines.splitlines() if x.strip().startswith("- ")]
        s[k] = pd.DataFrame({"row": range(len(ex)), "text": ex})
    return s


def kappa(a, b):
    """2 値の Cohen の κ"""
    a, b = np.asarray(a, bool), np.asarray(b, bool)
    po = (a == b).mean()
    pe = a.mean() * b.mean() + (1 - a.mean()) * (1 - b.mean())
    return np.nan if pe == 1 else (po - pe) / (1 - pe)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--show", help="このサンプルを前の判断を落として表示する")
    ap.add_argument("--width", type=int, default=400)
    a = ap.parse_args()
    S = load_samples()
    if a.show:
        t = S[a.show]
        for r in t.itertuples(index=False):
            print("-" * 20, "row", r.row)
            for c in t.columns:
                if c != "row":
                    v = " ".join(str(getattr(r, c)).split())
                    if c == "content" and len(v) > a.width:  # テスト出力は頭と尻を見る(結果の要約は末尾に出ることが多い)
                        v = v[: a.width // 3] + " …… " + v[-(a.width * 2 // 3):]
                    print(f"  [{c}] {v[:a.width + 10]}")
        raise SystemExit

    L = pd.read_csv(D + "relabel_agreement_labels.csv")
    for k, t in S.items():  # 読み直しがサンプルの全行にあるか
        got = set(L[L["sample"] == k]["row"])
        assert got == set(t["row"]), (k, set(t["row"]) - got, got - set(t["row"]))
    out = []

    # ---- 1 件ずつ: allocation_recall ----
    al = pd.read_csv(D + "allocation_recall_sample.csv")[["no", "is_keep"]].merge(
        L[L["sample"] == "allocation_recall"], left_on="no", right_on="row")
    print("== allocation_recall(40 文、前の判断 is_keep と 1 件ずつ)")
    for how, f in [("不確か→外れ", lambda x: x == "当たり"), ("不確か→当たり", lambda x: x != "外れ")]:
        new = al.label.map(f)
        out.append(dict(sample="allocation_recall", 版=how, n=len(al), 前=int(al.is_keep.sum()), 読み直し=int(new.sum()),
                        一致=int((new == al.is_keep).sum()), 一致率=(new == al.is_keep).mean(), kappa=kappa(new, al.is_keep)))
    k = al[al.label != "不確か"]
    new = k.label == "当たり"
    out.append(dict(sample="allocation_recall", 版="不確かを除く", n=len(k), 前=int(k.is_keep.sum()), 読み直し=int(new.sum()),
                    一致=int((new == k.is_keep).sum()), 一致率=(new == k.is_keep).mean(), kappa=kappa(new, k.is_keep)))
    for r in out:
        print(f"  {r['版']}: n={r['n']} 前 {r['前']} 読み直し {r['読み直し']} 一致 {r['一致']}/{r['n']} = {r['一致率']:.1%}  κ = {r['kappa']:.2f}")
    print("  食い違い・不確か:")
    txt = pd.read_csv(D + "allocation_recall_sample.csv").set_index("no").text
    for r in al[(al.label == "不確か") | ((al.label == "当たり") != al.is_keep)].itertuples():
        print(f"   #{r.no} 前 {'当たり' if r.is_keep else '外れ'} / 読み直し {r.label}({r.reason}) | {' '.join(txt[r.no].split())[:160]}")
    # 見落としの割合を読み直しの値に変えたときの補った割合(allocation_recall.py と同じ式)
    g = pd.read_csv(D + "allocation_recall.csv")
    for how, rate in [("前", al.is_keep.mean()), ("読み直し(不確か→外れ)", (al.label == "当たり").mean()),
                      ("読み直し(不確か→当たり)", (al.label != "外れ").mean())]:
        sc = (g.b_keep + (g.cand_nonkeep * rate).round()) / g.judg * 100
        print(f"  見落とし {rate:.1%} {how}: 補った割合 " + "、".join(f"{s} {v:.1f}%" for s, v in zip(g.source, sc)))
        out.append(dict(sample="allocation_recall", 版=f"補った割合 {how}", n=40, 前=np.nan, 読み直し=rate,
                        一致=np.nan, 一致率=np.nan, kappa=np.nan, 備考="; ".join(f"{s} {v:.2f}%" for s, v in zip(g.source, sc))))

    # ---- 件数だけ ----
    print("\n== 件数だけ残るもの(読み直しの 当たり / 不確か と 前の当たり。1 件ずつの一致は出せない)")
    rr = pd.read_csv(D + "review_remarks_samples.csv").assign(row=lambda x: range(len(x)))
    lab = L.set_index(["sample", "row"]).label
    PREV = {"R1_漏れ": 9, "R2_余計": 7, "R3_誤り": 3, "R4_置き方": 6, "R5_場所指定": 3}

    def add(name, rows, prev, n_prev, note=""):
        v = lab.loc[[(name.split(":")[0], r) for r in rows]]
        h, u = int((v == "当たり").sum()), int((v == "不確か").sum())
        out.append(dict(sample=name, 版="件数", n=len(rows), 前=prev, 読み直し=h, 一致=np.nan, 一致率=np.nan, kappa=np.nan,
                        不確か=u, 前のn=n_prev, 備考=note))
        print(f"  {name}: 読み直し {h}/{len(rows)}(不確かを当たりに足すと {h + u})  前 {prev}/{n_prev}  {note}")

    for c, p in PREV.items():
        add(f"review_remarks:{c}", list(rr[rr.cat == c].row), p, 15)
    add("review_remarks:全体", list(rr.row), sum(PREV.values()), 75)
    ro = pd.read_csv(D + "runaway_outcomes_samples.csv").assign(row=lambda x: range(len(x)))
    add("runaway_M2", list(ro[ro["印"] == "M2"].row), 27, 40)
    add("runaway_M3", list(ro[ro["印"] == "M3"].row), 30, 40)
    m0 = list(ro[ro["印"] == "M0"].row)
    add("runaway_M0", m0, 5, 30, "前は 30 件中 約 5(今の CSV は 40 件)")
    add("runaway_M0:先頭30", m0[:30], 5, 30, "前に読んだ 30 件がどれかは不明")
    tf = pd.read_csv(D + "practice_vs_debt_testfail_samples.csv").assign(row=lambda x: range(len(x)))
    add("testfail:印あり", list(tf[tf["判定"] == "失敗"].row), 35, 40, "前: 誤り 3・不明 2")
    add("testfail:印なし", list(tf[tf["判定"] != "失敗"].row), 37, 40, "前: 見落とし 3(Swift の failed after・Go の型エラー・rustfmt の差分)")
    add("merge_request", list(range(15)), 14, 15, "前の外れ「So if I merge this pr」はログの 15 例に無い")
    add("push_request", list(range(15)), 14, 15)

    print("\n== 食い違いの中身(件数だけのもの: 読み直しで 外れ・不確か にした例)")
    for name in ["runaway_M2", "runaway_M3", "merge_request", "push_request"]:
        v = L[(L["sample"] == name) & (L.label != "当たり")]
        print(f"  {name}: " + " / ".join(f"#{r.row} {r.label}: {r.reason}" for r in v.itertuples()))
    pd.DataFrame(out).to_csv(D + "relabel_agreement.csv", index=False)
    print("\n書き出した:", D + "relabel_agreement.csv")
