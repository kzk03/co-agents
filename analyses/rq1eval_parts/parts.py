"""E0(docs/plan/2026-12-17_rq1_eval/plan.md): 止めの前後の操作を部品に分ける段で、何も捨てない版を作る。

背景(なぜ)
  2026-12-17 にユーザーと決めた。部品に分ける段では表示・整形のコマンド(tail・grep・echo など)も、
  先頭の環境変数(CUDA_VISIBLE_DEVICES=1 など)も捨てない。人の言葉が指さない変化は「言葉との突き合わせ」で
  外れるので、外す理由をそこ一か所にそろえる。今の版(analyses/triples/elements.py・judgment_sort.py)は
  SHAPE(表示系)と GENERIC(sleep・ls など)と先頭の環境変数を捨てていて、485 対のうち言葉が指す部品がある対は 108(人 65)。
  RQ1 の評価の案 1(再実行で効くか、E1・E2)は、この版の部品で判定する。

何をしたか(定義)
  部品(cmd_parts): elements.py の cmd_elements と同じ分け方(skeleton で引用符の中を Q に、SPLIT で区切る、
    ラッパー sudo/env/timeout 等・予約語 for/do 等・cd・for の繰り返し変数は飛ばす)から、次の 2 つだけ変えた。
      - 表示・整形のプログラム(SHAPE: head・tail・grep・jq・echo など)も P:/S:/F:/T: の部品にする
      - 先頭の環境変数 NAME=VALUE を飛ばさず E:NAME=VALUE の部品にする(値が引用符なら Q)
    judgment_sort.py の GENERIC(sleep・ls・cat など)も落とさない。
  対: data/derived/triples.parquet のコマンドの止めで、通った操作があり(has_acc)、重複でない(~dup)もの。
    同じ (session_id, tool_call_id) の行は 1 つに、セッションのコピーは (user_id, ts, rej_cmd) で 1 つに(judgment_sort.py と同じ)。
    消えた部品 R = 止められた操作にあってやり直した操作に無い、足された部品 A = その逆。R か A があるものを対とする。
  言葉との突き合わせ: word_diff_anchor2.py の 3 段(完全一致・部分一致・コード片)を同じ規則で使う。
    E: の部品だけは、名前と値の両方を言葉と突き合わせる(どちらかが当たれば当たり)。
  対照の部品 ctrl = R ∪ A のうち言葉が指さなかったもの(E1 の条件 (b) に使う)。

使ったデータ
  data/derived/triples.parquet(analyses/triples/build_triples.py)、
  比べる相手として data/derived/triples_word_anchor2.parquet(今の版)

出力
  data/derived/rq1eval_parts_pairs.parquet   対 1 つ = 1 行。R・A・anchor(言葉が指す部品)・ctrl(指さない部品)・stage
  data/derived/audit_samples/rq1eval_parts_{gained,lost,env}.tsv   今の版との違いを読む用

再現手順
  docker compose run --rm -T app python analyses/rq1eval_parts/parts.py   (数十秒)
"""
import os
import re
import sys

import pandas as pd

sys.path.insert(0, "lib")
from actions import SPLIT, WRAPPERS, skeleton  # noqa: E402

OUT = "data/derived"
KEYWORDS = {"for", "do", "done", "while", "until", "if", "then", "else", "elif", "fi", "case", "esac", "break",
            "continue", "in", "function", "select", "{", "}", "!", "[[", "]]", "#"}
REDIR = re.compile(r"^\d?>&?\d?|^&>|^>|^<|^/dev/null$")
ENV = re.compile(r"^([A-Za-z_]\w*)=(.*)$")


def cmd_parts(cmd):
    """elements.cmd_elements から「表示系を捨てる」「先頭の環境変数を飛ばす」を外した版。"""
    out = set()
    if not isinstance(cmd, str):
        return out
    cmd = re.sub(r"\\\n", " ", cmd)
    cmd = "\n".join(L for L in cmd.split("\n") if not L.lstrip().startswith("#"))
    for seg in SPLIT.split(skeleton(cmd)):
        t = [w for w in seg.split() if not REDIR.match(w)]
        while t and (ENV.match(t[0]) or t[0] in WRAPPERS or t[0] in KEYWORDS or re.fullmatch(r"[\d.]+[smhd]?", t[0])):
            m = ENV.match(t[0])
            if m:
                out.add(f"E:{m.group(1)}={m.group(2)}")
            t = t[1:]
        if not t or t[0] == "cd":
            continue
        if seg.split()[:1] and seg.split()[0] in ("for", "select"):
            continue
        prog = os.path.basename(t[0])
        if prog == "Q" or prog.startswith("-") or prog.startswith("$"):
            continue
        out.add(f"P:{prog}")
        sub = None
        for w in t[1:]:
            if w.startswith("-"):
                f = w.split("=")[0]
                if not re.fullmatch(r"-\d+", f):
                    out.add(f"F:{prog} {f}")
            elif w == "Q" or re.fullmatch(r"[\d.:,]+", w) or len(w) < 2:
                continue
            elif sub is None and re.fullmatch(r"[a-z][a-z0-9:_-]*", w):
                sub = w
                out.add(f"S:{prog} {w}")
            else:
                out.add(f"T:{w.rstrip('/')}")
    return out


# ---- 言葉との突き合わせ(word_diff_anchor2.py と同じ規則。E: だけ名前と値の両方)
STOP = {"test", "tests", "run", "build", "file", "files", "main", "this", "that", "with", "from", "into", "only", "just", "should",
        "check", "make", "true", "false", "none", "data", "json", "yaml", "src", "lib", "bin", "tmp", "users", "home", "help",
        "list", "show", "push", "pull", "commit", "status", "update", "name", "path", "type", "code", "user", "config", "output",
        "format", "verbose", "quiet", "force", "all", "dir", "new", "old", "the", "and", "for", "not", "you", "can", "use"}


def names(v):
    if v.startswith("E:"):
        k, _, val = v[2:].partition("=")
        return [x.lower() for x in (k, val) if x and x != "Q"]
    p = v[2:].split()
    return [p[-1].lstrip("-").rstrip("/").split("/")[-1].lower()] if p else []


def word_in(w, txt):
    return re.search(r"(?<![\w.-])" + re.escape(w) + r"(?![\w-])", txt) is not None


def match(reason, rej_cmd, acc_cmd, R, A):
    txt = str(reason).lower()
    D = [("旧", v) for v in R] + [("新", v) for v in A]
    hit = {}
    for side, v in D:
        N = names(v)
        if any(len(n) >= 3 and word_in(n, txt) for n in N):
            hit.setdefault(1, set()).add((side, v))
            continue
        parts = [p for n in N for p in re.split(r"[-_./=:@]+", n) if len(p) >= 4 and not p.isdigit() and p not in STOP]
        if any(word_in(p, txt) for p in parts):
            hit.setdefault(2, set()).add((side, v))
    cmds = (str(rej_cmd) + "\n" + str(acc_cmd)).lower()
    for code in re.findall(r"`([^`\n]{3,120})`", str(reason)):
        c = code.strip().lower()
        if c and c in cmds:
            for side, v in D:
                if any(len(n) >= 3 and n in c for n in names(v)):
                    hit.setdefault(3, set()).add((side, v))
    return hit


if __name__ == "__main__":
    t = pd.read_parquet(f"{OUT}/triples.parquet")
    t = t.drop_duplicates(["session_id", "tool_call_id"])   # judgment_sort.py と同じ(同じ呼び出しの行が複数ある)
    t = t[(t.kind == "command") & t.has_acc & ~t.dup].copy()
    t = t.sort_values("session_id").drop_duplicates(["user_id", "ts", "rej_cmd"])
    a = t.rej_cmd.map(cmd_parts)
    b = t.acc_cmd.map(cmd_parts)
    t["R"] = [sorted(x - y) for x, y in zip(a, b)]
    t["A"] = [sorted(y - x) for x, y in zip(a, b)]
    t = t[(t.R.map(len) + t.A.map(len)) > 0].copy()
    assert not t.duplicated(["session_id", "tool_call_id"]).any()
    H = [match(r.norm_reason, r.rej_cmd, r.acc_cmd, r.R, r.A) for r in t.itertuples()]
    t["stage"] = [min(h) if h else 0 for h in H]
    t["anchor"] = [sorted({f"{s}{v}" for st in h.values() for s, v in st}) for h in H]
    t["ctrl"] = [sorted({f"旧{v}" for v in r.R} | {f"新{v}" for v in r.A} - set(r.anchor)) for r in t.itertuples()]
    t["has_env_diff"] = [any(v.startswith("E:") for v in r.R + r.A) for r in t.itertuples()]
    t["env_anchor"] = t.anchor.map(lambda L: any(x[1:].startswith("E:") for x in L))

    old = pd.read_parquet(f"{OUT}/triples_word_anchor2.parquet")
    key = lambda d: set(zip(d.session_id, d.tool_call_id))  # noqa: E731
    k_new_any, k_old_any = key(t), key(old)
    k_new, k_old = key(t[t.stage > 0]), key(old[old.stage > 0])
    print(f"対(何も捨てない版): {len(t)}・人 {t.user_id.nunique()}(今の版 485・人 {old.user_id.nunique()})")
    print(f"  今の版にも居る対 {len(k_new_any & k_old_any)}・新しく対になった {len(k_new_any - k_old_any)}・今の版にだけ居る {len(k_old_any - k_new_any)}")
    for k, lab in [(1, "段 1 完全一致"), (2, "段 2 部分一致で新たに"), (3, "段 3 コード片で新たに"), (0, "どれにも当たらない")]:
        print(f"  {lab}: {(t.stage == k).sum()}")
    an = t[t.stage > 0]
    print(f"  言葉が指す部品がある対 {len(an)}・人 {an.user_id.nunique()}(補っていない人だけ: 対 {(~an['補ったuser']).sum()}・人 {an[~an['補ったuser']].user_id.nunique()})")
    print(f"  今の版 108 対との重なり {len(k_new & k_old)}・増えた {len(k_new - k_old)}・減った {len(k_old - k_new)}")
    both = an[an.ctrl.map(len) > 0]
    print(f"  対照の部品もある対 {len(both)}・人 {both.user_id.nunique()}")
    print(f"  環境変数の差がある対 {t.has_env_diff.sum()}(人 {t[t.has_env_diff].user_id.nunique()})・言葉が環境変数を指す対 {t.env_anchor.sum()}")
    pref = pd.Series([x[1:3] for L in an.anchor for x in L]).value_counts()
    print(f"  言葉が指す部品の種類: {pref.to_dict()}")

    cols = ["session_id", "tool_call_id", "user_id", "補ったuser", "repo_id", "ts", "rej_cmd", "acc_cmd", "norm_reason",
            "label_k3", "R", "A", "stage", "anchor", "ctrl", "has_env_diff", "env_anchor"]
    t[cols].to_parquet(f"{OUT}/rq1eval_parts_pairs.parquet", index=False)

    o = old.set_index(["session_id", "tool_call_id"])
    tt = t.set_index(["session_id", "tool_call_id"])
    one = lambda x: " ".join(str(x).split())[:200]  # noqa: E731
    for nm, keys in [("gained", sorted(k_new - k_old)), ("lost", sorted(k_old - k_new))]:
        rows = []
        for kk in keys:
            r = tt.loc[kk] if kk in tt.index else None
            rows.append({"理由": one(r.norm_reason) if r is not None else "", "今の版で当たった": o.loc[kk].anchor if kk in o.index else "",
                         "新しい版で当たった": " ".join(r.anchor) if r is not None else "(対でない)",
                         "旧": one(r.rej_cmd)[:150] if r is not None else "", "新": one(r.acc_cmd)[:150] if r is not None else "", "判定": ""})
        pd.DataFrame(rows).to_csv(f"{OUT}/audit_samples/rq1eval_parts_{nm}.tsv", sep="\t", index=False)
        print(f"  audit_samples/rq1eval_parts_{nm}.tsv: {len(rows)} 件")
    z = t[t.has_env_diff]
    pd.DataFrame({"理由": z.norm_reason.map(one), "言葉が指す": z.anchor.map(" ".join),
                  "環境変数の差": [" ".join(v for v in r.R + r.A if v.startswith("E:"))[:150] for r in z.itertuples()],
                  "旧": z.rej_cmd.map(one).str[:150], "新": z.acc_cmd.map(one).str[:150]}).to_csv(
        f"{OUT}/audit_samples/rq1eval_parts_env.tsv", sep="\t", index=False)
