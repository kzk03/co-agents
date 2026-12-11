# co-agents

AI に開発を任せるときの「判断」(誰が決めるか)の研究の作業ディレクトリ。

2026-11-21 に、それまでのコード、出力、データを削除し、パイロットからやり直している。方向は下の案で、教授と確認中。

## 1. 研究の方向(案)

### 題目

コーディングエージェントの対話ログから、人間に残す判断を定め、抽出する(Human.md の基準と生成)

### 背景

- AGENTS.md / CLAUDE.md のように、エージェントの振る舞いを自然言語で定めるファイル(定義ファイル)が広く使われている。
- エージェントに任せても、人間が判断すべき事項がある(承認、公開、削除、費用、リスクの許容など)。それを Human.md として別に管理する考え方がある。
- しかし、Human.md に**何を、どう書くべきか**の基準は無い。それを作る方法も無い。

### これまでに分かったこと(旧分析。LLM による判定で、人手の確認はない。見当としてだけ使う)

- 定義ファイルには、人間の判断が必要な記述がほとんど無い(規則の 1% 程度)。あっても「承認を得てから」「頼まれない限り commit しない」のように文面に明示されているので、定義ファイルから切り出すこと自体は難しくない。
- 人間の判断は、定義ファイルではなく対話の中に現れる。却下、中断、「commit はまだ」「先に自分で試させて」といった発話である。人が行為を止めた 23 件のうち、対応する規則が定義ファイルにあったのは 0 件だった。
- 人は「次から聞かずに済むよう CLAUDE.md に書いて」とも頼む(255 件)。ただし、書かれる中身はほぼ「エージェントが自分で守る規則」(委任)で、「以後も人間が決める」(留保)という形ではほとんど残らない。
- したがって、**抽出元は定義ファイルではなく対話ログ**にする。

### 目的

1. **定める**: Human.md に書くべき判断とは何か、どう書くかの基準を、実際の介入をもとに定める。
2. **抽出する**: 対話ログから、その基準に沿って判断を抽出し、Human.md を作る手法を作る。
3. **評価する**: 抽出の精度と、後の介入を先取りできるかを示す(評価はログの上で行い、ユーザー実験やアンケートはしない)。

```
対話ログ(却下・中断・訂正の指摘・「CLAUDE.md に書いて」)
   │
   ├─① 定める:人が実際に止めた・決めた・書かせた判断から、Human.md の型と書式を作る
   │
   ├─② 抽出する:①の基準に沿って、ログから判断を抜き出す
   │      ├─ 留保(以後も人間が決める)  → Human.md
   │      └─ 委任(決めた内容を任せる) → CLAUDE.md / AGENTS.md
   │
   └─③ 評価する:人手の正解との一致、後の介入や追記を先取りできるか
```

### リサーチクエスチョン

- **RQ1(定める)**: Human.md に書くべき判断とは何か。実際の介入から、型と書式を定める。
- **RQ2(抽出)**: 対話ログから、RQ1 の基準に沿った判断をどの程度の精度で抽出できるか。
- **RQ3(有用性)**: 抽出した Human.md は、その後のセッションでの介入や、人が後から定義ファイルに足した規則を、どれだけ先取りできるか。

### Human.md の 1 項目の書式(叩き台)

| 欄 | 内容 | 例 |
|---|---|---|
| 何を | 対象の行為 | commit、push |
| どんなときに | 条件 | 動作を確かめる前 |
| 誰が決めるか | 人に聞く / 任せる | 人に聞く |
| どう確認するか | 事前に承認 / 止まって報告 など | 実行前に承認を得る |
| 根拠 | 元になった対話 | セッション id と発話 |

書かないもの:
- エージェントだけで守れる手順(CLAUDE.md 側に書く)
- 毎回その場で決める内容の判断(事前に書けない)

### 評価の考え方

- **小規模な正解**: 著者 1 人が、対話ログの判断に注釈する(100〜200 件)。LLM の判定をこれと比べて検証し、時間をおいて自分で付け直してぶれも確かめる。
- **大規模な自動評価(時系列での分割)**: ある時点までのログから抽出し、それより後に人が実際に定義ファイルに足した規則や、後の却下・訂正の指摘にどれだけ当たるかを見る。草案の合成データの役割(大規模な評価)を、実データで置き換える。
- **再実行による評価はしない**: 当時のリポジトリの状態を再現できないため。

### 既存研究との差分

既存研究は「書かれた規則をエージェントが守れたか、効果があるか」を見ている。この研究は「誰が決めるか」を軸にし、人間に残す判断の基準を定めて抽出する。

| 研究 | 中身 | 見ていないもの |
|---|---|---|
| Tang ら「How Coding Agents Fail Their Users」(EMNLP 2026) | SWE-chat などの 20,574 セッションでの訂正の指摘から、エージェントのずれを分類。最多は明示的な規則の無視(38%) | その判断を人に残すべきだったか |
| Hedwig(CAIS 2026 デモ、arXiv 2605.11495) | 承認・却下の履歴から、行為ごとに確認するかを学習 | 書ける判断の基準。評価は合成の人物像のみ |
| TellOnce / TRACE(arXiv 2606.13174) | ユーザーの修正を規則や実行時の検査に変換する | 留保。すべてを委任として扱う |
| Personalized Skills(arXiv 2608.10319) | 開発者の履歴から SKILL.md を作り、再実行で評価 | 決定権 |
| Self-Improving Rules(arXiv 2607.13091) | 受け入れられたレビューを規則にして蓄積 | 誰が決める規則か |
| Agent READMEs(TOSEM 2026)など | 定義ファイルの中身の分類 | 実際の介入との照合 |

### データ

- **主**: SWE-chat(COLM 2026、Hugging Face `SALT-NLP/SWE-chat`、約 44GB)
  - 実際の開発者とエージェントの対話ログ。17,968 セッション、707 リポジトリ。約 7 割が Claude Code。
  - 作業中の承認、却下、中断が見える唯一の公開データ。
  - ほぼ個人開発で、1 つのリポジトリ(`entireio/cli`)に介入の 28% が集中している。
- **補助**: AIDev(MSR 2026、Hugging Face `hao-li/AIDev`)
  - エージェントが作った PR。チームのリポジトリの定義ファイルと比べるために使う。

### 今の到達点(2026-12-02 夜)

- 主な結果と、確かめの強さ: `docs/results/claims.md`(主張の台帳)
- 分析ごとの数字: `docs/results/results_2026-12-03.md`
- 研究の筋のメモ(内部用): `docs/story/doc/story_2026-12-02.md`
- 作業の経緯: `docs/research/worklog.md`
- 要点: 止めることは「やるな」より「直せ・方向を変えろ」の合図で、止めたままにするのは 6%。前もって書ける「人に残す判断」は少ない。一方、同じ人は同じもの(とくにプログラム単位)を繰り返し止め、それは次のセッションにも定義ファイルにも持ち越されない(書き残しても止める率は下がらない)。

## 2. やり直すときの注意

- 定義ファイルは、セッション当時の版で照合する。いまの版とは 7 割で違う。版は GitHub のコミット履歴から復元できる。
- `entireio/cli` を除いた値を必ず併記する。
- 正規表現や単語の一致による分類と照合は誤りが多い。最終的な判定は人が確かめる。
- 正解は著者 1 人の目視で作る(2 人目の注釈者は置かない)。LLM どうしの一致では足りないので、必ず人の判定と比べる。主な主張は、人の判定ではなく後の行動(後の拒否、定義ファイルへの追記)で測る。

## 3. 最初のパイロット

1. SWE-chat を取り直し、定義ファイルのあるリポジトリから 30 セッションほどを抜き出す。
2. 人が読み、人間の判断が現れた場面に印を付ける。
   - Human.md に書くべきか
   - 留保か委任か
   - 何についての判断か
   - 書くならどう書くか
3. 次のことを確かめる。
   - 判断の定義と注釈の手順が成り立つか
   - 1 セッションあたり何件あるか
   - 書式の叩き台で書けるか
4. その結果で、RQ1 の基準と評価の設計を確定する。

## 4. 構成

```
co-agents/
├── pipeline/                 # 共通の表を作る(data/derived/ に出力)
├── analyses/
│   ├── pre_analysis/         # 事前分析(中間発表の事前分析 1〜3・課題 2 の図)
│   ├── followthrough/        # 聞いた・止められた行為が、その後に行われたか(重い行為だけの最初の版)
│   ├── labels/               # 止めた場面のラベル(やめさせた / 直させた / 確認してから通した)、Codex 版
│   ├── ask/                  # エージェントが自分から聞いた場面、返事と中身、前もっての禁止
│   ├── rq1/  rq2/  rq3/       # 行為ごとの比較、止めた時点の手がかり、先取り
│   ├── context/              # 開発人数・プロジェクトの年齢・利用期間
│   ├── rules/                # 定義ファイルに後から足された規則の抜き出し
│   ├── code/                 # 直させた場面で何を変えたか、コミットとの結び付け
│   ├── sensitivity/          # ラベルの作り方を変えた感度分析
│   └── viz/                  # 報告用の図
├── tools/                    # show_session.py(セッションを読める Markdown に)、export_chat.py(チャットの記録)
├── lib/                      # 共通部品(行為の分類 actions.py、md2pdf.py)
├── data/                     # 生データと中間の表(サーバーのみ、git 管理外)
│   ├── swe-chat/  repos/  derived/
└── docs/                     # メモ(git 管理外)
    ├── research/             # 研究の案・壁打ちの記録・タスク
    ├── results/              # 結果のメモ
    ├── papers/  figs/  slides/  inspection/  pilot/
```

## 5. 実行

すべての分析を順に作り直すときは `sh run_all.sh`(pipeline の後)。規則の確認は `docker compose run --rm -T app python tests/test_rules.py`。

サーバー(`/mnt/data1/kazuki-h/co-agents`)で、リポジトリの直下から Docker で動かす。

```sh
docker compose run --rm -T app python <スクリプト>
```

図を描くもの(`figures.py`・`signals_figures.py`)は、matplotlib の設定の置き場として `-e MPLCONFIGDIR=/tmp/mpl` を付ける。日本語フォントは `matplotlib-fontja` で入る。

### pipeline の実行順

上から順に動かす。後のものは前の出力を読む。

| 順 | スクリプト | 出力(data/derived/) |
|---|---|---|
| 1 | `pipeline/download.py` | `data/swe-chat/`(SWE-chat 本体) |
| 2 | `pipeline/clone_repos.py` | `data/repos/`(全リポジトリ) |
| 3 | `pipeline/defs_at_session.py` | `session_defs.parquet`(セッション時点の定義ファイル) |
| 4 | `pipeline/settings_at_session.py` | `session_settings.parquet`(権限設定) |
| 5 | `pipeline/tool_calls.py` | `tool_calls.parquet`(1 呼び出し 1 行、行為の分類と拒否・中断) |
| 6 | `pipeline/permission_mode.py` | `tool_calls_mode.parquet`(＋権限モード) |
| 7 | `pipeline/conditions.py` | `tool_calls_cond.parquet`(＋条件。分析はほぼこれを読む) |

### 分析

| スクリプト | 中身 |
|---|---|
| `analyses/pre_analysis/signals_overview.py` → `signals_figures.py` | 人の判断の信号がどれだけ・どこに出るか(課題 2 の図) |
| `analyses/pre_analysis/two_agents.py` | Claude Code と Codex の比較 |
| `analyses/pre_analysis/population_model.py` → `figures.py` | 行為・条件ごとの止められやすさ(事前分析 1・2 の図) |
| `analyses/pre_analysis/common_rules.py` | 共通の規則を前半で作り後半で当てる(事前分析 3) |
| `analyses/followthrough/followthrough.py` | 聞いた・止められた行為が、その後に行われたか(本分析 1) |
| `analyses/labels/veto_labels.py` | 止めた場面すべてに、止めた後の会話 3 往復の行動からラベル(`veto_labels.parquet`)。下の多くはこれを読む |
| `analyses/labels/split_stop.py` | やめさせた を、別の作業に移った / 質問で返した / 何もせず止まった に分ける |
| `analyses/labels/codex_labels.py` | Codex の中断に同じ規則でラベル |
| `analyses/ask/ask_2x2.py` | エージェントが自分から聞いた場面と、聞かずに実行した場面(`ask_units.parquet`) |
| `analyses/ask/ask_content.py`、`prior_prohibition.py`、`ask_policy_eval.py` | 問いの中身、前もっての禁止、聞く基準の評価 |
| `analyses/rq1/rq1.py`、`analyses/viz_summary.py` | 行為ごとの止められる率と、止めた後の内訳 |
| `analyses/rq2/rq2.py` | 止めた時点の手がかりで、やめさせた / 直させた を当てる |
| `analyses/rq3/rq3_interventions.py`、`rq3_rules.py` | 前の期間で作った基準で、後の期間の介入・後で足された規則を当てる |
| `analyses/context/project_context.py` | 開発人数・プロジェクトの年齢・利用期間 |
| `analyses/rules/def_rules.py` | 定義ファイルに後から足された「するな」「人に聞け」の規則(`def_rules.parquet`) |
| `analyses/code/change_diff.py` | 直させた場面で何を変えたか、コミットとの結び付け |
| `analyses/sensitivity/sens_labels.py` | ラベルの作り方を 24 通りに変えた感度分析 |
| `analyses/viz/fig_freq_meaning.py` | MTG 報告の図 |
| `analyses/labels/split_mix.py` | 止めた後の 4 区分(止めたまま / 別の作業に変えさせた / 確認してから通した / 直させた)の行為ごとの内訳 |
| `analyses/sensitivity/skew.py`、`sens_split.py`、`by_model_check.py` | 人・セッションの偏り、見る範囲(会話の往復数)、モデルの違いでの確かめ |
| `analyses/reasons/reason_types.py` | 止めた理由の文を決まった語で中身ごとに分ける(語の一覧は `lib/reason_words.py`) |
| `analyses/trends/trends.py`、`position.py`、`tenure.py`、`by_model.py` | 月ごと・セッションの中の位置・利用期間・モデルごとの変化 |
| `analyses/interrupts/turn_interrupts.py` | ターンの途中の中断(直前の行為、直後の発話) |
| `analyses/repeat/repeat_veto.py` ほか | 同じ人が同じ行為を別のセッションでまた止めるか(繰り返し)と、その確かめ(層・モデル・id を補った人を除く)、間隔、中身、コマンドの特徴、聞く割合の持ち越し、聞きすぎの持ち越し |
| `analyses/humanmd/draft_humanmd.py`、`draft_humanmd_filtered.py`、`decision_types.py`、`decision_talk.py`、`human_lines_within.py` | Human.md の試作、決定権に触れる止め方の型、人が自分で書く行 |
| `analyses/cost/stop_cost.py` | 止めることの手間(再開までの時間・書いた文字数) |
| `tools/show_session.py`、`tools/export_chat.py` | セッションを Markdown で読む、チャットの記録の書き出し |

結果の数字のまとめは `docs/results/results_2026-12-03.md`、作業の経緯は `docs/research/worklog.md`。
