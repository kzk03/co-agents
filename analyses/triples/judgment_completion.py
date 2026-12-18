"""S3(docs/plan/2026-12-13_triples/plan.md): 言葉・差・その後で、判断が「何を → 何に・どこまで」まで決まるか。

なぜ
  規則の形の言葉は理由文の 16.0%(主張 177)。言葉だけでは判断の形にならない止めが多い。
  却下案と通った案の差(S1)と、その後どうなったか(S2)を足すと、判断として決まる止めがどれだけ増えるかを測る。
  ユーザーの指摘(2026-12-13「理由は判断につながるものではないのか?」)を受け、質問・情報・許可も外さず、
  理由文を役割で分けて見る。

定義(すべて決まった規則。人や LLM の判定は使わない)
  理由文の役割(上から順に当てる):
    許可・続行   … 短い(5 語以下)同意・続行(ok / yes / continue / go ahead / 進めて 等)
    中身を言う   … 指示の語(don't / never / instead / use / switch / only / just / remove / add / keep / skip /
                   revert / rename / move / should / must / we need / i want / ではなく / 使って / して 等)を含む
    理解を求める … 疑問(? で終わる・why/what/how/is/are/does/can you explain で始まる・なぜ/なんで/何/どう)
    根拠を言う   … 上のどれでもない(事実・状況を述べる)
    空           … 理由文なし
  何を(対象): 言葉 = 理由文に「コードらしい語」(記号・数字・camelCase を含む語、バッククォート、
               または却下案/通った案の要素の名前)がある / 差 = 消えた要素(P/S/F/I/D)がある
  何に(代わり): 言葉 = 代わりを示す語(use / switch to / instead of / rather than / replace / change to / に変え / を使)
               がある / 差 = 足された要素がある、または既存ラベルが「やめさせた」(代わり = やめる)
  どこまで(範囲): 言葉 = 範囲の語(never / always / from now / in this repo / いつも / 必ず → プロジェクト、
               now / yet / first / for now / まだ / 先に / 一旦 → その場)/ その後 = S2 の範囲が決まった(決められない以外)
  判断が決まった = 何を・何に・どこまでの 3 つがすべて決まる。
  情報の段階: 言葉だけ → 言葉 + 差 → 言葉 + 差 + その後。
  対象は理由文の役割を問わず、重複を除いた止めのうち、通った案のあるもの(差が測れるもの)。
  区間は人を単位の bootstrap 2,000 回・seed 0。

出力
  data/derived/triples_completion.parquet
  data/derived/audit_samples/triples_completion_{done,notdone}.tsv   読む用(決まった 20・決まらない 20)

再現手順
  docker compose run --rm -T app python analyses/triples/judgment_completion.py   (S1・S2 の後、約 30 秒)
"""
import re

import numpy as np
import pandas as pd

OUT = "data/derived"
MAIN = ("P:", "S:", "F:", "I:", "D:")
PERMIT = re.compile(r"(?i)^\s*(ok(ay)?|yes|yep|y|sure|continue|go ahead|proceed|please (go ahead|continue|proceed)|"
                    r"lgtm|done|go|do it|carry on|keep going|はい|ok\s*進めて|進めて|続けて|お願いします|いいよ)[\s.!。]*$")
DIRECT = re.compile(r"(?i)\b(don'?t|do not|never|instead|use|switch|only|just|remove|add|keep|skip|revert|rename|move|"
                    r"should|must|stop|wait|rather|change|replace|put|let'?s|we need|i want|no\b|not\b|avoid|undo)"
                    r"|ではなく|使って|使わ|して|しないで|やめ|戻して|変えて|消して|追加|削除")
QUESTION = re.compile(r"(?i)[?？]\s*$|^\s*(why|what|how|is|are|does|do you|did|can you explain|explain|where|which|"
                      r"isn'?t|aren'?t|should we)\b|なぜ|なんで|何|どう|ですか|ますか")
CODE = re.compile(r"`[^`]+`|\b[\w-]*[_./@\d][\w./@-]*\b|\b[a-z]+[A-Z]\w*\b")
ALT = re.compile(r"(?i)\b(use|switch to|instead of|instead|rather than|replace|change (it )?to|go with|prefer)\b|に変え|を使|にして")
SCOPE_P = re.compile(r"(?i)\b(never|always|from now on|in this (repo|project)|every time|ever)\b|いつも|必ず|今後|毎回")
SCOPE_N = re.compile(r"(?i)\b(now|yet|first|for now|right now|later|this time)\b|まだ|先に|一旦|今は|まず")


def role(x):
    x = (x or "").strip()
    if not x:
        return "空"
    if len(x.split()) <= 5 and PERMIT.search(x):
        return "許可・続行"
    if DIRECT.search(x):
        return "中身を言う"
    if QUESTION.search(x):
        return "理解を求める"
    return "根拠を言う"


t = pd.read_parquet(f"{OUT}/triples.parquet")
e = pd.read_parquet(f"{OUT}/triples_elements.parquet")
t = pd.concat([t, e[["removed", "added", "diff_kind"]]], axis=1)
a = pd.read_parquet(f"{OUT}/triples_after.parquet")
# veto_labels に同じ (session_id, tool_call_id) が 18 組 2 行ずつある(S0 から持ち越し)。止めの内容は同じなので 1 行に寄せる
a["used_before"] = a.used_before_removed.map(len).gt(0) | a.pre_removed.fillna(0).gt(0)
a = a.drop_duplicates(["session_id", "tool_call_id"])[["session_id", "tool_call_id", "scope_removed", "used_before"]]
n_before = len(t)
t = t.drop_duplicates(["session_id", "tool_call_id"])
print(f"重複キーを寄せた: {n_before} → {len(t)}")
d = t[t.has_acc & ~t.dup].merge(a, on=["session_id", "tool_call_id"], how="left", validate="one_to_one")
d["reason"] = d.norm_reason.where(d.has_reason, "")
d["role"] = d.reason.map(role)


def names(r):
    txt = r.reason.lower()
    if CODE.search(r.reason):
        return True
    for el in list(r.removed) + list(r.added):
        nm = el.split(":", 1)[1].split()[-1].lower().strip("-")
        if len(nm) >= 3 and nm in txt:
            return True
    return False


d["what_w"] = d.apply(names, axis=1) & (d.role != "空")
d["what_d"] = d.removed.map(lambda L: any(x.startswith(MAIN) for x in L))
d["to_w"] = d.reason.str.contains(ALT, regex=True)
d["to_d"] = d.added.map(lambda L: any(x.startswith(MAIN) for x in L)) | (d.label_k3 == "やめさせた")
d["scope_w"] = d.reason.str.contains(SCOPE_P, regex=True) | d.reason.str.contains(SCOPE_N, regex=True)
# S2 の結果(2026-12-13): 消えた要素は平均すると止める前と同じ割合で戻ってくる。「プロジェクト」「セッション中」と出たものの
# 多くは要素がもともとまれなだけ。そこで「その後」で範囲が決まったとするのは、その場だけ(後で出て通った)と、
# **止める前に使われていた要素が、後で通らなくなった**ものだけにする。
d["scope_a"] = (d.scope_removed == "その場だけ") | (d.scope_removed.isin(["セッション中", "プロジェクト"]) & d.used_before.fillna(False))
d["L1"] = d.what_w & d.to_w & d.scope_w
d["L2"] = (d.what_w | d.what_d) & (d.to_w | d.to_d) & d.scope_w
d["L3"] = (d.what_w | d.what_d) & (d.to_w | d.to_d) & (d.scope_w | d.scope_a)
d["L2b"] = (d.what_w | d.what_d) & (d.to_w | d.to_d)   # 何を・何に まで(範囲は問わない)
d["L1b"] = d.what_w & d.to_w
d.drop(columns=["removed", "added"]).to_parquet(f"{OUT}/triples_completion.parquet", index=False)

rng = np.random.default_rng(0)


def ci(df, col, B=2000):
    us = df.user_id.unique()
    G = {u: df[df.user_id == u][col].values for u in us}
    v = [np.concatenate([G[u] for u in rng.choice(us, len(us))]).mean() for _ in range(B)]
    return f"{df[col].mean()*100:.1f}% [{np.percentile(v,2.5)*100:.1f}, {np.percentile(v,97.5)*100:.1f}]"


print(f"対象(通った案あり・重複除く) {len(d)}・人 {d.user_id.nunique()}")
print("\n== 理由文の役割 ==")
print(pd.crosstab(d.role, d.kind, margins=True).to_string())
print("\n== 役割 × 既存ラベル(その後どう決着したか)==")
print((pd.crosstab(d.role, d.label_k3, normalize="index") * 100).round(1).to_string())

print("\n== 判断が決まった割合(情報の段階ごと)==")
print("  何を・何に まで:  言葉だけ", ci(d, "L1b"), "→ 言葉 + 差", ci(d, "L2b"))
print("  何を・何に・どこまで: 言葉だけ", ci(d, "L1"), "→ 言葉 + 差", ci(d, "L2"), "→ 言葉 + 差 + その後", ci(d, "L3"))
print("\n== 役割ごと(何を・何に・どこまで)==")
g = d.groupby("role").agg(件数=("L1", "size"), 言葉だけ=("L1", "mean"), 言葉と差=("L2", "mean"),
                          その後も=("L3", "mean"), 何を何にまで_言葉=("L1b", "mean"), 何を何にまで_言葉と差=("L2b", "mean"))
print((g.assign(**{c: (g[c] * 100).round(1) for c in g.columns if c != "件数"})).to_string())
print("\n  要素ごと(言葉/差/その後):",
      f"何を {d.what_w.mean():.1%}/{d.what_d.mean():.1%}・何に {d.to_w.mean():.1%}/{d.to_d.mean():.1%}・"
      f"どこまで {d.scope_w.mean():.1%}/その後 {d.scope_a.mean():.1%}")
print("\n  補っていない人だけ:", "言葉だけ", ci(d[~d.補ったuser], "L1"), "→ 言葉+差+その後", ci(d[~d.補ったuser], "L3"))

cols = ["session_id", "kind", "role", "label_k3", "reason", "scope_removed"]
fmt = lambda z: z.assign(reason=z.reason.str[:160], 消えた=z.removed.map(lambda L: " | ".join(L[:5])),  # noqa: E731
                         足された=z.added.map(lambda L: " | ".join(L[:5])), 判定="")
fmt(d[d.L3].sample(20, random_state=0))[cols + ["消えた", "足された", "判定"]].to_csv(
    f"{OUT}/audit_samples/triples_completion_done.tsv", sep="\t", index=False)
fmt(d[~d.L3].sample(20, random_state=0))[cols + ["消えた", "足された", "判定"]].to_csv(
    f"{OUT}/audit_samples/triples_completion_notdone.tsv", sep="\t", index=False)
print(f"\n{OUT}/triples_completion.parquet・読む用(決まった 20・決まらない 20)")
