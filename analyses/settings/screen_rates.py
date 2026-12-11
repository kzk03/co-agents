"""LLL-C2: 分母を「確認画面が出るはずの呼び出し」にしたとき、行為ごとの拒否率の差は縮むか。

何をするか:
  analyses/settings/screen_infer.py の判定(screen_expected=厳しめ、screen_expected_lenient=緩め)を使い、
  default / acceptEdits モードの呼び出しについて、行為(action)ごとに
    rate_naive   : 拒否 / 全呼び出し(これまでの素朴な率)
    rate_screen  : 「出るはず」の呼び出しでの拒否 / 「出るはず」の呼び出し(画面 1 回あたりの拒否率、厳しめ)
    rate_screen_l: 同じく緩めの判定で
    intr_noscreen: 「出ないはず」の呼び出しのうち、その直後にターンの途中の中断が来た割合(厳しめの判定で)
    intr_screen  : 「出るはず」の呼び出しでの同じ割合(比べるため)
  を ‰(1000 回あたり)と Wilson の 95% 区間で出す。
  範囲は 2 通り: all(default/acceptEdits のすべて)と known(リポジトリの設定が表にあるセッションだけ)。
  行為の間の開き: git_push, git_commit の率を、読むだけの行為(read_only=読むだけの Bash、git_read)の率で割った倍率。
  read(Read/Grep/Glob の道具)は権限の要らない道具なので「出るはず」の呼び出しが 0 件になり、画面あたりの率は出せない。

使ったデータ(行数は実行時に表示):
  data/derived/screen_infer.parquet  全列(analyses/settings/screen_infer.py の出力、88,908 行)
  data/derived/turn_interrupts.parquet  列: session_id, t_call(中断の直前の呼び出しの turn_number)
      対象の呼び出しに当たった中断は 190 件(拒否は 391 件)
      呼び出し (session_id, turn_number) = (session_id, t_call) なら「直後に中断」とする
出力: data/derived/screen_rates.csv(scope × action の表。率は ‰)
再現手順:
  前提: data/derived/screen_infer.parquet(先に analyses/settings/screen_infer.py)、
        data/derived/turn_interrupts.parquet(analyses/interrupts/turn_interrupts.py)。
        それぞれの前提は pipeline/tool_calls.py → permission_mode.py → conditions.py、settings_at_session.py
  実行: docker compose run --rm -T app python analyses/settings/screen_infer.py
        docker compose run --rm -T app python analyses/settings/screen_rates.py
  乱数: 使わない
"""
import duckdb
import numpy as np
import pandas as pd

MIN_N = 200  # 表示する行為の最低の呼び出し数(CSV には全部書く)

con = duckdb.connect()
d = con.sql("select * from 'data/derived/screen_infer.parquet'").df()
it = con.sql("""select distinct session_id, cast(t_call as bigint) turn_number
                from 'data/derived/turn_interrupts.parquet' where t_call is not null""").df()
it["intr"] = True
d = d.merge(it, on=["session_id", "turn_number"], how="left")
d["intr"] = d.intr.fillna(False).astype(bool)
d["rej"] = d.outcome == "rejected"
print(f"呼び出し {len(d):,}(拒否 {int(d.rej.sum())}、直後に中断 {int(d.intr.sum())})")


def wilson(k, n, z=1.96):
    if n == 0:
        return np.nan, np.nan
    p = k / n
    c = (p + z * z / (2 * n)) / (1 + z * z / n)
    h = z * np.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / (1 + z * z / n)
    return c * 1000 - h * 1000, c * 1000 + h * 1000


def rate(k, n):
    return k / n * 1000 if n else np.nan


rows = []
scopes = {"all": d, "known": d[d.settings_status != "unknown"]}
for scope, s in scopes.items():
    for act, g in list(s.groupby("action")) + [("(ALL)", s)]:
        e, el = g[g.screen_expected], g[g.screen_expected_lenient]
        ne = g[~g.screen_expected]
        r = {"scope": scope, "action": act, "calls": len(g), "rejected": int(g.rej.sum()),
             "rate_naive": rate(g.rej.sum(), len(g)),
             "n_screen": len(e), "rej_screen": int(e.rej.sum()), "rate_screen": rate(e.rej.sum(), len(e)),
             "n_screen_l": len(el), "rej_screen_l": int(el.rej.sum()), "rate_screen_l": rate(el.rej.sum(), len(el)),
             "share_screen": len(e) / len(g),
             "n_noscreen": len(ne), "intr_noscreen_k": int(ne.intr.sum()), "intr_noscreen": rate(ne.intr.sum(), len(ne)),
             "intr_screen_k": int(e.intr.sum()), "intr_screen": rate(e.intr.sum(), len(e))}
        r["lo_naive"], r["hi_naive"] = wilson(r["rejected"], r["calls"])
        r["lo_screen"], r["hi_screen"] = wilson(r["rej_screen"], r["n_screen"])
        r["lo_intr_noscreen"], r["hi_intr_noscreen"] = wilson(r["intr_noscreen_k"], r["n_noscreen"])
        rows.append(r)
t = pd.DataFrame(rows)
t.to_csv("data/derived/screen_rates.csv", index=False)

pd.set_option("display.width", 250)
pd.set_option("display.max_columns", None)
for scope in scopes:
    x = t[(t.scope == scope) & (t.calls >= MIN_N)].sort_values("rate_screen", ascending=False)
    print(f"\n== {scope}: 行為ごとの拒否率(‰)。screen=厳しめ、screen_l=緩め。share_screen=「出るはず」の割合")
    print(x[["action", "calls", "rejected", "rate_naive", "share_screen", "n_screen", "rej_screen", "rate_screen",
             "lo_screen", "hi_screen", "n_screen_l", "rate_screen_l"]].round(2).to_string(index=False))
    print(f"\n== {scope}: 直後のターン中断の率(‰)。「出ないはず」と「出るはず」で")
    print(x.sort_values("n_noscreen", ascending=False)[["action", "n_noscreen", "intr_noscreen_k", "intr_noscreen",
          "lo_intr_noscreen", "hi_intr_noscreen", "n_screen", "intr_screen_k", "intr_screen"]].round(2).to_string(index=False))
    # 行為の間の開き
    a = x.set_index("action")
    print(f"\n== {scope}: 倍率(重い行為 / 読むだけの行為)")
    for hi in ["git_push", "git_commit"]:
        for lo in ["read_only", "git_read", "read"]:
            if hi in a.index and lo in a.index:
                f = lambda c: a.at[hi, c] / a.at[lo, c] if a.at[lo, c] and a.at[lo, c] > 0 else np.nan
                print(f"  {hi:10s} / {lo:9s}: 素朴 {f('rate_naive'):5.1f}x  画面あたり(厳しめ) {f('rate_screen'):5.1f}x"
                      f"  画面あたり(緩め) {f('rate_screen_l'):5.1f}x")
