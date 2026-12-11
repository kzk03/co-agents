"""CCC5: 人は同時に何件まで見られるか ― 並行して走るセッションと、その場の人の判断。

背景
  これまでの分析は「人がいつ・何を止めるか」(WWW4 のハザード、VVV4 のモード切り替え)を、1 つのセッションの中だけで見てきた。
  しかし同じ人が同時に 2 本・3 本のエージェントを走らせていれば、1 本あたりに割ける注意はその分だけ減る。
  人に残す判断を決めるとき、「何を残すか」だけでなく「人は 1 時間に何件の判断を引き受けられるか」が効くはずで、
  そこが押さえられていないと、Human.md に項目を足すほど良い、という話になってしまう。
  ここでは、同じ人の別のセッションが同時に走っている時間を「注意が割れている」印として使い、その場の人の判断が変わるかを見る。

並行度の決め方(ここが要)
  セッションの始まり〜終わりの重なりでは測れない。セッションは開いたまま何日も続くことがあり(長さの中央値 33 分、最大 100 日超)、
  そのままでは「重なっている」が「同時に見ている」を意味しない。そこで呼び出しの時刻で測る。
    conc_back(主)  = ある時刻 t の直前 W 分 [t−W, t] に、同じ人の「別の」セッションの呼び出しが 1 つでもある、その別セッションの数
    conc_sym(参考) = [t−W, t+W] の同じ数(前後)
  主な比べは conc_back を使う。人がこのセッションで待たされた「後」に別のセッションへ移った場合、conc_sym はその結果を
  原因として数えてしまうため(返事の遅れを測るときに循環する)。W は 5 分を主に、2・10 分を感度で出す。

交絡(先に書いておく)
  並行は無作為ではない。人は「エージェントが長く自走していて手が空いた」ときに 2 本目を始める。自走が長い場面は
  それ自体で止める率が低い(WWW4: 人の発話からの呼び出し数が倍で中断 0.73)。だから「呼び出しあたりの止める率」は
  並行度とほぼ機械的に絡む。主役は、その絡みが入りにくい次の 2 つに置く:
    (a) エージェントが待ちに入ってから人が返すまでの遅れ(自走の長さでは決まらない)
    (b) エージェントが聞いた場面での返事の中身(聞かれた時点で条件づける)
  「止める率」は記述として出し、深さ・行為・モードをそろえた値だけを読む。

何をしたか
  (A) 並行度: tool_calls_cond(is_entireio を除く)の呼び出しを人ごとに時刻で並べ、二点走査で上の 2 つを数える。
      問い合わせたい別の時刻(人の発話・聞いた場面)も同じ列に混ぜて走査し、その時刻での並行度を取る。
      人の単位: user_id。user_id の 3 分の 1 はリポジトリから補った値(user_inferred)で、同じリポジトリの別人が 1 人に
      潰れると「偽の並行」になる。主の集計は補っていない人(user_inferred=false)だけ。補った人を入れた版も出す。
  (B) 記述: 並行の呼び出しの割合、月ごとの移り変わり、人ごとの分布、並行の相手が同じリポジトリか別か。
  (C) 返事の遅れ: 「待ち」= 人の発話(turn_type='user_prompt'、'[Request interrupted' と '<' で始まる行を除く、セッション最初の発話を除く)。
      待ちの始まり = 同じセッションでその発話より前の、エージェントの最後の出来事(tool_result または assistant_response)の時刻。
      遅れ = 発話の時刻 − 待ちの始まり。0 より大きいものだけ。6 時間を超えるもの(日をまたいで戻ってきた)は別に数え、本体から外す。
      結果: 60 秒以内に返る割合・5 分以内に返る割合・遅れの中央値。並行度は待ちの始まりの時刻で測る(発話の時刻ではない)。
  (D) 聞かれた場面: ask_units(asked=true)。結果 = 「聞いたが「はい」だけ」になった割合(cell)と、返事の長さ。
      並行度は場面の時刻 ts で測る。厳しい版(strict、許可をはっきり聞いた場面)を主に、広い版も出す。
  (E) 止める率(記述): 呼び出しごとに、拒否(outcome<>'ok')と、その呼び出しの直後のすき間での中断(turn_interrupts)。
      そろえるもの: 人 × 深さの区分(depth_n: 0-1・2-5・6-30・31+)× 行為(action_c)× モード。
  (F) 2 本目が始まる瞬間のイベントスタディ: セッション A が走っている最中に、同じ人の別のセッション B の最初の呼び出しが入った瞬間を
      e=0 とし、A の呼び出しの番号で前後 40 回を見る。結果 = 止め(拒否・中断)の率、人の発話の数、エージェントが聞いた率。
      偽の瞬間(placebo)= 同じ人の、B の始まりが起きなかったセッションの同じ位置(呼び出し番号を合わせて抽出、seed 0)。
      重ねた差の差(stack × 人 の固定効果の代わりに、層 = 人 × stack で差を取る)。

比べ方
  層の中の差(outcome_power.py の cmp を写した)。差の重みは n1*n0/(n1+n0)。区間は人を単位の bootstrap 2000 回
  (numpy default_rng(0)、比べごとに順に引く)。MDE = (1.96+0.84) × bootstrap の標準偏差。

出力
  data/derived/parallel_calls.parquet   呼び出し × 並行度(W=2/5/10 分、back/sym)
  data/derived/parallel_desc.csv        記述(全体・月ごと・人ごと・相手のリポジトリ)
  data/derived/parallel_latency.csv     返事の遅れ
  data/derived/parallel_ask.csv         聞かれた場面の決め方
  data/derived/parallel_stops.csv       止める率(そろえた)
  data/derived/parallel_eventstudy.csv  2 本目が始まる瞬間の前後

再現手順
  docker compose run --rm -T app python analyses/parallel/parallel_oversight.py
  前提: pipeline(tool_calls_cond)、ask_units.parquet、turn_interrupts.parquet
"""
import os
import sys

import duckdb
import numpy as np
import pandas as pd

sys.path.insert(0, "lib")

import concurrency as cc  # noqa: E402
from concurrency import _ns  # noqa: E402

SEED = 0
B = 2000
K_MDE = 1.96 + 0.84
OUT_DIR = os.environ.get("CCC5_OUT", "data/derived")
rng = np.random.default_rng(SEED)
con = duckdb.connect()
con.sql("set enable_progress_bar=false")
con.sql("set threads=4")

# ---------------------------------------------------------------- 比べの道具(outcome_power.py の cmp を写した)
OUT = []


def cmp(d, y, g, stratum, cluster, sec, name, ver, scale=100.0, unit="%"):
    """g=1 − g=0 の層の中の差。もとの率・比・MDE も。scale は率の尺度(100 → %、1000 → ‰)。"""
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
    OUT.append(row)
    print(f"  [{sec}] {name} / {ver}: もと {row['もとの率']:.2f}{unit} 差 {row['差']:+.2f} "
          f"[{row['lo95']:+.2f}, {row['hi95']:+.2f}] 比 {row['比']:.2f} MDE {row['MDE']:.2f}"
          f"({row['MDE相対'] * 100:.0f}%) n {row['k_1']}/{row['n_1']} 対 {row['k_0']}/{row['n_0']} 人 {row['人']}", flush=True)
    return row


# ---------------------------------------------------------------- (A) 並行度(lib/concurrency.py)
conc_for_calls = cc.for_calls
conc_for_points = cc.for_points


print("== 呼び出しを読む ==", flush=True)
calls = con.sql("""select session_id, user_id, user_inferred, repo_id, timestamp ts, action, action_c, outcome,
                          depth_n, perm_mode, turn_number, tool_call_id
                   from 'data/derived/tool_calls_cond.parquet'
                   where not is_entireio and timestamp is not null""").df()
calls = calls.sort_values(["user_id", "ts"]).reset_index(drop=True)
print(f"  呼び出し {len(calls):,}  セッション {calls.session_id.nunique():,}  人 {calls.user_id.nunique():,}"
      f"  補っていない人 {calls.loc[~calls.user_inferred, 'user_id'].nunique():,}", flush=True)

N_NOTS = int(con.sql("""select count(*) from 'data/derived/tool_calls_cond.parquet'
                        where not is_entireio and timestamp is null""").fetchall()[0][0])
print(f"  時刻の無い呼び出しを除いた: {N_NOTS}", flush=True)

CACHE = f"{OUT_DIR}/parallel_calls.parquet"
if os.environ.get("CCC5_CACHE") == "1" and os.path.exists(CACHE):
    print("== 並行度: 作り置きを読む(CCC5_CACHE=1)==", flush=True)
    calls = pd.read_parquet(CACHE)
else:
    print("== 並行度を数える ==", flush=True)
    calls = conc_for_calls(calls)
    calls.to_parquet(CACHE, index=False)
for w in (2, 5, 10):
    print(f"  W={w} 分: 並行(back)≥1 の呼び出し {(calls[f'conc_back_{w}'] >= 1).mean() * 100:.1f}%  "
          f"(sym) {(calls[f'conc_sym_{w}'] >= 1).mean() * 100:.1f}%", flush=True)


# ---------------------------------------------------------------- (B) 記述
print("== (B) 記述 ==", flush=True)
W = 5  # 主の窓(分)
calls["conc"] = (calls[f"conc_back_{W}"] >= 1)
named = ~calls.user_inferred
DESC = []


def desc(name, **kw):
    DESC.append(dict(項目=name, **kw))
    print("  " + name + ": " + "  ".join(f"{k}={v}" for k, v in kw.items()), flush=True)


for lab, m in (("全体", np.ones(len(calls), bool)), ("補っていない人", named.to_numpy())):
    c = calls[m]
    desc(f"並行の呼び出しの割合・{lab}", 呼び出し=len(c), 人=c.user_id.nunique(),
         並行率=round(float(c.conc.mean()) * 100, 2),
         並行2本以上=round(float((c[f"conc_back_{W}"] >= 2).mean()) * 100, 2))
    s = c.groupby("session_id").conc.mean()
    desc(f"並行のあるセッション・{lab}", セッション=len(s), 並行が1回でも=round(float((s > 0).mean()) * 100, 1),
         半分以上が並行=round(float((s >= 0.5).mean()) * 100, 1))
    pp = c.groupby("user_id").conc.agg(["size", "mean"])
    pp = pp[pp["size"] >= 200]
    desc(f"人ごと(呼び出し200以上)・{lab}", 人=len(pp), 並行率の中央値=round(float(pp["mean"].median()) * 100, 1),
         並行率が5から95=int(((pp["mean"] > .05) & (pp["mean"] < .95)).sum()))

cm = calls[named].copy()
cm["月"] = cm.ts.dt.strftime("%Y-%m")
mt = cm.groupby("月").agg(呼び出し=("conc", "size"), 並行率=("conc", "mean"),
                          人=("user_id", "nunique")).reset_index()
mt["並行率"] = (mt["並行率"] * 100).round(2)
for _, r in mt.iterrows():
    desc(f"月ごと(補っていない人)・{r['月']}", 呼び出し=int(r["呼び出し"]), 並行率=r["並行率"], 人=int(r["人"]))

# 並行の相手のリポジトリ(セッションの組)
def partner_pairs(c, w_min=W):
    """窓の中で同時に動いていたセッションの組。窓に入ってきたセッションと、そのとき動いていたセッションだけを組にする。"""
    wn = int(w_min * 60 * 1e9)
    pairs = set()
    for _, g in c.groupby("user_id", sort=False):
        t = _ns(g.ts)
        s = g.session_id.to_numpy()
        cnt = {}
        lo = 0
        for i in range(len(g)):
            while t[lo] < t[i] - wn:
                cnt[s[lo]] -= 1
                if cnt[s[lo]] == 0:
                    del cnt[s[lo]]
                lo += 1
            if s[i] not in cnt:  # 新しく窓に入ったセッション
                for o in cnt:
                    pairs.add((o, s[i]) if o < s[i] else (s[i], o))
            cnt[s[i]] = cnt.get(s[i], 0) + 1
    return pairs


pairs = partner_pairs(calls[named].sort_values(["user_id", "ts"]))  # セッションの組
srepo = calls.groupby("session_id").repo_id.agg(lambda x: x.mode().iat[0] if len(x.mode()) else None)
pq = pd.DataFrame(list(pairs), columns=["a", "b"])
pq["ra"], pq["rb"] = pq.a.map(srepo), pq.b.map(srepo)
desc("並行のセッションの組", 組=len(pq), 同じリポジトリ=round(float((pq.ra == pq.rb).mean()) * 100, 1))
pd.DataFrame(DESC).to_csv(f"{OUT_DIR}/parallel_desc.csv", index=False)


# ---------------------------------------------------------------- (C) 返事の遅れ
print("== (C) 返事の遅れ ==", flush=True)
ent = set(con.sql("""select distinct session_id from 'data/derived/tool_calls_cond.parquet'
                     where is_entireio""").df().session_id)
pr = con.sql("""select session_id, turn_number t, timestamp ts, char_count,
                       row_number() over (partition by session_id order by timestamp, turn_number) rn
                from 'data/swe-chat/conversations.parquet'
                where agent = 'Claude Code' and turn_type = 'user_prompt' and timestamp is not null
                  and content not like '[Request interrupted%' and content not like '<%'""").df()
pr = pr[~pr.session_id.isin(ent) & (pr.rn > 1)]
ag = con.sql("""select session_id, timestamp ts from 'data/swe-chat/conversations.parquet'
                where agent = 'Claude Code' and timestamp is not null
                  and turn_type in ('tool_result', 'assistant_response')""").df()
ag = ag[~ag.session_id.isin(ent)].sort_values("ts", kind="mergesort")
pr = pr.sort_values("ts", kind="mergesort")
lat = pd.merge_asof(pr, ag.rename(columns={"ts": "wait_ts"}), left_on="ts", right_on="wait_ts",
                    by="session_id", allow_exact_matches=False)
lat = lat[lat.wait_ts.notna()].copy()
lat["sec"] = (lat.ts - lat.wait_ts).dt.total_seconds()
lat = lat[lat.sec > 0]
smap = calls.groupby("session_id").agg(user_id=("user_id", "first"), user_inferred=("user_inferred", "first"))
lat = lat.join(smap, on="session_id", how="inner")
lat["user_inferred"] = lat.user_inferred.astype(bool)
long = lat.sec > 6 * 3600
print(f"  待ち {len(lat):,}(6 時間超 {int(long.sum()):,} = {long.mean() * 100:.1f}% は本体から外す)", flush=True)
lat = lat[~long].copy()
lat["ts"] = lat["wait_ts"]  # 並行度は「待ちに入った時刻」で測る
LC = f"{OUT_DIR}/parallel_waits.parquet"
if os.environ.get("CCC5_CACHE") == "1" and os.path.exists(LC):
    lat = pd.read_parquet(LC)
else:
    lat = conc_for_points(lat, calls, windows=(2, 5, 10))
    lat.to_parquet(LC, index=False)
lat["g"] = (lat[f"conc_back_{W}"] >= 1).astype(int)
lat["y60"] = (lat.sec <= 60).astype(int)
lat["y300"] = (lat.sec <= 300).astype(int)
lat["logsec"] = np.log10(lat.sec)
lat["hour"] = lat.wait_ts.dt.hour // 6
lat["pos"] = pd.cut(lat.rn, [0, 3, 10, 30, 10 ** 9], labels=["2-3", "4-10", "11-30", "31+"])
LN = lat[~lat.user_inferred]
print(f"  本体 {len(LN):,} 件・{LN.user_id.nunique()} 人。中央値 並行 {LN[LN.g == 1].sec.median():.0f} 秒 対 "
      f"単独 {LN[LN.g == 0].sec.median():.0f} 秒", flush=True)
for y, sc, u in (("y60", 100, "%"), ("y300", 100, "%"), ("logsec", 1, "log10秒")):
    cmp(LN, y, "g", "user_id", "user_id", "C", f"返事の遅れ・{y}", "同じ人の中", sc, u)
    cmp(LN, y, "g", "session_id", "user_id", "C", f"返事の遅れ・{y}", "同じセッションの中", sc, u)
    LN2 = LN.copy()
    LN2["st"] = LN2.user_id + "|" + LN2.hour.astype(str) + "|" + LN2.pos.astype(str)
    cmp(LN2, y, "g", "st", "user_id", "C", f"返事の遅れ・{y}", "人×時間帯×位置", sc, u)
    cmp(lat, y, "g", "user_id", "user_id", "C", f"返事の遅れ・{y}", "補った人も入れる", sc, u)
for w in (2, 10):
    LN[f"g{w}"] = (LN[f"conc_back_{w}"] >= 1).astype(int)
    cmp(LN, "y60", f"g{w}", "user_id", "user_id", "C", "返事の遅れ・y60", f"窓 {w} 分", 100, "%")
LN["g2plus"] = np.where(LN[f"conc_back_{W}"] >= 2, 1, np.where(LN[f"conc_back_{W}"] == 0, 0, np.nan))
cmp(LN, "y60", "g2plus", "user_id", "user_id", "C", "返事の遅れ・y60", "2 本以上 対 単独", 100, "%")


# ---------------------------------------------------------------- (D) 聞かれた場面
print("== (D) 聞かれた場面 ==", flush=True)
au = con.sql("""select session_id, user_id, ts, act, action_c, asked, cell, cell_narrow, strict,
                       perm_mode, mode_group, requested, answer
                from 'data/derived/ask_units.parquet' where asked and ts is not null""").df()
au = au.join(smap[["user_inferred"]], on="session_id", how="left")
au["user_inferred"] = au.user_inferred.fillna(True).astype(bool)
AC = f"{OUT_DIR}/parallel_asks.parquet"
if os.environ.get("CCC5_CACHE") == "1" and os.path.exists(AC):
    au = pd.read_parquet(AC)
else:
    au = conc_for_points(au, calls, windows=(2, 5, 10))
    au.to_parquet(AC, index=False)
au["g"] = (au[f"conc_back_{W}"] >= 1).astype(int)
au["yes"] = (au.cell == "聞いたが「はい」だけ").astype(int)
au["yesn"] = (au.cell_narrow == "聞いたが「はい」だけ").astype(int)
au["alen"] = au.answer.fillna("").str.len()
au["short"] = (au.alen <= 15).astype(int)
AN = au[(~au.user_inferred) & au.strict]
print(f"  聞いた場面(厳しい版・補っていない人) {len(AN):,}・{AN.user_id.nunique()} 人。"
      f"並行 {AN.g.mean() * 100:.1f}%  はいだけ 並行 {AN[AN.g == 1].yes.mean() * 100:.1f}% 対 "
      f"単独 {AN[AN.g == 0].yes.mean() * 100:.1f}%", flush=True)
for y, sc, u in (("yes", 100, "%"), ("yesn", 100, "%"), ("short", 100, "%"), ("alen", 1, "文字")):
    cmp(AN, y, "g", "user_id", "user_id", "D", f"はいだけ・{y}", "同じ人の中", sc, u)
    A2 = AN.copy()
    A2["st"] = A2.user_id + "|" + A2.act.astype(str)
    cmp(A2, y, "g", "st", "user_id", "D", f"はいだけ・{y}", "人×行為", sc, u)
    A3 = AN.copy()
    A3["st"] = A3.user_id + "|" + A3.act.astype(str) + "|" + A3.mode_group.astype(str)
    cmp(A3, y, "g", "st", "user_id", "D", f"はいだけ・{y}", "人×行為×モード", sc, u)
cmp(au[au.strict], "yes", "g", "user_id", "user_id", "D", "はいだけ・yes", "補った人も入れる", 100, "%")
cmp(au[~au.user_inferred], "yes", "g", "user_id", "user_id", "D", "はいだけ・yes", "広い版", 100, "%")
pd.DataFrame(OUT).to_csv(f"{OUT_DIR}/parallel_latency.csv", index=False)


# ---------------------------------------------------------------- (E) 止める率(記述)
print("== (E) 止める率(そろえた記述)==", flush=True)
calls = calls.sort_values(["session_id", "ts", "turn_number", "tool_call_id"]).reset_index(drop=True)
calls["idx"] = calls.groupby("session_id").cumcount()
ti = con.sql("""select session_id, ts from 'data/derived/turn_interrupts.parquet' where ts is not null""").df()
cpos = {s: _ns(g.ts) for s, g in calls.groupby("session_id")}
cbase = calls.groupby("session_id").apply(lambda g: g.index[0], include_groups=False).to_dict()
calls["interrupted_after"] = 0
hit = []
for s, g in ti.groupby("session_id"):
    arr = cpos.get(s)
    if arr is None:
        continue
    p = np.searchsorted(arr, _ns(g.ts), "left") - 1  # 直前の呼び出し
    p = p[p >= 0]
    hit.extend((cbase[s] + p).tolist())
calls.loc[pd.Index(hit).unique(), "interrupted_after"] = 1
calls["reject"] = (calls.outcome != "ok").astype(int)
calls["stop"] = ((calls.reject == 1) | (calls.interrupted_after == 1)).astype(int)
calls["dep"] = pd.cut(calls.depth_n.fillna(-1), [-2, 1, 5, 30, 10 ** 9], labels=["0-1", "2-5", "6-30", "31+"])
calls["g"] = (calls[f"conc_back_{W}"] >= 1).astype(int)
CN = calls[~calls.user_inferred]
for y in ("stop", "reject", "interrupted_after"):
    cmp(CN, y, "g", "user_id", "user_id", "E", f"止める率・{y}", "同じ人の中", 1000, "‰")
    C2 = CN.copy()
    C2["st"] = C2.user_id + "|" + C2.dep.astype(str)
    cmp(C2, y, "g", "st", "user_id", "E", f"止める率・{y}", "人×深さ", 1000, "‰")
    C3 = CN.copy()
    C3["st"] = C3.user_id + "|" + C3.dep.astype(str) + "|" + C3.action_c.astype(str) + "|" + C3.perm_mode.astype(str)
    cmp(C3, y, "g", "st", "user_id", "E", f"止める率・{y}", "人×深さ×行為×モード", 1000, "‰")
# 深さそのものが並行とどれだけ絡むか(交絡の大きさを示す)
dd = CN.groupby("g").depth_n.median()
print(f"  深さ(人の発話からの呼び出し数)の中央値: 並行 {dd.get(1, np.nan):.0f} 対 単独 {dd.get(0, np.nan):.0f}", flush=True)
pd.DataFrame(OUT).to_csv(f"{OUT_DIR}/parallel_stops.csv", index=False)


# ---------------------------------------------------------------- (F) 2 本目が始まる瞬間
print("== (F) 2 本目が始まる瞬間 ==", flush=True)
PRE = POST = 40
first = calls.groupby("session_id").ts.min()
sess = calls.groupby("session_id").agg(user_id=("user_id", "first"), ui=("user_inferred", "first"),
                                       t0=("ts", "min"), t1=("ts", "max"), n=("ts", "size"))
pcount = pr.groupby("session_id").size()  # 人の発話の数(セッション)
prompts = {s: _ns(g.ts) for s, g in pr.groupby("session_id")}
# 注: ask_units.tool_call_id は全行 null なので、聞いた場面を呼び出しに結び付けられない
#     → イベントスタディの結果から「聞いた率」は外した。

episodes = []
for u, g in sess.groupby("user_id"):
    starts = g.t0.sort_values()
    for s, r in g.iterrows():
        later = starts[(starts > r.t0) & (starts < r.t1)]
        later = later[later.index != s]
        if len(later) == 0:
            continue
        shock = later.iloc[0]
        arr = calls[calls.session_id == s]
        k = int(np.searchsorted(_ns(arr.ts), np.int64(pd.Timestamp(shock).value), "left"))
        if k < PRE or len(arr) - k < POST:
            continue
        episodes.append(dict(session_id=s, user_id=u, ui=r.ui, k=k, n=len(arr), kind="実際"))
ep = pd.DataFrame(episodes)
print(f"  2 本目の瞬間 {len(ep)} 件・{ep.user_id.nunique()} 人(補っていない人 "
      f"{ep[~ep.ui].user_id.nunique()} 人・{int((~ep.ui).sum())} 件)", flush=True)

# 偽の瞬間: 並行が一度も起きなかったセッションの、同じ分布の位置
rng2 = np.random.default_rng(SEED)
noconc = calls.groupby("session_id").agg(mx=(f"conc_back_{W}", "max"), n=("ts", "size"),
                                         user_id=("user_id", "first"), ui=("user_inferred", "first"))
noconc = noconc[(noconc.mx == 0) & (noconc.n >= PRE + POST)]
frac = (ep.k / ep.n).to_numpy()
pl = []
for s, r in noconc.sort_index().iterrows():
    f = float(rng2.choice(frac))
    k = int(np.clip(round(f * r.n), PRE, r.n - POST))
    pl.append(dict(session_id=s, user_id=r.user_id, ui=r.ui, k=k, n=int(r.n), kind="偽"))
ep = pd.concat([ep, pd.DataFrame(pl)], ignore_index=True)
print(f"  偽の瞬間 {len(pl)} 件", flush=True)

rows = []
cg = {s: g for s, g in calls.groupby("session_id")}
for _, r in ep.iterrows():
    g = cg[r.session_id]
    lo, hi = max(0, r.k - PRE), min(len(g), r.k + POST)
    w = g.iloc[lo:hi]
    e = np.arange(lo, hi) - r.k
    tarr = _ns(w.ts)
    pt = prompts.get(r.session_id, np.array([], dtype="int64"))
    npr = np.zeros(len(w))
    if len(pt):
        pos = np.searchsorted(tarr, pt, "left") - 1
        for q in pos[(pos >= 0) & (pos < len(w))]:
            npr[q] += 1
    rows.append(pd.DataFrame(dict(session_id=r.session_id, user_id=r.user_id, ui=r.ui, kind=r.kind,
                                  e=e, stop=w.stop.to_numpy(), reject=w.reject.to_numpy(),
                                  interrupted_after=w.interrupted_after.to_numpy(),
                                  prompt=npr)))
EV = pd.concat(rows, ignore_index=True)
EV["post"] = (EV.e >= 0).astype(int)
EV["bin"] = pd.cut(EV.e, np.arange(-PRE, POST + 1, 10), right=False)
EVN = EV[~EV.ui]


def did(d, y):
    """重ねた差の差: (実際の 後−前) − (偽の 後−前)。人を単位の bootstrap。"""
    a = d.groupby(["user_id", "kind", "post"])[y].agg(["size", "sum"]).reset_index()
    users = np.sort(a.user_id.unique())
    ui_ = pd.factorize(a.user_id.to_numpy(), sort=True)[0]

    def est(wc):
        w = wc[ui_]
        out = {}
        for kk in ("実際", "偽"):
            for pp in (0, 1):
                m = (a.kind.to_numpy() == kk) & (a.post.to_numpy() == pp)
                nn = (a["size"].to_numpy() * w)[m].sum()
                ss = (a["sum"].to_numpy() * w)[m].sum()
                out[(kk, pp)] = ss / nn if nn > 0 else np.nan
        return (out[("実際", 1)] - out[("実際", 0)]) - (out[("偽", 1)] - out[("偽", 0)]), \
               out[("実際", 1)] - out[("実際", 0)], out[("偽", 1)] - out[("偽", 0)], out[("実際", 0)]

    pt_ = est(np.ones(len(users)))
    bs = np.array([est(rng.multinomial(len(users), np.ones(len(users)) / len(users)).astype(float))
                   for _ in range(B)])
    sc = 1000
    row = dict(節="F", 比べ=f"2 本目の瞬間・{y}", 版="重ねた差の差", 尺度="‰",
               もとの率=pt_[3] * sc, 実際=pt_[1] * sc, 偽=pt_[2] * sc, 差=pt_[0] * sc,
               lo95=np.nanpercentile(bs[:, 0], 2.5) * sc, hi95=np.nanpercentile(bs[:, 0], 97.5) * sc,
               SE=np.nanstd(bs[:, 0], ddof=1) * sc, MDE=K_MDE * np.nanstd(bs[:, 0], ddof=1) * sc,
               人=int(d.user_id.nunique()), n_1=int(d[d.post == 1].shape[0]), n_0=int(d[d.post == 0].shape[0]))
    OUT.append(row)
    print(f"  [F] {y}: 前 {row['もとの率']:.2f}‰  実際 {row['実際']:+.2f}  偽 {row['偽']:+.2f}  "
          f"差の差 {row['差']:+.2f} [{row['lo95']:+.2f}, {row['hi95']:+.2f}]  人 {row['人']}", flush=True)
    return row


for y in ("stop", "reject", "interrupted_after", "prompt"):
    did(EVN, y)
curve = EV.groupby(["kind", "bin", "ui"], observed=True)[["stop", "prompt"]].mean().reset_index()
curve.to_csv(f"{OUT_DIR}/parallel_eventstudy_curve.csv", index=False)
pd.DataFrame(OUT).to_csv(f"{OUT_DIR}/parallel_eventstudy.csv", index=False)


# ---------------------------------------------------------------- (G) 注意の予算
# 「同時に N 本走らせると、人の手数は N 倍になるのか、それとも一定のままか」。
# 人 × 10 分の枠ごとに、動いていたセッションの数 N と、その枠の中の 人の手数(発話・止め)・呼び出し数を数える。
# N が増えても人の手数が変わらなければ、注意は決まった量(予算)で、1 本あたりの見張りは 1/N に薄まる。
print("== (G) 注意の予算 ==", flush=True)
bk = calls[["user_id", "session_id", "ts", "stop", "user_inferred"]].copy()
bk["slot"] = bk.ts.dt.floor("10min")
agg = bk.groupby(["user_id", "slot"]).agg(N=("session_id", "nunique"), 呼び出し=("ts", "size"),
                                           止め=("stop", "sum"), ui=("user_inferred", "first")).reset_index()
prs = pr.join(smap[["user_id"]], on="session_id", how="inner").copy()
prs["slot"] = prs.ts.dt.floor("10min")
pc = prs.groupby(["user_id", "slot"]).size().rename("発話")
agg = agg.join(pc, on=["user_id", "slot"]).fillna({"発話": 0})
agg["手数"] = agg["発話"] + agg["止め"]
agg["Ncat"] = pd.cut(agg.N, [0, 1, 3, 8, 10 ** 9], labels=["1", "2-3", "4-8", "9+"])
GN = agg[~agg.ui]
print(f"  枠 {len(GN):,}・{GN.user_id.nunique()} 人", flush=True)
tab = GN.groupby("Ncat", observed=True).agg(枠=("N", "size"), 人=("user_id", "nunique"),
                                            呼び出し=("呼び出し", "mean"), 発話=("発話", "mean"),
                                            止め=("止め", "mean"), 手数=("手数", "mean")).round(3)
print(tab.to_string(), flush=True)
tab.reset_index().to_csv(f"{OUT_DIR}/parallel_budget_table.csv", index=False)
for lv in ("2-3", "4-8", "9+"):
    d = GN[GN.Ncat.isin(["1", lv])].copy()
    d["g"] = (d.Ncat == lv).astype(int)
    for y, u in (("手数", "件/10分"), ("発話", "件/10分"), ("止め", "件/10分"), ("呼び出し", "件/10分")):
        cmp(d, y, "g", "user_id", "user_id", "G", f"注意の予算・{y}", f"N={lv} 対 N=1", 1, u)
# 1 本あたり: 呼び出しあたりの手数(‰)
GN2 = GN.copy()
for nm in ("手数", "発話", "止め"):
    GN2[nm + "率"] = GN2[nm] / GN2["呼び出し"]
for lv in ("2-3", "4-8", "9+"):
    d = GN2[GN2.Ncat.isin(["1", lv])].copy()
    d["g"] = (d.Ncat == lv).astype(int)
    for nm in ("手数", "発話", "止め"):
        cmp(d, nm + "率", "g", "user_id", "user_id", "G",
            f"注意の予算・呼び出しあたりの{nm}", f"N={lv} 対 N=1", 1000, "‰")
pd.DataFrame(OUT).to_csv(f"{OUT_DIR}/parallel_budget.csv", index=False)


# ---------------------------------------------------------------- (H) 並行の度合いごと(用量反応)
print("== (H) 並行の度合いごと ==", flush=True)


def cat(v):
    return pd.cut(v, [-1, 0, 1, 3, 8, 10 ** 9], labels=["0", "1", "2-3", "4-8", "9+"])


for nm, d, y, sc, u in (("返事が 60 秒以内", LN, "y60", 100, "%"),
                        ("はいだけ", AN, "yes", 100, "%"),
                        ("止める率", CN, "stop", 1000, "‰")):
    d = d.copy()
    d["cat"] = cat(d[f"conc_back_{W}"])
    for lv in ("1", "2-3", "4-8", "9+"):
        dd = d[d.cat.isin(["0", lv])].copy()
        dd["g"] = (dd.cat == lv).astype(int)
        cmp(dd, y, "g", "user_id", "user_id", "H", f"{nm}・度合い", f"{lv} 対 0", sc, u)
pd.DataFrame(OUT).to_csv(f"{OUT_DIR}/parallel_dose.csv", index=False)
print("== 終わり(全部)==", flush=True)
