# analyses の索引(2026-12-18)

1 つの問いに 1 フォルダ。フォルダは動かさない(worklog・主張台帳の再現手順がパスで指しているため)。
詳しいことは各スクリプトの docstring、`docs/research/worklog.md`、`docs/results/claims.md`(主張番号)を見る。
動かし方:`docker compose run --rm -T app python analyses/<フォルダ>/<スクリプト>.py`

分けは目安(フォルダの最後のスクリプトの日付と docstring から付けた)。

## 今の筋(2026-12-13〜):止めた場面の言葉 × 前後の操作の違い

### RQ1 取り出し(手法)
| フォルダ | 中身 |
|---|---|
| `triples/` | 却下案・通った案・理由の組から判断を取り出す。突き合わせの最終版(却下の対 485) |
| `triples_spec/` | 対抗する方法(TF-IDF・埋め込み・ローカル LLM)と同じ指標で比べる |
| `triples_edit/` | 編集の対への広げ方、メモリに feedback が書かれた後の止め率 |
| `storyB_t1_*/` | トラック 1(12-15〜16):取りこぼし・誤りの型、中断への広げ方、フォーク、旧と新の使い分け |
| `words_alone/` | 言葉だけで中身が言える割合(100 件、Claude の暫定の分け) |
| `tuning_scope/` | 文脈を広げたときの確かめ |
| `rq1eval_parts/` | 前後の操作を部品に分ける段で、何も捨てない版 |

### RQ1 評価
| フォルダ | 中身 |
|---|---|
| `rq1eval_temporal/` | **主の評価**:前のセッションから書いたメモで、後のセッションで人が止める呼び出しを当てられるか |
| `rq1eval_verbal/` | 判断を言葉にしたメモ(答えを見ない書き手)を後で戻った場面に当てる(主張 279) |
| `rq1eval_rerun/` | 止めた当の場面での再実行(主張 262〜277)。リークがあるので上限・エージェントの従い方として扱う |
| `rq1eval_later/` | 後で旧に戻った場面の再実行と判定(主張 266〜270・278) |
| `rq1eval_restop/`・`rq1eval_debt/` | 下見(件数が足りず主張にしていない)、負債の印の棚卸し |

### RQ2 md・スキル
| フォルダ | 中身 |
|---|---|
| `storyB_t2_*/` | トラック 2(12-15):止めた時点の md、読み込まれる範囲、規則が足された後、置き場所ごとの割合、SATD |
| `mdcontent/` | md・スキルの中身と、配られたものの写しかどうか(埋め込みの類似度) |
| `mdstop/` | 人がその場に居ても大半は通す、md の規則と止めの関係(12-11) |
| `decision/` | 言葉で言った規則の持続、同じセッション/後のセッション(12-11〜12) |

### RQ3 何について
| フォルダ | 中身 |
|---|---|
| `repo_groups/` | git の操作を指した判断の向きが人どうしでそろうか |
| `replay_check/` | 止める直前のリポジトリの状態を作り直せるかの下調べ |

## 事前分析(2026-12-01〜12-12):止め方・聞き方・後の結果の集計

| 主題 | フォルダ |
|---|---|
| 止めた場面のラベルと記述 | `labels/`・`by_action/`・`followthrough/`・`interrupts/`・`sensitivity/`・`reasons/`・`taxonomy/` |
| エージェントが聞いた場面 | `ask/`・`plans/` |
| 繰り返し・持ち越し | `repeat/`・`deterrence/`・`trends/`・`cost/` |
| 確認画面・モード・hook | `settings/`・`causal/`・`autoswitch/`・`hooks/`・`compaction/`・`generalize/`・`parallel/` |
| 規則と md の効き | `rules/`・`mdcoverage/`・`mdrecall/` |
| 後の結果(負債・CI・取り消し) | `outcome/`・`outcome_validation/`・`interaction/`・`hazard/`・`understanding/`・`undo/`・`code/`・`codequality/`・`files/`・`repocmp/`・`context/` |
| 確かめ(複製して条件を変える) | `validation/` |
| 12-02 の旧 RQ1〜3 | `rq1/`・`rq2/`・`rq3/` |
| 論文の図 | `viz/` |

## 当分やらない・前の方向

| 何 | フォルダ |
|---|---|
| AIDev(PR の場)。2026-12-11 から当分やらない | `aidev/`・`merge/` |
| Human.md の頃(〜12-11)。出力は `docs/archive/humanmd/` | `humanmd/`・`method/`・`pre_analysis/`・`carry/`・`mdgeneral/`・`mdmatch/` |
