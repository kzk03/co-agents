"""[[質問すると返事が短くなる]] の次の問い: 「はいだけ」(15 文字以下)を、純粋な相づちと短い具体的な決定に分け直す。

背景
  return_reply.py は「はいだけ」(15 文字以下)が choice 型の質問だけで減る(人がより長く答える)と示したが、
  seed 0 で読んだ 20 件には「yes」「go」のような純粋な相づちと、「A」「option 2.」のような短いが具体的な決定が
  混ざっていた。choice の効果が「相づちが減る」のか「もともと相づちで済まない質問だから短い決定が増える」のか
  を分けないと、「人がより実質的に答える」とは言い切れない。

何をしたか
  return_reply.py と同じ「待ち」を複製する。15 文字以下の返事を、決まった相づちの語(yes/yeah/yep/yup/y/ok/okay/
  sure/go/proceed/continue/do it/please do/sounds good/lgtm/👍/go ahead、日本語の はい/うん/お願いします/進めて
  も含む)に一致するかどうかで、「相づち(ack)」と「短い決定(short_other、相づちではない 15 文字以下)」に分ける。
  質問の型(choice/yesno/open/なし)ごとに、ack 率・short_other 率をそれぞれ別に比べる(人×時間帯×位置×長さ)。

使ったデータ
  data/swe-chat/conversations.parquet、data/derived/tool_calls_cond.parquet

出力
  data/derived/return_reply_ack_cmp.csv
  data/derived/audit_samples/return_reply_ack_2026-12-09.csv  読んだ 20 件(short_other 側)

再現手順
  docker compose run --rm -T app python analyses/parallel/return_reply_ack.py(5〜10 分)
"""
import re
import sys

import duckdb
import numpy as np
import pandas as pd

sys.path.insert(0, "lib")

SEED, B, K_MDE = 0, 2000, 1.96 + 0.84
OUT_DIR = "data/derived"
rng = np.random.default_rng(SEED)
con = duckdb.connect()
con.sql("set enable_progress_bar=false")
con.sql("set threads=4")
OUT = []


def cmp(d, y, g, stratum, cluster, sec, name, ver, scale=100.0, unit="%"):
    """g=1 − g=0 の層の中の差(outcome_power.py / parallel_oversight.py の cmp を写した)。"""
    d = d[d[y].notna() & d[g].notna() & d[stratum].notna() & d[cluster].notna()].copy()
    if stratum == cluster:
        d["_s"] = d[stratum]
        stratum = "_s"
    d = d.sort_values([cluster, stratum, g])
    a = d.groupby([cluster, stratum, g])[y].agg(["size", "sum"]).reset_index()
    if a.empty:
        return None
    used0 = a.groupby(stratum)[g].transform("nunique") == 2
    if a.loc[used0 & (a[g].astype(int) == 1), "size"].sum() < 20 or \
       a.loc[used0 & (a[g].astype(int) == 0), "size"].sum() < 20:
        print(f"  [{sec}] {name} / {ver}: 件数が足りないので出さない", flush=True)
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
        return (float((ww * (s1[okk] / n1[okk] - s0[okk] / n0[okk])).sum() / ww.sum()),
                float((ww * (s0[okk] / n0[okk])).sum() / ww.sum()))

    pt, base = est(np.ones(nC))
    if not np.isfinite(pt):
        return None
    bs = np.array([est(rng.multinomial(nC, np.ones(nC) / nC).astype(float)) for _ in range(B)])
    bd = bs[:, 0][~np.isnan(bs[:, 0])]
    se = bd.std(ddof=1)
    au = a[used0]
    row = dict(節=sec, 比べ=name, 版=ver, 尺度=unit,
               n_1=int(au[au[g].astype(int) == 1]["size"].sum()), k_1=int(au[au[g].astype(int) == 1]["sum"].sum()),
               n_0=int(au[au[g].astype(int) == 0]["size"].sum()), k_0=int(au[au[g].astype(int) == 0]["sum"].sum()),
               人=int(a.loc[used0, cluster].nunique()), 層=int(a.loc[used0, stratum].nunique()),
               もとの率=base * scale, 差=pt * scale,
               lo95=np.percentile(bd, 2.5) * scale, hi95=np.percentile(bd, 97.5) * scale,
               比=1 + pt / base if base > 0 else np.nan, SE=se * scale, MDE=K_MDE * se * scale,
               MDE相対=K_MDE * se / base if base > 0 else np.nan)
    OUT.append(row)
    print(f"  [{sec}] {name} / {ver}: もと {row['もとの率']:.2f}{unit} 差 {row['差']:+.2f} "
          f"[{row['lo95']:+.2f}, {row['hi95']:+.2f}] 比 {row['比']:.2f} MDE {row['MDE']:.2f}"
          f"({row['MDE相対'] * 100:.0f}%) n {row['k_1']}/{row['n_1']} 対 {row['k_0']}/{row['n_0']} 人 {row['人']}", flush=True)
    return row


# ---------------------------------------------------------------- 「待ち」を複製(return_reply.py と同じ)
ent = set(con.sql("select distinct session_id from 'data/derived/tool_calls_cond.parquet' where is_entireio").df().session_id)
pr = con.sql("""select session_id, turn_number t, timestamp ts, content reply,
                       row_number() over (partition by session_id order by timestamp, turn_number) rn
                from 'data/swe-chat/conversations.parquet'
                where agent = 'Claude Code' and turn_type = 'user_prompt' and timestamp is not null
                  and content not like '[Request interrupted%' and content not like '<%' """).df()
pr = pr[~pr.session_id.isin(ent) & (pr.rn > 1)]
ag = con.sql("""select session_id, timestamp ts, content from 'data/swe-chat/conversations.parquet'
                where agent = 'Claude Code' and timestamp is not null and turn_type = 'assistant_response' """).df()
ag = ag[~ag.session_id.isin(ent)].sort_values("ts", kind="mergesort")
pr = pr.sort_values("ts", kind="mergesort")
lat = pd.merge_asof(pr, ag.rename(columns={"ts": "wait_ts"}), left_on="ts", right_on="wait_ts",
                     by="session_id", allow_exact_matches=False)
lat = lat[lat.wait_ts.notna()].copy()
lat["sec"] = (lat.ts - lat.wait_ts).dt.total_seconds()
lat = lat[(lat.sec > 0) & (lat.sec <= 6 * 3600)].copy()

tc = con.sql("select session_id, user_id, user_inferred from 'data/derived/tool_calls_cond.parquet' where not is_entireio").df().drop_duplicates("session_id")
lat = lat.merge(tc, on="session_id", how="inner")
lat["hour"] = lat.wait_ts.dt.hour // 6
lat["pos"] = pd.cut(lat.rn, [0, 3, 10, 30, 10 ** 9], labels=["2-3", "4-10", "11-30", "31+"])
LN = lat[~lat.user_inferred.astype(bool)].copy()
LN["txt"] = LN.content.fillna("")
LN["len"] = LN.txt.str.len()
LN["len_bin"] = pd.qcut(LN.len, 5, labels=["最短", "短", "中", "長", "最長"], duplicates="drop")
LN["reply_norm"] = LN.reply.fillna("").str.strip().str.lower()
LN["reply_len"] = LN.reply.fillna("").str.len()
LN["has_q"] = LN.txt.str.contains(r"\?", regex=True)

ACK = re.compile(r"(?i)^(yes+|yeah|yep|yup|y|ok(ay)?|sure|go( ahead)?|proceed|continue|do it|"
                  r"please do|sounds good|lgtm|👍|that works|good|great|correct|right|exactly|"
                  r"はい|うん|お願いします?|進めて|そうです|それで(いい|お願い)|大丈夫|ok です)[.!。 ]*$")
LN["short"] = (LN.reply_len <= 15).astype(int)
LN["ack"] = LN.reply_norm.map(lambda s: bool(ACK.match(s))).astype(int) * LN["short"]
LN["short_other"] = LN["short"] - LN["ack"]
print(f"本体 {len(LN):,} 件。短い返事(15 文字以下)全体 {LN['short'].mean()*100:.2f}%、"
      f"相づち {LN['ack'].mean()*100:.2f}%、短いが相づちでない {LN['short_other'].mean()*100:.2f}%", flush=True)

AR = LN[LN.has_q].copy()


def q_sentence(t):
    i = t.rfind("?")
    if i < 0:
        return ""
    j = max(t.rfind("\n", 0, i), t.rfind(". ", 0, i), t.rfind("! ", 0, i), t.rfind("。", 0, i))
    return t[j + 1:i + 1].strip()


AR["qs"] = AR.txt.map(q_sentence)
CHOICE = re.compile(r"(?i)\bor\b.{0,40}\?$|(?:^|\n)\s*(?:[0-9]+[.)]|[A-D][.)])\s.*(?:^|\n)\s*(?:[0-9]+[.)]|[A-D][.)])\s")
YESNO = re.compile(r"(?i)^\s*(do|does|did|is|are|was|were|should|would|could|can|will|have|has)\b")
OPEN = re.compile(r"(?i)^\s*(what|how|which|where|why|when)\b")
AR["choice"] = AR.qs.map(lambda s: bool(CHOICE.search(s)))
AR["yesno"] = AR.qs.map(lambda s: bool(YESNO.search(s))) & ~AR.choice
AR["open"] = AR.qs.map(lambda s: bool(OPEN.search(s))) & ~AR.choice & ~AR.yesno
AR["none"] = ~(AR.choice | AR.yesno | AR.open)

print("\n== 型ごとの ack 率・short_other 率(人×時間帯×位置×長さでそろえた、型なしを基準)==", flush=True)
for feat in ("choice", "yesno", "open"):
    sub = AR[AR[feat] | AR["none"]].copy()
    for y in ("ack", "short_other"):
        cmp(sub, y, feat, "user_id", "user_id", "A", f"{feat}・{y}", "同じ人の中")
        S2 = sub.copy(); S2["st"] = S2.user_id + "|" + S2.hour.astype(str) + "|" + S2.pos.astype(str) + "|" + S2.len_bin.astype(str)
        cmp(S2, y, feat, "st", "user_id", "A", f"{feat}・{y}", "人×時間帯×位置×長さ")

pd.DataFrame(OUT).to_csv(f"{OUT_DIR}/return_reply_ack_cmp.csv", index=False)

samp = LN[LN.short_other == 1].sample(min(20, int(LN.short_other.sum())), random_state=0)
out = [dict(reply=str(r.reply)[:60]) for _, r in samp.iterrows()]
pd.DataFrame(out).to_csv("data/derived/audit_samples/return_reply_ack_2026-12-09.csv", index=False)
print(f"\n読む例 {len(out)} 件を書き出した", flush=True)
print("done", flush=True)
