"""XXX4: エージェントの書いたコードは膨らんでいるか(使っていない import・中身の薄いテスト)。増えているか。

背景: ユーザー(2026-12-08)「無駄なテストとかも増えてるんじゃない?いらないインポートとかも」。

何をしたか
  (0) 出来事: file_rework.py の前半を exec して、通った Edit・MultiEdit・Write(失敗の結果・文書・一時ファイル・伏せ字のパスを除く、鍵 = 人×リポジトリ×相対パス)
      を取り、さらに conversations.parquet の Read のうち offset・limit の無い全体の読み取り(結果の「N→」の行番号が 1 から続き、2000 行未満)を足した。
      対象は .py・.js/.jsx/.ts/.tsx/.mjs/.cjs/.mts/.cts(.d.ts を除く)・.go(.go はテストだけ)。
      中身のたどり: 鍵ごとに時刻順に、Write と全体の Read で中身が分かり、Edit は old_string が 1 回だけある(replace_all はすべて)ときに当てる。合わなければ
      「分からない」にして次の Write・Read まで待つ。点検の点 = Write の時点・セッションで最初に書く前(始め)・セッションの終わり・Read。
      始めが分かる組 = 新しいファイル(それまで中身の分かる点が無く最初が Write)か、同じセッションの中の Write・全体の Read で分かっている。
  (1) 使っていない import
      Python(ast): import・from import の名前(import a.b は a、as はその名前)を、ast.Name・関数の引数名(pytest のフィクスチャ)・__all__ の文字列・
        注釈の文字列(前方参照、cast・TypeVar の文字列)に出るかで見る。除く: __init__.py、__future__、# noqa のある import、
        try: … except ImportError の中、from x import y as y(明示の再公開)、globals()・locals()・vars()・__import__ を使うファイル(全体を除く)。
        TYPE_CHECKING の中の import は注釈で使えば使ったことになる。
      JS/TS(正規表現): 行頭の import … from '…' の名前(既定・{A, B as C}・* as NS)を、import 文を消した残りの本文に単語として出るか(obj.NAME は数えない、
        ...NAME は数える)で見る。除く: import type・{type X}、副作用だけの import 'x'、React(古い JSX の変換で要る)、@jsx の指示のあるファイル。
        コメント・文字列の中に名前があれば使ったとみなす(見落としの側に倒す)。
      (1a) Write の時点: 鍵×セッションの最初の Write の中身。行方: 後の点検の点(同じセッションの終わり・後のセッション・Read)でその名前が
        消えた(removed)・使われた(used)・使われないまま(残った)を最初に変わったところで決める。同じセッションで後に ruff --fix・eslint --fix・
        pre-commit 等(自動で直しうるコマンド)があったかも付けた。
      (1b) セッションの終わりに残したもの: 始めが分かる鍵×セッションで、終わりの中身の使っていない名前のうち、始めに無かったもの(入れたまま)と、
        始めは使っていたのに使わなくなったもの(使う所を消して import を残した)の和。
  (2) テスト: パスの規則 TEST(tests/・__tests__/・spec/・e2e/・test_*.py・*_test.py/go・*.test/spec.[jt]sx?・conftest.py など)、testdata/・fixtures/ の下は除く。
      (2a) file_rework_items.parquet の足した行(コードの拡張子だけ)のうちテストのファイルの割合(セッション単位)、後のセッションの手戻り(行の割合)の
        テスト 対 ソース(観測窓 14 日、生き残った行 5 以上)。
      (2b) 新しく足したテスト(始めが分かる鍵×セッションで、終わりにあって始めに無いテストの名前。Python は test* 関数・Test* クラスの test* メソッド、
        JS/TS は it/test の題、Go は func TestX(t *testing.T))の形: empty(本体が空・pass・it.todo)、skip(it.skip・xit・pytest.mark.skip・最初の文が
        pytest.skip/t.Skip)、const(確かめが expect(true).toBe(true)・assert True だけ)、mock_only(確かめがモックの呼び出しだけ)、
        no_check(確かめが無い。assert・expect・getBy・assert*/check*/verify* の呼び出し・pytest.raises 等が無い)、ok。
        「中身の薄い形」= empty・skip・const。mock_only は読んだ 4 件がすべて振る舞いの確かめだったので含めない。no_check は別に数える(緩い)。
        行方: 後のセッションの中身の分かる点でそのテストの名前が消えたか。
  (3) 流れと比べ: y(ファイル×セッション の 0/1、セッションのテストの割合、テスト 1 本の 0/1)を、月(2026-02-01 からの連続の月)・人の固定効果
      (人ごとの平均を引く)で OLS。共変量 log(行数)・JS・テストのファイル(テストは JS・Go・新しいファイル)。モデル = セッションの assistant_response の
      model の最多(haiku を除く、model_switch.py と同じ決め方・同じ名前の写し)を 9 群にし opus-4.6 との差(人の中、月あり/なし)。
      モード = perm_mode の最頻(画面 = default・acceptEdits、auto系 = auto・bypassPermissions・dontAsk)。止め = 拒否・中断・veto・turn_interrupts のどれか
      (file_rework.py の clean の逆)、直させた = file_rework.py の fix。区間は人を単位の bootstrap 2000 回(default_rng(0)、人の名前順、比べごとに引き直す)。
      MDE = 2.80 × SE。月ごと・群ごとの率は Σ分子/Σ分母 と人を単位の区間。
  (4) 比べ相手(リポジトリの前からのコード): data/repos は blobless の bare clone で中身(blob)が無く、ネットワークを使わない決まりなので git の HEAD は読めない。
      代わりに、エージェントがそのファイルに書く前に全体を Read した最初の中身(鍵ごとに 1 つ)を「前からあったコード」とした。人が書いたとは限らない
      (ログより前のエージェントが書いたものも混ざる)。同じ人の中で エージェントの Write 対 前から を比べた。
  (5) 読んで確かめ: 使っていないと判定した 20(py 12・js 8)+ 前からのコード 4 + 使っていないものが無いと判定したファイル 10 + テストの形 21 を
      item 順に並べて random_state=0 で抜き、読んで JUDGED に書いた(鍵 = パス・名前)。

使ったデータ
  data/swe-chat/conversations.parquet(tool_use の tool_input_json、Read の結果、assistant_response の model)、data/derived/tool_calls_cond.parquet、
  data/derived/file_rework_items.parquet、file_rework.py が読むもの(veto_labels・turn_interrupts・self_merge_prs・sessions)

出力
  data/derived/code_bloat_write_files.parquet     (1a) 鍵×セッションの最初の Write(import の数・使っていない名前・行数・印)
  data/derived/code_bloat_import_fate.csv         (1a) 使っていない import 1 つ 1 行と行方
  data/derived/code_bloat_session_end.parquet     (1b) 鍵×セッションの終わり(入れたまま・使わなくなった・前からの)
  data/derived/code_bloat_baseline_files.parquet  (4) 前からあったコード
  data/derived/code_bloat_tests.parquet           (2b) 新しいテスト 1 本 1 行(形・行方)
  data/derived/code_bloat_trends.csv              (3) 回帰の係数・区間・MDE・人数
  data/derived/code_bloat_groups.csv              月・言語・モデル・モード・止め ごとの率(%、1000 行あたり)と区間
  data/derived/code_bloat_replay_stats.csv        中身のたどりの具合
  data/derived/audit_samples/code_bloat_2026-12-08.csv  読んだ例と判断

再現手順
  docker compose run --rm -T app python analyses/codequality/code_bloat.py(約 7 分。前提: file_rework.py の出力)。2 回流して出力の md5 が一致(2026-12-08)。

結果(2026-12-08。[ ] は人を単位の 95% 区間。pt = パーセントポイント)
  たどり: 出来事 121,963(鍵 24,705、Edit 86,627・Read 22,721・Write 12,615)。中身が分かっているときの Edit が合った 96.5%。中身が分かっていて全体を
    読み直したとき前と同じ 81.0%(19% はログに見えない変更 = 人の手・Bash・整形の道具)。全体の Read の中身は 2〜3 月に偏る(前からのコード 8,151 の 98%)。
  判定の精度(読んだ例): 使っていない import 20/20 正しい(asyncio が @pytest.mark.asyncio と patch の文字列にしか出ない 1 件も pyflakes と同じく正しい)、
    前からのコード 4/4、使っていないものが無いとしたファイル 10/10 で見落とし 0。テスト: skip 3/3・empty 2/3(1 件は題の重複で不明。リンターの試験データの
    空テストを見て testdata/ を除いた)・const 1/1。mock_only 4/4 は形は正しいが振る舞いの確かめ(→ 中身の薄い形から外した)。no_check は正しい 2・
    無駄ではない 1・不明 2(緩い印)。
  (1a) Write の時点の使っていない import(鍵×セッション 9,681、316 人): あるファイル Python 18.2% [12.2, 23.4](3,443)・JS/TS 2.8% [2.0, 3.7](6,238)。
    1000 行あたり Python 1.78・JS/TS 0.29(上位 1% の大きいファイルを除いても全体 0.89 → 0.94)。Python は上位 5 人で 55%、除くと 12.0%、
    人ごとの率の中央値 10.3%。
    行方(Python 964 個・JS/TS 236 個): エージェントが同じセッションで消した 11.1%・25.4%、後のセッションで消した 5.7%・6.8%、後で使った 5.7%・9.7%、
    使われないまま残った 75.7%(うち後のセッションの点でも残っていた 15.5%)・51.7%、観測なし 1.9%・6.4%。同じセッションで後に ruff --fix 等が走ったのは 10.5%。
  (1b) セッションの終わりに残したもの(15,204、337 人): 新しいファイル Python 16.9%・JS/TS 2.1%、前からあるファイルの編集 Python 2.3%・JS/TS 0.7%。
    使う所を消して import を残したのは Python 19・JS/TS 22 個(入れたままは 789・155 個)。
  (4) 前からあったコード(8,151、204 人): あるファイル Python 13.5% [9.6, 18.3]・JS/TS 2.3% [1.1, 3.3]、1000 行あたり 1.26・0.19。
    同じ人の中で エージェントの Write − 前から = +3.1pt [+1.4, +4.8](両方ある 164 人)、大きさ・言語・テストをそろえて +2.7 [+1.3, +4.3]。
    セッションの終わりの新しいファイル − 前から(そろえて)+1.4 [−0.3, +3.2]。→ Write した直後はやや多いが、セッションの終わりでは前からのコードと区別できない。
  (3) 流れ(1 か月あたりの差、MDE):
    Write の時点: 月ごと 8.6(2月)・10.9・14.4(4月)・4.8・3.8・2.8・3.8%(8月)。素 −1.37pt [−2.38, −0.42]、人の中 −1.67 [−4.52, +0.36](動く人 175、MDE 3.4)、
      人の中+共変量 −2.25 [−4.78, −0.56]。Python だけ人の中 −4.46 [−9.99, −0.32]。
    セッションの終わり: 月ごと 3.3・4.4・12.3(4月)・4.4・2.6・2.7・3.8%。素 +0.07 [−0.55, +0.74]、人の中 −0.28 [−2.29, +1.41](もと 4.5%、MDE 2.7)。
    モデル(人の中+月、対 opus-4.6): Write の時点 opus-4.8 −12.0 [−25.1, −2.6]・fable-5 −13.1 [−26.2, −2.5]・sonnet-5 −13.8 [−28.3, −2.5]・opus-5 −14.8 [−29.8, −3.4]、
      セッションの終わり −9.5〜−11.9(区間はどれも 0 未満)。ただし動く人は 13〜35 人。素の率: opus-4.6 11.4%・sonnet-4.6 7.4%・opus-4.7 3.4%・opus-4.8 3.5%・
      fable-5 1.9%・sonnet-5 3.4%・opus-5 2.8%。
    auto系 対 画面(人の中、18 人): Write の時点 −3.4pt [−15.4, +0.3]。止めあり 対 なし +0.2 [−1.3, +2.0](MDE 2.4)、直させた +2.2 [−0.1, +4.8]。
      セッションの終わり: 止め +0.4 [−0.6, +1.3](MDE 1.3)、直させた +1.3 [−0.1, +3.0]。
  (2a) テストの行の割合(5,898 セッション、477 人): 全体 22.6%。月ごと 21.6・20.6・16.2・23.2・23.6・26.7・31.0%(8月)。素 +2.70pt/月 [+1.30, +3.93]、
    人の中 +1.76 [−0.04, +4.08](MDE 3.0)。モデル(人の中、月なし)fable-5 +11.8 [+3.0, +22.1]・sonnet-5 +8.8・opus-5 +8.0・opus-4.7 +5.8(0 を除く)、
    月を入れるとどれも 0 をまたぐ。auto系 +5.2 [−2.7, +14.5]、止め −1.3 [−3.3, +0.7]。
    後の手戻り: テストの行はソースより −2.35pt [−3.71, −1.22](もと 3.8%)= テストは後で直されにくい。月 × テスト +0.28 [+0.02, +0.59](ソースの手戻りが月とともに
    減るほどにはテストは減らない)。
  (2b) 新しいテスト 21,786 本(2,698 鍵×セッション、219 人): 中身の薄い形 120 本 0.55% [0.03, 1.41](skip 105・empty 14・const 1。skip の 96 は JS の
    1 人の受け入れテスト)、mock_only 379(1.7%)、no_check 123(0.56%)。月の傾き 素 −0.18pt [−0.45, −0.01]、人の中 +0.14 [−0.01, +0.56](MDE 0.44)。
    後のセッションで観測できた ok のテスト 5,033 本のうち 14 日以内に消された 8.6%、skip 48 本は 0 本。
  言えること: 使っていない import はエージェントの Python の Write で多い(18%)が、多くは少数の人・古いモデル(opus-4.6 以前)に寄り、時期とともに減っている
    (同じ人の中でも、新しいモデルで減る)。増えている形は無い。残したものの 4 分の 3 はエージェント自身は片付けない(人の手・道具での片付けは見えない)。
    前からのコードと比べると Write の直後は +3pt だが、セッションの終わりでは差が見えない。テストの行の割合は 2026-04 の 16% → 8 月 31% と増えたが、
    同じ人の中では +1.8pt/月 [−0.04, +4.1] で決めきれず、新しいモデル(fable-5・opus-5・sonnet-5)への入れ替わりと重なる。中身の薄いテストは 0.5% と少なく増えていない。
  限界: 中身の分かるのは Write と全体の Read から Edit を当てられた所だけ(Edit だけで触ったファイルの多くは見えない、中身が分からない Edit 40,345)。
    後の人の手・Bash(sed・ruff --fix 等)の片付けは見えない(読み直しの 19% で中身が変わっていた)。JS/TS は正規表現で、コメントや文字列に名前があれば
    使ったとみなす(少なめに出る)。比べ相手は「人が書いた」とは限らず、2〜3 月に偏る。テストの「無駄」は形だけで、意味の重複(同じことを何度も確かめる)は見ていない。
"""
import ast
import hashlib
import json
import re
import warnings
from pathlib import Path

warnings.filterwarnings("ignore")

import numpy as np
import pandas as pd

B, SEED = 2000, 0
K_MDE = 1.959964 + 0.841621
WIN = pd.Timedelta(days=14)
OUT = "data/derived"
AUD = f"{OUT}/audit_samples/code_bloat_2026-12-08.csv"
pd.set_option("display.width", 250)
pd.set_option("display.max_rows", 500)
pd.set_option("display.max_columns", 40)
pd.set_option("display.max_colwidth", 120)

# ---------------- file_rework.py の前半(呼び出し・セッション・印・書き込みの取り出し・パスの鍵)を使う ----------------
SRC = "analyses/outcome/file_rework.py"
src = Path(SRC).read_text()
G = {"__name__": "fr_exec"}
exec(compile(src[:src.index("rows = []  # (call_i")], SRC, "exec"), G)
calls, ses, ed, con, relpath = G["calls"], G["ses"], G["ed"], G["con"], G["relpath"]
DATA_END = G["DATA_END"]
con.sql("set enable_progress_bar=false")

PY = re.compile(r"\.py$")
JS = re.compile(r"\.(js|jsx|ts|tsx|mjs|cjs|mts|cts)$")
GO = re.compile(r"\.go$")
DTS = re.compile(r"\.d\.[cm]?ts$")
TEST = re.compile(r"(^|/)(tests?|__tests__|spec|specs|e2e)/|(^|/)test_[^/]*\.py$|_test\.(py|go)$|\.(test|spec)\.[cm]?[jt]sx?$"
                  r"|(^|/)conftest\.py$|Tests?\.(java|kt|swift|cs)$|_spec\.rb$", re.I)
FIXTURE = re.compile(r"(^|/)(testdata|fixtures?|__fixtures__|__snapshots__)/", re.I)   # 試験データ(わざと悪いテストを置く)は除く
CODE = re.compile(r"\.(py|js|jsx|ts|tsx|mjs|cjs|mts|cts|go|rs|java|kt|kts|swift|rb|php|cs|c|cc|cpp|cxx|h|hpp|vue|svelte|scala|dart|ex|exs|lua|zig)$", re.I)


def lang_of(p):
    if PY.search(p):
        return "py"
    if JS.search(p) and not DTS.search(p):
        return "js"
    if GO.search(p):
        return "go"
    return None


# ---------------- 使っていない import の判定 ----------------
MOCK_ASSERT = {"assert_called", "assert_called_once", "assert_called_with", "assert_called_once_with", "assert_any_call",
               "assert_has_calls", "assert_not_called", "assert_awaited", "assert_awaited_once", "assert_awaited_with",
               "assert_awaited_once_with", "assert_any_await", "assert_has_awaits", "assert_not_awaited"}
MOCK_ATTR = {"called", "call_count", "call_args", "call_args_list", "await_count", "await_args", "mock_calls"}
IMPORT_ERR = {"ImportError", "ModuleNotFoundError", "Exception", "BaseException"}


def _ann_strings(tree):
    """注釈の位置にある文字列(前方参照)の中の名前"""
    out = set()
    anns = []
    for n in ast.walk(tree):
        if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)) and n.returns is not None:
            anns.append(n.returns)
        elif isinstance(n, ast.arg) and n.annotation is not None:
            anns.append(n.annotation)
        elif isinstance(n, ast.AnnAssign):
            anns.append(n.annotation)
        elif isinstance(n, ast.Call) and isinstance(n.func, (ast.Name, ast.Attribute)):
            fn = n.func.id if isinstance(n.func, ast.Name) else n.func.attr
            if fn in ("cast", "TypeVar", "NewType"):
                anns.extend(n.args[:2])
    for a in anns:
        for m in ast.walk(a):
            if isinstance(m, ast.Constant) and isinstance(m.value, str) and len(m.value) < 300:
                try:
                    for k in ast.walk(ast.parse(m.value.strip(), mode="eval")):
                        if isinstance(k, ast.Name):
                            out.add(k.id)
                except Exception:
                    pass
    return out


def py_check(text, path):
    """戻り値: dict(ok, n_imp, imported(set), unused(dict 名前 -> 行), skipped)。__init__.py・.pyi は呼ばない"""
    try:
        tree = ast.parse(text)
    except Exception:
        return {"ok": False}
    lines = text.split("\n")
    guarded = set()   # try: import ... except ImportError の中(在るかの確かめ)
    for n in ast.walk(tree):
        if isinstance(n, ast.Try):
            hs = set()
            for h in n.handlers:
                if h.type is None:
                    hs.add("Exception")
                for k in ast.walk(h.type) if h.type is not None else []:
                    if isinstance(k, ast.Name):
                        hs.add(k.id)
            if hs & IMPORT_ERR:
                for s in n.body:
                    for k in ast.walk(s):
                        if isinstance(k, (ast.Import, ast.ImportFrom)):
                            guarded.add(id(k))
    binds = {}   # 名前 -> 最初の import の行
    skipped = 0
    for n in ast.walk(tree):
        if not isinstance(n, (ast.Import, ast.ImportFrom)):
            continue
        if isinstance(n, ast.ImportFrom) and n.module == "__future__":
            continue
        seg = "\n".join(lines[n.lineno - 1:(n.end_lineno or n.lineno)])
        if "noqa" in seg or id(n) in guarded:
            skipped += len(n.names)
            continue
        for a in n.names:
            if a.name == "*":
                continue
            nm = a.asname or (a.name.split(".")[0] if isinstance(n, ast.Import) else a.name)
            if a.asname and a.asname == a.name and isinstance(n, ast.ImportFrom):
                skipped += 1   # from x import y as y は明示の再公開
                continue
            binds.setdefault(nm, lines[n.lineno - 1].strip()[:200])
    used = set()
    dyn = False
    for n in ast.walk(tree):
        if isinstance(n, ast.Name):
            used.add(n.id)
            if n.id in ("globals", "locals", "vars", "__import__"):
                dyn = True
        elif isinstance(n, ast.arg):
            used.add(n.arg)   # pytest のフィクスチャを import して引数名で使う
        elif isinstance(n, (ast.Assign, ast.AugAssign)):
            tg = n.targets if isinstance(n, ast.Assign) else [n.target]
            if any(isinstance(t, ast.Name) and t.id == "__all__" for t in tg) and isinstance(n.value, (ast.List, ast.Tuple)):
                used |= {e.value for e in n.value.elts if isinstance(e, ast.Constant) and isinstance(e.value, str)}
    used |= _ann_strings(tree)
    if dyn:
        return {"ok": True, "dyn": True, "n_imp": len(binds), "imported": set(binds), "unused": {}, "skipped": skipped}
    unused = {k: v for k, v in binds.items() if k not in used}
    return {"ok": True, "dyn": False, "n_imp": len(binds), "imported": set(binds), "unused": unused, "skipped": skipped}


JS_IMP = re.compile(r"^[ \t]*import\s+(?!\()([^;'\"`]*?)\s*\bfrom\s*(['\"])([^'\"\n]+)\2[ \t]*;?", re.M)
JS_SIDE = re.compile(r"^[ \t]*import\s*(['\"])[^'\"\n]+\1", re.M)
JSIDENT = r"[A-Za-z_$][\w$]*"


def js_check(text, path):
    imps = []   # (名前, 行)
    spans = []
    skipped = 0
    for m in JS_IMP.finditer(text):
        clause = m.group(1).strip()
        spans.append((m.start(), m.end()))
        line = text[m.start():m.end()].strip().replace("\n", " ")[:200]
        if clause.startswith("type ") or clause.startswith("type{") or clause == "type":
            skipped += 1
            continue
        rest = clause
        bm = re.search(r"\{([\s\S]*)\}", rest)
        if bm:
            for spec in bm.group(1).split(","):
                spec = re.sub(r"/\*[\s\S]*?\*/|//[^\n]*", "", spec).strip()
                if not spec:
                    continue
                if spec.startswith("type "):
                    skipped += 1
                    continue
                mm = re.fullmatch(rf"({JSIDENT}|default|'[^']*'|\"[^\"]*\")(?:\s+as\s+({JSIDENT}))?", spec)
                if not mm:
                    skipped += 1
                    continue
                imps.append((mm.group(2) or mm.group(1), line))
            rest = rest[:bm.start()] + rest[bm.end():]
        nm = re.search(rf"\*\s*as\s+({JSIDENT})", rest)
        if nm:
            imps.append((nm.group(1), line))
            rest = rest[:nm.start()] + rest[nm.end():]
        for tok in [t.strip() for t in rest.split(",")]:
            if re.fullmatch(JSIDENT, tok or "-"):
                imps.append((tok, line))
    body = text
    for a, b in reversed(spans):
        body = body[:a] + " " * (b - a) + body[b:]
    binds = {}
    for nm_, ln in imps:
        if nm_ == "React" or nm_.startswith("'") or nm_.startswith('"'):
            skipped += 1   # JSX の古い変換では React が要る(使っていないとは言い切れない)
            continue
        binds.setdefault(nm_, ln)
    if "@jsx" in text:
        return {"ok": True, "dyn": True, "n_imp": len(binds), "imported": set(binds), "unused": {}, "skipped": skipped}
    unused = {}
    for nm_, ln in binds.items():
        found = False
        for m in re.finditer(rf"(?<![\w$]){re.escape(nm_)}(?![\w$])", body):
            pre = body[max(0, m.start() - 3):m.start()]
            if pre.endswith(".") and not pre.endswith("..."):
                continue   # obj.NAME はその名前を使っていない
            found = True
            break
        if not found:
            unused[nm_] = ln
    return {"ok": True, "dyn": False, "n_imp": len(binds), "imported": set(binds), "unused": unused, "skipped": skipped}


# ---------------- テストの判定 ----------------
def _is_check_call(c):
    f = c.func
    nm = f.attr if isinstance(f, ast.Attribute) else (f.id if isinstance(f, ast.Name) else "")
    return nm, bool(re.match(r"(assert|check|verify|expect|validate|ensure)", nm, re.I)) or nm in ("fail", "raises", "warns", "assertRaises")


def py_tests(tree):
    """テストの関数ごとの判定。戻り値: {名前: 種類}。種類 = empty / skip / const / mock_only / no_check / ok"""
    out = {}

    def judge(fn):
        body = list(fn.body)
        if body and isinstance(body[0], ast.Expr) and isinstance(getattr(body[0], "value", None), ast.Constant) and isinstance(body[0].value.value, str):
            body = body[1:]
        for d in fn.decorator_list:
            ds = ast.unparse(d)
            if re.search(r"(mark\.skip\b(?!if)|unittest\.skip\b(?!If|Unless)|^skip\b)", ds) and "skipif" not in ds.lower():
                return "skip"
        if not body or all(isinstance(s, ast.Pass) or (isinstance(s, ast.Expr) and isinstance(s.value, ast.Constant)) for s in body):
            return "empty"
        s0 = body[0]
        if isinstance(s0, ast.Expr) and isinstance(s0.value, ast.Call):
            nm0 = ast.unparse(s0.value.func)
            if nm0 in ("pytest.skip", "self.skipTest"):
                return "skip"
        checks, mock, const = 0, 0, 0
        for n in ast.walk(fn):
            if isinstance(n, ast.Assert):
                checks += 1
                t = n.test
                if isinstance(t, ast.Constant) and t.value:
                    const += 1
                elif any(isinstance(k, ast.Attribute) and k.attr in MOCK_ATTR for k in ast.walk(t)):
                    mock += 1
            elif isinstance(n, ast.Call):
                nm, isc = _is_check_call(n)
                if isc:
                    checks += 1
                    if nm in MOCK_ASSERT:
                        mock += 1
                    elif nm in ("assertTrue", "assertIsNotNone") and n.args and isinstance(n.args[0], ast.Constant) and n.args[0].value:
                        const += 1
                    elif nm in ("assertEqual", "assertEquals") and len(n.args) >= 2 and all(isinstance(a, ast.Constant) for a in n.args[:2]):
                        const += 1
            elif isinstance(n, (ast.With, ast.AsyncWith)):
                for it in n.items:
                    if isinstance(it.context_expr, ast.Call):
                        nm, isc = _is_check_call(it.context_expr)
                        if isc:
                            checks += 1
        if checks == 0:
            return "no_check"
        if const == checks:
            return "const"
        if mock == checks:
            return "mock_only"
        return "ok"

    for n in tree.body:
        if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)) and n.name.startswith("test"):
            out[n.name] = judge(n)
        elif isinstance(n, ast.ClassDef):
            for m in n.body:
                if isinstance(m, (ast.FunctionDef, ast.AsyncFunctionDef)) and m.name.startswith("test"):
                    out[f"{n.name}.{m.name}"] = judge(m)
    return out


def match_brace(s, i):
    """s[i] == '{' の対の '}' の位置(文字列・テンプレート・コメントを飛ばす)。見つからなければ -1"""
    depth, n = 0, len(s)
    j = i
    while j < n:
        c = s[j]
        if c in "'\"`":
            q = c
            j += 1
            while j < n and s[j] != q:
                if s[j] == "\\":
                    j += 1
                elif q == "`" and s[j] == "$" and j + 1 < n and s[j + 1] == "{":
                    k = match_brace(s, j + 1)
                    if k < 0:
                        return -1
                    j = k
                elif q != "`" and s[j] == "\n":
                    break
                j += 1
        elif c == "/" and j + 1 < n and s[j + 1] == "/":
            k = s.find("\n", j)
            j = n if k < 0 else k
            continue
        elif c == "/" and j + 1 < n and s[j + 1] == "*":
            k = s.find("*/", j + 2)
            j = n if k < 0 else k + 2
            continue
        elif c == "{":
            depth += 1
        elif c == "}":
            depth -= 1
            if depth == 0:
                return j
        j += 1
    return -1


JS_TEST = re.compile(r"(?<![\w$.])(it|test|xit|xtest)((?:\.(?:only|skip|todo|concurrent|failing))*)\s*\(\s*(['\"`])((?:\\.|(?!\3).){0,300})\3", re.S)
JS_CHECK = re.compile(r"\bexpect\s*\(|\bassert\b|\.should\b|\b(getBy|getAllBy|findBy|findAllBy)\w*\(|\bexpectTypeOf\b|\bt\.(is|deepEqual|true|truthy|throws)\b")
JS_CONST = re.compile(r"expect\(\s*(true|false|1|0|null|undefined|'[^']*'|\"[^\"]*\")\s*\)\s*\.\s*(toBe|toEqual|toBeTruthy|toBeFalsy|toStrictEqual|toBeDefined|toBeNull)\(\s*(true|false|1|0|null|undefined|'[^']*'|\"[^\"]*\")?\s*\)")
JS_MOCK = re.compile(r"\.(not\s*\.\s*)?(toHaveBeenCalled\w*|toBeCalled\w*|toHaveBeenNthCalledWith|toHaveBeenLastCalledWith|toHaveReturned\w*)\b")


def js_tests(text):
    out = {}
    for m in JS_TEST.finditer(text):
        kind, mods, title = m.group(1), m.group(2), m.group(4)
        nm = title.strip()
        if "skip" in mods or kind in ("xit", "xtest"):
            out[nm] = "skip"
            continue
        if "todo" in mods:
            out[nm] = "empty"
            continue
        seg = text[m.end():m.end() + 400]
        fm = re.search(r"=>\s*\{|function\s*\w*\s*\([^)]*\)\s*\{", seg)
        if not fm:
            arrow = re.match(r"\s*,\s*(async\s*)?\([^)]*\)\s*=>\s*([^{\s])", seg)
            if arrow:
                out[nm] = "ok"   # 式の本体
            continue
        bi = m.end() + fm.end() - 1
        be = match_brace(text, bi)
        if be < 0:
            continue
        body = text[bi + 1:be]
        stripped = re.sub(r"//[^\n]*|/\*[\s\S]*?\*/", "", body).strip()
        if not stripped:
            out[nm] = "empty"
            continue
        if re.match(r"(return\s+)?(t|this|ctx|context)\.skip\(", stripped):
            out[nm] = "skip"
            continue
        n_exp = len(re.findall(r"\bexpect\s*\(", stripped))
        n_chk = len(JS_CHECK.findall(stripped))
        helper = re.search(r"\b(assert|check|verify|expect|validate|ensure)\w*\s*\(", stripped, re.I)
        if n_chk == 0 and not helper:
            out[nm] = "no_check"
        elif n_exp > 0 and n_exp == len(JS_CONST.findall(stripped)) and n_exp == n_chk:
            out[nm] = "const"
        elif n_exp > 0 and n_exp == len(JS_MOCK.findall(stripped)) and n_exp == n_chk:
            out[nm] = "mock_only"
        else:
            out[nm] = "ok"
    return out


GO_TEST = re.compile(r"^func\s+(Test\w+)\s*\(\s*\w+\s+\*testing\.T\s*\)\s*\{", re.M)


def go_tests(text):
    out = {}
    for m in GO_TEST.finditer(text):
        be = match_brace(text, m.end() - 1)
        if be < 0:
            continue
        body = re.sub(r"//[^\n]*|/\*[\s\S]*?\*/", "", text[m.end():be]).strip()
        if not body:
            out[m.group(1)] = "empty"
        elif re.match(r"\w+\.Skip(f|Now)?\(", body):
            out[m.group(1)] = "skip"
        elif not re.search(r"\.(Error|Errorf|Fatal|Fatalf|Fail|FailNow|Run)\b|\b(assert|require)\.|\b(check|verify|expect|assert|must)\w*\(", body, re.I):
            out[m.group(1)] = "no_check"
        else:
            out[m.group(1)] = "ok"
    return out


CACHE = {}


def analyze(text, path, lang):
    """内容の判定(内容のハッシュで覚える)。imports は py・js、tests はテストのファイルだけ"""
    h = hashlib.md5((lang + "|" + path.rsplit("/", 1)[-1] + "|" + text).encode("utf-8", "replace")).hexdigest()
    if h in CACHE:
        return CACHE[h]
    r = {"lines": text.count("\n") + (0 if text.endswith("\n") else 1)}
    base = path.rsplit("/", 1)[-1]
    if lang == "py" and base != "__init__.py":
        r["imp"] = py_check(text, path)
    elif lang == "js":
        r["imp"] = js_check(text, path)
    if TEST.search(path) and not FIXTURE.search(path):
        if lang == "py":
            try:
                r["tests"] = py_tests(ast.parse(text))
            except Exception:
                r["tests"] = None
        elif lang == "js":
            r["tests"] = js_tests(text)
        elif lang == "go":
            r["tests"] = go_tests(text)
    CACHE[h] = r
    return r


# ---------------- 書き込み・読み取りの出来事 ----------------
print("出来事を取り出す", flush=True)
EXT_SQL = r"regexp_matches(lower(json_extract_string(u.tool_input_json, '$.file_path')), '\.(py|js|jsx|ts|tsx|mjs|cjs|mts|cts|go)$')"
rd = con.sql(f"""with u as (select tool_call_id, min(tool_input_json) j from 'data/swe-chat/conversations.parquet' u
                            where agent = 'Claude Code' and turn_type = 'tool_use' and tool_name = 'Read' and {EXT_SQL} group by 1),
                 r as (select tool_call_id, min(content) c from 'data/swe-chat/conversations.parquet'
                       where turn_type = 'tool_result' and tool_name = 'Read' and tool_call_id in (select tool_call_id from u) group by 1)
              select u.tool_call_id, u.j, r.c from u join r using (tool_call_id)""").df()
rd = rd.merge(calls[["tool_call_id", "session_id", "user_id", "ts", "idx"]], on="tool_call_id")
rd = rd.merge(ses[["repo"]], left_on="session_id", right_index=True)
rd = rd[rd.user_id.notna() & rd.repo.notna()]
LN = re.compile(r"^ *(\d+)→(.*)$")


def read_content(j, c):
    """オフセット・行数の指定が無い全体の Read の結果から中身を戻す。全体でないものは None"""
    try:
        d = json.loads(j)
    except Exception:
        return None
    if d.get("offset") not in (None, 0, 1, "0", "1") or d.get("limit") not in (None,):
        return None
    if not isinstance(c, str) or not c.startswith("     1→"):
        return None
    out = []
    for k, x in enumerate(c.split("\n")):
        m = LN.match(x)
        if not m or int(m.group(1)) != k + 1:
            break
        out.append(m.group(2))
    if not out or len(out) >= 2000:
        return None   # 2000 行で切られたかもしれない
    return "\n".join(out) + "\n"


rd["content"] = [read_content(j, c) for j, c in zip(rd.j, rd.c)]
rd["fp"] = [json.loads(j).get("file_path") if j else None for j in rd.j]
rd = rd[rd.content.notna()].drop(columns=["c", "j"])
print(f"全体の Read {len(rd)}", flush=True)

EV = []
for r in ed.itertuples(index=False):
    try:
        d = json.loads(r.j)
    except Exception:
        continue
    fp = d.get("file_path")
    if not isinstance(fp, str) or lang_of(fp) is None:
        continue
    rp = relpath(fp, r.repo)
    if rp in (None, "", "R"):
        continue
    EV.append(dict(tool_call_id=r.tool_call_id, tool=r.tool_name, session_id=r.session_id, user_id=r.user_id, repo=r.repo,
                   ts=r.ts, idx=r.idx, rp=rp, d=d))
for r in rd.itertuples(index=False):
    rp = relpath(r.fp, r.repo)
    if rp in (None, "", "R") or lang_of(r.fp) is None:
        continue
    EV.append(dict(tool_call_id=r.tool_call_id, tool="Read", session_id=r.session_id, user_id=r.user_id, repo=r.repo,
                   ts=r.ts, idx=r.idx, rp=rp, d={"content": r.content}))
EV = pd.DataFrame(EV)
EV["key"] = EV.user_id + "|" + EV.repo + "|" + EV.rp
EV["lang"] = EV.rp.map(lang_of)
EV = EV.sort_values(["key", "ts", "session_id", "idx", "tool_call_id"], kind="stable").reset_index(drop=True)
print(f"出来事 {len(EV)}(鍵 {EV.key.nunique()})", EV.tool.value_counts().to_dict(), flush=True)

# 後で import を自動で直しうるコマンド(同じセッション)
LINT = re.compile(r"ruff\b[^|;&\n]*--fix|ruff\b[^|;&\n]*--unsafe-fixes|autoflake|eslint\b[^|;&\n]*--fix|biome\b[^|;&\n]*(--write|--apply|--fix)"
                  r"|pre-commit run|lint:fix|lint\s+--\s*--fix|lint\s+--fix|organize.?imports|unimport|pycln", re.I)
cm = calls[calls.action.notna()][["session_id", "ts", "idx"]].copy()
cmd = con.sql("select tool_call_id, command from 'data/derived/tool_calls_cond.parquet' where command is not null and not is_entireio").df()
cmd = cmd[cmd.command.str.contains(LINT, regex=True)]
lint = calls.merge(cmd[["tool_call_id"]], on="tool_call_id")[["session_id", "ts"]]
LINT_TS = lint.groupby("session_id").ts.apply(lambda s: np.sort(s.to_numpy())).to_dict()
print(f"自動で直しうるコマンド {len(lint)}(セッション {lint.session_id.nunique()})", flush=True)

# ---------------- 中身をたどる(Write・全体の Read で中身が分かる。Edit を当てる。合わなければ分からない) ----------------
print("中身をたどる", flush=True)
last_in_sess = EV.groupby(["key", "session_id"]).cumcount(ascending=False) == 0
first_w = (EV.tool != "Read") & ~EV.assign(w=EV.tool != "Read").duplicated(["key", "session_id", "w"])
CK = []     # 点検の点: (key, session_id, ts, idx, what, state_hash or None, base_src)
CONTENT = {}  # 中身(Write の最初・セッションの終わり・始めの状態・読み取り)
stat = dict(edit_ok=0, edit_miss=0, edit_unknown=0, read_same=0, read_drift=0)
pending_base = {}


def apply_edit(state, pairs):
    for o, n, ra in pairs:
        if not isinstance(o, str) or not isinstance(n, str):
            return None
        if o == "":
            return None
        c = state.count(o)
        if c == 0 or (c > 1 and not ra):
            return None
        state = state.replace(o, n) if ra else state.replace(o, n, 1)
    return state


def put(text):
    h = hashlib.md5(text.encode("utf-8", "replace")).hexdigest()
    CONTENT[h] = text
    return h


for key, g in EV.groupby("key", sort=True):
    state, snap_sess = None, None
    rp, lang = g.rp.iat[0], g.lang.iat[0]
    for i, r in zip(g.index, g.itertuples(index=False)):
        sid = r.session_id
        if first_w.at[i]:
            # このセッションで初めて書く前の状態(始め): このセッションの中の Write・全体の Read で分かっているときだけ
            src_ = "new" if (state is None and snap_sess is None) else ("in" if (state is not None and snap_sess == sid) else
                                                                        ("carried" if state is not None else "unknown"))
            CK.append((key, sid, r.ts, r.idx, "base", put(state) if state is not None else None, src_, r.tool))
        d = r.d
        if r.tool == "Read":
            c = d["content"]
            if state is not None:
                if state.rstrip("\n") == c.rstrip("\n"):
                    stat["read_same"] += 1
                else:
                    stat["read_drift"] += 1
            state, snap_sess = c, sid
            CK.append((key, sid, r.ts, r.idx, "read", put(c), "", r.tool))
        elif r.tool == "Write":
            c = d.get("content") if isinstance(d.get("content"), str) else ""
            state, snap_sess = c, sid
            CK.append((key, sid, r.ts, r.idx, "write", put(c), "", r.tool))
        else:
            pairs = ([(d.get("old_string"), d.get("new_string"), bool(d.get("replace_all")))] if r.tool == "Edit"
                     else [(e.get("old_string"), e.get("new_string"), bool(e.get("replace_all"))) for e in (d.get("edits") or [])])
            if state is None:
                stat["edit_unknown"] += 1
            else:
                ns = apply_edit(state, pairs)
                if ns is None:
                    stat["edit_miss"] += 1
                    state = None
                else:
                    stat["edit_ok"] += 1
                    state = ns
        if last_in_sess.at[i]:
            CK.append((key, sid, r.ts, r.idx, "end", put(state) if state is not None else None, "", r.tool))
CK = pd.DataFrame(CK, columns=["key", "session_id", "ts", "idx", "what", "h", "base_src", "tool"])
print("たどりの具合:", stat, flush=True)
print(f"  Edit が合った {stat['edit_ok'] / max(1, stat['edit_ok'] + stat['edit_miss']) * 100:.1f}%、"
      f"中身が分かっていて全体を読み直したとき前と同じ {stat['read_same'] / max(1, stat['read_same'] + stat['read_drift']) * 100:.1f}%", flush=True)
KL = EV.drop_duplicates("key").set_index("key")[["rp", "lang", "user_id", "repo"]]
CK = CK.join(KL, on="key")

print(f"判定する中身 {CK.h.nunique()}", flush=True)
AN = {}
for h, rp, lang in CK[CK.h.notna()].drop_duplicates("h")[["h", "rp", "lang"]].itertuples(index=False):
    AN[h] = analyze(CONTENT[h], rp, lang)
print("判定した", flush=True)


def imp_of(h):
    if h is None or (isinstance(h, float) and np.isnan(h)):
        return None
    a = AN[h].get("imp")
    if a is None or not a.get("ok") or a.get("dyn"):
        return None
    return a


# ---------------- セッションの印(モデル・モード・止め・月) ----------------
MODEL_RANK = {"claude-opus-4-6": 1, "claude-opus-4-6-thinking": 1, "claude-sonnet-4-6": 1, "claude-4.6-sonnet": 1,
              "claude-opus-4-7": 2, "claude-opus-4-8": 3, "claude-fable-5": 4, "claude-sonnet-5": 5, "claude-opus-5": 6,
              "claude-fable-5-1": 7}   # analyses/causal/model_switch.py の写し
OLD = r"^claude-(sonnet-4-5|opus-4-5|haiku-4-5|opus-4-1|sonnet-4|opus-4|3)"
mm = con.sql("""select session_id, model, count(*) n from 'data/swe-chat/conversations.parquet'
                where agent = 'Claude Code' and turn_type = 'assistant_response' and model is not null and model not like '<%'
                group by 1, 2 order by 1, 2""").df()
mm["haiku"] = mm.model.str.contains("haiku")
mm = mm.sort_values(["session_id", "haiku", "n", "model"], ascending=[True, True, False, True], kind="stable")
smodel = mm.groupby("session_id", sort=True).head(1).set_index("session_id").model


def mgroup(m):
    if not isinstance(m, str):
        return None
    if m in ("claude-opus-4-6", "claude-opus-4-6-thinking"):
        return "opus-4.6"
    if m in ("claude-sonnet-4-6", "claude-4.6-sonnet"):
        return "sonnet-4.6"
    for k, v in (("claude-opus-4-7", "opus-4.7"), ("claude-opus-4-8", "opus-4.8"), ("claude-fable-5-1", "fable-5.1"),
                 ("claude-fable-5", "fable-5"), ("claude-sonnet-5", "sonnet-5"), ("claude-opus-5", "opus-5")):
        if m == k:
            return v
    if re.match(OLD, m):
        return "4.5以前"
    return None


SI = ses[["user_id", "st", "en", "modeg", "fix", "clean"]].copy()
SI["model"] = SI.index.map(smodel)
SI["mg"] = SI.model.map(mgroup)
SI["month"] = SI.st.dt.tz_convert(None).dt.to_period("M").astype(str)
SI["mon"] = (SI.st.dt.tz_convert(None) - pd.Timestamp("2026-02-01")).dt.days / 30.44   # 2026-02-01 からの月(連続)
SI["stop"] = ~SI.clean


# ---------------- 推定の道具(人を単位の bootstrap、人の固定効果は人ごとの平均を引く) ----------------
def fe_fit(df, y, xs, fe=True, label=""):
    """y ~ xs(+ 人の固定効果)の OLS。人を単位に 2000 回の bootstrap。戻り値: 係数・区間・SE の行のリスト"""
    d = df[[y, "user_id"] + xs].dropna().copy()
    d = d.sort_values("user_id", kind="stable")
    X = d[xs].to_numpy(float)
    Y = d[y].to_numpy(float)
    if fe:
        gm = d.groupby("user_id")[xs + [y]].transform("mean").to_numpy(float)
        X = X - gm[:, :-1]
        Y = Y - gm[:, -1]
    else:
        X = np.column_stack([np.ones(len(X)), X])
    users = np.sort(d.user_id.unique())
    uix = pd.Index(users).get_indexer(d.user_id)
    k = X.shape[1]
    XX = np.zeros((len(users), k, k))
    XY = np.zeros((len(users), k))
    np.add.at(XX, uix, X[:, :, None] * X[:, None, :])
    np.add.at(XY, uix, X * Y[:, None])
    try:
        bhat = np.linalg.solve(XX.sum(0), XY.sum(0))
    except np.linalg.LinAlgError:
        return []
    rng = np.random.default_rng(SEED)
    bs = []
    for _ in range(B):
        c = np.bincount(rng.integers(0, len(users), len(users)), minlength=len(users)).astype(float)
        try:
            bs.append(np.linalg.solve(np.tensordot(c, XX, 1), c @ XY))
        except np.linalg.LinAlgError:
            bs.append(np.full(k, np.nan))
    bs = np.array(bs)
    names = xs if fe else ["const"] + xs
    # 処置(x)が人の中で動く人の数(固定効果のとき効く人)
    out = []
    for j, nm in enumerate(names):
        if nm == "const":
            continue
        col = d[nm]
        n_var = int((d.assign(_x=col).groupby("user_id")._x.nunique() > 1).sum()) if fe else len(users)
        se = np.nanstd(bs[:, j])
        out.append(dict(model=label, term=nm, fe=fe, coef=bhat[j], lo=np.nanpercentile(bs[:, j], 2.5), hi=np.nanpercentile(bs[:, j], 97.5),
                        se=se, mde=K_MDE * se, n=len(d), persons=len(users), persons_varying=n_var, base=float(d[y].mean())))
    return out


def boot_ratio(df, num, den, by=None):
    """比(Σnum/Σden)と人を単位の 95% 区間"""
    rows = []
    groups = [(None, df)] if by is None else list(df.groupby(by, sort=True))
    for gk, g in groups:
        p = g.groupby("user_id")[[num, den]].sum().sort_index()
        if p[den].sum() == 0:
            continue
        rng = np.random.default_rng(SEED)
        v = p.to_numpy(float)
        est = v[:, 0].sum() / v[:, 1].sum()
        bs = []
        for _ in range(B):
            c = np.bincount(rng.integers(0, len(p), len(p)), minlength=len(p))
            s = c @ v
            bs.append(s[0] / s[1] if s[1] > 0 else np.nan)
        rows.append(dict(group=gk, est=est, lo=np.nanpercentile(bs, 2.5), hi=np.nanpercentile(bs, 97.5), den=v[:, 1].sum(), persons=len(p)))
    return pd.DataFrame(rows)


# ================= (1) 使っていない import =================
CK["pos"] = np.arange(len(CK))
CK["is_test"] = CK.rp.str.contains(TEST, regex=True)
CK["base_name"] = CK.rp.str.rsplit("/", n=1).str[-1]
CKS = {k: g for k, g in CK.groupby("key", sort=True)}


def status(h, nm):
    a = imp_of(h)
    if a is None:
        return None
    if nm not in a["imported"]:
        return "removed"
    if nm in a["unused"]:
        return "unused"
    return "used"


# (1a) Write の時点(人×リポジトリ×パス × セッション の最初の Write)
W = CK[(CK.what == "write") & CK.lang.isin(["py", "js"])].drop_duplicates(["key", "session_id"]).copy()
W["imp"] = W.h.map(imp_of)
W = W[W.imp.notna()].copy()
W["n_imp"] = W.imp.map(lambda a: a["n_imp"])
W["n_unused"] = W.imp.map(lambda a: len(a["unused"]))
W["lines"] = W.h.map(lambda h: AN[h]["lines"])
W["any_unused"] = (W.n_unused > 0).astype(int)
FATE = []
for r in W[W.n_unused > 0].itertuples(index=False):
    g = CKS[r.key]
    later = g[g.pos > r.pos]
    lts = LINT_TS.get(r.session_id, np.array([]))
    lint_after = bool((lts > r.ts).any()) if len(lts) else False
    for nm, ln in sorted(r.imp["unused"].items()):
        fate, fsess, fts, n_obs, last = "観測なし", None, None, 0, None
        for c in later.itertuples(index=False):
            s_ = status(c.h, nm)
            if s_ is None:
                continue
            n_obs += 1
            last = (s_, c.session_id)
            if s_ != "unused":
                fate, fsess, fts = s_, c.session_id, c.ts
                break
        if fsess is None and last is not None:
            fate = "残った(後の別のセッションでも)" if last[1] != r.session_id else "残った(同じセッションの終わり)"
        FATE.append(dict(key=r.key, session_id=r.session_id, ts=r.ts, user_id=r.user_id, lang=r.lang, rp=r.rp, is_test=r.is_test,
                         name=nm, import_line=ln, fate=fate, fate_same_session=(fsess == r.session_id) if fsess else None,
                         fate_days=((fts - r.ts).total_seconds() / 86400) if fts is not None else None, n_later_obs=n_obs,
                         lint_after_in_session=lint_after, h=r.h))
FATE = pd.DataFrame(FATE)
print(f"\n(1a) Write の時点: ファイル×セッション {len(W)}(py {int((W.lang == 'py').sum())}・js {int((W.lang == 'js').sum())}、人 {W.user_id.nunique()})", flush=True)
print(W.groupby("lang").agg(files=("key", "size"), any_unused=("any_unused", "mean"), unused=("n_unused", "sum"), imports=("n_imp", "sum"), lines=("lines", "sum")))
FATE["fate2"] = np.select([FATE.fate.isin(["removed", "used"]) & (FATE.fate_same_session == True),
                           FATE.fate.isin(["removed", "used"]) & (FATE.fate_same_session == False)],
                          [FATE.fate + "(同じセッション)", FATE.fate + "(後のセッション)"], FATE.fate)
print("使っていない import の行方:\n", FATE.groupby("lang").fate2.value_counts(normalize=False).unstack(0).fillna(0).astype(int))

# (1b) セッションの終わりにエージェントが残した使っていない import(始めの状態が分かる組だけ)
bse = CK[CK.what == "base"][["key", "session_id", "h", "base_src", "tool"]].rename(columns={"h": "h0", "tool": "first_tool"})
end = CK[CK.what == "end"][["key", "session_id", "ts", "h", "lang", "rp", "user_id", "is_test", "base_name"]]
E2 = end.merge(bse, on=["key", "session_id"])
E2 = E2[E2.lang.isin(["py", "js"]) & E2.h.notna() & E2.base_src.isin(["new", "in"])].copy()
E2["a1"] = E2.h.map(imp_of)
E2["a0"] = [imp_of(h) if isinstance(h, str) else {"imported": set(), "unused": {}, "n_imp": 0} for h in E2.h0]
E2 = E2[E2.a1.notna() & E2.a0.notna()].copy()
E2["new_file"] = (E2.base_src == "new").astype(int)
E2["n_imp"] = E2.a1.map(lambda a: a["n_imp"])
E2["n_new_imp"] = [len(a1["imported"] - a0["imported"]) for a0, a1 in zip(E2.a0, E2.a1)]
E2["n_intro"] = [len([n for n in a1["unused"] if n not in a0["imported"]]) for a0, a1 in zip(E2.a0, E2.a1)]
E2["n_orphan"] = [len([n for n in a1["unused"] if n in a0["imported"] and n not in a0["unused"]]) for a0, a1 in zip(E2.a0, E2.a1)]
E2["n_pre"] = [len([n for n in a1["unused"] if n in a0["unused"]]) for a0, a1 in zip(E2.a0, E2.a1)]
E2["n_pre0"] = E2.a0.map(lambda a: len(a["unused"]))
E2["lines"] = E2.h.map(lambda h: AN[h]["lines"])
E2["n_left"] = E2.n_intro + E2.n_orphan
E2["any_left"] = (E2.n_left > 0).astype(int)
print(f"\n(1b) セッションの終わり: ファイル×セッション {len(E2)}(新しいファイル {int(E2.new_file.sum())}、人 {E2.user_id.nunique()})")
print(E2.groupby(["lang", "new_file"]).agg(files=("key", "size"), any_left=("any_left", "mean"), intro=("n_intro", "sum"),
                                         orphan=("n_orphan", "sum"), new_imp=("n_new_imp", "sum"), pre=("n_pre", "sum"), lines=("lines", "sum")))

# (4) 比べ相手: エージェントが書く前の中身(全体の Read で、そのファイルにエージェントがまだ書いていない時点の最初のもの)
firstw = CK[CK.what == "write"].groupby("key").pos.min()
RB = CK[(CK.what == "read") & CK.lang.isin(["py", "js"])].copy()
RB = RB[RB.pos < RB.key.map(firstw).fillna(np.inf)].drop_duplicates("key")
RB["imp"] = RB.h.map(imp_of)
RB = RB[RB.imp.notna()].copy()
RB["n_imp"] = RB.imp.map(lambda a: a["n_imp"])
RB["n_unused"] = RB.imp.map(lambda a: len(a["unused"]))
RB["lines"] = RB.h.map(lambda h: AN[h]["lines"])
RB["any_unused"] = (RB.n_unused > 0).astype(int)
print(f"\n(4) 前からあったコード(エージェントが書く前に全体を読んだファイル){len(RB)}、人 {RB.user_id.nunique()}")
print(RB.groupby("lang").agg(files=("key", "size"), any_unused=("any_unused", "mean"), unused=("n_unused", "sum"), imports=("n_imp", "sum"), lines=("lines", "sum")))

# ================= (2) テスト =================
# (2a) 足した行のうちテストのファイルの割合・後の手戻り(file_rework_items.parquet)
IT = con.sql("select session_id, user_id, key, kind from 'data/derived/file_rework_items.parquet'").df()
IT["rp"] = IT.key.str.split("|", n=2).str[2]
IT = IT[IT.rp.str.contains(CODE, regex=True)]
IT["is_test"] = IT.rp.str.contains(TEST, regex=True)
LS = IT.groupby(["session_id", "is_test"]).agg(n=("kind", "size"), n_within=("kind", lambda s: int((s == "その場の書き直し").sum())),
                                               n_rw=("kind", lambda s: int((s == "手戻り").sum()))).reset_index()
LS = LS.pivot(index="session_id", columns="is_test", values=["n", "n_within", "n_rw"]).fillna(0)
LS.columns = [f"{a}_{'t' if b else 's'}" for a, b in LS.columns]
LS = LS.join(SI)
LS["n_all"] = LS.n_t + LS.n_s
LS["test_share"] = LS.n_t / LS.n_all
LS["window_ok"] = (LS.en + WIN) <= DATA_END
print(f"\n(2a) コードの行を足したセッション {len(LS)}、行 {int(LS.n_all.sum())}、テストの行 {int(LS.n_t.sum())}({LS.n_t.sum() / LS.n_all.sum() * 100:.1f}%)")

# (2b) 新しく足したテストの中身(セッションの終わりの中身 − 始めの中身。始めが分かる組だけ)
T2 = CK[CK.what == "end"].drop(columns=["base_src", "tool"]).merge(bse, on=["key", "session_id"])
T2 = T2[T2.is_test & T2.h.notna() & T2.base_src.isin(["new", "in"])]
TR = []
for r in T2.itertuples(index=False):
    t1 = AN[r.h].get("tests")
    if t1 is None:
        continue
    t0 = (AN[r.h0].get("tests") or {}) if isinstance(r.h0, str) else {}
    if t0 is None:
        t0 = {}
    g = CKS[r.key]
    later = g[(g.pos > r.pos) & (g.session_id != r.session_id) & g.h.notna() & g.what.isin(["end", "read", "write"])]
    later_t = [(c.ts, AN[c.h].get("tests")) for c in later.itertuples(index=False) if AN[c.h].get("tests") is not None]
    for nm, cat in sorted(t1.items()):
        if nm in t0:
            continue
        fate = "観測なし"
        for lt, tt in later_t:
            fate = "残った" if nm in tt else "消された"
            if fate == "消された":
                fate = "消された(14日以内)" if (lt - r.ts) <= WIN else "消された(14日より後)"
                break
        TR.append(dict(key=r.key, session_id=r.session_id, ts=r.ts, user_id=r.user_id, lang=r.lang, rp=r.rp, test=nm, cat=cat,
                       new_file=r.base_src == "new", fate=fate, h=r.h))
TR = pd.DataFrame(TR)
TR["trivial"] = TR.cat.isin(["empty", "skip", "const"]).astype(int)   # モックだけのテストは読んだ 4 件すべてが振る舞いの確かめだったので外した
TR["nocheck"] = (TR.cat == "no_check").astype(int)
print(f"\n(2b) 新しく足したテスト {len(TR)}(ファイル×セッション {TR[['key', 'session_id']].drop_duplicates().shape[0]}、人 {TR.user_id.nunique()})")
print(TR.groupby("lang").cat.value_counts().unstack(0).fillna(0).astype(int))
print("後の行方 × 種類:\n", pd.crosstab(TR.cat, TR.fate))


# ================= (3) 流れ: 月(人の中)・モデル・モード・止め =================
def attach(df):
    d = df.join(SI[["mon", "month", "mg", "modeg", "fix", "stop"]], on="session_id")
    d["loglines"] = np.log1p(d["lines"]) if "lines" in d else 0.0
    d["js"] = (d.lang == "js").astype(float) if "lang" in d else 0.0
    d["test"] = d.is_test.astype(float) if "is_test" in d else 0.0
    return d


W = attach(W)
E2 = attach(E2)
RB = attach(RB)
TR = TR.join(SI[["mon", "month", "mg", "modeg", "fix", "stop"]], on="session_id")
TR["js"] = (TR.lang == "js").astype(float)
TR["go"] = (TR.lang == "go").astype(float)
TR["newf"] = TR.new_file.astype(float)
LSa = LS[LS.n_all >= 1].copy()
LSa["loglines"] = np.log1p(LSa.n_all)
# テストの行の手戻り(観測窓あり): セッション × テスト/ソース の行
RWs = []
for t, nn, nw, nr in (("s", "n_s", "n_within_s", "n_rw_s"), ("t", "n_t", "n_within_t", "n_rw_t")):
    x = LS[LS.window_ok & (LS[nn] - LS[nw] >= 5)][["user_id", "mon", "month", nn, nw, nr]].copy()
    x["is_test"] = float(t == "t")
    x["n_surv"] = x[nn] - x[nw]
    x["n_rw"] = x[nr]
    x["rw_rate"] = x.n_rw / x.n_surv
    RWs.append(x.reset_index()[["session_id", "user_id", "mon", "month", "is_test", "n_surv", "n_rw", "rw_rate"]])
RWs = pd.concat(RWs, ignore_index=True)
RWs["test_x_mon"] = RWs.is_test * RWs.mon

OUTC = [  # (名前, 表, y, 共変量)
    ("import_Write時点_使っていないimportあり", W, "any_unused", ["loglines", "js", "test"]),
    ("import_セッション終わりに残したもの_あり", E2, "any_left", ["loglines", "js", "test"]),
    ("import_Write時点_Pythonだけ", W[W.lang == "py"], "any_unused", ["loglines", "test"]),
    ("import_セッション終わり_Pythonだけ", E2[E2.lang == "py"], "any_left", ["loglines", "test"]),
    ("test_足した行のうちテストの割合", LSa, "test_share", ["loglines"]),
    ("test_新しいテストのうち中身の薄い形", TR, "trivial", ["js", "go", "newf"]),
    ("test_新しいテストのうち確かめの無い形", TR, "nocheck", ["js", "go", "newf"]),
]
TRD = []
MG_ORDER = ["4.5以前", "opus-4.6", "sonnet-4.6", "opus-4.7", "opus-4.8", "fable-5", "sonnet-5", "opus-5", "fable-5.1"]
for nm, df, y, cov in OUTC:
    TRD += fe_fit(df, y, ["mon"], fe=False, label=f"{nm}|月(素)")
    TRD += fe_fit(df, y, ["mon"], fe=True, label=f"{nm}|月(人の中)")
    TRD += fe_fit(df, y, ["mon"] + cov, fe=True, label=f"{nm}|月(人の中+共変量)")
    d = df[df.mg.notna()].copy()
    mgs = [m for m in MG_ORDER if m != "opus-4.6" and (d.mg == m).sum() >= 30]
    for m in mgs:
        d[f"mg_{m}"] = (d.mg == m).astype(float)
    TRD += fe_fit(d, y, [f"mg_{m}" for m in mgs], fe=True, label=f"{nm}|モデル(人の中、対 opus-4.6)")
    TRD += fe_fit(d, y, [f"mg_{m}" for m in mgs] + ["mon"], fe=True, label=f"{nm}|モデル(人の中+月)")
    d = df[df.modeg.notna()].copy()
    d["auto"] = (d.modeg == "auto系").astype(float)
    TRD += fe_fit(d, y, ["auto"], fe=True, label=f"{nm}|auto系 対 画面(人の中)")
    d = df.copy()
    d["stopf"] = d["stop"].astype(float)
    d["fixf"] = d["fix"].astype(float)
    TRD += fe_fit(d, y, ["stopf"], fe=True, label=f"{nm}|止めあり 対 なし(人の中)")
    TRD += fe_fit(d, y, ["fixf"], fe=True, label=f"{nm}|直させた 対 それ以外(人の中)")
TRD += fe_fit(RWs, "rw_rate", ["is_test", "mon", "test_x_mon"], fe=True, label="test_行の後の手戻り率(セッション×テスト/ソース)|人の中")
# 比べ相手: エージェントの書いたもの 対 前からあったもの(同じ人の中)
CMPD = pd.concat([W.assign(agent=1.0, kindc="Write時点")[["user_id", "any_unused", "agent", "loglines", "js", "test", "kindc"]],
                  RB.assign(agent=0.0, kindc="前から")[["user_id", "any_unused", "agent", "loglines", "js", "test", "kindc"]]])
TRD += fe_fit(CMPD, "any_unused", ["agent"], fe=True, label="比べ相手|エージェントの Write 対 前からあったコード(人の中)")
TRD += fe_fit(CMPD, "any_unused", ["agent", "loglines", "js", "test"], fe=True, label="比べ相手|同 + 大きさ・言語・テスト(人の中)")
E2n = E2[E2.new_file == 1].assign(any_unused=lambda x: x.any_left, agent=1.0)
CMPE = pd.concat([E2n[["user_id", "any_unused", "agent", "loglines", "js", "test"]],
                  RB.assign(agent=0.0)[["user_id", "any_unused", "agent", "loglines", "js", "test"]]])
TRD += fe_fit(CMPE, "any_unused", ["agent", "loglines", "js", "test"], fe=True, label="比べ相手|エージェントの新しいファイル(セッション終わり)対 前から(人の中+共変量)")
TRD = pd.DataFrame(TRD)
TRD.to_csv(f"{OUT}/code_bloat_trends.csv", index=False)
print("\n(3) 流れ・比べ(係数は y の差。月は 1 か月あたり。MDE は検出力 80%)")
print(TRD[["model", "term", "coef", "lo", "hi", "mde", "n", "persons", "persons_varying", "base"]].round(4).to_string())

# 月ごとの記述(人を単位の区間)
MON = []
for nm, df, num, den in (("import Write時点 使っていないimportのあるファイル", W, "any_unused", "one"),
                         ("import Write時点 1000 行あたり", W, "n_unused", "lines"),
                         ("import Write時点 100 import あたり", W, "n_unused", "n_imp"),
                         ("import セッション終わり 残したもののあるファイル", E2, "any_left", "one"),
                         ("import セッション終わり 1000 行あたり", E2, "n_left", "lines"),
                         ("前からのコード 使っていないimportのあるファイル", RB, "any_unused", "one"),
                         ("前からのコード 1000 行あたり", RB, "n_unused", "lines"),
                         ("test 足した行のうちテスト", LS.reset_index(), "n_t", "n_all"),
                         ("test 新しいテストのうち中身の薄い形", TR, "trivial", "one"),
                         ("test 新しいテストのうち確かめの無い形", TR, "nocheck", "one")):
    d = df.assign(one=1.0)
    for by in ("month", "mg", "modeg", "stop"):
        if by not in d:
            continue
        r_ = boot_ratio(d[d[by].notna()], num, den, by=by)
        r_["what"], r_["by"] = nm, by
        MON.append(r_)
    if nm.startswith("import") or nm.startswith("前から"):
        r_ = boot_ratio(d, num, den, by="lang")
        r_["what"], r_["by"] = nm, "lang"
        MON.append(r_)
    r_ = boot_ratio(d, num, den)
    r_["what"], r_["by"] = nm, "all"
    MON.append(r_)
MON = pd.concat(MON, ignore_index=True)[["what", "by", "group", "est", "lo", "hi", "den", "persons"]]
sc = np.where(MON.what.str.contains("1000 行"), 1000, np.where(MON.what.str.contains("100 import"), 100, 100))
for c in ("est", "lo", "hi"):
    MON[c] = MON[c] * sc   # % か 1000 行あたり・100 import あたり
MON.to_csv(f"{OUT}/code_bloat_groups.csv", index=False)
print(MON[MON.by.isin(["all", "month", "lang"])].round(4).to_string())
print(MON[MON.by.isin(["mg", "modeg", "stop"])].round(4).to_string())

# 外れ値の確かめ: 1000 行あたりの率を、大きいファイル(上位 1%)を除いて
for nm, df, num in (("Write時点", W, "n_unused"), ("前から", RB, "n_unused")):
    cut = df.lines.quantile(0.99)
    x = df[df.lines <= cut]
    print(f"  {nm}: 1000 行あたり 全部 {df[num].sum() / df.lines.sum() * 1000:.2f}、上位 1%(>{cut:.0f} 行)を除く {x[num].sum() / x.lines.sum() * 1000:.2f}、"
          f"ファイルの中央値の行 {df.lines.median():.0f}")

# 人の偏りの確かめ: 使っていない import のある Write の多い上位 5 人を除く
for lg in ("py", "js"):
    x = W[W.lang == lg]
    top = x.groupby("user_id").any_unused.sum().sort_values(ascending=False, kind="stable")
    t5 = list(top.index[:5])
    y_ = x[~x.user_id.isin(t5)]
    print(f"  {lg}: 使っていない import のあるファイル {int(x.any_unused.sum())} のうち上位 5 人 {int(top.iloc[:5].sum())}"
          f"({top.iloc[:5].sum() / max(1, x.any_unused.sum()) * 100:.0f}%)。上位 5 人を除く率 {y_.any_unused.mean() * 100:.1f}%(全部 {x.any_unused.mean() * 100:.1f}%)、"
          f"人ごとの率の中央値(5 ファイル以上の人){x.groupby('user_id').filter(lambda g: len(g) >= 5).groupby('user_id').any_unused.mean().median() * 100:.1f}%")
x = RB[RB.lang == "py"]
print(f"  前からの py: 人ごとの率の中央値(5 ファイル以上の人){x.groupby('user_id').filter(lambda g: len(g) >= 5).groupby('user_id').any_unused.mean().median() * 100:.1f}%")
print("  行方の割合(言語ごと、%):\n", (pd.crosstab(FATE.fate2, FATE.lang, normalize="columns") * 100).round(1))
print(f"  同じセッションで後に自動で直しうるコマンド(ruff --fix 等)があった: {FATE.lint_after_in_session.mean() * 100:.1f}%")

# ================= 保存 =================
W.drop(columns=["imp"]).assign(unused=W.imp.map(lambda a: ";".join(sorted(a["unused"])))).drop(columns=["h"]).to_parquet(f"{OUT}/code_bloat_write_files.parquet", index=False)
E2.drop(columns=["a0", "a1", "h", "h0"]).to_parquet(f"{OUT}/code_bloat_session_end.parquet", index=False)
RB.drop(columns=["imp", "h"]).to_parquet(f"{OUT}/code_bloat_baseline_files.parquet", index=False)
FATE.drop(columns=["h"]).sort_values(["key", "ts", "name"]).to_csv(f"{OUT}/code_bloat_import_fate.csv", index=False)
TR.drop(columns=["h"]).sort_values(["key", "ts", "test"]).to_parquet(f"{OUT}/code_bloat_tests.parquet", index=False)
pd.DataFrame([stat]).to_csv(f"{OUT}/code_bloat_replay_stats.csv", index=False)


# ================= 読んで確かめる例 =================
def ctx_name(text, nm, k=6):
    out = []
    for i, x in enumerate(text.split("\n")):
        if re.search(rf"(?<![\w$]){re.escape(nm)}(?![\w$])", x):
            out.append(f"{i + 1}: {x.strip()[:160]}")
            if len(out) >= k:
                break
    return " || ".join(out)


def ctx_test(text, nm, lang):
    lines = text.split("\n")
    short = nm.split(".")[-1]
    pat = (rf"def\s+{re.escape(short)}\s*\(" if lang == "py" else (rf"func\s+{re.escape(short)}\s*\(" if lang == "go" else re.escape(nm[:60])))
    for i, x in enumerate(lines):
        if re.search(pat, x):
            return " || ".join(f"{i + 1 + j}: {y.rstrip()[:160]}" for j, y in enumerate(lines[max(0, i - 2):i + 40]))
    return ""


AU = []
fl = FATE[FATE.lang == "py"].sort_values(["key", "ts", "name"]).sample(12, random_state=0)
fl2 = FATE[FATE.lang == "js"].sort_values(["key", "ts", "name"]).sample(8, random_state=0)
for r in pd.concat([fl, fl2]).itertuples(index=False):
    AU.append(dict(part="import_flagged", lang=r.lang, rp=r.rp, item=r.name, flag=1, line=r.import_line, fate=r.fate,
                   context=ctx_name(CONTENT[r.h], r.name)))
rbf = RB[RB.n_unused > 0].sort_values(["key"]).sample(4, random_state=0)
for r in rbf.itertuples(index=False):
    nm = sorted(r.imp["unused"])[0]
    AU.append(dict(part="baseline_flagged", lang=r.lang, rp=r.rp, item=nm, flag=1, line=r.imp["unused"][nm], fate="",
                   context=ctx_name(CONTENT[r.h], nm)))
cl = W[(W.n_unused == 0) & (W.n_imp >= 3)].sort_values(["key", "ts"])
for lg, k in (("py", 5), ("js", 5)):
    for r in cl[cl.lang == lg].sample(k, random_state=0).itertuples(index=False):
        names = sorted(r.imp["imported"])
        AU.append(dict(part="import_unflagged", lang=r.lang, rp=r.rp, item=";".join(names), flag=0, line="", fate="",
                       context=" ## ".join(f"{n} -> {ctx_name(CONTENT[r.h], n, 4)}" for n in names)[:4000]))
for cat, k in (("empty", 3), ("skip", 3), ("const", 3), ("mock_only", 4), ("no_check", 5), ("ok", 2)):
    x = TR[TR.cat == cat].sort_values(["key", "ts", "test"])
    for r in x.sample(min(k, len(x)), random_state=0).itertuples(index=False):
        AU.append(dict(part=f"test_{cat}", lang=r.lang, rp=r.rp, item=r.test, flag=int(cat != "ok"), line="", fate=r.fate,
                       context=ctx_test(CONTENT[r.h], r.test, r.lang)))
AU = pd.DataFrame(AU)
AU.insert(0, "sample_id", [f"{p}_{i}" for i, p in enumerate(AU.part)])
JUDGED = {   # (rp, item[:80]) -> (判断, メモ)。2026-12-08 に読んだ。正しい = 判定どおり / 形は正しいが無駄ではない / 誤り
    ('paper1_mood_axis/scripts/experiment_d_steering_override.py', 'Tuple'): ("正しい", "import の行にしか出ない"),
    ('tests/research/test_orborous.py', 'patch'): ("正しい", "import の行にしか出ない"),
    ('monitoring/aggregate.py', 'os'): ("正しい", "import の行にしか出ない。後のセッションでも残った"),
    ('/home/mike-anderson/vaults/cohezion-vault/scripts/triune-frontmatter.py', 're'): ("正しい", "import の行にしか出ない"),
    ('test/test-skf-detect-scripts-assets.py', 'textwrap'): ("正しい", "import の行にしか出ない"),
    ('tests/platform/test_skill_tracker_charter.py', 'CharterSkillScore'): ("正しい", "括弧の import の中だけ"),
    ('tests/unit/test_emergency_shutdown_logic.py', 'asyncio'): ("正しい", "@pytest.mark.asyncio(pytest の属性)と patch の文字列 'asyncio.sleep' にしか出ない。モジュールとしては使っていない(pyflakes も同じ判定)"),
    ('tests/swarm/test_topological_router.py', 'pytest'): ("正しい", "import の行にしか出ない"),
    ('src/fossa_mcp/tools/reports.py', 'asyncio'): ("正しい", "import の行にしか出ない。後で消された"),
    ('scripts/run_augmented_grammar.py', 'generate_random_adapter_code'): ("正しい", "括弧の import の中だけ"),
    ('strategies/30m-concentrated/strategy_hl_signal.py', 'PortfolioState'): ("正しい", "import の行にしか出ない"),
    ('src/bids_utils/merge.py', 'json'): ("正しい", "文字列・コメントの 'dataset_description.json' にしか出ない"),
    ('app/src/components/SessionRow.tsx', 'View'): ("正しい", "Write の時点では使っていない。後の Edit で使われた(行方 used)"),
    ('/Users/marcus/conductor/workspaces/brain-v1/karachi/tests/acceptance/agent-learnings/milestone-6-collision-detection.test.ts', 'generateEmbedding'): ("正しい", "括弧の import の中だけ"),
    ('test-evening-6.mjs', 'DEFAULT_ASK_TIMEOUT_MS'): ("正しい", "括弧の import の中だけ"),
    ('/Users/marcus/conductor/workspaces/brain-v1/lahore-v1/tests/acceptance/mcp-server-auth/11-static-headers.test.ts', 'beforeAll'): ("正しい", "import の行にしか出ない"),
    ('/Users/marcus/conductor/workspaces/brain-v1/montreal/tests/acceptance/reactive/milestone-2-agent-coordinator.test.ts', 'endAgentSession'): ("正しい", "括弧の import の中だけ"),
    ('tests/spec_agent.test.ts', 'vi'): ("正しい", "import の行にしか出ない"),
    ('/Users/marcus/conductor/workspaces/brain-v1/lahore-v1/tests/acceptance/tool-registry/02-proxy-tool-injection.test.ts', 'seedBrainNativeTool'): ("正しい", "括弧の import の中だけ"),
    ('app/src/renderer/src/screens/SessionTree.tsx', 'Text'): ("正しい", "Write の時点では使っていない。後で使われた"),
    ('tests/game_db_test.py', 'SKIP_EVENTS'): ("正しい", "前からのコード。括弧の import の中だけ"),
    ('game_db.py', 'timedelta'): ("正しい", "前からのコード"),
    ('amd_202602/moe-mxfp4/submission.py', 'torch'): ("正しい", "前からのコード"),
    ('/home/noah_elixirtrials_com/.rune/adapters/rune-9f5ea8eb/outputs/final.py', 'Optional'): ("正しい", "前からのコード(ただし生成物のディレクトリ)"),
    ('backend/app/services/api_key_service.py', 'ApiKey;DataQError;Session;UTC;User;datetime;get_logger;hashlib;secrets;select;ti'): ("正しい", "12 個すべて本文で使っている"),
    ('scripts/demo_run.py', 'asyncio;logging;os;sys;uuid'): ("正しい", "5 個すべて使っている"),
    ('/Users/arijit/Coding/Python/DataQ-harness/mockdata/emit.py', 'GenConfig;Path;ROUTES;json;pd'): ("正しい", "json は docstring の後 58 行目の json.dumps で使っている(元の内容を読んで確かめた)"),
    ('src/cohezion/api/routes/flume.py', 'APIRouter;Any;BaseModel;FlumeVAETrainer;HTTPException;PCA;Path;SyntheticFlumeDat'): ("正しい", "関数の中の import も使っている"),
    ('src/authsome/vault/crypto.py', 'AESGCM;Any;Argon2Type;AsyncKeyValue;BaseEncryptionWrapper;EncryptionUnavailableE'): ("正しい", "AsyncKeyValue は注釈(121 行目)で使っている(元の内容を読んで確かめた)"),
    ('frontend/tests/api/apiKeys.test.ts', 'api;createApiKey;describe;expect;it;listApiKeys;revokeApiKey;vi'): ("正しい", "api は 3 行目以降で使う(vi.mock の中)"),
    ('stuttgart/apps/cli/src/commands/logout.ts', 'buildCommand;clearCredentials;loadCredentials;p'): ("正しい", "すべて使っている"),
    ('tpmjs/apps/web/src/components/ExecutorConfigPanel.tsx', 'Button;FormField;Icon;Input;Link;useState'): ("正しい", "JSX で使っている"),
    ('apps/tui/src/mem/core/parsers/tree-sitter-parser.ts', 'BaseParser;Parser;createLogger'): ("正しい", "Parser は型 Parser.Tree で使っている"),
    ('demo-video/src/DemoVideo.tsx', 'AbsoluteFill;interpolate;useCurrentFrame'): ("正しい", "すべて使っている"),
    ('/Users/135yshr/go/src/github.com/135yshr/savanna/analyzer/testdata/src/testsmells/testsmells_test.go', 'TestEmpty'): ("形は正しいが無駄ではない", "テストの悪い形を見つけるリンターの試験データ(わざと空)→ testdata/・fixtures/ の下を除いた"),
    ('/Users/michael/Code/cipher-box-phase-20/tee-worker/src/__tests__/ssrf-validation.test.ts', 'connection test rejects malformed hex in encryptedConfig'): ("正しい", "it.todo の置き場所(中身の無いテスト)"),
    ('/Users/michael/Code/cipher-box-phase-20/tee-worker/src/__tests__/ssrf-validation.test.ts', 'migration rejects ECIES decryption with wrong epoch key'): ("正しい", "it.todo の置き場所"),
    ('/Users/marcus/conductor/workspaces/brain-v1/caracas/tests/acceptance/gateway/r3-governance.test.ts', 'R3-1: policy violation returns error with policy detail'): ("正しい", "it.skip(中身はあるが走らない)"),
    ('/Users/marcus/conductor/workspaces/brain-v1/houston-v1/tests/acceptance/observer-llm-reasoning/milestone-2-semantic-verification.test.ts', 'observation is created even when LLM references non-existent entities'): ("正しい", "it.skip"),
    ('/Users/marcus/conductor/workspaces/brain-v1/caracas/tests/acceptance/gateway/openclaw-cli-smoke.test.ts', 'CLI-2: CLI sessions.list returns valid JSON response'): ("正しい", "it.skip"),
    ('/Users/marcus/conductor/workspaces/brain/san-jose-v1/tests/smoke/unified-identity/minimal.test.ts', 'passes'): ("正しい", "expect(1).toBe(1) だけ(何も確かめない)"),
    ('/Users/tony_vi/.warp/jackrabbit-dry-lightning/apps/viewer/src/client/hooks/useDraftBody.test.ts', 'cancel drops the pending save and disables future ones'): ("形は正しいが無駄ではない", "モックの呼び出しだけを確かめるが、『保存が呼ばれない』が確かめたい振る舞いそのもの"),
    ('src/test/js/drilldown.test.js', 'toggles visibility without refetching on a second click'): ("形は正しいが無駄ではない", "fetch が 1 回だけ = 振る舞いの確かめ"),
    ('E:\\projects\\ado-git-repo-insights\\extension\\tests\\version-fallback-contract.test.ts', 'passes correct URL with version to fetchFn'): ("形は正しいが無駄ではない", "渡す URL を確かめる"),
    ('E:\\projects\\ado-git-repo-insights\\extension\\tests\\settings-host-resize.test.ts', 'does not call VSS.resize when a queued rAF fires after re-initialization'): ("形は正しいが無駄ではない", "呼ばれる回数が確かめたい振る舞い → モックだけのテストは中身の薄い形から外した"),
    ('tests/e2e/tests/full-workflow.spec.ts', '8.2 Delete remaining root files'): ("形は正しいが無駄ではない", "e2e の片付けの手順で、確かめは無い"),
    ('integration-tests/knirvtestnet_integration_test.go', 'TestKNIRVTestnetTokens'): ("正しい", "t.Logf だけで失敗しない(何も確かめない)"),
    ('backend/tests/test_sql_injection_fix.py', 'TestDatabaseDropTable.test_drop_nonexistent_table'): ("形は正しいが無駄ではない", "『例外が出ない』ことの確かめ"),
    ('backend/tests/alerting/test_slack_email_publishers.py', 'test_slack_noop_when_unconfigured'): ("形は正しいが無駄ではない", "『例外が出ない』ことの確かめ(ネットワークに触れないかは見ていない)"),
    ('packages/contracts/test/KarmaBridge.test.ts', 'should allow owner to sign up a user'): ("形は正しいが無駄ではない", "tx.wait() が失敗で投げる暗黙の確かめ"),
    ('/Users/justinbeaudry/Projects/cairn-trust-boundary/tests/get.test.ts', 'accepts .md suffix'): ("正しい", "ふつうのテスト"),
    ('apps/web/lib/r-plumber/client.test.ts', 'returns false on error'): ("正しい", "ふつうのテスト"),
    # testdata/ を除いた後に引き直された例
    ('des-moines/apps/api/src/__tests__/analytics.integration.test.ts', 'details'): ("不明", "同じ題 'details' のテストがファイルに複数あり(describe ごと)、表示したものは中身がある。題を名前にしたので取り違えうる"),
    ('/Users/raman/.config/superpowers/b3/tests/test_zz_rev4.py', 'test_probe_chained_inside_template'): ("正しい", "print だけの調べもの(PROBE)で何も確かめない。~/.config の下の使い捨て"),
    ('tests/test_probe_restart.py', 'test_observe_restored_entity_transitions'): ("不明", "表示が途中まで(本体が長い)。名前は probe で観察用らしい"),
    ('tests/load/src/scenarios/mixed-workload.test.ts', '${NUM_CLIENTS} clients × ${OPS_PER_CLIENT} mixed ops'): ("不明", "負荷試験。表示が途中まで"),
    ('/Users/raman/.config/superpowers/b3/tests/test_zz_r1447.py', 'test_probe_one_entry_reuses_its_own_freed_number'): ("正しい", "print だけの調べもの(PROBE)で何も確かめない"),
    ('tests/e2e/tests/sharing-workflow.spec.ts', '9.1 Bob hides the shared file'): ("形は正しいが無駄ではない", "waitFor… が時間切れで失敗する暗黙の確かめ"),
    ('tests/physics/test_riemannian_lagrangian.py', 'TestHIHOPotential.test_hiho_gradient_points_inward'): ("正しい", "ふつうのテスト"),
    ('/home/mike-anderson/vaults/cohezion-vault/tools/tests/test_inject_single.py', 'TestInjectSingleFunction.test_dry_run_does_not_modify_file'): ("正しい", "ふつうのテスト"),
}
jk = [(a, str(b)[:80]) for a, b in zip(AU.rp, AU["item"])]
AU["judgment"] = [JUDGED.get(k, ("", ""))[0] for k in jk]
AU["note"] = [JUDGED.get(k, ("", ""))[1] for k in jk]
AU.to_csv(AUD, index=False)
if JUDGED:
    print("\n読んだ例の判断:\n", AU.groupby(["part", "judgment"]).size().unstack(fill_value=0))
print("終わり", flush=True)
