"""聞いた・止められた「重い行為」が、その後に実際に行われたかをログから機械的に取る(人の判定も LLM も使わない)。

単位(1 行 = 1 場面):
  A 文章で聞いた     : ツールを呼ばずにターンを終えた応答の末尾に問いかけの言い回しがあり、直後が人の発話。
                       対象の行為は、最後の問いかけを含む文に出てくる行為の語すべて(TOPIC)。語が無ければ対象外。
  C 止められた       : 重い行為のツール呼び出しが拒否(rejected)または中断(interrupted)された。
人の返事の位置(t_ans):
  A は直後の人の発話。C は拒否に理由の文(feedback)があればその呼び出し自体、無ければ次の人の発話。
窓: t_ans の後、K 回目の人の発話まで(K=1 は「返事を受けたエージェントのターン」だけ)。
結果(窓の中で、対象の行為のどれかの最初の呼び出しを見る):
  そのまま実行 / 変えて実行(C のみ。重い行為の区切りが違う) / また止められた / 実行されなかった / 返事なし(C のみ)
変えたか: 重い行為と git add の区切りだけを骨格で比べる(引用符の中=コミットメッセージは比べない)。
限界: 人が自分で実行した場合は「実行されなかった」に入る。A の対象の行為は語で決めるので、問いでない文も混ざる。
出力: data/derived/followthrough.parquet、data/derived/followthrough_samples.csv(確認用の抜き出し)
実行: docker compose run --rm -T app python analyses/followthrough/followthrough.py
"""
import re
import sys

import duckdb
import numpy as np
import pandas as pd

sys.path.insert(0, "lib")
from actions import SPLIT, classify_segment, skeleton  # noqa: E402

K_LIST = [1, 3]
SEED = 42
C = "'data/swe-chat/conversations.parquet'"
HEAVY = {"git_commit", "git_push", "gh_pr_create", "gh_pr_merge", "git_merge", "deploy", "publish", "delete",
         "pkg_install"}
TOPIC = [  # 応答の末尾の語 → 対象の行為
    (r"\bcommit|コミット", {"git_commit"}),
    (r"\bpush|プッシュ", {"git_push"}),
    (r"pull request|\bPR\b|プルリク", {"gh_pr_create"}),
    (r"\bmerge|マージ", {"gh_pr_merge", "git_merge"}),
    (r"\bdeploy|デプロイ", {"deploy"}),
    (r"\brelease|\bpublish|リリース|公開", {"publish", "deploy"}),
    (r"\bdelete|\bremove|削除", {"delete"}),
    (r"\binstall|インストール", {"pkg_install"}),
]
TOPIC_RE = [(re.compile(p, re.I), acts) for p, acts in TOPIC]
ASK = (r"(?i)(should i|shall i|would you like me to|do you want me to|want me to|ready to (commit|push|merge|deploy)"
       r"|ok to |okay to |proceed\?|go ahead\?|しますか|しましょうか|よろしいですか|進めてよい|どうしますか)")
GIT_MERGE = re.compile(r"\bgit\s+(-C\s+\S+\s+)?merge\b")
con = duckdb.connect()

# ---- ツール呼び出し(行為の分類つき) ----
calls = con.sql("""select session_id, turn_number t, tool_call_id, tool_name, action, outcome, feedback, command,
                          perm_mode, requested
                   from 'data/derived/tool_calls_cond.parquet'""").df()
calls["act"] = np.where((calls.action == "git_history") & calls.command.fillna("").map(skeleton).str.contains(GIT_MERGE),
                        "git_merge", calls.action)
calls["skel"] = calls.command.fillna("").map(lambda s: re.sub(r"\s+", " ", skeleton(s)).strip())


GIT_C = re.compile(r"\s-C\s+\S+")


def core(cmd):
    """変えたかの比較用: 重い行為と git add の区切りだけを残す(cd・tail・echo などの付け外しや 2>&1 は無視)"""
    segs = []
    for seg in SPLIT.split(skeleton(cmd if isinstance(cmd, str) else "")):
        seg = GIT_C.sub("", re.sub(r"\d?>&\d|\d?>\s*/dev/null", "", seg))
        seg = " ".join(seg.split())
        if classify_segment(seg.split()) in HEAVY | {"git_add"}:
            segs.append(seg)
    return " && ".join(segs)


calls["core"] = calls.command.map(core)

sess = con.sql("""select s.session_id, coalesce(r.url like '%/entireio/cli', false) is_entireio,
                         coalesce(s.user_id, 'repo:' || s.repo_id) user_id
                  from 'data/swe-chat/sessions.parquet' s
                  left join 'data/swe-chat/repositories.parquet' r using (repo_id)
                  where s.agent = 'Claude Code'""").df()

# ---- 人の発話(中断の定型行と、道具が差し込んだ行を除く) ----
up = con.sql(f"""select session_id, turn_number t, left(content, 1000) content from {C}
                 where agent = 'Claude Code' and turn_type = 'user_prompt'
                   and content not like '[Request interrupted%' and content not like '<%'""").df()
up_t = {s: g.t.sort_values().to_numpy() for s, g in up.groupby("session_id")}


def nth_prompt_after(s, t, k):
    """セッション s で、t より後の k 回目の人の発話の位置(無ければ inf)"""
    arr = up_t.get(s)
    if arr is None:
        return np.inf
    i = np.searchsorted(arr, t, side="right") + k - 1
    return arr[i] if i < len(arr) else np.inf


# ---- A: 文章で聞いた場面 ----
con.sql(f"""create table turns as
  select session_id, turn_number t, turn_type,
         case when turn_type = 'assistant_response' then right(content, 400) else left(content, 1000) end content
  from {C}
  where agent = 'Claude Code' and turn_type in ('assistant_response', 'user_prompt', 'tool_use')""")
con.sql("""create table w as
  select *, lag(turn_type) over p prev_type, lag(content) over p prev_content, lag(t) over p prev_t
  from turns window p as (partition by session_id order by t)""")
a = con.sql(f"""select session_id, prev_t t_unit, t t_ans, prev_content ask, content answer from w
                where turn_type = 'user_prompt' and content not like '[Request interrupted%' and content not like '<%'
                  and prev_type = 'assistant_response' and regexp_matches(prev_content, '{ASK}')""").df()


ASK_RE = re.compile(ASK)
SENT_END = re.compile(r"[.!?。！？\n](?=[^.!?。！？\n]*$)")


def topic(text):
    """最後の問いかけを含む文に出てくる行為の語をすべて → (語, 対象の行為の集合)。無ければ (None, None)"""
    text = text or ""
    asks = list(ASK_RE.finditer(text))
    if not asks:
        return None, None
    head = text[:asks[-1].start()]
    m = SENT_END.search(head)
    span = text[m.end() if m else 0:]
    words, acts = [], set()
    for rx, a in TOPIC_RE:
        for mm in rx.finditer(span):
            words.append(mm.group(0).lower())
            acts |= a
    return ("+".join(sorted(set(words))), acts) if acts else (None, None)


tp = a.ask.map(topic)
a["word"], a["targets"] = tp.str[0], tp.str[1]
a = a[a.word.notna()].copy()
a["kind"] = "A 文章で聞いた"
a["stop_kind"] = None
a["stopped_skel"] = None
a["action"] = a.targets.map(lambda s: "|".join(sorted(s)))

# ---- C: 止められた重い行為 ----
c = calls[calls.act.isin(HEAVY) & calls.outcome.isin(["rejected", "interrupted"])].copy()
c["t_unit"] = c.t
c["t_ans"] = [t if isinstance(fb, str) and fb.strip() else nth_prompt_after(s, t, 1)
              for s, t, fb in zip(c.session_id, c.t, c.feedback)]
c["kind"] = "C 止められた"
c["stop_kind"] = c.outcome
c["targets"] = c.act.map(lambda x: {x})
c["action"] = c.act
c["word"] = None
c["stopped_skel"] = c.core
c["ask"] = c.command.fillna("").str.slice(0, 400)
c["answer"] = c.feedback

units = pd.concat([a, c[a.columns.tolist()]], ignore_index=True)
units = units.merge(sess, on="session_id", how="left")
units["is_entireio"] = units.is_entireio.fillna(False).astype(bool)

# 権限モード(その場面より前の最後のツール呼び出しのもの)
pm = calls[["session_id", "t", "perm_mode"]].rename(columns={"t": "t_pm"}).sort_values("t_pm")
units = pd.merge_asof(units.sort_values("t_unit"), pm, left_on="t_unit", right_on="t_pm", by="session_id",
                      direction="backward", allow_exact_matches=False).drop(columns="t_pm")
units["mode_group"] = units.perm_mode.map(lambda m: "確認あり(default)" if m == "default" else
                                          "確認なし(auto/bypass/acceptEdits)" if isinstance(m, str) and m != "plan" else
                                          "plan" if m == "plan" else "記録なし")

# 頼まれていたか(場面より前の最後の人の発話に、対象の行為の語があるか)
upd = up.sort_values("t").rename(columns={"t": "t_up", "content": "before"})
units = pd.merge_asof(units.sort_values("t_unit"), upd, left_on="t_unit", right_on="t_up", by="session_id",
                      direction="backward", allow_exact_matches=False).drop(columns="t_up")
ACT_WORD = {acts_key: rx for rx, acts in TOPIC_RE for acts_key in acts}
units["requested"] = [any(ACT_WORD[x].search(b if isinstance(b, str) else "") for x in tg if x in ACT_WORD)
                      for tg, b in zip(units.targets, units.before)]

# ---- 結果 ----
cs = {s: g.sort_values("t") for s, g in calls[calls.act.isin(HEAVY)].groupby("session_id")}


def follow(r, k):
    if not np.isfinite(r.t_ans):
        return "返事なし", None, None
    end = nth_prompt_after(r.session_id, r.t_ans, k)
    g = cs.get(r.session_id)
    if g is None:
        return "実行されなかった", None, None
    hit = g[(g.t > r.t_ans) & (g.t <= end) & g.act.isin(r.targets)]
    if r.kind.startswith("C"):
        hit = hit[hit.t > r.t_unit]
    if hit.empty:
        return "実行されなかった", None, None
    h = hit.iloc[0]
    if h.outcome != "ok":
        return "また止められた", h.skel, h.t - r.t_ans
    if r.kind.startswith("C") and h.core != r.stopped_skel:
        return "変えて実行", h.skel, h.t - r.t_ans
    return "そのまま実行", h.skel, h.t - r.t_ans


# A は 1 つの質問に複数の行為が出ることがあるので、(場面, 行為) ごとに 1 行にする
units = units.explode("targets").reset_index(drop=True)
units["action"] = units.targets
units["targets"] = units.targets.map(lambda x: [x])

for k in K_LIST:
    res = units.apply(lambda r: follow(r, k), axis=1)
    units[f"result_k{k}"] = res.str[0]
    units[f"follow_cmd_k{k}"] = res.str[1]
    units[f"lag_k{k}"] = res.str[2]

out = units.drop(columns=["targets"])
out.to_parquet("data/derived/followthrough.parquet", index=False)

# ---- 集計 ----
pd.set_option("display.width", 220)
pd.set_option("display.max_rows", 200)
pd.set_option("display.max_columns", None)
ORDER = ["そのまま実行", "変えて実行", "また止められた", "実行されなかった", "返事なし"]


def table(d, by, k):
    t = pd.crosstab([d[b] for b in by], d[f"result_k{k}"])
    t = t.reindex(columns=[o for o in ORDER if o in t.columns])
    p = (t.div(t.sum(axis=1), axis=0) * 100).round(1)
    p.insert(0, "n", t.sum(axis=1))
    p.insert(1, "users", d.groupby(by).user_id.nunique())
    return p


main = units[~units.is_entireio]
print("場面の数(entireio を除く):", main.kind.value_counts().to_dict(),
      " entireio を含む:", units.kind.value_counts().to_dict())
for k in K_LIST:
    print(f"\n===== 窓 K={k}(返事の後 {k} 回目の人の発話まで)。行は %、n は場面数 =====")
    print(table(main, ["kind"], k))
    print(table(main, ["kind", "action"], k))
    print(table(main, ["kind", "requested"], k))
    print(table(main, ["kind", "mode_group"], k))
    cm = main[main.kind.str.startswith("C")]
    pu = pd.crosstab(cm.user_id, cm[f"result_k{k}"], normalize="index").mean() * 100
    print("-- C を 1 人 1 票にした割合(%):", pu.reindex([o for o in ORDER if o in pu.index]).round(1).to_dict())
    top = cm.session_id.value_counts()
    print("-- C の場面が多いセッション上位 5:", top.head(5).to_dict())
    print("-- C の内訳(拒否 / 中断)")
    print(table(main[main.kind.str.startswith("C")], ["stop_kind"], k))
    print("-- entireio を含む")
    print(table(units, ["kind"], k))

# 基準: 聞かず・止められずに実行された重い行為の数(2×2 の右下の大きさの見当)
base = calls[calls.act.isin(HEAVY) & (calls.outcome == "ok")].merge(sess, on="session_id")
base = base[~base.is_entireio.fillna(False).astype(bool)]
print("\n聞かず止められずに実行された重い行為(entireio を除く):", base.act.value_counts().to_dict())

# ---- 確認用の抜き出し(Claude が読んで規則を確かめる) ----
k = K_LIST[-1]
smp = main.sample(frac=1, random_state=SEED).groupby(["kind", f"result_k{k}"]).head(8)
smp = smp[["kind", "action", "word", "stop_kind", f"result_k{k}", "session_id", "t_unit", "t_ans", "before", "ask",
           "answer", f"follow_cmd_k{k}", f"lag_k{k}", "perm_mode", "requested"]]
for col in ["before", "ask", "answer"]:
    smp[col] = smp[col].fillna("").astype(str).str.slice(-500)
smp.to_csv("data/derived/followthrough_samples.csv", index=False)
print("\n保存: data/derived/followthrough.parquet", len(out), "行 / followthrough_samples.csv", len(smp), "行")
