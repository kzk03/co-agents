"""NNN3: Human.md の項目を「前半のセッションだけ」から決まった手順で作る(手順を明示する)。

何をするか(手順):
  0. 対象: tool_calls_cond.parquet のセッション(is_entireio と repo 'entireio/cli' を除く)。人ごとにセッションを開始時刻順に並べ、
     順位 i < 件数 k × SPLIT(既定 0.5 = 中央)を前半、残りを後半とする。項目は前半だけから作る(後半は humanmd_eval.py の評価用)。
  1. 行為(6 つ): commit = git_commit、push = git_push、PR作成 = gh_pr_create、merge = gh_pr_merge・git_merge、
     deploy・publish = deploy・publish、削除 = delete。
  2. セッション × 行為ごとに、ログの構造の印だけで次を立てる:
       自分で   : commit は lib/self_commit.py の self、push は analyses/humanmd/self_push.py の self(人が commit・push した)。
                  ほかの行為は人が自分でやったかをログから取れないので常に偽。
       止めた   : veto_labels.parquet の止め(label_k3 ≠ 除外)がその行為にある
       聞いて決めた: ask_units.parquet の cell = 聞いて人が決めた
       はいだけ : ask_units.parquet の cell = 聞いたが「はい」だけ
       黙って通った: ask_units.parquet の cell = 聞かずに通った
       頼まれた : エージェントのその行為の呼び出しのうち requested_v2.parquet の requested_v2 = 真のものがある(評価の補助にだけ使う)
       起きた   : 自分で か、エージェントの呼び出し(結果を問わず)か、聞いた場面(ask_units の asked)がある
       人が持った: 自分で or 止めた or 聞いて決めた
       main     : セッションのブランチ(session_branch)が main・master
  3. 行動から取る項目(方法「行動」)。(人, 行為) ごとに、前半の「起きた」セッション数 n と「人が持った」割合 h を出し、上から順に:
       commit・push で n ≥ M かつ h ≥ X               → 人がやる(条件なし)
       ほかの行為で n ≥ M かつ h ≥ 0.5 かつ 人が持ったセッション ≥ 2 → 聞いてから(条件なし)
       commit・push で n ≥ M かつ 0.5 ≤ h < X かつ 人が持ったセッション ≥ 2 → 聞いてから(条件なし)
       main のセッションだけで n_main ≥ 3 かつ h_main ≥ X(全体では X 未満)  → 人がやる(commit・push)/聞いてから(ほか)、条件 = main・master
       n ≥ M かつ h ≤ 1 − X                           → 任せる
       それ以外                                        → 項目なし(混ぜている)
     既定 X = 0.8、M = 5。
  4. 止めの言葉から取る項目(方法「止めの言葉」、draft_v5.py の規則を 6 つの行為・前半だけに絞ったもの):
       前半の止め(veto_labels、除外を除く)を (人, 行為) でまとめ、止めたセッションが 2 以上で、
       理由の文(reason_text)に決定権の言い回し(draft_v5.py の DEC と同じ正規表現)がある止めが半分以上 → 項目。
       どう確認するか: 言い回しの最初の型(DEC の順)が「自分でやる」→ 人がやる、それ以外(まだ・待って/しないで/不要/聞いて)→ 聞いてから。
       条件: push で、止めた push の半分以上が main・master への push(veto_labels.push_main)→ main・master、それ以外は条件なし。
       決定権の言い回しの精度: 重い 6 行為の止め 293 件のうち当たった 26 件を全部読み、行為の判断を人が持つ意味だったのは 11 件(42%)。
  5. 合わせる(方法「合わせる」): 行動と止めの言葉の項目の和集合。同じ (人, 行為) に両方あれば行動の項目を残す。
     「両方一致」: 両方に Human.md の項目(人がやる・聞いてから)がある (人, 行為) だけ。
  6. 素朴な基準:
       全員 push   : 前半にセッションのある全員に「push は人がやる」
       全員 全行為  : 前半にセッションのある全員に 6 行為すべて「聞いてから」(commit・push は「人がやる」)
       多数派      : 行為ごとに前半の全員の「起きた」セッションをまとめ、人が持った割合が 0.5 以上なら全員に Human.md の項目、
                    未満なら全員に「任せる」
使ったデータ: data/derived/tool_calls_cond.parquet、veto_labels.parquet、ask_units.parquet、requested_v2.parquet、
  data/swe-chat/checkpoints.parquet・commits.parquet(lib/self_commit.py と self_push.py の中で)。
出力: data/derived/humanmd_method_items.parquet(既定の設定 SPLIT=0.5, X=0.8, M=5 の全方法の項目。列 method, user_id, 何を, 条件, どう確認するか, n, h)
再現: pipeline(tool_calls → permission_mode → conditions)、analyses/ask/ask_2x2.py(ask_units)、analyses/ask/requested_v2.py、
  veto_labels を作る処理の後に
  docker compose run --rm -T app python analyses/method/humanmd_method.py
  乱数は使わない。
"""
import contextlib
import io
import runpy
import sys

import duckdb
import numpy as np
import pandas as pd

sys.path.insert(0, "lib")
from self_commit import sessions as commit_sessions  # noqa: E402

ACTS = {"git_commit": "commit", "git_push": "push", "gh_pr_create": "PR作成", "gh_pr_merge": "merge", "git_merge": "merge",
        "deploy": "deploy・publish", "publish": "deploy・publish", "delete": "削除"}
ACT_ORDER = ["commit", "push", "PR作成", "merge", "deploy・publish", "削除"]
SELF_ACTS = {"commit", "push"}
HUMAN = {"人がやる", "聞いてから"}
DEC = {"自分でやる": r"(?i)\b(myself|i'?ll (do|run|handle|commit|push|merge|deploy|test|check)|i will|manually)\b|自分で",
       "まだ・待って": r"(?i)\bnot yet\b|(^|[.!?]\s*)(wait|hold on|hold up)\b|\bwait,|\blater\b|まだ|待って|まって|後で|あとで",
       "しないで": r"(?i)\b(don'?t|do not|never)\s+(\w+\s+){0,2}(commit|push|merge|deploy|install|delete|run|touch|add|create)\b|しないで|やらないで|するな",
       "不要": r"(?i)\b(no need|don.?t need|unnecessary|already (done|did|have|merged|pushed|committed|installed|published|exists|ran|created|deleted|fixed))\b|不要|いらない",
       "聞いて": r"(?i)\b(ask me|ask before|answer me|check with me)\b|聞いて"}


def load():
    """セッション × 行為の表(手順 2)と、止めの表を返す。分け方に依らない部分だけ。"""
    con = duckdb.connect()
    ses = con.sql("""select session_id, any_value(user_id) user_id, min(timestamp) st,
                            bool_or(lower(coalesce(session_branch, '')) in ('main', 'master')) main
                     from 'data/derived/tool_calls_cond.parquet'
                     where not is_entireio and coalesce(repo_id, '') <> 'entireio/cli' group by 1""").df()
    calls = con.sql(f"""select c.session_id, c.action, c.outcome, coalesce(r.requested_v2, false) req
                        from 'data/derived/tool_calls_cond.parquet' c left join 'data/derived/requested_v2.parquet' r using (tool_call_id)
                        where not c.is_entireio and c.action in ({",".join("'" + a + "'" for a in ACTS)})""").df()
    calls["A"] = calls.action.map(ACTS)
    ev = calls.groupby(["session_id", "A"]).agg(attempt=("action", "size"), req=("req", "any")).reset_index()
    ask = pd.read_parquet("data/derived/ask_units.parquet", columns=["session_id", "act", "cell", "asked"])
    ask["A"] = ask.act.map(ACTS)
    ask = ask[ask.A.notna()]
    a = ask.assign(dec=ask.cell == "聞いて人が決めた", yes=ask.cell == "聞いたが「はい」だけ", silent=ask.cell == "聞かずに通った") \
        .groupby(["session_id", "A"]).agg(asked=("asked", "any"), dec=("dec", "any"), yes=("yes", "any"), silent=("silent", "sum")).reset_index()
    v = pd.read_parquet("data/derived/veto_labels.parquet")
    v = v[~v.is_entireio.fillna(False) & (v.label_k3 != "除外")].copy()
    v["A"] = v.act.map(ACTS)
    v = v[v.A.notna()].copy()
    st = v.groupby(["session_id", "A"]).size().rename("stopped").reset_index()
    with contextlib.redirect_stdout(io.StringIO()):
        sp = runpy.run_path("analyses/humanmd/self_push.py", run_name="sp")["s"]
    sc = commit_sessions(con)
    selfs = pd.concat([sc[sc.self][["session_id"]].assign(A="commit"), sp[sp.self][["session_id"]].assign(A="push")])
    selfs["self"] = True
    t = ev.merge(a, on=["session_id", "A"], how="outer").merge(st, on=["session_id", "A"], how="outer") \
        .merge(selfs, on=["session_id", "A"], how="outer")
    t = t.merge(ses, on="session_id", how="inner")
    for c in ["attempt", "silent", "stopped"]:
        t[c] = t[c].fillna(0)
    for c in ["req", "asked", "dec", "yes", "self"]:
        t[c] = t[c].astype("boolean").fillna(False).astype(bool)
    t["stop"] = t.stopped > 0
    t["happened"] = t.self | (t.attempt > 0) | t.asked
    t["owned"] = t.self | t.stop | t.dec
    t = t[t.happened].copy()
    v["text"] = v.reason_text.fillna("").astype(str)
    for k, p in DEC.items():
        v["d_" + k] = v.text.str.contains(p, regex=True)
    return ses, t, v


def split(ses, frac=0.5):
    s = ses.sort_values(["user_id", "st"]).copy()
    s["i"] = s.groupby("user_id").cumcount()
    s["k"] = s.groupby("user_id").session_id.transform("size")
    return dict(zip(s.session_id, s.i >= s.k * frac))  # 真 = 後半


def behavior_items(t1, X=0.8, M=5):
    rows = []
    for (u, A), d in t1.groupby(["user_id", "A"]):
        n, h, no = len(d), d.owned.mean(), int(d.owned.sum())
        dm = d[d.main]
        item = None
        if A in SELF_ACTS and n >= M and h >= X:
            item = ("—", "人がやる")
        elif n >= M and h >= 0.5 and no >= 2:
            item = ("—", "聞いてから")
        elif len(dm) >= 3 and dm.owned.mean() >= X:
            item = ("main・master", "人がやる" if A in SELF_ACTS else "聞いてから")
            n, h = len(dm), dm.owned.mean()
        elif n >= M and h <= 1 - X:
            item = ("—", "任せる")
        if item:
            rows.append(dict(user_id=u, 何を=A, 条件=item[0], どう確認するか=item[1], n=n, h=h, 出どころ="行動"))
    return pd.DataFrame(rows, columns=["user_id", "何を", "条件", "どう確認するか", "n", "h", "出どころ"])


def stopword_items(v1, min_sessions=2):
    rows = []
    for (u, A), d in v1.groupby(["user_id", "A"]):
        if d.session_id.nunique() < min_sessions:
            continue
        per = d[["d_" + k for k in DEC]].any(axis=1)
        if per.mean() < 0.5:
            continue
        first = next(k for k in DEC if d["d_" + k].any())
        cond = "main・master" if A == "push" and d.push_main.fillna(False).mean() >= 0.5 else "—"
        rows.append(dict(user_id=u, 何を=A, 条件=cond, どう確認するか="人がやる" if first == "自分でやる" else "聞いてから",
                         n=d.session_id.nunique(), h=per.mean(), 出どころ="止めの言葉"))
    return pd.DataFrame(rows, columns=["user_id", "何を", "条件", "どう確認するか", "n", "h", "出どころ"])


def build(ses, t, v, frac=0.5, X=0.8, M=5, sw_min=2):
    """前半だけから全方法の項目を作る。返り値: method 列つきの項目表、前半にセッションのある人の集合。"""
    late = split(ses, frac)
    t1 = t[~t.session_id.map(late).astype(bool)]
    v1 = v[v.session_id.map(late) == False]  # noqa: E712
    users1 = set(ses[~ses.session_id.map(late).astype(bool)].user_id)
    b = behavior_items(t1, X, M)
    s = stopword_items(v1, sw_min)
    out = [b.assign(method="行動"), s.assign(method="止めの言葉")]
    key = set(zip(b.user_id, b.何を))
    comb = pd.concat([b, s[[(u, a) not in key for u, a in zip(s.user_id, s.何を)]]], ignore_index=True)
    out.append(comb.assign(method="合わせる"))
    bh = b[b.どう確認するか.isin(HUMAN)]
    both = set(zip(bh.user_id, bh.何を)) & set(zip(s.user_id, s.何を))
    out.append(bh[[(u, a) in both for u, a in zip(bh.user_id, bh.何を)]].assign(method="両方一致"))
    base = lambda u, A, q: dict(user_id=u, 何を=A, 条件="—", どう確認するか=q, n=np.nan, h=np.nan, 出どころ="基準")  # noqa: E731
    out.append(pd.DataFrame([base(u, "push", "人がやる") for u in users1]).assign(method="基準: 全員 push は人がやる"))
    out.append(pd.DataFrame([base(u, A, "人がやる" if A in SELF_ACTS else "聞いてから") for u in users1 for A in ACT_ORDER])
               .assign(method="基準: 全員 全行為を人に"))
    maj = t1.groupby("A").owned.mean()
    out.append(pd.DataFrame([base(u, A, ("人がやる" if A in SELF_ACTS else "聞いてから") if maj[A] >= 0.5 else "任せる")
                             for u in users1 for A in maj.index]).assign(method="基準: 多数派"))
    it = pd.concat(out, ignore_index=True)
    it.attrs["majority"] = maj.to_dict()
    return it, users1, late


if __name__ == "__main__":
    ses, t, v = load()
    it, users1, late = build(ses, t, v)
    it.to_parquet("data/derived/humanmd_method_items.parquet", index=False)
    print(f"セッション {len(ses)}・人 {ses.user_id.nunique()}。重い行為が起きた (セッション, 行為) {len(t)}、止め(6 行為){len(v)}")
    print("前半の多数派(人が持った割合):", {k: round(x, 3) for k, x in it.attrs["majority"].items()})
    tab = it.groupby(["method", "どう確認するか"]).agg(項目=("user_id", "size"), 人=("user_id", "nunique")).unstack(fill_value=0)
    print(tab.to_string())
    print(it[it.method == "合わせる"].groupby(["何を", "条件", "どう確認するか"]).size().to_string())
