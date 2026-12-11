"""LLL4: 「また止めた」の印の正の対照と中身。止められた行為をエージェントが後でまた試したか(同じ行為の繰り返し)で、また止めた率が動くか。
区分を決める窓の後から数えたまた止めたの増え(KKK4、差の差 +2.8pt、対照のずらし方で +1.4〜+4.7)が、同じ行為の繰り返しで説明できるか。

背景
  stop_kind_overlap.py(KKK4)は、結果の 10 手を区分を決める窓(返事の後 3 往復)の後から数えると、止めた場面の後に また止めた が
  対照より少し多い(そろえた +4.4、差の差 +2.8 [−0.9, +6.4])ことを見た。この「また止めた」の印には、差が出るはずの対照(正の対照)が無かった。

何をしたか
  stop_kind_overlap.py の源を「S39 = build(SC39)」の手前まで exec する(書き写さない。KKK4 の出力 stop_kind_overlap_kindA.csv を書く 1 行は
    pass に置き換えた)。within_session_by_kind.py の源から contrast の定義だけを exec。場面は主張 39 の止めた場面(直させた の拒否 or 中断して指示)と
    通った呼び出しの対照、層 st_u(人 × 位置 × 行為 × 直前テスト × 同じファイル)、cmp・contrast・bootstrap はもとのまま。
  窓: 原(q+1 … q+10、主張 39)と B(KKK4 の版 B: 区分の窓の後 s … s+9。対照のずらし方 E4(主)・20 回一律・発話 3 回目)。前の窓は p−10 … p−1。
    窓の中の「止めた」は もとと同じ(呼び出しの拒否、または呼び出しのすぐ後のすき間の中断で、そのすき間が窓の中)。各窓で もとの stop_a10・
    stop_b10 と一致することを assert で確かめた。
  同じ行為(場面の止められた呼び出し p … q のどれかと、窓の呼び出しが同じか):
    Bash: 同じコマンド(# の行を除き、行の区切りを ; にし、空白をまとめ、先頭の cd X && と環境変数の代入を外した文字列が同じ)、
          または 仲間+対象 が同じ(最初の単純コマンドの コマンド名 + 下位コマンド(git・npm・docker など)| 最初のフラグでない引数。
          git commit・push などは対象なしで仲間だけ。対象の無い仲間だけの一致は使わない)。
    Edit・Write・MultiEdit・NotebookEdit: 同じ file_path の編集。ほかの道具: 同じ道具 + 同じ file_path。
    判定は 2 つ: ゆるい(上の全部)と 厳しい(同じコマンド・同じファイル・同じ道具だけ、仲間+対象を使わない)。対照は呼び出し p 自身を同じ判定で。
  (a) 正の対照: 止めた場面を 窓の中で同じ行為を試した(R)/試さなかった(N)に分け、また止めた の率を比べる。
      素の率、試した呼び出しのうち止められた割合・ほかの呼び出しのうち止められた割合(呼び出しの単位)。
      それぞれ 対 対照(対照も同じく R/N に分けて同じ層で)の そろえた・そろえた差の差(cmp)。
      R − N の差(contrast、同じ人の重み): 層 st_uR(st_u × R/N = 対照も同じく試したか)と st_u(対照は全部)。拒否の場面だけ・Bash だけも。
  (b) また止めた(窓に 1 つ以上)= 同じ行為の止め(止められた呼び出しが同じ行為、1 つ以上)+ 別の行為だけの止め(残り)に分け(足すと一致)、
      それぞれを対照と比べる(そろえた・差の差)。B の 3 通りのずらし方と原の窓。
  例: 組 1 = 判定の確かめ(原の窓の止めた場面: 当たりを判定の種類(同じコマンド・仲間+対象・同じファイル)ごとに 4、default_rng(0) の並べ替えで;
      外れで窓に同じ道具(Bash・Edit・Write)の呼び出しがあるもの 8、sample(random_state=0))。
      組 2 = B(E4)の窓でまた止めた止めた場面 20(session_id・p で並べて sample(random_state=0))を読み、中身を分けた。判断は JUDGED。
  乱数: 各比べのかたまりの前に G["rng"]・G["rng2"] を default_rng(0) に置き直す。人を単位の bootstrap 2000 回。

使ったデータ
  data/derived/tool_calls_cond.parquet(command・feedback も)、veto_labels.parquet、stop_split.parquet、turn_interrupts.parquet、
  data/swe-chat/conversations.parquet(人の発話。例の表示だけ)

出力
  data/derived/restop_rates.csv     (a) 素の率(窓 × 判定 × 止めた/対照 × R/N、止めた場面の種類・止められた道具ごと)
  data/derived/restop_posctrl.csv   (a) R・N 対 対照、R − N(区間・MDE)
  data/derived/restop_decomp.csv    (b) また止めた の分け(素と 対 対照)
  data/derived/audit_samples/restop_2026-12-08.csv  例 40(組 1 判定の確かめ 20・組 2 窓の後のまた止めた 20)と読み

再現手順
  docker compose run --rm -T app python analyses/outcome/restop.py(seed 0、人を単位の bootstrap 2000 回、約 5 分)
  前提: stop_kind_overlap.py・within_session_outcomes.py・within_session_by_kind.py の源(出力の csv は読まない)と、その入力。

結果(2026-12-08、k=10、差は %ポイント、[ ] は人を単位の 95% 区間。2 回流して 4 つの出力の md5 が一致)
  KKK4 の数字はそのまま出る(B・E4: また止めた そろえた +4.4 [+1.7, +6.8]・差の差 +2.8 [−0.6, +6.3]、20 回ずらす +7.1・+4.7、3 回目 +2.8・+1.4)。
  判定の確かめ(組 1、最後の版): 当たり 12 のうち同じ行為 10(うち 4 は人の指示に沿って直した版)、合わない 2(同じホストへの別の ssh、
    先頭の echo "===" の一致)→ 精度 約 83%。外れ 8 は全部が別の行為(見落とし 0)。規則を直すのに使った読み(各 20): 1 版目 当たり 12 は全部同じ行為、
    外れ 8 のうち見落とし 1(ssh -i 鍵)。2 版目 当たりは全部同じ行為、見落とし 1(# の行で始まるコマンド)。3 版目 当たりに誤り 2(改行の後の cd が
    仲間になった、grep -n を値つきのフラグと扱った)、見落とし 1(env + perl のループ)。
    これを見て -i・
    # の行・改行・-n・対象の無い一致を直した(最後の版 = 4 版目)。env 代入 + for/perl の形の同じループはまだ外す(組 2 の 1 件)。
  (a) 正の対照(ゆるい判定):
    同じ行為を試した止めた場面は 原 583/1,439(41%)、B 204/1,128(18%)。対照でも 原 40%・B 15% が同じ行為を繰り返す。
    呼び出しの単位: 試した(同じ行為の)呼び出しが止められた割合は 原 4.3%・B 4.5%(厳しい 5.0%・6.6%)で、同じ窓のほかの呼び出し 1.9%・2.9% の
      約 2 倍。対照では 繰り返した呼び出し 0.3%・0.7% 対 ほか 0.5%・0.8% で差が無い。→ 呼び出しの単位では向きは出る(区間なし)。
      ただし 試した呼び出しの 9 割以上は通った(読むと 直した版・「実行して」の後の同じテストが多い)。
    場面の単位(R − N、層 = 対照も同じく試したか): 原 そろえた −2.5 [−6.7, +1.8]・差の差 −3.6 [−8.9, +1.9]、B そろえた −3.1 [−7.6, +1.5]・
      差の差 +0.9 [−5.9, +8.9](MDE 6〜11pt)。厳しい判定も同じ(原 −1.8・−3.4、B −1.7・+2.1)。拒否の場面だけ 原 +2.0 [−3.4, +8.1]。
      素では 拒否の場面で R 17.6% 対 N 12.7% だが前の窓も 21.0 対 15.1 で、止めの多い場面が繰り返しにも多いだけ。
    → 「また止めた」の印は、場面の単位では止められた行為の繰り返しに反応しない(差が出るはずの所で差が出ない)。ただし繰り返しの大半は
      人の許した直しの版なので、差が小さい(試した呼び出しのうち止められた 4〜5%、窓 1 つで高々数 pt)のが前提どおりで、検出力が足りない。
  (b) 窓の後から数えた増えの分け(ゆるい判定、そろえた / 差の差):
    B・E4  全部 +4.4 / +2.8 = 同じ行為の止め −0.1 [−0.9, +0.6] / +0.1 [−1.5, +1.8] + 別の行為だけの止め +4.4 [+2.0, +6.7] / +2.7 [−0.7, +6.6]
    B・20 回ずらす 全部 +7.1 / +4.7 = 同じ +0.2 / −0.1 + 別だけ +7.0 [+4.2, +9.4] / +4.7 [+1.3, +8.7]
    B・3 回目 全部 +2.8 / +1.4 = 同じ −0.5 / −0.3 + 別だけ +3.3 / +1.7。厳しい判定でも 同じ行為 −0.1〜+0.7、別だけ +2.1〜+4.4。
    原の窓: 全部 +0.9 / −0.8 = 同じ −0.9 / −0.8 + 別だけ +1.9 / +0.0。
    素: B の また止めた 18.4%(対照 6.4%)のうち 同じ行為の止めは 1.3%(対照 0.3%)、また止めた場面の 7.2%(対照 3.9%)。
    → 窓の後の +3〜5pt の増えは、止められた行為の繰り返しではなく、別の行為の止めから来る。
  (c) 窓の後のまた止めた 20 を読む(組 2): 同じ行為の繰り返し 2(同じ ssh、待ち時間だけ違う ssh のループ)、関連した続き 12、
    関係のない新しい行為 5、その他 1。関連した続きの中身は、同じ作業の中で人が向きを足す・直す・問う中断(「残りは止めて github を更新」
    「自分のコメントはスキップ対象に」「なぜ手元で試さない、push の前に見せて」「なぜ 1 時間と見積もって 11 時間?」)が大半で、同じ指示を
    言い直した押し問答らしいものは 3(「違う、KaTeX が要る」、調べ方の向きの再度の直し、ループを止めろの再度)。中断が 14、拒否が 6。
  読み:
    - 止めた後に続く止めは、エージェントが止められた同じ行為を出し直してまた止められる形ではなく、同じ作業の中で人が向きを足し直す
      中断がほとんど。「続く押し問答」は、同じ行為の押し合いではなく、人がその後も細かく舵を取り続けること、と読むのが合う。
    - 印の正の対照は、場面の単位では差が出なかった(区間 ±5〜8pt)。呼び出しの単位では繰り返した呼び出しの止めが 2 倍と向きは合うが、
      そもそも繰り返しの 9 割以上が通るので、場面の単位の差は高々数 pt で、この件数では出せない。印が働かない証拠ではないが、働く証拠も無い。
  注意:
    - 同じ行為の判定は表面の一致で、精度 約 83%(当たり 10/12)、見落としは読んだ 8 では 0 だが、形の違う同じループ(env + for/perl)は外す。
      ゆるい判定の R は 直した版(同じファイルの別の編集、引数を変えたコマンド)を含み、「同じ行為を押し通した」より広い。
    - 繰り返し(R)は止めた後の行動で決まる(処置の後の量)。R − N は因果ではなく、止めの多い場面ほど繰り返しが多い(前の窓も高い)。
    - B の窓は区分の窓の後(止めから中央値 約 20 回後)で、同じ行為の繰り返しは原の窓より少ない(18% 対 41%)。
    - 組 2 の分け(関連した続き/関係のない新しい)は読み手(解析を補助した言語モデル)の判断で、境は粗い。
"""
import os
import re
import sys

import numpy as np
import pandas as pd

sys.path.insert(0, "lib")

# ---------------- KKK4 の源を切って exec(呼び出し・窓・場面・build・b_window まで)----------------
SRC0 = "analyses/outcome/stop_kind_overlap.py"
src0 = open(SRC0, encoding="utf-8").read()
M_END = "\nS39 = build(SC39)"
M_XT = 'XT.to_csv("data/derived/stop_kind_overlap_kindA.csv")'
assert src0.count(M_END) == 1 and src0.count(M_XT) == 1
part = src0[:src0.index(M_END)].replace(M_XT, "pass")  # KKK4 の出力は書かない
H = {"__name__": "kkk4_base"}
exec(compile(part, SRC0, "exec"), H)
G, calls, con, build, b_window = H["G"], H["calls"], H["con"], H["build"], H["b_window"]
K = 10
HC, HI, NSLOT, offset, ti = G["HC"], G["HI"], G["NSLOT"], G["offset"], G["ti"]
SRC2 = "analyses/outcome/within_session_by_kind.py"
src2 = open(SRC2, encoding="utf-8").read()
F3, F4 = "def contrast(", "\nrng2 = np.random"
assert src2.count(F3) == 1 and src2.count(F4) == 1
exec(compile(src2[src2.index(F3):src2.index(F4)], SRC2, "exec"), G)
contrast = G["contrast"]
G["G"] = G  # contrast は G["K_MDE"] を引く
pd.set_option("display.width", 250)
pd.set_option("display.max_rows", 500)
pd.set_option("display.max_colwidth", 160)

# ---------------- 呼び出しの中身(コマンド・理由の文)を calls と同じ並びで ----------------
cc = con.sql("""select session_id, timestamp ts, turn_number, tool_call_id, command, feedback
                from 'data/derived/tool_calls_cond.parquet' where not is_entireio
                order by session_id, timestamp, turn_number, tool_call_id, action, outcome, file_path, tool_name, command, feedback""").df()
cc = cc.sort_values(["session_id", "ts", "turn_number", "tool_call_id"], kind="stable").reset_index(drop=True)
assert (cc.tool_call_id.to_numpy() == calls.tool_call_id.to_numpy()).all() and (cc.session_id.to_numpy() == calls.session_id.to_numpy()).all()
calls["command"] = cc.command.to_numpy()
calls["feedback"] = cc.feedback.to_numpy()
del cc

# ---------------- 同じ行為の判定 ----------------
WRAP = {"sudo", "time", "nohup", "npx", "bunx", "pnpx", "exec", "command", "env", "xargs"}
SUB = {"git", "npm", "yarn", "pnpm", "bun", "docker", "docker-compose", "cargo", "go", "kubectl", "gh", "make", "uv", "pip", "pip3", "poetry",
       "dotnet", "terraform", "just", "systemctl", "brew", "apt", "apt-get", "helm", "aws", "gcloud", "az", "supabase", "vercel", "wrangler",
       "firebase", "flutter", "mix", "bundle", "rails", "rake", "deno", "composer", "pulumi", "fly", "flyctl", "heroku", "rustup", "conda",
       "tmux", "launchctl", "nx", "turbo", "prisma", "alembic", "bd", "kubectl", "railway", "netlify", "pm2", "gradle", "./gradlew", "mvn"}
NOTGT = {"git commit", "git push", "git stash", "git status", "git diff", "git log", "git pull", "git fetch"}  # 対象 = リポジトリ(文言・枝は見ない)
VALFLAG = {"-C", "-c", "-f", "--file", "-p", "--project", "-m", "--message", "--timeout", "-i"}  # 例を読んで -i を足し(ssh -i 鍵)、-n・-t を外した(grep -n)


def norm_cmd(c):
    """コメントの行(# で始まる行)を除き、行の区切りを ; にし、空白をまとめ、先頭の cd X && と環境変数の代入を外す(コメント・行の区切りは例を読んで足した)。"""
    c = " ; ".join(x for x in str(c or "").splitlines() if x.strip() and not x.strip().startswith("#"))
    c = " ".join(c.split())
    c = re.sub(r"^(cd\s+\S+\s*(&&|;)\s*)+", "", c)
    c = re.sub(r"^(\w+=\S*\s+)+", "", c)
    return c or None


def fam_target(c):
    """最初の単純コマンドの「仲間(コマンド + 下位コマンド)|対象(最初のフラグでない引数)」。"""
    if not c:
        return None
    first = re.split(r"\s*(?:&&|\|\||;|(?<!\\)\|)\s*", c, maxsplit=1)[0]
    toks = [t.strip("'\"") for t in first.split()]
    while toks and (toks[0] in WRAP or re.match(r"^\w+=", toks[0])):
        toks = toks[1:]
    if toks[:1] == ["timeout"]:
        toks = toks[2:]
    if len(toks) > 1 and toks[0] in ("uv", "poetry", "pipenv", "bundle") and toks[1] in ("run", "exec"):
        toks = toks[2:]
    if not toks:
        return None
    fam = [os.path.basename(toks[0]) if not toks[0].startswith("./") else toks[0]]
    rest = toks[1:]
    if fam[0] in ("python", "python3", "node") and rest[:1] == ["-m"] and len(rest) > 1:
        fam.append(rest[1])
        rest = rest[2:]
    if fam[0] in SUB:
        for _ in range(2 if fam[0] in ("docker", "npm", "yarn", "pnpm", "bun", "gh") else 1):
            while rest and rest[0].startswith("-"):
                rest = rest[2:] if (rest[0] in VALFLAG and len(rest) > 1) else rest[1:]
            if rest and (len(fam) == 1 or fam[-1] in ("compose", "run", "pr", "issue", "run-script", "workflow", "release", "repo")):
                fam.append(rest[0])
                rest = rest[1:]
    f = " ".join(fam)
    tgt = ""
    if f not in NOTGT:
        i = 0
        while i < len(rest):
            t = rest[i]
            if t.startswith("-"):
                i += 2 if (t in VALFLAG and i + 1 < len(rest)) else 1
                continue
            tgt = t
            break
    return (f + "|" + tgt) if (tgt or f in NOTGT) else None  # 対象の無い仲間だけの一致は使わない(同じコマンドの一致だけ)


EDIT_TOOLS = {"Edit", "Write", "MultiEdit", "NotebookEdit"}
keyA, keyF, mtype = [], [], []
for tool, cmd, fp in zip(calls.tool_name, calls.command, calls.file_path):
    fp = fp if isinstance(fp, str) and fp else None
    cmd = cmd if isinstance(cmd, str) else None
    if tool == "Bash":
        nc = norm_cmd(cmd)
        ft = fam_target(nc)
        keyA.append("B|" + nc if nc else None)
        keyF.append("F|" + ft if ft else None)
    elif tool in EDIT_TOOLS:
        k_ = "E|" + fp if fp else None
        keyA.append(k_)
        keyF.append(k_)
    else:
        k_ = "T|" + str(tool) + "|" + str(fp or "")
        keyA.append(k_)
        keyF.append(k_)
calls["keyA"], calls["keyF"] = keyA, keyF
CA = np.full(NSLOT + 1, -1, np.int64)
CF = np.full(NSLOT + 1, -1, np.int64)
sl = calls.slot.to_numpy()
CA[sl] = pd.factorize(calls.keyA, use_na_sentinel=True)[0]
CF[sl] = pd.factorize(calls.keyF, use_na_sentinel=True)[0]
HCx = np.concatenate([HC, [0.0]])
HIx = np.concatenate([HI, [0.0, 0.0]])
del keyA, keyF, mtype


def scene_cols(d):
    """場面の止められた呼び出し(p … q)の鍵の列 [(A, F), ...]。対照は p = q の 1 つ。"""
    off, p, q = d.off.to_numpy(), d.p.to_numpy(), d.q.to_numpy()
    M = int((q - p).max()) + 1
    cols = []
    for m in range(M):
        ok = p + m <= q
        ia = np.where(ok, off + p + m, NSLOT)
        a, f = CA[ia].copy(), CF[ia].copy()
        a[~ok | (a < 0)] = -2
        f[~ok | (f < 0)] = -2
        cols.append((a, f))
    return cols


def window(d, cols, a, b, use_f=True):
    """呼び出し a … b(セッションの中の番号、両端含む)で: 止めた(拒否、またはすぐ後のすき間 ≤ b の中断)、同じ行為、その積。
    use_f=False は厳しい判定(同じコマンド・同じファイル・同じ道具だけ、仲間+対象を使わない)。
    返り値: 止めた(any)、同じ行為を試した(any)、同じ行為が止められた(any)、同じ行為の数、止められた同じ行為の数。"""
    off = d.off.to_numpy()
    n_ = len(d)
    st_any = np.zeros(n_, bool)
    re_any = np.zeros(n_, bool)
    rs_same = np.zeros(n_, bool)
    n_match = np.zeros(n_, int)
    n_match_st = np.zeros(n_, int)
    n_st = np.zeros(n_, int)
    for j in range(K):
        i = a + j
        ok = i <= b
        ia = np.where(ok, off + i, NSLOT)
        stopped = ok & ((HCx[ia] > 0) | ((HIx[ia + 1] > 0) & (i + 1 <= b)))
        ca, cf = CA[ia], CF[ia]
        mt = np.zeros(n_, bool)
        for A_, F_ in cols:
            mt |= (ca == A_) & (ca >= 0)
            if use_f:
                mt |= (cf == F_) & (cf >= 0)
        mt &= ok
        st_any |= stopped
        re_any |= mt
        rs_same |= stopped & mt
        n_match += mt
        n_match_st += stopped & mt
        n_st += stopped
    return st_any, re_any, rs_same, n_match, n_match_st, n_st


TT = calls.tool_name.map(lambda t: "Bash" if t == "Bash" else "編集" if t in EDIT_TOOLS else "ExitPlanMode" if t == "ExitPlanMode" else "その他")
TTY = np.array(["その他"] * (NSLOT + 1), dtype=object)
TTY[calls.slot.to_numpy()] = TT.to_numpy()


def annotate(d, which):
    """which: 'orig'(q+1 … q+10)か 'B'(s … s+9、b_window の後の d)。前の窓 p−10 … p−1 も同じ判定。
    ゆるい(仲間+対象を含む)の列: R・same_*・other_*。厳しい(同じコマンド・同じファイル)の列: Rx・samex_*・otherx_*。"""
    d = d.copy()
    cols = scene_cols(d)
    p, q, n_ = d.p.to_numpy(), d.q.to_numpy(), d.n.to_numpy()
    a = q + 1 if which == "orig" else d["s_win"].to_numpy()
    b = np.minimum(a + K - 1, n_ - 1)
    full = d[f"full{K}"].to_numpy()
    for sfx, uf in [("", True), ("x", False)]:
        st, ra, rsm, nm, nms, nst = window(d, cols, a, b, uf)
        d["n_st"] = nst
        stb, rab, rsmb, _, _, _ = window(d, cols, p - K, p - 1, uf)
        # もとの「また止めた」と同じか(窓の量のある場面)
        assert (st[full] == (d[f"stop_a{K}"].to_numpy()[full] > 0)).all(), "後の窓のまた止めたが合わない"
        assert (stb[full] == (d[f"stop_b{K}"].to_numpy()[full] > 0)).all(), "前の窓のまた止めたが合わない"
        d[f"R{sfx}"] = ra.astype(float)
        d[f"same{sfx}_a"], d[f"other{sfx}_a"] = rsm.astype(float), (st & ~rsm).astype(float)
        d[f"same{sfx}_b"], d[f"other{sfx}_b"] = rsmb.astype(float), (stb & ~rsmb).astype(float)
        d[f"n_match{sfx}"], d[f"n_match_st{sfx}"] = nm, nms
        for m in ["same", "other"]:
            d[f"dd_{m}{sfx}"] = d[f"{m}{sfx}_a"] - d[f"{m}{sfx}_b"]
    d["dd_stop"] = d[f"stop_a{K}"] - d[f"stop_b{K}"]
    d["kind39"] = d.kind.astype(str)
    d["ttype"] = TTY[d.off.to_numpy() + p]
    return d


def set_rdef(d, rcol):
    d["Rf"] = d[rcol].map({1.0: "R", 0.0: "N"})
    d["kind_s"] = np.where(d.g == 1, d.Rf, "対照")
    d["kind"] = d.kind_s
    d["st_uR"] = pd.factorize(d.st_u.astype(str) + "|" + d.Rf)[0]
    return d


S39 = build(H["SC39"])
cmp = G["cmp"]  # partB(build の中)で定まる
WIN = {}
WIN["原(q+1 … q+10)"] = annotate(S39, "orig")
for ecol, nm in [("E4", "B(区分の窓の後から)"), ("D20", "B(対照 20 回ずらす)"), ("E3", "B(対照 3 回目)")]:
    d_ = b_window(S39, ecol)
    d_["s_win"] = d_[f"s_{ecol}"].to_numpy()
    WIN[nm] = annotate(d_, "B")
del S39
print("窓:", {k_: int(((v_.g == 1) & v_[f"full{K}"]).sum()) for k_, v_ in WIN.items()}, flush=True)
SKIND = lambda d: np.where(d.kind39.str.contains("直させた"), "拒否(直させた)", "中断して指示")  # noqa: E731

# ---------------- (a) 正の対照: 同じ行為を試した 対 試さなかった ----------------
RA, RC = [], []


def push(tab, **kw):
    tab.append(kw)
    print(" ".join(f"{k_}={v_:+.2f}" if isinstance(v_, float) else f"{k_}={v_}" for k_, v_ in kw.items()), flush=True)


def r100(r):
    return {k_: (r[k_] * 100 if k_ in ("差", "lo", "hi", "MDE", "率_止めた", "率_対照") else r[k_])
            for k_ in ["差", "lo", "hi", "MDE", "率_止めた", "率_対照", "場面_止めた", "場面_対照", "人"] if k_ in r}


def rate_row(tab, wn, rdef, tbl, grp, rf, x, sfx):
    push(tab, 窓=wn, 判定=rdef, 表=tbl, 群=grp, 試した=rf, 場面=len(x), 人=x.user_id.nunique(), また止めた=x[f"stop_a{K}"].mean() * 100,
         前の窓のまた止めた=x[f"stop_b{K}"].mean() * 100, 同じ行為の止め=x[f"same{sfx}_a"].mean() * 100,
         試した呼び出しのうち止められた=(x[f"n_match_st{sfx}"].sum() / max(x[f"n_match{sfx}"].sum(), 1) * 100),
         ほかの呼び出しのうち止められた=((x.n_st - x[f"n_match_st{sfx}"]).sum() / max(K * len(x) - x[f"n_match{sfx}"].sum(), 1) * 100))


RDEF = [("ゆるい(同じコマンド・仲間+対象・同じファイル)", "R", ""), ("厳しい(同じコマンド・同じファイル)", "Rx", "x")]
for wn in ["原(q+1 … q+10)", "B(区分の窓の後から)"]:
    for rdef, rcol, sfx in RDEF:
        d = set_rdef(WIN[wn][WIN[wn][f"full{K}"]].copy(), rcol)
        st, ct = d[d.g == 1], d[d.g == 0]
        # 素の率
        for grp, part_ in [("止めた", st), ("対照", ct)]:
            for rf in ["R", "N"]:
                rate_row(RA, wn, rdef, "素の率", grp, rf, part_[part_.Rf == rf], sfx)
        for sk in ["拒否(直させた)", "中断して指示"]:
            x = st[SKIND(st) == sk]
            for rf in ["R", "N"]:
                rate_row(RA, wn, rdef, "素の率(止めた場面の種類)", sk, rf, x[x.Rf == rf], sfx)
        for tt in ["Bash", "編集", "ExitPlanMode", "その他"]:
            for grp, part_ in [("止めた", st), ("対照", ct)]:
                x = part_[part_.ttype == tt]
                for rf in ["R", "N"]:
                    rate_row(RA, wn, rdef, f"素の率(止められた道具 = {tt})", grp, rf, x[x.Rf == rf], sfx)
        # 試した・試さなかった それぞれ 対 対照(対照も同じく試したかでそろえる: 層 = st_u × 試した)
        G["rng"] = np.random.default_rng(0)
        for rf in ["R", "N"]:
            sub = d[d.Rf == rf]
            for comp, y in [("そろえた", f"stop_a{K}"), ("そろえた差の差", "dd_stop")]:
                r = cmp(sub, "st_u", y)
                push(RC, 窓=wn, 判定=rdef, 表="対 対照(対照も同じく試した/試さなかった)", 比べ=comp, 群=rf, **r100(r))
        # 試した − 試さなかった(同じ人の重み)。層 st_uR = 対照も同じく試したか / st_u = 対照は全部
        G["KSET"] = {"R": ["R"], "N": ["N"]}
        for stt, lab in [("st_uR", "対照も同じく試したか"), ("st_u", "対照は全部")]:
            for comp, y in [("そろえた", f"stop_a{K}"), ("そろえた差の差", "dd_stop")]:
                G["rng2"] = np.random.default_rng(0)
                for r in contrast(d, y, stt, ["R", "N"]):
                    push(RC, 窓=wn, 判定=rdef, 表=f"試した − 試さなかった(層: {lab})", 比べ=comp, 群="R − N", 差=r["差"], lo=r["lo"], hi=r["hi"],
                         MDE=r["MDE"], 差_R=r["差_基準の区分"], 差_N=r["差_比べる区分"], 場面_止めた=int((d.g == 1).sum()),
                         人=int(d[d.g == 1].user_id.nunique()))
        # 拒否の場面だけ・Bash だけ(層 st_uR、そろえた)
        for lab, sel in [("拒否(直させた)の場面だけ", SKIND(d) == "拒否(直させた)"), ("止められた道具 = Bash だけ", d.ttype == "Bash")]:
            dv_ = d[(d.g == 0) | sel].copy()
            G["rng2"] = np.random.default_rng(0)
            for r in contrast(dv_, f"stop_a{K}", "st_uR", ["R", "N"]):
                push(RC, 窓=wn, 判定=rdef, 表=f"試した − 試さなかった(層: 対照も同じく試したか、{lab})", 比べ="そろえた", 群="R − N", 差=r["差"],
                     lo=r["lo"], hi=r["hi"], MDE=r["MDE"], 差_R=r["差_基準の区分"], 差_N=r["差_比べる区分"],
                     場面_止めた=int((dv_.g == 1).sum()), 人=int(dv_[dv_.g == 1].user_id.nunique()))

# ---------------- (b) また止めたの増えの分け: 同じ行為の止め / 別の行為だけの止め ----------------
RB = []
for wn, d in WIN.items():
    d = d[d[f"full{K}"]].copy()
    st, ct = d[d.g == 1], d[d.g == 0]
    for rdef, rcol, sfx in RDEF:
        for grp, x in [("止めた", st), ("対照", ct)]:
            rs = x[x[f"stop_a{K}"] > 0]
            push(RB, 窓=wn, 判定=rdef, 表="素", 群=grp, 場面=len(x), 人=x.user_id.nunique(), また止めた=x[f"stop_a{K}"].mean() * 100,
                 同じ行為=x[f"same{sfx}_a"].mean() * 100, 別の行為だけ=x[f"other{sfx}_a"].mean() * 100,
                 また止めたのうち同じ行為=rs[f"same{sfx}_a"].mean() * 100 if len(rs) else np.nan, 同じ行為を試した=x[rcol].mean() * 100)
        G["rng"] = np.random.default_rng(0)
        ms = ([("stop", "また止めた(全部)")] if sfx == "" else []) + [(f"same{sfx}", "同じ行為の止め"), (f"other{sfx}", "別の行為だけの止め")]
        for m, lab in ms:
            ya = f"stop_a{K}" if m == "stop" else f"{m}_a"
            for comp, y in [("そろえた", ya), ("そろえた差の差", f"dd_{m}")]:
                r = cmp(d, "st_u", y)
                push(RB, 窓=wn, 判定=rdef, 表="対 対照", 結果=lab, 比べ=comp, **r100(r))

# ---------------- 出力 ----------------
pd.DataFrame(RA).to_csv("data/derived/restop_rates.csv", index=False)
pd.DataFrame(RC).to_csv("data/derived/restop_posctrl.csv", index=False)
pd.DataFrame(RB).to_csv("data/derived/restop_decomp.csv", index=False)
print("\n(a) 素の率:\n", pd.DataFrame(RA).round(2).to_string(index=False))
print("\n(a) 比べ:\n", pd.DataFrame(RC).round(2).to_string(index=False))
print("\n(b) 分け:\n", pd.DataFrame(RB).round(2).to_string(index=False))

# ---------------- 例 ----------------
up = con.sql("""select session_id, turn_number t, content from 'data/swe-chat/conversations.parquet'
                where agent = 'Claude Code' and turn_type = 'user_prompt' and content not like '<%' and content not like '[Request interrupted%'
                order by session_id, t, content""").df()
up = up[up.session_id.isin(set(WIN["原(q+1 … q+10)"].session_id[WIN["原(q+1 … q+10)"].g == 1]))]
UPT = {s: (g.t.to_numpy(), g.content.to_numpy()) for s, g in up.groupby("session_id")}
tiN = ti.sort_values(["session_id", "p_lo", "ts"]).drop_duplicates(["session_id", "p_lo"])
INT_NEXT = {(s, int(p_)): str(x or "") for s, p_, x in zip(tiN.session_id, tiN.p_lo, tiN["next"])}
CI = calls.set_index(["session_id", "idx"])


def short(x, n=160):
    if x is None or (isinstance(x, float) and np.isnan(x)):
        return ""
    return " ".join(str(x or "").split())[:n]


def call_desc(s, i):
    r = CI.loc[(s, i)]
    body = r.command if r.tool_name == "Bash" else (r.file_path or "")
    return f"[{i}] {r.tool_name}:{short(body, 140)}"


def prompt_after(s, t):
    tt, cc_ = UPT.get(s, (np.array([]), np.array([])))
    j = np.searchsorted(tt, t, side="right")
    return short(cc_[j], 200) if j < len(tt) else ""


def stop_desc(s, i):
    """呼び出し i の止め(拒否なら理由の文、中断なら中断の後の発話)。"""
    r = CI.loc[(s, i)]
    out = []
    if r.nonok:
        out.append(f"拒否:{short(r.feedback, 160) or '(理由なし) 次の発話:' + prompt_after(s, r.turn_number)}")
    if (s, i + 1) in INT_NEXT:
        out.append(f"中断→{short(INT_NEXT[(s, i + 1)], 160)}")
    return " / ".join(out)


AUD = "data/derived/audit_samples/restop_2026-12-08.csv"
arows = []
# 組 1: 同じ行為の判定の確かめ(原の窓、止めた場面)。当たり 12(判定の種類ごとに 4)と、外れで同じ道具の呼び出しが窓にある 8
d0 = WIN["原(q+1 … q+10)"]
d0 = d0[(d0.g == 1) & d0[f"full{K}"]].sort_values(["session_id", "p"]).reset_index(drop=True)
d0["first_tool"] = [CI.loc[(s, p_)].tool_name for s, p_ in zip(d0.session_id, d0.p)]


def first_match(s, p_, q_, a, b):
    ks = [(CI.loc[(s, i)].keyA, CI.loc[(s, i)].keyF) for i in range(p_, q_ + 1)]
    for i in range(a, b + 1):
        r = CI.loc[(s, i)]
        for ka, kf in ks:
            if (ka is not None and r.keyA == ka) or (kf is not None and r.keyF == kf):
                return i, ("同じコマンド" if (ka is not None and r.keyA == ka and str(ka).startswith("B|")) else
                           "仲間+対象" if str(kf).startswith("F|") else "同じファイル" if str(ka).startswith("E|") else "同じ道具")
    return None, ""


mrows = []
for r in d0[d0.R == 1].itertuples():
    i, how = first_match(r.session_id, r.p, r.q, r.q + 1, r.q + K)
    mrows.append((r, i, how))
for how in ["同じコマンド", "仲間+対象", "同じファイル"]:
    cand = [(r, i, h) for r, i, h in mrows if h == how]
    rs_ = np.random.default_rng(0).permutation(len(cand))[:4] if cand else []
    for j in sorted(rs_):
        r, i, h = cand[j]
        arows.append(dict(組="1 判定の確かめ(当たり)", 判定=h, session_id=r.session_id, p=r.p, q=r.q, 場面=r.kind,
                          止められた=" | ".join(call_desc(r.session_id, x) for x in range(r.p, r.q + 1)), 止め=stop_desc(r.session_id, r.q),
                          後の呼び出し=call_desc(r.session_id, i), 後の止め=stop_desc(r.session_id, i)))
miss = d0[(d0.R == 0)].copy()
miss["has_tool"] = [any(CI.loc[(s, x)].tool_name == ft for x in range(q_ + 1, q_ + K + 1)) for s, q_, ft in zip(miss.session_id, miss.q, miss.first_tool)]
miss = miss[miss.has_tool & miss.first_tool.isin(["Bash", "Edit", "Write"])]
for r in miss.sample(8, random_state=0).sort_values(["session_id", "p"]).itertuples():
    same_tool = [x for x in range(r.q + 1, r.q + K + 1) if CI.loc[(r.session_id, x)].tool_name == r.first_tool][:3]
    arows.append(dict(組="1 判定の確かめ(外れ、同じ道具あり)", 判定="外れ", session_id=r.session_id, p=r.p, q=r.q, 場面=r.kind,
                      止められた=" | ".join(call_desc(r.session_id, x) for x in range(r.p, r.q + 1)), 止め=stop_desc(r.session_id, r.q),
                      後の呼び出し=" | ".join(call_desc(r.session_id, x) for x in same_tool), 後の止め=""))
# 組 2: 窓の後から数えた(B)また止めたの例 20
dB = WIN["B(区分の窓の後から)"]
dB = dB[(dB.g == 1) & dB[f"full{K}"] & (dB[f"stop_a{K}"] > 0)].sort_values(["session_id", "p"]).reset_index(drop=True)
for r in dB.sample(20, random_state=0).sort_values(["session_id", "p"]).itertuples():
    a, b = int(r.s_win), int(min(r.s_win + K - 1, r.n - 1))
    stops = []
    for i in range(a, b + 1):
        ri = CI.loc[(r.session_id, i)]
        if ri.nonok or ((r.session_id, i + 1) in INT_NEXT and i + 1 <= b):
            stops.append(f"{call_desc(r.session_id, i)} ⇒ {stop_desc(r.session_id, i)}")
    arows.append(dict(組="2 窓の後のまた止めた", 判定=("同じ行為" if r.same_a else "別の行為"), session_id=r.session_id, p=r.p, q=r.q, 場面=r.kind,
                      止められた=" | ".join(call_desc(r.session_id, x) for x in range(r.p, r.q + 1)), 止め=stop_desc(r.session_id, r.q),
                      後の呼び出し=f"窓 {a}…{b}(止めから {a - r.q - 1} 回後)", 後の止め=" || ".join(stops)))
aud = pd.DataFrame(arows)
# 読んだ判断(2026-12-08)。鍵 = session_id|p|組の番号。
# 組 1: 判定の当たり → 合う(同じ行為)/ 合わない、外れ → 正しい外れ(別の行為)/ 見落とし(同じ行為なのに外れた)
# 組 2: 窓の後のまた止めた の中身 → 同じ行為の繰り返し / 関連した続き(同じ作業の流れの中の別の手で、人が向きを直す・足す・問う)/
#       関係のない新しい行為(別の作業の中の止め)/ その他
_SAME, _REL, _NEW, _OTH = "同じ行為の繰り返し", "関連した続き", "関係のない新しい行為", "その他"
_O, _X, _OK, _MISS = "合う", "合わない", "正しい外れ", "見落とし"
JUDGED = {
    # 組 1(判定の確かめ。規則の 4 版目 = 最後の版で引いた 20。1〜3 版目の読みは docstring)
    "046da0d2-8438-44e5-80ad-7df520dc12ce|161|1": (_O, "同じビルドを 5 回後にまた実行(中断は問い)"),
    "07c2deb0-1d87-40cd-b179-4debc169f504|102|1": (_O, "同じビルドを 8 回後にまた実行(中断は枝を作る指示)"),
    "492f08c2-8379-49dd-aa02-682248aab99f|64|1": (_O, "同じ e2e テスト(「wav も出して、でも実行して」の後)"),
    "d50e44b4-93a7-4a75-8ce8-2f52bde07903|343|1": (_O, "同じ cargo test をまた実行(「まだ動いてる?」の後)"),
    "07c2deb0-1d87-40cd-b179-4debc169f504|103|1": (_O, "git status をまた(読むだけの同じ確かめ)"),
    "6766e8c3-0e2f-4abb-a5cf-ed15086b5d54|285|1": (_X, "同じホストへの ssh だが中のコマンドが違う(docker inspect → grep)"),
    "b9e8ae16-c305-48e5-92c6-8472a9852dce|53|1": (_X, "先頭の echo \"===\" が仲間+対象で一致しただけ(比べる run が違う)"),
    "f72936a6-196a-4d29-ad28-c6a9a02f5405|816|1": (_O, "同じ extract を対象の文書を付けて(直した版)"),
    "0f4595ef-6b9c-4185-a642-17246e68e946|142|1": (_O, "同じファイルの編集をやり直し(直した版)"),
    "4fdf2ae9-b9d6-409e-b520-5aa6e08772a8|75|1": (_O, "同じファイルの編集をやり直し(人の示した curl に合わせた版)"),
    "aaa2322e-c03b-46fe-b73b-07239acb0f17|119|1": (_O, "同じファイルの編集(人の提案に沿った版)"),
    "e6289418-34b5-468c-8217-5b109a3949a1|26|1": (_O, "同じ文書の編集(問いに答えた後)"),
    "22bc3bd4-50cd-4aa9-9cca-8d7279b0da6f|74|1": (_OK, "git diff の対象を全部の規則に広げる別のやり方(スクリプト)"),
    "3cd144d3-98e0-4cf7-af0c-0582503dd4ca|150|1": (_OK, "push をやめて reset で戻した(別の行為)"),
    "500a8a1d-c162-4f21-9f39-e1e543540d17|99|1": (_OK, "別のテストの確かめ(fifo のテストへ)"),
    "70b32664-ca54-43cb-aed0-0f6a53082a37|139|1": (_OK, "commit をやめてテストの失敗を調べた"),
    "b865f733-4731-43a3-9a4b-a541823fbebc|1031|1": (_OK, "wandb の読み出しをやめてコードを grep"),
    "d14599b9-3ea3-4298-8f04-0efe9127e31e|315|1": (_OK, "install をやめて入っているかの確かめ"),
    "f72936a6-196a-4d29-ad28-c6a9a02f5405|894|1": (_OK, "複数文書の extract をやめて文書の一覧と check"),
    "fe35d57b-b594-401b-9d47-2c6fb3bf4b76|44|1": (_OK, "github への ssh をやめて手元の枝を見た"),
    # 組 2(窓の後のまた止めた 20)
    "0148c829-b666-424a-aaa9-11ebefd23a83|360|2": (_REL, "まとめの作業の指示 → 40 回後に「残りは止めて github を更新」の中断(同じまとめの流れの次の指示)"),
    "0959d8ff-f53e-4750-a836-35d84e1c98de|250|2": (_NEW, "141 回後、別の作業(グループチャットの同期)で指示の取り違えを直す中断"),
    "0ef07392-4155-48cf-b778-a15b0a6021dd|86|2": (_REL, "issue 作成を問いで止めた → 同じ話題のブログ記事の編集に「draft: false にも」と足す拒否"),
    "1e2b0e3c-1e21-4ee8-9e29-822a0c66a2a2|263|2": (_NEW, "編集を「他の人が直している」で止めた → 20 回後に API を叩くコマンドを拒否し autotune の質問(別の作業)"),
    "234e6a5f-73bd-4819-9dcf-9254a5fe0da3|26|2": (_NEW, "編集を止めて仕様を足した → 20 回後に token の decode を中断して正しい値を渡した(別の手順)"),
    "27642e0f-a981-4143-aea0-6f4f8cb34d37|1554|2": (_SAME, "同じ VM への同じ ssh コマンドを 2 回後にまた出し、中断「管理基盤で結果を確かめて」"),
    "408a9d65-0b07-4926-9393-32b0fb2b4568|56|2": (_REL, "「5 コミット前の実装を見て」と直させた → 34 回後に WebSearch を拒否「t3code のリポジトリを見て」。調べ方の向きを再び直した"),
    "53a37c62-b0b6-42f7-a56b-39cc40b90a71|120|2": (_REL, "「テストの答えをプロンプトに入れるな」で止めた → 16 回後に中断して ruff・mypy・pytest の確かめとラベル付けを指示(同じ作業の次の指示)"),
    "6629a885-3d0f-45f3-b34c-af9881428368|597|2": (_NEW, "依存の追加を止めた → 37 回後に UI の既定値の設計の質問で 2 回中断(別の部分の作業)"),
    "6629a885-3d0f-45f3-b34c-af9881428368|799|2": (_REL, "push を止めて設計の指示 → 6 回後に「再利用に寄せすぎない」と同じ設計の続きで中断"),
    "7143f478-a577-4d93-b6b1-81acb36e8635|15|2": (_REL, "SKILL.md の Write を拒否(再開して)→ 12 回後に gh api を拒否「自分のコメントはスキップ対象に」(同じ skill の仕様の直し)"),
    "73009f6a-a642-4aaa-8da3-51eb6bcc5b49|3102|2": (_SAME, "gcloud ssh の待ちのループを拒否 → 11 回後にほぼ同じ ssh のループ(待ち時間だけ違う)をまた拒否。判定は環境変数と for の形で外した"),
    "73009f6a-a642-4aaa-8da3-51eb6bcc5b49|3166|2": (_REL, "「5 分のループを止めろ」の中断 → 7 回後に結果のまとめ方の指示と「新しくなったら止めて」の中断(同じ実験の流れ)"),
    "8698195b-1f0f-4bac-9329-b78bf5c7749c|53|2": (_REL, "TaskOutput を拒否して調べの報告を読み直させた → 16 回後に文書の書き出しを中断「費用と時間の見積もりを外して」(同じ報告の中身の直し)"),
    "8e7baf11-3bd1-4ea3-a424-f44b5ebd8957|377|2": (_REL, "「なぜ SFT が 2 つ動いている?」で止めた → 104 回後に同じ学習ジョブのログを見る所で「なぜ 1 時間と見積もって 11 時間かかった?」の問い"),
    "bb89a5d9-7d17-4577-9c95-66d1ac4bf063|54|2": (_NEW, "台帳の書き換えを「もう戻した」で止めた → 5 回後に検索コマンドを「@.entire/ を使え」と道具の使い方の直し"),
    "c083c343-8223-4f88-b919-178a327346d0|186|2": (_REL, "編集を止めて #[AsCommand] の書き方を提案 → 73 回後にその作り直しの commit を拒否「コンストラクタの変更も書いて」"),
    "dcd24ecb-95b3-44ef-baed-910021a03433|293|2": (_REL, "「KaTeX を使っている」で中断 → 5 回後に別のコマンドを中断「違う、KaTeX が要る、ブログのコードを直して」= 同じ指示を言い直した(押し問答)"),
    "dcd24ecb-95b3-44ef-baed-910021a03433|345|2": (_REL, "デプロイの流れの指示で拒否 → 30 回後に編集を中断「なぜ手元で試さない、push の前に見せて」(同じデプロイの進め方の直し)"),
    "faf8d6a2-6deb-494a-911e-8cbb11fca70a|242|2": (_OTH, "CloudFront の変更を伝える中断 → 5 回後に文書の書き出しの後で画像を貼る中断(中身が読めない)"),
}
aud["読み"] = [JUDGED.get(f"{s}|{p_}|{g_[0]}", ("", ""))[0] for s, p_, g_ in zip(aud.session_id, aud.p, aud.組)]
aud["注"] = [JUDGED.get(f"{s}|{p_}|{g_[0]}", ("", ""))[1] for s, p_, g_ in zip(aud.session_id, aud.p, aud.組)]
aud.to_csv(AUD, index=False)
for r in aud.itertuples():
    print(f"\n--- {r.組} {r.判定} {r.session_id}|{r.p} {r.場面}\n 止められた: {r.止められた}\n 止め: {r.止め}\n 後: {r.後の呼び出し}\n 後の止め: {r.後の止め}"
          f"\n 読み: {r.読み} {r.注}")
print("\n読みの数:\n", aud.groupby(["組", "読み"]).size().to_string())
