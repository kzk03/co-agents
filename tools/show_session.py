"""1 つのセッションの会話を、読める Markdown にして書き出す(実データを目で見るための道具)。

使い方(リポジトリの直下で):
  # セッションを指定
  docker compose run --rm -T app python tools/show_session.py <session_id>
  # 止められた場面からランダムに選ぶ(ラベルで絞れる: やめさせた / 確認してから通した / 直させた / 除外)
  docker compose run --rm -T app python tools/show_session.py --veto 修正
  # 行為でも絞れる(git_commit, git_push, file_edit など)
  docker compose run --rm -T app python tools/show_session.py --veto やめさせた --act git_push
  # 止めた場面の前後だけ(前 15 行、後 40 行)
  docker compose run --rm -T app python tools/show_session.py --veto 直させた --around
出力: docs/inspection/sessions/<session_id 先頭 8 文字>_<repo>.md(VS Code などで開く)
  止められた呼び出しには ⛔ と、veto_labels のラベル(K=3)を付ける。
"""
import argparse
import json
import re
from pathlib import Path

import duckdb
import pandas as pd

C = "'data/swe-chat/conversations.parquet'"
OUT = Path("docs/inspection/sessions")
SKIP = {"progress", "file_snapshot", "queue_operation"}
ICON = {"user_prompt": "👤 人", "assistant_response": "🤖 エージェント", "assistant_thinking": "💭 思考",
        "tool_use": "🔧 ツール", "tool_result": "📄 結果", "system_injected": "⚙ 差し込み", "summary": "📝 要約",
        "system_event": "⚙ イベント"}
MAXLEN = {"tool_result": 600, "assistant_thinking": 400, "system_injected": 300}

ap = argparse.ArgumentParser()
ap.add_argument("session_id", nargs="?")
ap.add_argument("--veto", help="止められた場面から選ぶ。ラベル(やめさせた / 確認してから通した / 直させた / 除外)か all")
ap.add_argument("--act", help="行為で絞る(git_commit など)")
ap.add_argument("--around", action="store_true", help="止めた場面の前後だけ出す")
ap.add_argument("--seed", type=int, default=None)
a = ap.parse_args()

lab = pd.read_parquet("data/derived/veto_labels.parquet")
focus = None
if a.veto:
    v = lab[~lab.is_entireio.fillna(False)]
    if a.veto != "all":
        v = v[v.label_k3 == a.veto]
    if a.act:
        v = v[v.act == a.act]
    if v.empty:
        raise SystemExit("当てはまる場面がありません")
    r = v.sample(1, random_state=a.seed).iloc[0]
    sid, focus = r.session_id, int(r.t)
    print(f"選んだ場面: {r.act} / {r.label_k3}({r.result_k3}) / turn {focus}")
elif a.session_id:
    sid = a.session_id
else:
    raise SystemExit("session_id か --veto を指定してください")

meta = duckdb.sql(f"""select s.session_id, s.repo_id, r.url, s.agent, s.branch, s.created_at, s.prompt_count,
                             s.viewer_url_hf, s.viewer_url_entireio
                      from 'data/swe-chat/sessions.parquet' s left join 'data/swe-chat/repositories.parquet' r
                      using (repo_id) where s.session_id = '{sid}'""").df()
if meta.empty:
    raise SystemExit(f"セッションが見つかりません: {sid}")
m = meta.iloc[0]
rows = duckdb.sql(f"""select turn_number t, turn_type, tool_name, tool_call_id, command, file_path, tool_input_json,
                             content, timestamp from {C} where session_id = '{sid}' order by turn_number""").df()
rows = rows[rows.turn_type.isin(ICON.keys()) & ~rows.turn_type.isin(SKIP)]  # 添付・タイトルなどの雑音は出さない
rows = rows[~((rows.turn_type == "assistant_thinking") & (rows.content.fillna("").str.strip() == ""))]
if a.around and focus is not None:
    rows = rows[(rows.t >= focus - 15) & (rows.t <= focus + 40)]
vl = lab[lab.session_id == sid].set_index("tool_call_id")
calls = duckdb.sql(f"""select tool_call_id, action, outcome from 'data/derived/tool_calls_cond.parquet'
                       where session_id = '{sid}'""").df().set_index("tool_call_id")


def quote(s):
    return "\n".join("> " + ln for ln in str(s).splitlines()) or "> "


def edit_diff(js):
    """Edit/Write の入力を、書き換え前・後として見せる"""
    try:
        d = json.loads(js)
    except Exception:
        return None
    if "old_string" in d or "new_string" in d:
        old, new = str(d.get("old_string", ""))[:800], str(d.get("new_string", ""))[:800]
        return "```diff\n" + "\n".join("- " + x for x in old.splitlines()) + "\n" + \
               "\n".join("+ " + x for x in new.splitlines()) + "\n```"
    if "content" in d:
        return "```\n" + str(d["content"])[:800] + "\n```"
    return None


out = [f"# {m.url or m.repo_id}", "",
       f"- session_id: `{sid}`", f"- エージェント: {m.agent} / ブランチ: {m.branch} / 開始: {m.created_at} / 人の発話: {m.prompt_count}",
       f"- Hugging Face の生の記録: {m.viewer_url_hf}", f"- Entire の画面: {m.viewer_url_entireio}",
       f"- 止められた呼び出し: {len(vl)} 件(⛔ の行)", ""]
if focus is not None:
    out.append(f"注目する場面: [t={focus}]" + (" の前後のみ" if a.around else ""))
    out.append("")
for r in rows.itertuples():
    head = ICON.get(r.turn_type, r.turn_type)
    mark = ""
    if r.turn_type == "tool_use":
        c = calls.loc[r.tool_call_id] if r.tool_call_id in calls.index else None
        act = c.action if c is not None else ""
        head += f" {r.tool_name}({act})"
        if c is not None and c.outcome in ("rejected", "interrupted"):
            mark = " ⛔ " + ("拒否" if c.outcome == "rejected" else "中断")
            if r.tool_call_id in vl.index:
                x = vl.loc[r.tool_call_id]
                mark += f" → **{x.label_k3}**({x.result_k3}、K=3)"
    star = " ◀ 注目" if r.t == focus else ""
    level = "###" if r.turn_type == "user_prompt" else "####"
    out.append(f"{level} [t={r.t}] {head}{mark}{star}  <sub>{str(r.timestamp)[:19]}</sub>")
    if r.turn_type == "tool_use":
        if isinstance(r.command, str) and r.command:
            out.append("```bash\n" + r.command[:1500] + "\n```")
        elif isinstance(r.file_path, str) and r.file_path:
            out.append(f"`{r.file_path}`")
            d = edit_diff(r.tool_input_json)
            if d:
                out.append(d)
        else:
            out.append("```json\n" + str(r.tool_input_json)[:600] + "\n```")
    else:
        text = str(r.content or "")
        n = MAXLEN.get(r.turn_type)
        if n and len(text) > n:
            text = text[:n] + f" …(残り {len(text) - n} 文字)"
        out.append(quote(text))
    out.append("")

OUT.mkdir(parents=True, exist_ok=True)
name = re.sub(r"[^\w.-]", "_", (m.repo_id or "repo").replace("/", "__"))
path = OUT / f"{sid[:8]}_{name}.md"
path.write_text("\n".join(out), encoding="utf-8")
print("書き出し:", path, f"({len(rows)} 行)")
