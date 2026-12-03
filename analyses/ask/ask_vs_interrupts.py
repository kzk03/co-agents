"""HHH11: 主張 5(エージェントが聞く場所と人が止める場所がずれる)を、確認画面と関係のない人の中断で確かめる。
重い行為ごとに、聞いた割合(ask_2x2_by_action.csv)と、
  聞かずに止められた率(確認画面での拒否が中心)/ ターンの途中の中断を直前の行為で数えた率(画面と関係ない)
の順位相関を出す。
出力: data/derived/ask_vs_interrupts.csv
実行: docker compose run --rm -T app python analyses/ask/ask_vs_interrupts.py
"""
import duckdb
import pandas as pd

a = pd.read_csv("data/derived/ask_2x2_by_action.csv").set_index("act")
n = a[["聞いて人が決めた", "聞いたが「はい」だけ", "聞かずに止められた", "聞かずに通った"]].sum(axis=1)
a["聞かずに止められた率"] = 1000 * a.聞かずに止められた / (a.聞かずに止められた + a.聞かずに通った)
calls = duckdb.sql("""select action, count(*) n from 'data/derived/tool_calls_cond.parquet' where not is_entireio group by 1""").df().set_index("action").n
ti = pd.read_parquet("data/derived/turn_interrupts.parquet")
a["中断の率"] = 1000 * ti.action.value_counts().reindex(a.index).fillna(0) / calls.reindex(a.index)
t = a[["聞いた割合%", "聞かずに止められた率", "中断の率"]].round(2)
t.to_csv("data/derived/ask_vs_interrupts.csv")
print(t.sort_values("聞いた割合%").to_string())
print(f"\n順位相関: 聞いた割合 対 聞かずに止められた率 {t['聞いた割合%'].corr(t.聞かずに止められた率, method='spearman'):.2f}、"
      f"聞いた割合 対 中断の率 {t['聞いた割合%'].corr(t.中断の率, method='spearman'):.2f}(行為 {len(t)} 個)")
