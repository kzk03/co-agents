"""中断の編集の対で、比べる相手つきの評価(2026-12-14 夜、B)。主張 199 に区間と相手をつける。

標本と参照
  interrupt_edits.parquet の同じファイル・差あり 515 から、主張 199 で読んだ 40 件のセッション(hit・miss の tsv)を除き、
  seed 2 で 40 件(audit_samples/interrupt_edits_eval_ids.tsv、人 31)。読む用の一覧は interrupt_edits_eval_read.txt(要素は 60 で切った)。
  Claude が発話と差の要素を読み、発話が名前か意味で指している差の要素(REF)を、方法の出力を見る前に書いた。
方法・指標は edit_anchor_eval.py と同じ(言葉だけ・差だけ・突き合わせ 段 1・2 / 2b / 2c、精度・再現率・空振り・対の精度)。

再現手順
  docker compose run --rm -T app python analyses/triples_edit/interrupt_edits.py
  docker compose run --rm -T app python analyses/triples_edit/interrupt_edits_eval.py
"""

import re
import sys

import numpy as np
import pandas as pd

sys.path.insert(0, "analyses/triples_edit")
from edit_anchor import STOP, match  # noqa: E402

REF = {
    0: ["I:etc/profile.d", "I:etc/profile.d/sandcastle-path.sh", "I:profile_d"], 1: [], 2: [], 3: ["I:code-review", "I:security-review"],
    4: ["I:io_uring"],
    5: ["I:remark-parse", "I:remark-stringify", "I:remark-gfm", "I:remark-frontmatter", "I:remark-redactable",
        "I:prose-in-html-markdown-in-cssdoc_comment", "I:docs/guide/getting-started.md", "I:agent-command", "I:codeBlocks", "I:docs/api/css/"],
    6: ["I:cargo-audit@0.22.1", "I:cargo-machete@0.9.1"], 7: [], 8: [], 9: [],
    10: ["I:self._coordinator", "I:self._coordinator_group", "I:coordinator_resources"], 11: [],
    12: ["I:FontStyle.Italic", "I:fontStyle", "I:colors.share", "I:R.string.share"], 13: [],
    14: ["I:i18n.config.json", "I:Intl.PluralRules", "I:verbatim.allow", "I:Per-space"], 15: [], 16: ["I:Bun.serve"], 17: [],
    18: ["I:github.com/dexidp/dex/api/v2", "I:github.com/dexidp/dex/server", "I:github.com/dexidp/dex/storage",
         "I:github.com/dexidp/dex/storage/sql"], 19: [], 20: [], 21: [], 22: ["I:asyncio.gather"], 23: [], 24: [],
    25: ["I:getWorkspaceContext", "I:get_context", "I:SessionStart", "I:load-context"],
    26: [], 27: ["I:DAYTONA_API_KEY", "I:env_vars", "I:forwarded_env_vars"], 28: ["I:docs/"],
    29: ["I:year_month", "I:yearMonth", "I:getCurrentYearMonth", "I:maybeResetSeason", "I:reset_leaderboard_for_season"],
    30: ["I:env_arg", "I:env_args"], 31: [], 32: ["I:minSize", "I:DIFF_TEXT_MIN_SIZE", "I:defaultSize", "I:DIFF_TEXT_DEFAULT_SIZE"],
    33: [], 34: [], 35: [], 36: [], 37: [], 38: ["I:ServerSentEventGenerator", "I:SseEvent"], 39: [],
}

x = pd.read_parquet("data/derived/interrupt_edits.parquet")
d = x[x.same_file & x.has_diff].reset_index(drop=True)
h = pd.read_csv("data/derived/audit_samples/interrupt_edits_hit.tsv", sep="\t")
m = pd.read_csv("data/derived/audit_samples/interrupt_edits_miss.tsv", sep="\t")
z = d[~d.session_id.isin(set(h.session_id) | set(m.session_id))].sample(40, random_state=2).reset_index(drop=True)
ids = pd.read_csv("data/derived/audit_samples/interrupt_edits_eval_ids.tsv", sep="\t", index_col=0)
assert (ids.tool_call_id.values == z.tool_call_id.values).all()
for i, r in z.iterrows():
    miss = set(REF[i]) - set(r.removed) - set(r.added)
    assert not miss, (i, miss)


def nparts(v):
    raw = v[2:].strip().rstrip("/").lower()
    out = {raw, raw.split("/")[-1]}
    if "." in raw:
        out.add(raw.rsplit(".", 1)[0])
    out |= {p for p in re.split(r"[-_./=:@]+", raw) if len(p) >= 4 and not p.isdigit() and p not in STOP}
    return {x for x in out if len(x) >= 3}


def words_only(txt):
    t = str(txt)
    toks = set(re.findall(r"`([^`\n]{2,80})`", t))
    for w in re.findall(r"[A-Za-z0-9_./@:~-]{3,}", t):
        w = w.strip(".:,")
        if re.search(r"[_./@\d-]", w) or re.search(r"[a-z][A-Z]", w):
            toks.add(w)
    return {x.lower() for x in toks}


rows = []
for i, r in z.iterrows():
    acc = set(REF[i])
    R, A = list(r.removed), list(r.added)
    hit = match(r.reason, R, A)
    outs = {"df": set(R) | set(A),
            "an": {v for k, L in hit.items() if k <= 2 for _, v in L},
            "an2b": {v for k, L in hit.items() if k <= 3 for _, v in L},
            "an2c": {v for k, L in hit.items() for _, v in L}}
    wo = words_only(r.reason)
    acc_names = set().union(*[nparts(v) for v in acc]) if acc else set()
    wo_ok = {w for w in wo if w in acc_names or bool(nparts("X:" + w) & acc_names)}
    row = {"user_id": r.user_id, "cut": max(len(R), len(A)) > 60, "has_ref": bool(acc), "wo_n": len(wo), "wo_ok": len(wo_ok), "wo_hit": bool(wo_ok)}
    for k, S in outs.items():
        row.update({f"{k}_n": len(S), f"{k}_ok": len(S & acc), f"{k}_hit": bool(S & acc)})
    rows.append(row)
e = pd.DataFrame(rows)
e.to_parquet("data/derived/interrupt_edits_eval.parquet", index=False)
rng = np.random.default_rng(0)
us = e.user_id.unique()
IX = {u: np.flatnonzero(e.user_id.values == u) for u in us}
BS = [np.concatenate([IX[u] for u in rng.choice(us, len(us))]) for _ in range(2000)]


def boot(f):
    v = [f(e.iloc[ix]) for ix in BS]
    return f"{f(e):.0%} [{np.nanpercentile(v, 2.5):.0%}, {np.nanpercentile(v, 97.5):.0%}]"


prec = lambda k: (lambda x: x[f"{k}_ok"].sum() / max(x[f"{k}_n"].sum(), 1))  # noqa: E731
rec = lambda k: (lambda x: x[x.has_ref][f"{k}_hit"].mean())                  # noqa: E731
miss = lambda k: (lambda x: (x[~x.has_ref][f"{k}_n"] > 0).mean())            # noqa: E731
pp = lambda k: (lambda x: x[x[f"{k}_n"] > 0][f"{k}_hit"].mean())          # noqa: E731
print(f"標本 40・人 {e.user_id.nunique()}・言葉が差の要素を指す対 {e.has_ref.sum()}(人 {e[e.has_ref].user_id.nunique()})")
for k, lab in [("wo", "言葉だけ"), ("df", "差だけ"), ("an", "突き合わせ(段 1・2)"), ("an2b", "突き合わせ(段 2b まで)"),
               ("an2c", "突き合わせ(段 2c まで)")]:
    print(f"  {lab}: 出力 {int(e[f'{k}_n'].sum())}・精度 {boot(prec(k))}・再現率 {boot(rec(k))}・空振り {boot(miss(k))}"
          f"・対の精度(出した対のうち正しい要素を 1 つでも含む) {boot(pp(k))}")
ec = e[~e.cut]
print(f"\n読む一覧を 60 で切った対({e.cut.sum()})を除くと(要素単位の精度):",
      "・".join(f"{lab} {prec(k)(ec):.0%}" for k, lab in [("wo", "言葉だけ"), ("df", "差だけ"), ("an", "突き合わせ")]))
# 突き合わせ − 言葉だけ・差だけ の精度の差(同じ bootstrap の組で)
for a, b in [("an", "wo"), ("an", "df")]:
    v = [prec(a)(e.iloc[ix]) - prec(b)(e.iloc[ix]) for ix in BS]
    print(f"  精度の差 {a} − {b}: {prec(a)(e) - prec(b)(e):+.0%} [{np.percentile(v, 2.5):+.0%}, {np.percentile(v, 97.5):+.0%}]")
