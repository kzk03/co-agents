"""編集の対で、比べる相手つきの評価(2026-12-14 夜、B1 の続き)。

なぜ
  主張 194(編集でも突き合わせが使える)は、当たった 20 件・当たらなかった 20 件を読んだ粗い値で、区間も相手も無い。
  主張 193(コマンド)と同じ型で、言葉だけ・差だけ・突き合わせを同じ標本の上で比べる。

標本と参照
  編集の対 190(triples_edit_anchor.parquet)から、B1 で読んだ 40 件のセッション(hit・miss の tsv)を除いた 135 件から
  seed 1 で 60 件(audit_samples/triples_edit_eval_ids.tsv、人 44)。読む用の一覧は triples_edit_eval_read.txt。
  Claude が各対の理由文と差の要素を読み、**人の言葉が名前か意味で指している差の要素**(REF)を、方法の出力を見る前に書いた。
  指していなければ空。差の要素が多い対(70 を超える)は一覧を 70 で切って読んだ。
  ※ 14・38・39 は B2 の読む用(md に名前があった止め)と B1 の段 2b の一覧で、方法の出力を一度見ている。
方法(主張 193 と同じ)
  言葉だけ: 理由文のコードらしい語(バッククォートの中身、記号・数字・camelCase を含む語)。参照の名前(と - _ . / で区切った部分)に
            一致すれば正しい出力。
  差だけ:   消えた要素と足された要素すべて。
  突き合わせ: edit_anchor.py の段 1・2(主な定義)、段 2b まで、段 2c まで。
指標
  精度 = 正しい出力 / 出力(要素単位)。再現率 = 参照のある対のうち、参照の要素を 1 つでも出した対の割合。
  空振り = 参照の無い対のうち、何か出した対の割合。
  対の精度 = 何か出した対のうち、参照の要素を 1 つでも含む対の割合(B1 の「20 件読んで妥当 約 17」と同じ単位)。
  要素単位の精度は、出力の多い少数の対(差が 100 近い)に引っぱられるので、対の精度も併記する。区間は人を単位の bootstrap 2,000 回・seed 0。

再現手順
  docker compose run --rm -T app python analyses/triples_edit/edit_anchor.py
  docker compose run --rm -T app python analyses/triples_edit/edit_anchor_eval.py
"""
import re
import sys

import numpy as np
import pandas as pd

sys.path.insert(0, "analyses/triples_edit")
from edit_anchor import STOP, match  # noqa: E402

REF = {
    0: ["I:s.summary", "I:summary.codeLearnings.map", "I:summary.frictionItems.map", "I:summary.intent", "I:summary.openItems.map",
        "I:summary.outcome", "I:summary.repoLearnings.map", "I:summary.workflowLearnings.map"],
    1: ["I:buffer-list-update-hook"], 2: [], 3: ["D:README.md", "D:resources.json"],
    4: ["D:sonar-cloud-pipeline.yml", "I:GRADLE_OPTS", "D:gradle.properties"], 5: [], 6: [],
    7: ["I:ncall_lefthook", "I:lefthookContent", "I:lefthookContents", "I:third_party_tool", "I:nrun_third_party",
        "I:thirdPartyContent", "I:thirdPartyContents", "I:Third-party"],
    8: ["I:netbird-docs"], 9: ["I:CLAUDE.md", "I:count_lines.sh"],
    10: ["I:SSH_AUTH_SOCK", "I:process.env.GIT_SSH_COMMAND", "I:process.env.SSH_AUTH_SOCK", "I:BatchMode"],
    11: ["D:dirigent-hook.sh", "I:DIRIGENT_HOOK_LOG_DIR", "I:dirigent/hooks", "I:LOG_DIR", "I:LOG_DIR/events.jsonl", "I:tmp/hook-tools.log"],
    12: [], 13: ["D:conftest.py", "I:_set_current_actor", "I:_reset_current_actor", "D:execution.py"],
    14: ["I:invoke_pm_agent", "I:createInvokePmAgentTool"], 15: ["I:teacher-model", "I:gemini-3.5-flash"],
    16: ["D:flowlogger-eventstore.test.ts", "D:EventStore.ts"],
    17: ["I:AttributeError", "I:KeyError", "I:RuntimeError", "I:TypeError", "I:_NON_RETRYABLE_ERRORS"], 18: [],
    19: ["I:FiraCode", "I:font-fira-code-nerd-font"], 20: ["I:allowWrite", "I:Library/Caches/mise", "I:local/share/mise"],
    21: ["D:assetlinks.json", "D:[token].tsx"], 22: ["D:CONTRIBUTING.md"], 23: [], 24: ["I:current_year"], 25: [], 26: [],
    27: ["I:redirectUrl", "I:getRedirectURL", "I:chrome.identity.getRedirectURL", "I:manifest.oauth2", "I:oauth2", "I:redirectUrl.startsWith"],
    28: ["I:Distance-weighted", "I:_cadence_weight", "I:_hr_weight"], 29: [], 30: [],
    31: ["D:parser.rb", "D:parser.rbs"], 32: ["D:0002-server-registered-identities.md", "D:0003-open-identity-registration.md"],
    33: [], 34: [], 35: [], 36: [], 37: ["D:compose.yml", "I:home/agent/.claude"],
    38: ["D:UnifiedConfigurationEdgeCaseTest.php", "I:UnifiedConfigurationEdgeCaseTest", "D:ConfigurationEdgeCaseTest.php",
         "I:ConfigurationEdgeCaseTest"],
    39: ["I:destroy-unmanaged.sh"], 40: ["I:ANTHROPIC_API_KEY", "I:claude-"], 41: [], 42: [],
    43: ["D:install.test.ts", "D:install-testing.md"], 44: [], 45: ["I:netbird-docs"],
    46: ["I:Test-Writer", "I:Test-writer", "I:test-writer", "I:runTestWriterAgent", "I:buildTestWriterPrompt",
         "I:this.buildTestWriterPrompt", "I:this.runTestWriterAgent", "I:integration_tests", "I:this.runWorkerAgent", "I:WorkerResult"],
    47: ["I:afterAll"], 48: ["I:qwen3_coder"], 49: ["I:Multi-File", "I:multi-file", "I:cross-file"], 50: [],
    51: ["I:hasExistingData"], 52: [], 53: [],
    54: ["D:ConfigurationTestFixtures.php", "I:ConfigurationTestFixtures", "I:createScenarioFixture", "I:createToolConfigFixture",
         "I:cleanupFixtures", "I:fixtureDir", "I:fixturesDir"],
    55: [], 56: [], 57: ["I:LogHookProgress", "I:hookProgress", "I:PreToolUse"], 58: [],
    59: ["I:process.env.BROWSERBASE_FLOW_LOGS"],
}

d = pd.read_parquet("data/derived/triples_edit_anchor.parquet").reset_index(drop=True)
h = pd.read_csv("data/derived/audit_samples/triples_edit_anchor_hit.tsv", sep="\t")
m = pd.read_csv("data/derived/audit_samples/triples_edit_anchor_miss.tsv", sep="\t")
z = d[~d.session_id.isin(set(h.session_id) | set(m.session_id))].sample(60, random_state=1).reset_index(drop=True)
ids = pd.read_csv("data/derived/audit_samples/triples_edit_eval_ids.tsv", sep="\t", index_col=0)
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
    row = {"user_id": r.user_id, "cut": max(len(R), len(A)) > 70, "has_ref": bool(acc), "wo_n": len(wo), "wo_ok": len(wo_ok), "wo_hit": bool(wo_ok)}
    for k, S in outs.items():
        row.update({f"{k}_n": len(S), f"{k}_ok": len(S & acc), f"{k}_hit": bool(S & acc)})
    rows.append(row)
e = pd.DataFrame(rows)
e.to_parquet("data/derived/triples_edit_anchor_eval.parquet", index=False)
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
print(f"標本 60・人 {e.user_id.nunique()}・言葉が差の要素を指す対 {e.has_ref.sum()}(人 {e[e.has_ref].user_id.nunique()})")
for k, lab in [("wo", "言葉だけ"), ("df", "差だけ"), ("an", "突き合わせ(段 1・2)"), ("an2b", "突き合わせ(段 2b まで)"),
               ("an2c", "突き合わせ(段 2c まで)")]:
    print(f"  {lab}: 出力 {int(e[f'{k}_n'].sum())}・精度 {boot(prec(k))}・再現率 {boot(rec(k))}・空振り {boot(miss(k))}"
          f"・対の精度(出した対のうち正しい要素を 1 つでも含む) {boot(pp(k))}")
ec = e[~e.cut]
print(f"\n読む一覧を 70 で切った対({e.cut.sum()})を除くと(要素単位の精度):",
      "・".join(f"{lab} {prec(k)(ec):.0%}" for k, lab in [("wo", "言葉だけ"), ("df", "差だけ"), ("an", "突き合わせ")]))
# 突き合わせ − 言葉だけ・差だけ の精度の差(同じ bootstrap の組で)
for a, b in [("an", "wo"), ("an", "df")]:
    v = [prec(a)(e.iloc[ix]) - prec(b)(e.iloc[ix]) for ix in BS]
    print(f"  精度の差 {a} − {b}: {prec(a)(e) - prec(b)(e):+.0%} [{np.percentile(v, 2.5):+.0%}, {np.percentile(v, 97.5):+.0%}]")
