"""B1(docs/plan/2026-12-13_triples/tasks_overnight.md): 言葉と差の突き合わせを、編集の対に広げる。

なぜ
  コマンドの対 485 では、差の要素の名前が人の言葉に出るものだけを判断の対象にすると、
  言葉だけ・差だけより精度が大きく高かった(主張 193)。却下の対のもう 1 つの種類である編集(Edit・Write)でも
  同じ取り出し方が使えるかを見る。編集の差はコマンドより大きく(識別子が中央 4 個、多いと 100 個以上)、
  偶然の一致が増えるはずなので、言葉を別の人の対と入れ替えた偽の対照で偶然の水準も出す。

定義(決まった規則。人や LLM の判定は使わない)
  対象: triples_elements.parquet のうち kind == file_edit・diff_kind == 要素の差あり・dup でない(190・人 78)。
  要素: analyses/triples/elements.py の edit_elements(識別子 I:・ファイル名 D:)。
        旧 = 却下案にあって通った案に無い(removed)、新 = その逆(added)。
  名前: I: は識別子そのもの(パスなら最後の部分も)、D: はファイル名と拡張子を除いた形。小文字にする。
  段 1 完全一致: 名前(3 文字以上)が理由文に単語として出る。
  段 2 部分一致: 名前を - _ . / = : @ で区切った部分(4 文字以上・数字だけは除く・よくある語は除く)が単語として出る。
  段 2b 切り方を広げる: camelCase の切れ目・末尾の数字を除く形・理由文側の簡単な複数形
        (analyses/triples/prompt_corrections_lib.py の name_parts・anchor2 と同じ考え。ここにコピーした)。
  よくある語: コマンドで使った STOP に、コードの予約語(import・from・const・return・self 等)を足した。
  段 2c: . / : @ = だけで区切った部分(method.instance_of → instance_of)・_ - を空白にした句(mal_user → mal user)・
        名前側の簡単な複数形。当たらなかった 20 件を読んで足したので、その 20 件の上では甘い(別の標本での確かめはしていない)。
  主な数は 段 1 + 段 2(コマンドの 108/485 と同じ定義)。段 2b・2c は併記。
  偶然の水準(偽の対照): 理由文を別の人の対の理由文と入れ替え(人を単位に並べ替え、自分の言葉は当たらない)、
        同じ規則で当たる割合。100 回の平均。束ねる単位(人)ごと割り直すので、本物と同じ値にはならない。
  区間は人を単位の bootstrap 2,000 回・seed 0。主な数は全員(user_id を補った人も含む)、補っていない人だけも併記
  (コマンドの 108/485 も全員で数えている)。

確かめ(Claude が読む。正解として主張には使わない)
  当たった 20 件(精度: 当たった要素が人の言葉の指す対象か)、当たらなかった 20 件(取りこぼし: 言葉が差の要素を
  指しているのに取れていない)。どちらも seed 0。結果は worklog と下の READ に書く。

出力
  data/derived/triples_edit_anchor.parquet   1 行 = 編集の対(session_id・tool_call_id・user_id・stage・anchor・anchor_list)
  data/derived/audit_samples/triples_edit_anchor_{hit,miss}.tsv

再現手順
  docker compose run --rm -T app python analyses/triples/diff_elements.py   (前提。triples_elements.parquet)
  docker compose run --rm -T app python analyses/triples_edit/edit_anchor.py   (数秒)
"""
import os
import re

import numpy as np
import pandas as pd

OUT = "data/derived"
STOP = {"test", "tests", "run", "build", "file", "files", "main", "this", "that", "with", "from", "into", "only", "just", "should",
        "check", "make", "true", "false", "none", "data", "json", "yaml", "src", "lib", "bin", "tmp", "users", "home", "help",
        "list", "show", "push", "pull", "commit", "status", "update", "name", "path", "type", "code", "user", "config", "output",
        "format", "verbose", "quiet", "force", "all", "dir", "new", "old", "the", "and", "for", "not", "you", "can", "use"}
# 編集で足す: コードの予約語・どの言語にも出る語(理由文の英語と偶然一致しやすい)
STOP |= {"import", "export", "default", "require", "using", "include", "const", "let", "var", "def", "class", "return",
         "self", "async", "await", "function", "string", "number", "boolean", "null", "value", "values", "error", "errors",
         "index", "item", "items", "result", "results", "text", "content", "props", "state", "time", "date", "info",
         "description", "title", "step", "task", "tasks", "plan", "here", "there", "when", "what", "will", "need", "each",
         "have", "more", "some", "also", "then", "than", "them", "they", "your", "same", "other", "first", "next", "line",
         "lines", "page", "view", "open", "close", "start", "stop", "write", "read", "save", "load", "call", "send", "http",
         "https", "www", "com", "org", "md", "py", "ts", "js", "tsx", "jsx", "html", "css", "readme", "todo", "docs", "doc"}
# 2026-12-14: readme・todo・docs は落とさない方がよい(コマンドでは README・TODO が妥当な当たりだった)。STOP から戻す
STOP -= {"readme", "todo", "docs"}


def word_in(w, txt):
    return re.search(r"(?<![\w.-])" + re.escape(w) + r"(?![\w-])", txt) is not None


def full_names(v):
    """段 1 に使う名前: 識別子そのもの・パスの最後・ファイル名の拡張子を除いた形。"""
    raw = v[2:].strip().rstrip("/").lower()
    out = {raw, raw.split("/")[-1]}
    if v.startswith("D:") and "." in raw:
        out.add(raw.rsplit(".", 1)[0])
    return {x for x in out if len(x) >= 3}


def parts2(v):
    raw = v[2:].strip().rstrip("/").lower()
    return {p for p in re.split(r"[-_./=:@]+", raw) if len(p) >= 4 and not p.isdigit() and p not in STOP}


def parts2b(v):
    raw = v[2:].strip().rstrip("/")
    out = set()
    for seg in re.split(r"[-_./=:@,~$]+", raw):
        for w in re.sub(r"([a-z])([A-Z])", r"\1 \2", seg).split():
            w = w.lower()
            for x in {w, w.rstrip("0123456789")}:
                if len(x) >= 4 and not x.isdigit() and x not in STOP:
                    out.add(x)
    return out


def parts2c(v):
    """段 2c(2026-12-14、当たらなかった 20 件を読んで足した。開発用の標本で作ったので甘い):
    . / : @ = だけで区切った部分(_ と - は残す: method.instance_of → instance_of)、
    _ と - を空白にした句(mal_user → "mal user")、名前側の簡単な複数形(icons → icon)。"""
    raw = v[2:].strip().rstrip("/").lower()
    out = {p for p in re.split(r"[./=:@]+", raw) if len(p) >= 4 and not p.isdigit() and p not in STOP}
    phr = {re.sub(r"[_-]+", " ", p).strip() for p in out | {raw} if re.search(r"[_-]", p)}
    out |= {p for p in phr if len(p) >= 6}
    out |= {p[:-1] for p in parts2b(v) if p.endswith("s") and len(p) >= 5 and p[:-1] not in STOP}
    return out


def text_words(txt):
    words = set(re.findall(r"[a-z0-9][a-z0-9_.-]*", txt))
    words |= {w[:-2] for w in words if w.endswith("es") and len(w) > 5} | {w[:-1] for w in words if w.endswith("s") and len(w) > 4}
    words |= {w.strip(".") for w in words}
    return words


def match(reason, R, A):
    """{段: [(側, 要素)]}。要素は最初に当たった段にだけ入れる。"""
    txt = str(reason or "").lower()
    words = text_words(txt)
    hit = {}
    for side, S in (("旧", R), ("新", A)):
        for v in S:
            if any(word_in(n, txt) for n in full_names(v) if n not in STOP):
                hit.setdefault(1, []).append((side, v))
            elif any(word_in(p, txt) for p in parts2(v)):
                hit.setdefault(2, []).append((side, v))
            elif parts2b(v) & words:
                hit.setdefault(3, []).append((side, v))   # 3 = 段 2b
            elif any(re.search(r"(?<![\w.-])" + re.escape(p) + r"(?![\w-])", txt) for p in parts2c(v)):
                hit.setdefault(4, []).append((side, v))   # 4 = 段 2c
    return hit


if __name__ == "__main__":
    e = pd.read_parquet(f"{OUT}/triples_elements.parquet")
    t = pd.read_parquet(f"{OUT}/triples.parquet")
    assert len(e) == len(t)
    e["補ったuser"] = t["補ったuser"].values
    for c in ["rej_path", "acc_path", "rej_new", "acc_new", "rej_old", "acc_old", "rej_tool", "acc_tool"]:
        e[c] = t[c].values
    d = e[(e.kind == "file_edit") & (e.diff_kind == "要素の差あり") & ~e.dup].copy()
    d["reason"] = d.norm_reason.where(d.has_reason, "").fillna("")
    print(f"編集の対 {len(d)}・人 {d.user_id.nunique()}(理由文あり {(d.reason.str.strip() != '').sum()})")

    H = [match(r.reason, list(r.removed), list(r.added)) for r in d.itertuples()]
    d["stage"] = [min(h) if h else 0 for h in H]
    d["stage12"] = [min([k for k in h if k <= 2], default=0) for h in H]
    d["anchor_list"] = [[s + v for k in sorted(h) for s, v in h[k]] for h in H]
    d["anchor12"] = [[s + v for k in sorted(h) if k <= 2 for s, v in h[k]] for h in H]
    d["anchor"] = d.anchor_list.map(" ".join)

    # 独立の数え方と突き合わせ: 段 1 の有無を、理由文を空白で切った語(前後の記号を落とす)との集合の照合で数え直す
    def naive1(r):
        toks = {w.strip(".,:;!?()[]{}'\"`*<>") for w in r.reason.lower().split()}
        names = set()
        for v in list(r.removed) + list(r.added):
            raw = v[2:].strip().rstrip("/").lower()
            names |= {raw, raw.split("/")[-1]} | ({raw.rsplit(".", 1)[0]} if v.startswith("D:") and "." in raw else set())
        return bool({n for n in names if len(n) >= 3 and n not in STOP} & toks)
    nv = d.apply(naive1, axis=1)
    s1 = pd.Series([1 in h for h in H], index=d.index)
    print(f"  突き合わせ(段 1 の有無を別の書き方で): 一致 {(nv == s1).sum()}/{len(d)}"
          f"(規則だけ {(s1 & ~nv).sum()}・別の書き方だけ {(nv & ~s1).sum()})")

    rng = np.random.default_rng(0)

    def ci(df, col, B=2000):
        us = df.user_id.unique()
        G = {u: df.loc[df.user_id == u, col].values.astype(float) for u in us}
        v = [np.concatenate([G[u] for u in rng.choice(us, len(us))]).mean() for _ in range(B)]
        return f"{df[col].mean()*100:.1f}% [{np.percentile(v, 2.5)*100:.1f}, {np.percentile(v, 97.5)*100:.1f}]"

    d["hit12"] = d.stage12 > 0
    d["hit2b"] = d.stage.isin([1, 2, 3])
    d["hit2c"] = d.stage > 0
    for lab, z in [("全員", d), ("補っていない人だけ", d[~d.補ったuser])]:
        print(f"\n== {lab}: 対 {len(z)}・人 {z.user_id.nunique()} ==")
        for k, nm in [(1, "段 1 完全一致"), (2, "段 2 部分一致で新たに"), (3, "段 2b で新たに"), (4, "段 2c で新たに"),
                      (0, "どれにも当たらない")]:
            print(f"  {nm}: {(z.stage == k).sum()}")
        print(f"  段 1+2 で当たった {z.hit12.sum()}({ci(z, 'hit12')})・人 {z[z.hit12].user_id.nunique()}")
        print(f"  段 2b まで {z.hit2b.sum()}({ci(z, 'hit2b')})・人 {z[z.hit2b].user_id.nunique()}")
        print(f"  段 2c まで {z.hit2c.sum()}({ci(z, 'hit2c')})・人 {z[z.hit2c].user_id.nunique()}")

    # 偽の対照: 理由文を別の人の対のものと入れ替える(人ごとに割り直す)
    users = d.user_id.values
    reasons = d.reason.values
    Rm, Ad = d.removed.map(list).values, d.added.map(list).values
    fake12, fake2b, fake2c = [], [], []
    for it in range(100):
        r2 = np.random.default_rng(it)
        perm = r2.permutation(len(d))
        # 自分(同じ人)の言葉に当たらないよう、同じ人に当たったものは別の人のものと交換し直す
        for i in range(len(d)):
            tries = 0
            while users[perm[i]] == users[i] and tries < 50:
                j = r2.integers(len(d))
                if users[perm[j]] != users[i] and users[perm[i]] != users[j]:
                    perm[i], perm[j] = perm[j], perm[i]
                tries += 1
        hh = [match(reasons[perm[i]], Rm[i], Ad[i]) for i in range(len(d))]
        fake12.append(np.mean([any(k <= 2 for k in h) for h in hh]))
        fake2b.append(np.mean([any(k <= 3 for k in h) for h in hh]))
        fake2c.append(np.mean([bool(h) for h in hh]))
    print(f"\n== 偽の対照(理由文を別の人の対と入れ替え、100 回)==")
    print(f"  段 1+2: 平均 {np.mean(fake12)*100:.1f}%(範囲 {np.min(fake12)*100:.1f}〜{np.max(fake12)*100:.1f})"
          f" 本物 {d.hit12.mean()*100:.1f}%")
    print(f"  段 2b まで: 平均 {np.mean(fake2b)*100:.1f}%(範囲 {np.min(fake2b)*100:.1f}〜{np.max(fake2b)*100:.1f})"
          f" 本物 {d.hit2b.mean()*100:.1f}%")
    print(f"  段 2c まで: 平均 {np.mean(fake2c)*100:.1f}%(範囲 {np.min(fake2c)*100:.1f}〜{np.max(fake2c)*100:.1f})"
          f" 本物 {d.hit2c.mean()*100:.1f}%")

    # 何が当たったか(要素の種類 × 側)
    ac = pd.Series([a[:3] for L in d.anchor12 for a in L]).value_counts()
    print("\n  段 1+2 で当たった要素(側+種類):", ac.to_dict())
    side = d[d.hit12].anchor12.map(lambda L: "両方" if {a[0] for a in L} == {"旧", "新"} else ("旧だけ" if L[0][0] == "旧" else "新だけ"))
    print("  対ごとの側:", side.value_counts().to_dict())
    print("  当たった対の差の大きさ(要素の数 中央):", int((d[d.hit12].n_removed + d[d.hit12].n_added).median()),
          "/ 当たらない対:", int((d[~d.hit12].n_removed + d[~d.hit12].n_added).median()))

    d[["session_id", "tool_call_id", "user_id", "repo_id", "ts", "補ったuser", "stage", "stage12", "anchor", "anchor_list",
       "anchor12", "reason", "removed", "added", "rej_path", "acc_path"]].to_parquet(f"{OUT}/triples_edit_anchor.parquet", index=False)

    os.makedirs(f"{OUT}/audit_samples", exist_ok=True)
    # 取りこぼしを読む 20 件は、段 2c を足す前の「段 1・2・2b のどれにも当たらない」(いまの段 0 と段 4)から seed 0 で抜く
    # (段 2c はこの 20 件を読んで作った。同じ集合・同じ順なので、足す前に読んだ 20 件と同じものになる)
    short = lambda L: " ".join(list(L)[:8])[:200]  # noqa: E731
    for nm, z in [("hit", d[d.hit12]), ("miss", d[d.stage.isin([0, 4])]),
                  ("new2bc", d[d.stage.isin([3, 4])])]:
        z = z.sample(min(20, len(z)), random_state=0)
        pd.DataFrame({"session_id": z.session_id, "段": z.stage, "理由": z.reason.map(lambda x: " ".join(str(x).split())[:300]),
                      "当たった要素": z.anchor.str[:150],
                      "ファイル": z.rej_path.fillna("").map(os.path.basename) + " → " + z.acc_path.fillna("").map(os.path.basename),
                      "旧": z.removed.map(short), "新": z.added.map(short), "判定": ""}).to_csv(
            f"{OUT}/audit_samples/triples_edit_anchor_{nm}.tsv", sep="\t", index=False)
    print(f"\n{OUT}/triples_edit_anchor.parquet・audit_samples/triples_edit_anchor_{{hit,miss}}.tsv")
