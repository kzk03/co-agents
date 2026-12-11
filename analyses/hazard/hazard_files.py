"""BBB5: 人の介入のハザード(WWW4)に、ファイルの種類と履歴の中心さ(RRR4)を入れる。人の介入は「テストで捕まる危なさ」より
「テストでは捕まらない重さ(大事なファイル・重い行為)」に向いているか。

何をしたか
  土台: analyses/hazard/oversight_hazard.py(WWW4)の前半(「# 危なさの十分位の切れ目は」の手前)をそのまま exec して、呼び出しの並び・特徴・
    出来事(中断・拒否)・危険集合(中断 / 拒否 広い / 拒否 画面が出るはず)・交差の外の危なさ(risk_post・risk_pre)・人の固定効果つきロジット
    (fe_logit、boot、model_data のケース・コントロールの抜き出し 10%、default_rng(0))を同じに作る。読む例の道具(ctx・desc・next_human)も
    WWW4 の「# ---------------- 読む例」から「arows = []」までを exec して使う。WWW4 の出力の csv は読まない・書かない。
  ファイルの特徴: data/derived/file_importance_calls.parquet(RRR4、1 行 = 1 編集の呼び出し)を (session_id, turn_number) で編集の呼び出し
    (action = file_edit = Edit・Write・MultiEdit・NotebookEdit)に結ぶ。種類 = file_kind.py の決まった規則(CI・DB・依存・ビルド・設定・インフラ・
    認証・セキュリティ・テスト・文書・ソース・エージェント設定・その他)、重要の束 = CI・DB・依存・ビルド・設定・インフラ・認証・セキュリティ。
    中心さ = セッションの始まりより前の git の履歴で n_prior(そのファイルの前の commit 数)・n_auth(作者の数)・ホットスポット(n_prior ≥ 2 かつ
    同じリポジトリの 90 百分位以上)。リポジトリの外・パスの無い編集は種類が無い(全体の模型では「大事なファイル」= 0、編集だけの模型からは除く)。
  2 つの「危なさ」:
    (a) テストで捕まる危なさ = WWW4 の危なさ(エージェントだけの特徴から、次の 10 回にテスト・ビルドの失敗か厳しい書き直しがある確率。
        中断は呼び出しの結果まで risk_post、拒否は結果の前 risk_pre)。logit を危険集合の中で標準化(1SD)、または上位 10%(危険集合の中の 90 百分位)。
    (b) テストでは捕まらない重さ(結果の重さの目安)= 重要の束のファイルの編集(imp)、ホットスポットの編集(hot)、重い行為(WWW4 の heavy =
        commit・push・PR・merge・gh 書き込み・deploy・publish・削除・git 履歴・依存の追加)。どれか 1 つ = 重さあり(cons)。
  模型(どれも人の固定効果つきロジット、出来事のある人だけ、出来事の無い行は 10% を抜き出し。3 つの危険集合ごと):
    A  (a) だけ(危なさ 1SD)            B  (b) だけ(imp・hot・heavy)          AB  危なさ上位 10% と 重さあり の 2 つの 0/1 を並べる
    C  全部 = WWW4 の特徴(行為の区分・モードを含む)+ 危なさ + imp + hot(heavy は行為の区分の 1 つ)
    C−a・C−b(heavy の区分を read の側に混ぜ imp・hot を抜く)・特徴だけ(a も b も無し): 説明の割合のためだけ(bootstrap 無し)
    説明の割合 = 人だけの模型からの対数尤度の改善(C まで)のうち、A だけ・B だけで得る割合、C から a・b を抜くと失う割合(それだけが足すもの)。
    D  編集だけ(種類のある編集の呼び出し): WWW4 の特徴(行為の区分を除く)+ 危なさ +
       D種類 = 種類(対 ソース: CI・DB・依存・ビルド・設定・インフラ・認証・テスト・文書・その他 = その他 + エージェント設定)+ ホットスポット + 履歴なし
       D束   = 重要の束・テスト・文書・その他(対 ソース)+ ホットスポット + 履歴なし
       D中心 = D束 のホットスポットの代わりに log2(1+前の commit 数)・log2(1+作者の数)(履歴なしは 0 と印)
    E  見えるつまずき(直前 3 回にツールのエラー err3)の掛け合わせ: E全体 = C + err3×imp + err3×hot + err3×heavy、E編集 = D束 + err3×重要 + err3×ホットスポット。
    区間は人を単位の bootstrap 2000 回(人の重みの多項分布、seed 0。WWW4 の boot)。
  人の中の AUC: 危険集合の全部の行(抜き出し前、出来事のある人)で、人ごとの AUC を n1*n0 で重み。危なさ と 重さあり(0/1。同点は半分)と 2 つの差を、
    同じ bootstrap の重み(seed 0、2000 回)で対にして区間。編集だけでも 危なさ 対 大事なファイル(imp か hot)。
  記述の表: 危険集合ごと・呼び出しの型(重要ファイルの編集 / ホットスポットの編集 / 普通の編集 / 重い行為 / ほか)ごとの 呼び出し・出来事・千あたりの率・
    危なさの平均・実際の次の 10 回の失敗か書き直し、編集の種類ごと、err3 × 重要 の 2×2 の率。
  読む例: (i) 重要の束のファイルの編集への介入(中断・拒否 広いの出来事、1 セッション 1 件)20 件、(ii) 重要の束のファイルの編集で危なさが高い
    (中断の危険集合の 90 百分位以上)のに後 10 回に介入の無い呼び出し(窓が満ちる、1 セッション 1 件)20 件。どちらも tool_call_id で並べ
    random_state 0 で抜き出し、読んで JUDGED に書いた。

使ったデータ
  WWW4 と同じ(tool_calls_cond.parquet・turn_interrupts.parquet・veto_labels.parquet・screen_infer.parquet・conversations.parquet)+
  data/derived/file_importance_calls.parquet(analyses/files/file_importance.py)

出力
  data/derived/hazard_files_coef.csv     模型 × 項 の OR と 95% 区間・行・出来事・人
  data/derived/hazard_files_explain.csv  対数尤度・説明の割合・人の中の AUC(危なさ・重さ・差)
  data/derived/hazard_files_rates.csv    呼び出しの型・種類・err3×重要 ごとの率と危なさ
  data/derived/audit_samples/hazard_files_2026-12-08.csv  読んだ 40 件と判断

再現手順
  docker compose run --rm -T app python analyses/hazard/hazard_files.py
  環境変数 HAZ_B・HAZ_RISKCACHE(WWW4 の開発用)と BBB5_OUT(出力の置き場。2 回目の同じさの確かめだけ)は本番では付けない。
  混んだ機械で約 2.6 時間(危なさの交差 約 7 分、bootstrap 27 本が大半)。2 回(並べて)流して 4 つの出力の md5 が一致(2026-12-08)。

結果(2026-12-08、[ ] は人を単位の 95% 区間。OR は同じ人の中)
  件数: 編集の呼び出し 226,863 のうち種類あり 214,469(94.5%)、重要の束 18,840、ホットスポット 66,955、重い行為 82,877。
    模型に入る行・出来事・人は WWW4 と同じ(中断 99,151 行・1,821・271 人、拒否 広い 50,693・1,397・253、画面 4,472・316・65)。
  (1) どちらの「危なさ」に向くか
    中断:  A 危なさ 1SD 0.93 [0.85, 1.01]。B 重要の束の編集 1.22 [0.68, 1.91]・ホットスポットの編集 0.63 [0.42, 0.82]・重い行為 1.02 [0.80, 1.27]。
      AB 危なさ上位 10% 0.80 [0.57, 1.03]・重さあり 0.85 [0.70, 0.99]。C(特徴でそろえる)重要の束 1.70 [0.98, 2.70]・ホットスポット 1.12・
      重い行為 0.87・危なさ 0.99。説明の割合: (a) だけ 1.4%、(b) だけ 2.6%(ほぼ全部ファイルの部分)、C から抜くと失う (a) 0.01%・(b) 1.5%、
      特徴(走りの長さなど)だけで 98.5%。人の中の AUC 危なさ 0.49 [0.45, 0.53]・重さあり 0.50 [0.48, 0.51]、差 +0.00 [−0.04, +0.05]。
      → 中断はどちらにも向かない。
    拒否 広い: A 0.85 [0.79, 0.92]。B 重い行為 3.21 [2.35, 4.16]・重要の束 1.08 [0.65, 1.66]・ホットスポット 0.55 [0.37, 0.81]。
      AB 上位 10% 0.25 [0.17, 0.36]・重さあり 1.84 [1.47, 2.21]。C 重い行為 5.9 [4.3, 8.1]・重要の束 1.42 [0.88, 2.10]・ホットスポット 0.90・
      危なさ 1.04。説明の割合: (a) だけ 3.1%、(b) だけ 32.9%(重い行為 30.2%・ファイル 5.7%)、抜くと失う (a) 0.08%・(b) 37.8%
      (重い行為 37.4%・ファイル 0.4%)。人の中の AUC 危なさ 0.44 [0.41, 0.46]・重さあり 0.57 [0.53, 0.59]、差 +0.13 [+0.09, +0.16]。
      編集だけでも 危なさ 0.42・大事なファイル 0.56、差 +0.14 [+0.07, +0.20]。
    拒否 画面: A 1.13 [0.97, 1.37]。B 重い行為 2.39 [1.47, 3.69]・重要の束 2.01 [0.94, 3.78]。AB 上位 10% 0.56 [0.26, 1.05]・
      重さあり 2.05 [1.44, 3.17]。C 重い行為 4.2・重要の束 1.35 [0.68, 2.55]。(b) を抜くと失う 41%(重い行為 40%・ファイル 1.6%)。
      AUC の差 +0.07 [−0.01, +0.14]。
    → 拒否(画面での止め)は (a) より (b) に向くが、(b) の中身はほぼ「重い行為」(行為の種類 = 画面に出る見た目)。ファイルの重要さが足す分は小さい。
  (2) 編集だけ(種類・中心さ。WWW4 の特徴と危なさでそろえる)
    中断(190 出来事・84 人): 依存・ビルド 2.14 [1.12, 4.08](19 件)、テスト 0.36 [0.12, 0.61]、重要の束 1.39 [0.90, 2.03]、
      ホットスポット 1.22 [0.80, 1.81]、前の commit 数 倍で 1.04 [0.89, 1.24]、作者の数 0.95 [0.51, 1.49]、危なさ 1.15 [0.84, 1.50]。
    拒否 広い(223・85 人): 設定・インフラ 1.88 [1.00, 3.62](13 件)、DB 3.38 [0.41, 10.1](8 件、生の率 千あたり 9.1 対 ソース 1.1)、
      依存・ビルド 0.73、重要の束 1.31 [0.77, 2.03]、ホットスポット 1.09 [0.69, 1.76]、作者の数 1.35 [0.82, 2.08]、履歴なし(新しいファイル)
      1.89 [1.07, 3.47]、危なさ 0.79 [0.54, 1.07]。認証・セキュリティは拒否 0 件。画面だけ(67 件・23 人)は区間が広く何も言えない。
    → 履歴の中心さ(よく変わる・作者が多い)には向かない(RRR4 と同じ)。種類では依存・ビルド(中断)・設定・DB(拒否)にやや寄り、テストは止めにくい。
  (3) 見えるつまずき × 重さ: 重要の束の編集で直前にエラーがあった出来事は 中断 4・拒否 2 しかなく、掛け合わせは 0.95 [0.20, 2.28]・
    0.61 [0.00, 2.51](決められない)。重い行為では、エラーの効き目はむしろ小さい(拒否 広い エラー×重い行為 0.51 [0.31, 0.81]、
    画面 0.29 [0.06, 0.69]):重い行為はエラーが無くても止められ、エラーの合図は普通の呼び出しで効く。中断のエラー×重い行為 1.20 [0.69, 2.02]。
  (4) 重い行為の中身(拒否 広い、千あたり): commit 7.6・push 6.6・deploy 6.5・git 履歴 3.7・削除 3.6・依存の追加 3.3・PR 作成 2.8・merge 1.7。
    中断では どれも 0〜3 で ほかの呼び出し(1.9)と変わらない。
  読んだ例(40 件): 重要の束の編集への介入 20(拒否 11・中断 9)= 方向・中身 8・場所・前提 5・範囲・勝手に 3・結果の重さ(データのバックアップ・
    ビルドの費用・使う人への影響)3・質問 1。重要の束・危なさ上位 10%・後 10 回に介入なし 20 = 進めた 11・後で動かして気づく 3・後で中身の指摘 3・
    外のレビューの指摘 2・後で中断 1。種類の規則の外れ: config.go・k8s/ の下の Go などソースが「設定・インフラ」に入ったもの 4/40。
  読み(関連であって因果ではない):
    - 拒否(画面)は、テストで捕まる危なさ (a) より、テストで捕まらない重さ (b) に沿う(AUC の差 +0.13)。ただし沿っているのはほぼ「重い行為」
      (commit・push・deploy)という行為の見た目で、同じ編集の中ではファイルの種類が少し(設定・DB)効くだけ、履歴の中心さは効かない。
    - 中断はどちらにも沿わない(AUC 0.49・0.50)。中断は相変わらず走りの長さ・エラー・長い文で決まる(特徴で 98%)。
    - 重要なファイルへの介入を読むと、理由は重さそのもの(バックアップ・ビルドの費用)は 3/20 で、多くは方向・中身・場所の前提。
      人はファイルの種類を手がかりに目を向けるが、そこで指摘するのは「その人にしか分からないこと」。
    - 重要なファイルで危なさが高いのに止めなかった場面の多くはエージェントが進めて人が次を頼む。ずれは後で人が動かして(3)・中身を読んで(3)・
      外のレビューで(2)見つける = 画面の上ではなく、結果を動かした後に見つかる。
  注意: 種類はパスの規則の目安(認証は名前の語だけ、config という名のソースが設定に入る)。中心さはセッションより前の履歴で数えた(37 リポジトリは
    履歴が無い)。重要の束の編集への出来事は 中断 33・拒否 35 と少ない。危険集合と危なさは WWW4 のまま(人が危ない場面ではそもそも長く任せない、
    などの選択は除けない)。画面の有無は推定。説明の割合は抜き出し後の対数尤度で、区間は付けていない(AUC の差に区間)。
"""
import os

import numpy as np
import pandas as pd

OUTDIR = os.environ.get("BBB5_OUT", "data/derived")   # 2 回目の同じさの確かめだけ別の置き場にする

# ---------------- WWW4 の前半をそのまま exec ----------------
SRC_W = "analyses/hazard/oversight_hazard.py"
_srcw = open(SRC_W, encoding="utf-8").read()
_CUT = "\n# 危なさの十分位の切れ目は"
assert _srcw.count(_CUT) == 1
exec(compile(_srcw[:_srcw.index(_CUT)], SRC_W, "exec"))
_A0, _A1 = "\n# ---------------- 読む例", "\narows = []"
assert _srcw.count(_A0) == 1 and _srcw.count(_A1) == 1
exec(compile(_srcw[_srcw.index(_A0):_srcw.index(_A1)], SRC_W, "exec"))
log(f"WWW4 の土台 済み(B = {B})")

# ---------------- ファイルの特徴を結ぶ ----------------
fi = con.sql("""select session_id, turn_number, rel, kind, grp, in_hist, has_repo, n_prior, n_auth, hotspot
                from 'data/derived/file_importance_calls.parquet'""").df()
fi = fi.set_index(["session_id", "turn_number"])
assert fi.index.is_unique
fj = fi.reindex(pd.MultiIndex.from_arrays([calls.session_id, calls.turn_number]))
is_edit = (calls.action == "file_edit").to_numpy()
fkind = np.where(is_edit, fj.kind.to_numpy(object), None)
known = is_edit & pd.notna(fkind)
KIND_OTHER = {"その他", "エージェント設定"}
kind8 = np.array([("その他" if k in KIND_OTHER else k) if kk else "" for k, kk in zip(fkind, known)], dtype=object)
imp = known & (fj.grp.to_numpy(object) == "重要")
hot = known & (fj.hotspot.fillna(0).to_numpy(float) == 1)
nohist = known & ~(fj.in_hist.fillna(False).to_numpy(bool))
nprior = np.where(known, fj.n_prior.fillna(0).to_numpy(float), 0.0)
nauth = np.where(known, fj.n_auth.fillna(0).to_numpy(float), 0.0)
heavy = (calls.acl == "heavy").to_numpy()
cons = imp | hot | heavy
err3_post, err3_pre = F.err3.to_numpy().astype(float), Fpre.err3.to_numpy().astype(float)
log(f"編集の呼び出し {int(is_edit.sum())}、種類あり {int(known.sum())}({known.sum() / is_edit.sum():.3f})、重要の束 {int(imp.sum())}、"
    f"ホットスポット {int(hot.sum())}、重い行為 {int(heavy.sum())}、重さあり {int(cons.sum())}")

COEF, EXPL, RATES = [], [], []


def fit(tag, X, names, y, pid, do_boot=True):
    b, a, ll = fe_logit(X, y, pid, np.ones(len(y)))
    if do_boot:
        bs = boot(X, y, pid, b, a)
        lo, hi = np.percentile(bs, 2.5, axis=0), np.percentile(bs, 97.5, axis=0)
        for j, nm in enumerate(names):
            COEF.append(dict(模型=tag, 項=nm, OR=np.exp(b[j]), lo=np.exp(lo[j]), hi=np.exp(hi[j]), 係数=b[j],
                             項が1の行=int((X[:, j] != 0).sum()), 項が1の出来事=int(((X[:, j] != 0) & (y == 1)).sum()),
                             行=len(y), 出来事=int(y.sum()), 人=int(pid.max() + 1)))
            print(f"  {tag} | {nm}: OR {np.exp(b[j]):.3f} [{np.exp(lo[j]):.3f}, {np.exp(hi[j]):.3f}]", flush=True)
    log(f"{tag}(行 {len(y)}、出来事 {int(y.sum())}、人 {pid.max() + 1}、ll {ll:.2f})")
    return ll


def wauc_pair(s1, s2, y, u, tag, n1_, n2_):
    """人の中の AUC(人ごと、n1*n0 で重み)を 2 つの点数で。差は同じ bootstrap の重みで対に。"""
    out = []
    for s in (s1, s2):
        d = pd.DataFrame({"u": u, "y": y, "s": s})
        d["r"] = d.groupby("u").s.rank()
        g = d.groupby("u").agg(n1=("y", "sum"), n=("y", "size"))
        g["rs"] = d[d.y == 1].groupby("u").r.sum().reindex(g.index).fillna(0)
        g["n0"] = g.n - g.n1
        g = g[(g.n1 > 0) & (g.n0 > 0)].sort_index()
        g["auc"] = (g.rs - g.n1 * (g.n1 + 1) / 2) / (g.n1 * g.n0)
        out.append(g)
    assert (out[0].index == out[1].index).all()
    wt = (out[0].n1 * out[0].n0).to_numpy(float)
    a1, a2 = out[0].auc.to_numpy(), out[1].auc.to_numpy()
    nP = len(wt)
    rng = np.random.default_rng(SEED)
    bs = np.empty((B, 3))
    for i in range(B):
        c = rng.multinomial(nP, np.ones(nP) / nP) * wt
        bs[i] = [(a1 * c).sum() / c.sum(), (a2 * c).sum() / c.sum(), ((a2 - a1) * c).sum() / c.sum()]
    pt = [(a1 * wt).sum() / wt.sum(), (a2 * wt).sum() / wt.sum(), ((a2 - a1) * wt).sum() / wt.sum()]
    for j, nm in enumerate([n1_, n2_, f"差({n2_} − {n1_})"]):
        EXPL.append(dict(模型=tag, 指標=f"人の中の AUC: {nm}", 値=pt[j], lo=np.percentile(bs[:, j], 2.5), hi=np.percentile(bs[:, j], 97.5), 人=nP))
        print(f"  {tag} 人の中の AUC {nm}: {pt[j]:.3f} [{np.percentile(bs[:, j], 2.5):.3f}, {np.percentile(bs[:, j], 97.5):.3f}]", flush=True)


def rate_rows(tag, mask, yname, risk, grp_arr, grp_name):
    yv = calls[yname].to_numpy()
    cy = calls.y_risk.to_numpy()
    for gv in pd.unique(grp_arr[mask]):
        mm = mask & (grp_arr == gv)
        mf = mm & (cy >= 0)
        RATES.append(dict(危険集合=tag, 分け方=grp_name, 群=gv, 呼び出し=int(mm.sum()), 人=int(calls.user_id[mm].nunique()),
                          出来事=int(yv[mm].sum()), 率_千あたり=1000 * yv[mm].mean(), 危なさ_平均=risk[mm].mean(),
                          実際の失敗か書き直し=cy[mf].mean() if mf.any() else np.nan))


# 呼び出しの型(記述用)
ctype = np.full(N, "ほか(読み・Bash・テストなど)", dtype=object)
ctype[is_edit] = "編集(種類なし・リポジトリの外)"
ctype[known] = "普通の編集(ソース・テスト・文書・その他)"
ctype[known & hot & ~imp] = "ホットスポットの編集(重要の束でない)"
ctype[imp] = "重要の束のファイルの編集"
ctype[heavy] = "重い行為"
errimp = np.where(known, np.where(imp, "重要", "重要でない"), "")

KINDS = ["CI", "DB", "依存・ビルド", "設定・インフラ", "認証・セキュリティ", "テスト", "文書", "その他"]
GROUPS = ["重要の束", "テスト", "文書", "その他"]

MODELS = [("中断", R_INT, "ev_int", F, False, "risk_post", err3_post),
          ("拒否(広い)", R_REJ, "ev_rej", Fpre, True, "risk_pre", err3_pre),
          ("拒否(画面が出るはず)", R_REJS, "ev_rej", Fpre, True, "risk_pre", err3_pre)]
for tag, mask, yname, FF_, pre, rcol, e3 in MODELS:
    risk = calls[rcol].to_numpy()
    rows, y, pid, full_rows = model_data(mask, yname)
    zall = np.log(risk[full_rows] / (1 - risk[full_rows]))
    RZ_MU, RZ_SD = zall.mean(), zall.std()
    top_cut = np.quantile(risk[mask], 0.9)
    log(f"== {tag}: 行 {len(rows)}(全部 {len(full_rows)})、出来事 {int(y.sum())}、人 {pid.max() + 1}、危なさの 90 百分位 {top_cut:.3f}")
    # 記述
    rate_rows(tag, mask, yname, risk, ctype, "呼び出しの型")
    rate_rows(tag, mask & known, yname, risk, kind8, "編集の種類")
    rate_rows(tag, mask & known, yname, risk, np.where(hot, "ホットスポット", np.where(nohist, "履歴なし", "履歴あり・ホットスポットでない")),
              "編集の中心さ")
    rate_rows(tag, mask & known, yname, risk, np.array([f"{a}・直前3回にツールのエラー{'あり' if b else 'なし'}" for a, b in
                                                     zip(errimp, e3 > 0)], dtype=object), "編集の 重要 × エラー")
    rate_rows(tag, mask & heavy, yname, risk, calls.action.to_numpy(object), "重い行為の中身")
    rate_rows(tag, mask, yname, risk, np.where(risk >= top_cut, "危なさ上位10%", "危なさ下位90%"), "危なさ上位10%")
    rate_rows(tag, mask, yname, risk, np.where(cons, "重さあり", "重さなし"), "重さあり")
    rate_rows(tag, mask, yname, risk, np.array([f"危なさ{'上位10%' if a else '下位90%'}・重さ{'あり' if b else 'なし'}" for a, b in
                                                zip(risk >= top_cut, cons)], dtype=object), "危なさ × 重さ")

    # 全体の模型
    Xc0, nc0 = design(rows, FF_, pre, risk=risk[rows])      # WWW4 の特徴 + 危なさ
    Xc = np.column_stack([Xc0, imp[rows], hot[rows]]).astype(float)
    nc = nc0 + ["重要の束のファイルの編集", "ホットスポットの編集"]
    j_risk = nc.index("危なさ(logit、1SD)")
    j_heavy = nc.index("行為=heavy(対 read)")
    j_imp, j_hot = len(nc) - 2, len(nc) - 1
    _, _, ll_0 = fe_logit(np.zeros((len(y), 0)), y, pid, np.ones(len(y)))
    ll_A = fit(f"{tag}・A 危なさだけ", Xc[:, [j_risk]], ["危なさ(logit、1SD)"], y, pid)
    ll_B = fit(f"{tag}・B 重さだけ", Xc[:, [j_imp, j_hot, j_heavy]], ["重要の束のファイルの編集", "ホットスポットの編集", "重い行為"], y, pid)
    Xab = np.column_stack([risk[rows] >= top_cut, cons[rows]]).astype(float)
    fit(f"{tag}・AB 上位10% と 重さあり", Xab, ["危なさ上位10%", "重さあり(重要の束・ホットスポットの編集か重い行為)"], y, pid)
    ll_C = fit(f"{tag}・C 全部", Xc, nc, y, pid)
    keep_ma = [j for j in range(len(nc)) if j != j_risk]
    keep_mb = [j for j in range(len(nc)) if j not in (j_imp, j_hot, j_heavy)]
    keep_f = [j for j in keep_mb if j != j_risk]
    ll_Cma = fit(f"{tag}・C−a", Xc[:, keep_ma], [nc[j] for j in keep_ma], y, pid, do_boot=False)
    ll_Cmb = fit(f"{tag}・C−b", Xc[:, keep_mb], [nc[j] for j in keep_mb], y, pid, do_boot=False)
    ll_F = fit(f"{tag}・特徴だけ", Xc[:, keep_f], [nc[j] for j in keep_f], y, pid, do_boot=False)
    # (b) をファイルの部分(imp・hot)と重い行為に分ける
    ll_Bf = fit(f"{tag}・B ファイルだけ", Xc[:, [j_imp, j_hot]], ["重要の束のファイルの編集", "ホットスポットの編集"], y, pid, do_boot=False)
    ll_Bh = fit(f"{tag}・B 重い行為だけ", Xc[:, [j_heavy]], ["重い行為"], y, pid, do_boot=False)
    keep_mf = [j for j in range(len(nc)) if j not in (j_imp, j_hot)]
    keep_mh = [j for j in range(len(nc)) if j != j_heavy]
    ll_Cmf = fit(f"{tag}・C−ファイル", Xc[:, keep_mf], [nc[j] for j in keep_mf], y, pid, do_boot=False)
    ll_Cmh = fit(f"{tag}・C−重い行為", Xc[:, keep_mh], [nc[j] for j in keep_mh], y, pid, do_boot=False)
    tot = ll_C - ll_0
    for nm, v in [("説明の割合: (b) のうちファイル(重要の束・ホットスポット)だけで得る", (ll_Bf - ll_0) / tot),
                  ("説明の割合: (b) のうち重い行為だけで得る", (ll_Bh - ll_0) / tot),
                  ("説明の割合: C からファイル(重要の束・ホットスポット)を抜くと失う", (ll_C - ll_Cmf) / tot),
                  ("説明の割合: C から重い行為を抜くと失う", (ll_C - ll_Cmh) / tot)]:
        EXPL.append(dict(模型=tag, 指標=nm, 値=v, 人=int(pid.max() + 1)))
    for nm, v in [("対数尤度 人だけ", ll_0), ("対数尤度 A 危なさだけ", ll_A), ("対数尤度 B 重さだけ", ll_B), ("対数尤度 C 全部", ll_C),
                  ("対数尤度 C−a", ll_Cma), ("対数尤度 C−b", ll_Cmb), ("対数尤度 特徴だけ(a も b も無し)", ll_F),
                  ("説明の割合: (a) 危なさだけで得る", (ll_A - ll_0) / tot), ("説明の割合: (b) 重さだけで得る", (ll_B - ll_0) / tot),
                  ("説明の割合: C から (a) を抜くと失う", (ll_C - ll_Cma) / tot), ("説明の割合: C から (b) を抜くと失う", (ll_C - ll_Cmb) / tot),
                  ("説明の割合: 特徴だけ(a も b も無し)", (ll_F - ll_0) / tot)]:
        EXPL.append(dict(模型=tag, 指標=nm, 値=v, 人=int(pid.max() + 1)))
    log(f"{tag}: 説明の割合 a だけ {(ll_A - ll_0) / tot:.3f}・b だけ {(ll_B - ll_0) / tot:.3f}・a を抜く {(ll_C - ll_Cma) / tot:.3f}・"
        f"b を抜く {(ll_C - ll_Cmb) / tot:.3f}")
    # 掛け合わせ(全体)
    e = e3[rows]
    Xe = np.column_stack([Xc, e * imp[rows], e * hot[rows], e * heavy[rows]])
    fit(f"{tag}・E全体 エラー×重さ", Xe, nc + ["エラー×重要の束の編集", "エラー×ホットスポットの編集", "エラー×重い行為"], y, pid)
    # 人の中の AUC(全部の行)
    yy, uu = calls[yname].to_numpy()[full_rows], calls.user_id.to_numpy()[full_rows]
    wauc_pair(risk[full_rows], cons[full_rows].astype(float), yy, uu, tag, "危なさ", "重さあり")
    fe_ = full_rows[known[full_rows]]
    if calls[yname].to_numpy()[fe_].sum() > 0:
        wauc_pair(risk[fe_], (imp | hot)[fe_].astype(float), calls[yname].to_numpy()[fe_], calls.user_id.to_numpy()[fe_],
                  tag + "(編集だけ)", "危なさ", "大事なファイル(重要の束かホットスポット)")

    # 編集だけの模型
    rows_e, y_e, pid_e, _ = model_data(mask & known, yname)
    if y_e.sum() < 5:
        log(f"{tag}: 編集だけの出来事 {int(y_e.sum())} → 飛ばす")
        continue
    zz = np.log(risk[rows_e] / (1 - risk[rows_e]))
    Xd0, nd0 = design(rows_e, FF_, pre, risk=risk[rows_e])
    keep = [j for j, nm in enumerate(nd0) if not nm.startswith("行為=") and Xd0[:, j].std() > 0]
    Xd0, nd0 = Xd0[:, keep], [nd0[j] for j in keep]
    k8 = kind8[rows_e]
    Xk = np.column_stack([Xd0] + [(k8 == k).astype(float) for k in KINDS] + [hot[rows_e], nohist[rows_e]])
    nk = nd0 + [f"種類={k}(対 ソース)" for k in KINDS] + ["ホットスポット", "履歴なし"]
    sel = [j for j in range(Xk.shape[1]) if Xk[:, j].std() > 0]
    fit(f"{tag}・D種類 編集だけ", Xk[:, sel], [nk[j] for j in sel], y_e, pid_e)
    g4 = np.where(imp[rows_e], "重要の束", np.where(np.isin(k8, ["テスト", "文書", "その他"]), k8, "ソース"))
    Xg = np.column_stack([Xd0] + [(g4 == g).astype(float) for g in GROUPS] + [hot[rows_e], nohist[rows_e]])
    ng = nd0 + [f"束={g}(対 ソース)" for g in GROUPS] + ["ホットスポット", "履歴なし"]
    fit(f"{tag}・D束 編集だけ", Xg, ng, y_e, pid_e)
    Xm = np.column_stack([Xd0] + [(g4 == g).astype(float) for g in GROUPS] + [l2(nprior[rows_e]), l2(nauth[rows_e]), nohist[rows_e]])
    nm_ = nd0 + [f"束={g}(対 ソース)" for g in GROUPS] + ["前の commit 数(倍)", "作者の数(倍)", "履歴なし"]
    fit(f"{tag}・D中心 編集だけ", Xm, nm_, y_e, pid_e)
    ee = e3[rows_e]
    Xge = np.column_stack([Xg, ee * imp[rows_e], ee * hot[rows_e]])
    fit(f"{tag}・E編集 エラー×大事なファイル", Xge, ng + ["エラー×重要の束", "エラー×ホットスポット"], y_e, pid_e)

pd.DataFrame(COEF).to_csv(f"{OUTDIR}/hazard_files_coef.csv", index=False)
pd.DataFrame(EXPL).to_csv(f"{OUTDIR}/hazard_files_explain.csv", index=False)
pd.DataFrame(RATES).to_csv(f"{OUTDIR}/hazard_files_rates.csv", index=False)
print(pd.DataFrame(RATES).round(4).to_string(index=False), flush=True)
print(pd.DataFrame(EXPL).round(4).to_string(index=False), flush=True)

# ---------------- 読む例 ----------------
tinext = dict(zip(ti.row, ti.next.fillna("").astype(str)))
tij = con.sql("""select t.tool_call_id, min(left(c.tool_input_json, 500)) inp
                 from 'data/derived/tool_calls_cond.parquet' t join 'data/swe-chat/conversations.parquet' c
                   on c.tool_call_id = t.tool_call_id and c.turn_type = 'tool_use'
                 where t.action = 'file_edit' and not t.is_entireio group by 1""").df().set_index("tool_call_id").inp
arows = []


def add_rows(kind_, sm, rcol):
    for r in sm.index:
        bf, af, to = ctx(r)
        tcid = calls.tool_call_id[r]
        if calls.ev_rej[r] == 1:
            v = vl.loc[tcid] if tcid in vl.index else None
            hn = (f"[拒否 {v.lab}] fb={v.fb} | 次={v.np_}" if v is not None else next_human(calls.session_id[r], calls.turn_number[r]))
            ev = "拒否"
        elif calls.ev_int[r] == 1:
            hn, ev = tinext.get(r, next_human(calls.session_id[r], calls.turn_number[r])), "中断"
        else:
            hn, ev = next_human(calls.session_id[r], calls.turn_number[r]), "なし"
        arows.append(dict(種類=kind_, 介入=ev, tool_call_id=tcid, session_id=calls.session_id[r], idx=int(calls.idx[r]),
                          ファイルの種類=fkind[r], パス=str(fj.rel.iat[r])[:150], ホットスポット=int(hot[r]), 前のcommit数=nprior[r],
                          モード=calls.perm_mode[r], 危なさ=calls[rcol][r], 次の10回に失敗か書き直し=int(calls.y_risk[r]),
                          直前3回にエラー=int(err3_post[r] if rcol == "risk_post" else err3_pre[r]),
                          編集の中身=str(tij.get(tcid, ""))[:500], 人の発話=str(calls.ptext[r])[:300], 前の5回=bf, 後の10回=af,
                          人の次の発話=str(hn)[:300]))


# (i) 重要の束のファイルの編集への介入(中断の危険集合の中断 + 拒否 広いの拒否)。1 セッション 1 件
ci = calls[imp & ((R_INT & (calls.ev_int == 1).to_numpy()) | (R_REJ & (calls.ev_rej == 1).to_numpy()))].copy()
ci = ci.sort_values(["session_id", "idx"]).groupby("session_id").head(1).sort_values("tool_call_id")
log(f"重要の束の編集への介入(1 セッション 1 件){len(ci)}")
add_rows("重要の束・介入あり", ci.sample(min(20, len(ci)), random_state=SEED), "risk_post")
# (ii) 重要の束のファイルの編集で危なさが高い(中断の危険集合の 90 百分位以上)、後 10 回に介入の無い呼び出し。1 セッション 1 件
cut_i = np.quantile(calls.risk_post.to_numpy()[R_INT], 0.9)
cn = calls[R_INT & imp & (calls.risk_post.to_numpy() >= cut_i) & ~touched & full].copy()
cn = cn.sort_values(["session_id", "idx"]).groupby("session_id").head(1).sort_values("tool_call_id")
log(f"重要の束の編集・危なさ上位 10%・介入なし(1 セッション 1 件){len(cn)}")
add_rows("重要の束・危なさ高い・介入なし", cn.sample(min(20, len(cn)), random_state=SEED), "risk_post")
aud = pd.DataFrame(arows)
# 読んだ判断(2026-12-08)。分類は読んでから付けた。
#  介入あり: 方向・中身 = 設計・名前・やり方・中身の誤りへの指摘 / 場所・前提 = 直すべきファイル・場所・環境の前提が違う /
#    範囲・勝手に = 頼んでいない変更・範囲の外 / 結果の重さ = データ・ビルドの費用・使う人への影響を気にした / 質問 = 分かるための問い
#  介入なし: 進めた = 人の次は次の頼み・commit・continue など / 後で動かして気づく = 人が動かした結果のずれを後で言う /
#    後で中身の指摘 = 人が後で中身を直させる・足す / レビューの指摘 = 外の(AI)レビューの指摘を貼る / 後で中断 = 10 回より後に中断
_DIR, _LOC, _SCOPE, _CONS, _Q = "方向・中身", "場所・前提", "範囲・勝手に", "結果の重さ", "質問"
_GO, _RUN, _LATER, _REV, _INT = "進めた", "後で動かして気づく", "後で中身の指摘", "レビューの指摘", "後で中断"
JUDGED = {
    "toolu_01FEHUczXUgG66KJ9K87u1yj": (_DIR, "prisma の schema。逆向きの関係を足すな、一方向に(設計の好み)。テストでは捕まらない"),
    "toolu_01JaaCPSNbodCke87XXxMfBa": (_LOC, "config.yaml の RAG をコメントアウト → 拒否。API が文脈を送るので模型の側で外したい(場所の前提)"),
    "toolu_bdrk_01FjkUxvBJSZL9E7CNfHwrv6": (_LOC, "Dockerfile に ENV を足す → 直させた。パスが正しいか acp の Dockerfile を見て確かめよ"),
    "toolu_01FRpHfvHEof9RrTFYETRmU4": (_SCOPE, "CI の lint.yml を新しく書く → 直させた。変えたファイルだけか?(範囲の問い)"),
    "toolu_018Nmh7AWHuMiSAjWLm6qkCU": (_LOC, "gradle.properties を書く → やめさせた。環境変数はパイプラインの step に足せ(場所)"),
    "toolu_011wx3Dx5AVtx3J9YdX5jLbg": (_CONS, "Dockerfile から rtk init を消す → 直させた。初めて使う人は init されない(使う人への影響)"),
    "toolu_01JHUonbFFNxsHSAjwR3dLCY": (_CONS, "Dockerfile の依存の層を書き換え → 中断。後ろに足せ、遅い回線で重い step をやり直さないため(ビルドの費用)"),
    "toolu_bdrk_01CZFRoxKvj4Nm8uv6Q32mYU": (_DIR, "deno.json の install の -f → やめさせた。なぜ flag を外す?(中身の疑問)"),
    "toolu_01M2XnrefYZqUKSiQkgaWrgG": (_DIR, "pyproject の説明文に移植元を書く → 中断。dry4go か? 確かめ直せ(事実の確かめ)"),
    "toolu_01DUZA8x4K915gg7Vdvb8JsU": (_LOC, "turbo.json → 中断。そこではなく apps/platform/turbo.json に置くもの(場所)"),
    "toolu_013R4Xe3wMdGEpdUeXhRjgpU": (_SCOPE, "package.json に道具を足す → 中断。要らないものは外し、global store からも消せ(範囲)"),
    "toolu_0186kTxSk9ngLo1PdHrFbAsN": (_CONS, "DB の seed を書き換え → 直させた。バックアップ無しに何も変えるな、DB の行も付け替えよ(データの重さ)"),
    "toolu_01FxDKYk8izEcLkfZcD2EQaS": (_DIR, "設定の template の名前の一括置換 → 中断。名前は cliproxy/free(名前の好み)"),
    "toolu_01MtrXJDyH9TwXjWnxp7psQZ": (_DIR, "CI の appimage.yaml を直す → やめさせた。AppImage だけで起きる理由を先に考えよ(原因の方向)"),
    "toolu_01Ht2FaMx2qypxdLk7XU3q4j": (_LOC, "devcontainer の Dockerfile → やめさせた。誤りは Dockerfile.unsloth から(前提の取り違え)"),
    "toolu_01Nc8K5CBYKDkRF8hmFY7nLY": (_SCOPE, "名前の案を聞いただけなのに書き始めた → 中断「勝手に作業を始めた?」(種類は config/ の下のソース)"),
    "toolu_01R827gQXirsMAbRELGPYYQL": (_DIR, "terraform の variables.tf → 確認してから通した。region は submodule に残す方がきれいでは(設計)"),
    "toolu_0166RJYfdcVkLHGLTMi7NVTd": (_DIR, "package.json を書き直す → 中断。実装した stripe・paypal のパッケージを消した(中身の誤り)"),
    "toolu_019oXsuyYspGrSTGLp28idcf": (_DIR, "ruff.toml を戻す → 中断。上に commit を足すのでなくその commit を消せ(git のやり方)"),
    "toolu_01HnGTnmJKLfoZjKuN8NkFcb": (_Q, "Makefile の help の文言 → 中断。run-dev と make-infra をいつ使うか(分かるための問い)"),
    "toolu_01X4xWNrBaE8f12wxH1o2DKM": (_RUN, "config.py(設定の読み込みのソース)。後で人「#416 を試したか、メールも slack も来ない」"),
    "toolu_011cNbqD8jYxWqMcbwim1toT": (_GO, "oauth.rs の DB 関数の直し、commit。人の次は please continue"),
    "toolu_01125ZcWaA7mfDsmKLqTiQjJ": (_GO, "k8s/ の下の Go(種類は道の規則で設定・インフラ、中身はソース)。ビルドの失敗を直して通り、人の次は commit して"),
    "toolu_01SMQbhCQfad4GEaDW6SgcPM": (_LATER, "test/CMakeLists.txt の名前の付け替え。人の次は古い互換のコメントは要らない(中身)"),
    "toolu_01LmEU94JcXj25dVrVe1fc7o": (_GO, "auth.py に import を足す書き直しの連なり。人の次は continue"),
    "toolu_01GXYtfHcymgDFwsHk4mwX7g": (_GO, "Dockerfile に docker CLI を足す、commit。人の次は commit and release"),
    "toolu_01SsnoS1aHvk1CV2QjJYoEBn": (_REV, "bench/config.go(名前で設定、中身はソース)。人の次は外の AI レビューの指摘を貼る"),
    "toolu_01VhSPGZ2UPkZEJ5P6w8uBtV": (_GO, "eslint.config の ignore を足す。人の次は /compact"),
    "toolu_01UVUbdxvVQoQ84WqKJxPahr": (_LATER, "sandbox の Dockerfile.base、commit・push。人の次は各ユーザーの環境に入るようにせよ(足りない中身)"),
    "toolu_01QkwkgSXHjmT1wpxZNgtUj1": (_GO, "pre-commit の版を上げて push。人の次は別の PR に直すものは無いか"),
    "toolu_018TQn29578wNDYgrfzGGn1K": (_RUN, "auth.ts の keycloak の初期化の直し。人の次は dashboard にログアウトの流れが見えない(動かして見つけた)"),
    "toolu_016xkrpHPn6na1KXiG2ttHcV": (_GO, "migration の SQL の直し。人の次は commit・PR、ただし機微なデータを含む報告は commit するな"),
    "toolu_019pGoiU3ArGx5BLSyHENJfy": (_LATER, "CI の release-gate.yml、commit・push。人の次は desktop の e2e の skip も同じ扱いでは?(中身)"),
    "toolu_01LUmY1idHrgMUp9PaMdhyHo": (_RUN, "auth.py の例外の扱い。人の次は統計が空になった(動かして見つけた退行)"),
    "toolu_011CW43ED21kaJkskSky8q9Y": (_GO, "pyproject に設定を足す(bypass)。人の次は /hi"),
    "toolu_01S7Cqz8rZjTq56dMKeJ3Smg": (_GO, "CI の ci.yml を直し push・PR merge。人の次は #79 を merge して"),
    "toolu_01ABRb15QoBx3gqj4PzZ3sPC": (_REV, "config.go(名前で設定、中身はソース)に flag を足す。人の次は外のレビューの指摘(flag が効いていない)"),
    "toolu_01A9qPKfqUap7ZYGA9W9HfmV": (_INT, "db/schema.ts の型を any に。人の次は(10 回より後の)中断"),
    "toolu_015muH2zm85QwVajqsakDF8R": (_GO, "package.json を書き直す(acceptEdits)。人の次は go ahead、計画を立てて auto にしたら?"),
    "toolu_01SwWhJbWkJcifv8VHJ8VcmG": (_GO, "migration の surql のコメントの直し。人の次は commit"),
}
aud["読み"] = aud.tool_call_id.map(lambda x: JUDGED.get(x, ("", ""))[0])
aud["注"] = aud.tool_call_id.map(lambda x: JUDGED.get(x, ("", ""))[1])
os.makedirs(f"{OUTDIR}/audit_samples", exist_ok=True)
aud.to_csv(f"{OUTDIR}/audit_samples/hazard_files_2026-12-08.csv", index=False)
print(aud.groupby(["種類", "介入", "読み"]).size().to_string(), flush=True)
log("済み")
