"""S1(docs/plan/2026-12-13_triples/plan.md): 却下案と通った案の「差の要素」を取り出す。

なぜ
  言葉だけでは判断の形にならない止め(「no githubcli」「use bun」、質問の形)を、
  却下案と通った案の **差** で「何を → 何に」まで決めるための材料。S2(その後)・S3(言葉との対応)が使う。

定義
  コマンド: lib/actions の skeleton(引用符の中を Q に、heredoc を除く)と SPLIT で区切りに分け、
    各区切りの先頭の環境変数・ラッパー(sudo/env 等)・cd を飛ばしたあと、要素を作る:
      P:<プログラム>            例 P:pnpm
      S:<プログラム> <サブコマンド>  例 S:git push
      F:<プログラム> <フラグ>       例 F:git --force(=値 は落とす)
      T:<対象>                    フラグでもサブコマンドでもない引数(パス・ブランチ名など)。
                                  数字だけ・Q(引用符の中)・1 文字のものは落とす
    出力の整形だけの区切り(head/tail/grep/wc/sort/jq/cat/echo/less/tee/2>&1 等)は要素にしない。
  編集: 却下案と通った案の書き換え後の文字列から識別子(英字で始まる 3 文字以上、. / - @ を含んでよい)を取り、
      **普通の英単語は落とす**(記号・数字・camelCase を含むか、import 行に出た語だけ残す)。I:<識別子> とする。
  2026-12-13 直し: 1 回目に 20 件読んで、行の継続(\ + 改行)で 1 本のコマンドが割れる・for/do/done などの予約語や
      コメント行をプログラム扱いする・編集の差に英単語が大量に混ざる、の 3 つが見つかったので直した。対象のファイルが変わったら D:<ファイル名>(却下)→ D:<ファイル名>(通った)も要素にする。
  消えた要素 = 却下案にあって通った案に無い。足された要素 = その逆。
  **付随の差だけ**: 消えた・足された要素が無いのに文字列は違う(数・引用符の中・整形だけの違い)。
  **要素の差なし**: 文字列も同じ(そのまま通した)。

使ったデータ
  data/derived/triples.parquet(S0)

出力
  data/derived/triples_elements.parquet   止め 1 件 = 1 行。removed / added(リスト)・diff_kind
  data/derived/audit_samples/triples_elements.tsv   読む用 20 件(要素の差がある組)

再現手順
  docker compose run --rm -T app python analyses/triples/diff_elements.py   (約 30 秒)
"""
import sys

import pandas as pd

sys.path.insert(0, "analyses/triples")
from elements import cmd_elements, edit_elements  # noqa: E402

OUT = "data/derived"
t = pd.read_parquet(f"{OUT}/triples.parquet")
rows = []
for r in t.itertuples():
    if r.kind == "command":
        a, b = cmd_elements(r.rej_cmd), cmd_elements(r.acc_cmd)
        same = isinstance(r.rej_cmd, str) and r.rej_cmd == r.acc_cmd
    else:
        a, b = edit_elements(r.rej_path, r.rej_new), edit_elements(r.acc_path, r.acc_new)
        same = isinstance(r.rej_new, str) and r.rej_new == r.acc_new and r.rej_path == r.acc_path
    if not r.has_acc:
        kind = "通った案なし"
        rem, add = sorted(a), []
    else:
        rem, add = sorted(a - b), sorted(b - a)
        kind = "要素の差あり" if (rem or add) else ("要素の差なし" if same else "付随の差だけ")
    rows.append({"removed": rem, "added": add, "diff_kind": kind, "n_removed": len(rem), "n_added": len(add)})
e = pd.concat([t[["session_id", "tool_call_id", "user_id", "repo_id", "ts", "kind", "label_k3", "has_reason",
                  "rule_form", "dup", "triple", "norm_reason"]].reset_index(drop=True), pd.DataFrame(rows)], axis=1)
assert len(e) == len(t)
e.to_parquet(f"{OUT}/triples_elements.parquet", index=False)

print("== 差の種類(通った案のある止め)==")
print(pd.crosstab(e.diff_kind, e.kind, margins=True).to_string())
x = e[e.diff_kind == "要素の差あり"]
print(f"\n要素の差あり: 消えた要素の数 中央 {x.n_removed.median():.0f}・足された 中央 {x.n_added.median():.0f}")
for k in ["command", "file_edit"]:
    y = x[x.kind == k]
    pref = pd.Series([z[:2] for L in y.removed for z in L]).value_counts()
    print(f"  {k} の消えた要素の種類: {pref.to_dict()}")

a = x[x.triple & ~x.dup].sample(20, random_state=0)
cut = lambda L: " | ".join(L[:8]) + (" …" if len(L) > 8 else "")  # noqa: E731
pd.DataFrame({"session_id": a.session_id, "kind": a.kind, "理由文": a.norm_reason.str[:160],
              "消えた要素": a.removed.map(cut), "足された要素": a.added.map(cut),
              "判定1(要素が実際の変化を正しく表すか)": "", "判定2(理由文が判断のとき、その中身を含むか)": ""}).to_csv(
    f"{OUT}/audit_samples/triples_elements.tsv", sep="\t", index=False)
print(f"\n{OUT}/triples_elements.parquet・読む用 20 件")
