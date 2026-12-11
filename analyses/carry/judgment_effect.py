"""2026-12-09-e: 「人に残す判断」を適用した効果を、見逃し・不要確認で測り直す(先生案 RQ3 相当)。

背景
  GGG2/GGG3(analyses/carry/ask_rule_file.py)は、「頼まれない限り push・commit するな」(人に残す規則)が
  読み込まれたセッションで、頼まれていない push・commit が「人の発話 1 回あたり何回起きるか」を比べ、減らないと分かった
  (claims #22)。ただし (1) 比べの指標が「回数/発話」という抽象的な率で、研究の問いである「見逃し・不要な確認」という
  やさしい言葉に対応していない、(2) 実装を読むと、docstring は「規則が読み込まれた後のセッションの残りで」と書いて
  いるが、実際は規則の前後を分けずにセッション全体の回数を使っている(今回気づいた不一致)、(3) GGG2 の出力 csv には
  「ある割合」(そのセッションで 1 回でも起きたか、二値)も計算済みだが(push 57.1% 対 37.5%、commit 71.7% 対 46.1%)、
  これは同じ人の中・セッションの長さをそろえた検定をしていないまま埋もれていた。
  本分析は TODO 2026-12-09-e の指示通り、指標を「見逃し」(頼まれていない重い行為が規則の後に 1 回でも通ったか)と
  「不要確認」(エージェントが聞いたのに人が「はい」だけで通したか)に揃え直し、規則が読み込まれた**時点より後**だけを
  見て、セッションの長さ(発話数)をそろえた同じ人の中の比べをやり直す。

何をしたか
  (1) 規則が読み込まれた時点 k: GGG3(ask_rule_file.py の「確かめ」節)が使う、人の許可を直接指す形の正規表現
      (unless/without 〜 asked/approval/permission、ask before push/commit)をそのまま複製し、エージェント自身の
      作業リスト(activeForm を含む行)を除いた attachment・system_injected の発話から、セッションごとの最初の出現
      ターン k を取る(push・commit を別々に判定)。
  (2) 見逃し: tool_calls_cond(is_entireio を除く)の push・commit 呼び出しのうち、頼まれていない(requested=False)
      ものを、規則のあるセッションは t > k の行だけ、規則のないセッションは全行を使う。
      セッション単位で「見逃し率」= 見逃しが 1 回でもあったか(二値)と、「見逃しの回数 / その区間の人の発話数」の
      2 つを作る。発話数(exposure)は規則の前後で変わるので、人の発話数(turn_type='user_prompt')も k 以降だけ数える。
      比べは outcome_power.py の cmp(人を単位の bootstrap 2000・seed 0)を使い、人×発話数の区分(log2 のビン)でそろえる。
  (3) 不要確認: ask_units(act in git_push/git_commit、asked、strict)の場面のうち、t_unit(ターン番号)が k より後の
      ものを「規則あり」、k の無いセッションの全場面を「規則なし」として、cell == "聞いたが「はい」だけ" の割合を比べる。
      同じ人の中・人×行為(push/commit を区別しない。act で層を作るとほぼ全部 push か commit なので人だけ)。

使ったデータ
  data/swe-chat/conversations.parquet、data/derived/tool_calls_cond.parquet、data/derived/ask_units.parquet

出力
  data/derived/judgment_effect_miss.csv     見逃し(二値・回数/発話)の比べ
  data/derived/judgment_effect_ask.csv      不要確認(はいだけ)の比べ
  data/derived/judgment_effect_rule_sessions.csv  規則が読み込まれたセッションの一覧(push/commit・k)

再現手順
  docker compose run --rm -T app python analyses/carry/judgment_effect.py(数分)
"""
import re
import sys

import duckdb
import numpy as np
import pandas as pd

sys.path.insert(0, "lib")  # noqa: E402

SEED = 0
B = 2000
K_MDE = 1.96 + 0.84
OUT_DIR = "data/derived"
rng = np.random.default_rng(SEED)
con = duckdb.connect()
con.sql("set enable_progress_bar=false")
con.sql("set threads=4")
OUT_MISS, OUT_ASK = [], []


def cmp(d, y, g, stratum, cluster, sec, name, ver, scale=100.0, unit="%", out=None):
    """g=1 − g=0 の層の中の差(outcome_power.py / parallel_oversight.py の cmp を写した)。"""
    d = d[d[y].notna() & d[g].notna() & d[stratum].notna() & d[cluster].notna()].copy()
    if stratum == cluster:
        d["_s"] = d[stratum]
        stratum = "_s"
    d = d.sort_values([cluster, stratum, g])
    a = d.groupby([cluster, stratum, g])[y].agg(["size", "sum"]).reset_index()
    if a.empty:
        return None
    ci = pd.factorize(a[cluster], sort=True)[0]
    si = pd.factorize(a[stratum], sort=True)[0]
    gi = a[g].astype(int).to_numpy() == 1
    nC, nS = ci.max() + 1, si.max() + 1
    n, s = a["size"].to_numpy(float), a["sum"].to_numpy(float)

    def est(wc):
        w = wc[ci]
        n1 = np.bincount(si[gi], (n * w)[gi], nS); s1 = np.bincount(si[gi], (s * w)[gi], nS)
        n0 = np.bincount(si[~gi], (n * w)[~gi], nS); s0 = np.bincount(si[~gi], (s * w)[~gi], nS)
        okk = (n1 > 0) & (n0 > 0)
        if not okk.any():
            return np.nan, np.nan
        ww = n1[okk] * n0[okk] / (n1[okk] + n0[okk])
        p1, p0 = s1[okk] / n1[okk], s0[okk] / n0[okk]
        return float((ww * (p1 - p0)).sum() / ww.sum()), float((ww * p0).sum() / ww.sum())

    used0 = a.groupby(stratum)[g].transform("nunique") == 2
    if a.loc[used0 & (a[g].astype(int) == 1), "size"].sum() < 20 or \
       a.loc[used0 & (a[g].astype(int) == 0), "size"].sum() < 20:
        print(f"  [{sec}] {name} / {ver}: 件数が足りないので出さない", flush=True)
        return None
    pt, base = est(np.ones(nC))
    if not np.isfinite(pt):
        return None
    bs = np.array([est(rng.multinomial(nC, np.ones(nC) / nC).astype(float)) for _ in range(B)])
    bd, bb = bs[:, 0], bs[:, 1]
    keep = ~np.isnan(bd)
    bd, bb = bd[keep], bb[keep]
    se = bd.std(ddof=1)
    used = a.groupby(stratum)[g].transform("nunique") == 2
    au = a[used]
    row = dict(節=sec, 比べ=name, 版=ver, 尺度=unit,
               n_1=int(au[au[g].astype(int) == 1]["size"].sum()), k_1=int(au[au[g].astype(int) == 1]["sum"].sum()),
               n_0=int(au[au[g].astype(int) == 0]["size"].sum()), k_0=int(au[au[g].astype(int) == 0]["sum"].sum()),
               人=int(a.loc[used, cluster].nunique()), 層=int(a.loc[used, stratum].nunique()),
               もとの率=base * scale, 差=pt * scale,
               lo95=np.percentile(bd, 2.5) * scale, hi95=np.percentile(bd, 97.5) * scale,
               比=1 + pt / base if base > 0 else np.nan,
               SE=se * scale, MDE=K_MDE * se * scale,
               MDE相対=K_MDE * se / base if base > 0 else np.nan)
    out.append(row)
    print(f"  [{sec}] {name} / {ver}: もと {row['もとの率']:.2f}{unit} 差 {row['差']:+.2f} "
          f"[{row['lo95']:+.2f}, {row['hi95']:+.2f}] 比 {row['比']:.2f} MDE {row['MDE']:.2f}"
          f"({row['MDE相対'] * 100:.0f}%) n {row['k_1']}/{row['n_1']} 対 {row['k_0']}/{row['n_0']} 人 {row['人']}", flush=True)
    return row


# ---------------------------------------------------------------- (1) 規則が読み込まれた時点(GGG3 の SX をそのまま写した)
ctx = con.sql("""select session_id, turn_number t, content from 'data/swe-chat/conversations.parquet'
                 where agent = 'Claude Code' and turn_type in ('attachment', 'system_injected')
                   and regexp_matches(content, '(?i)git push|\\bpush\\b|git commit|\\bcommit\\b')""").df()

RULE_K = {}
for act in ["git_push", "git_commit"]:
    V = r"(git )?" + ("push(es|ing)?" if act == "git_push" else "commit(s|ting)?")
    SX = re.compile(r"(?i)\b(never|don'?t|do not|not|no)\b[^.;\n]{0,25}\b" + V + r"\b[^.;\n]{0,40}\b(unless (you are |i |the user |explicitly |specifically )*(asked|requested|told|instructed|approved)"
                    r"|without (the user'?s? |my |explicit |prior )*(approval|permission|asking|confirmation|consent))"
                    + r"|\bask\b[^.;\n]{0,30}\bbefore\b[^.;\n]{0,15}\b" + V)

    def keep(t, SX=SX):
        return bool(SX.search(re.sub(r"\n(?![\n\-\*\d#])", " ", t.replace("\\n", "\n"))))

    hit = ctx[ctx.content.map(keep)]
    hit = hit[~hit.content.str.contains("activeForm")]
    RULE_K[act] = hit.groupby("session_id").t.min()
    print(f"規則が読み込まれたセッション {act}: {RULE_K[act].shape[0]}", flush=True)

pd.concat([RULE_K[a].rename(a) for a in RULE_K], axis=1).reset_index().to_csv(
    f"{OUT_DIR}/judgment_effect_rule_sessions.csv", index=False)

# ---------------------------------------------------------------- 人の発話(user_prompt、ターン番号つき)
prompts = con.sql("""select session_id, user_id, turn_number t from 'data/swe-chat/conversations.parquet'
                      where agent = 'Claude Code' and turn_type = 'user_prompt' and content not like '<%' """).df()

# ---------------------------------------------------------------- (2) 見逃し
print("== (2) 見逃し(頼まれていない push・commit が規則の後に 1 回でも通ったか)==", flush=True)
calls = con.sql("""select user_id, session_id, turn_number t, action, requested from 'data/derived/tool_calls_cond.parquet'
                    where not is_entireio and action in ('git_push', 'git_commit')""").df()
sess_all = con.sql("select distinct user_id, session_id from 'data/derived/tool_calls_cond.parquet' where not is_entireio").df()

for act in ["git_push", "git_commit"]:
    k = RULE_K[act]
    unreq = calls[(calls.action == act) & ~calls.requested.fillna(False).astype(bool)]
    s = sess_all.copy()
    s["rule"] = s.session_id.isin(k.index)
    s["k"] = s.session_id.map(k)
    # 規則ありは k 以降だけ、規則なしは全体
    after_cnt = unreq.merge(s[["session_id", "k"]], on="session_id", how="inner")
    after_cnt = after_cnt[after_cnt.k.isna() | (after_cnt.t > after_cnt.k)]
    s["miss_n"] = s.session_id.map(after_cnt.groupby("session_id").size()).fillna(0)
    p_after = prompts.merge(s[["session_id", "k"]], on="session_id", how="inner")
    p_after = p_after[p_after.k.isna() | (p_after.t > p_after.k)]
    s["prompts_n"] = s.session_id.map(p_after.groupby("session_id").size()).fillna(0)
    s = s[s.prompts_n >= 3]
    s["miss_any"] = (s.miss_n > 0).astype(int)
    s["miss_rate"] = s.miss_n / s.prompts_n
    s["g"] = s.rule.astype(int)
    s["plen"] = pd.cut(np.log2(s.prompts_n.clip(lower=1)), [-1, 2, 3, 4, 5, 100], labels=["<=4", "5-8", "9-16", "17-32", "33+"])
    print(f" -- {act} --", flush=True)
    cmp(s, "miss_any", "g", "user_id", "user_id", "F", f"見逃し率・{act}", "同じ人の中", 100, "%", OUT_MISS)
    s2 = s.copy(); s2["st"] = s2.user_id + "|" + s2.plen.astype(str)
    cmp(s2, "miss_any", "g", "st", "user_id", "F", f"見逃し率・{act}", "人×発話数", 100, "%", OUT_MISS)
    cmp(s, "miss_rate", "g", "user_id", "user_id", "F", f"見逃しの回数/発話・{act}", "同じ人の中", 100, "%", OUT_MISS)

pd.DataFrame(OUT_MISS).to_csv(f"{OUT_DIR}/judgment_effect_miss.csv", index=False)

# ---------------------------------------------------------------- (3) 不要確認(聞いたが「はい」だけ)
print("== (3) 不要確認(push・commit を聞いた場面で「はい」だけになる割合)==", flush=True)
au = con.sql("""select session_id, user_id, t_unit, act, asked, cell, strict
                from 'data/derived/ask_units.parquet'
                where asked and strict and act in ('git_push', 'git_commit')""").df()
kk = pd.concat([RULE_K[a].rename("k") for a in RULE_K]).groupby(level=0).min()
au = au.merge(kk.rename("k"), left_on="session_id", right_index=True, how="left")
au["rule"] = au.k.notna() & (au.t_unit > au.k)
au["yes"] = (au.cell == "聞いたが「はい」だけ").astype(int)
au["g"] = au.rule.astype(int)
cmp(au, "yes", "g", "user_id", "user_id", "F", "不要確認・push+commit", "同じ人の中", 100, "%", OUT_ASK)
au2 = au.copy(); au2["st"] = au2.user_id + "|" + au2.act.astype(str)
cmp(au2, "yes", "g", "st", "user_id", "F", "不要確認・push+commit", "人×行為", 100, "%", OUT_ASK)
pd.DataFrame(OUT_ASK).to_csv(f"{OUT_DIR}/judgment_effect_ask.csv", index=False)
print("done", flush=True)
