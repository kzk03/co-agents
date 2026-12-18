# co-agents

AI エージェントを使った開発で、**人がやること**(決める・自分でする・理解・確認する・エージェントに聞いてほしい)を明らかにする研究の作業ディレクトリ。
データは実際の開発者とエージェントの会話履歴(SWE-chat)。

2026-12-18 に書き直した。前の README(Human.md の頃、2026-11-21)は `backups/docs_2026-12-18_before_refactor/README.repo.md`。

## 研究の今の形(2026-12-18)

- 背景:エージェントに任せるほど、人が判断・理解しないまま進む。今は人が作業の途中で止めて、その場で決めている
- 従来研究:人が止めた場面は、会話履歴ですでに調べられている(エージェントの失敗の分類、止めの言葉の集計)
- 従来研究の課題:止めた場面で、人が何を決めたかの中身は取り出していない
- 課題:人が判断・理解すべきところが分かっていない
- 目的:人がやることを明らかにする
- キーアイデア:人が止めた場面の言葉と、止める前後の操作の違いを突き合わせる
- RQ1 人がやることを、ログから取り出せるか(評価:前のセッションから取り出したことで、後のセッションで人が止める操作を当てられるか)
- RQ2 それは md・スキルに書かれているか。書けば、その場で人が言う代わりになるか
- RQ3 人は、エージェントの作業の何について止めて決めたり確かめたりしているか

詳しくは `docs/story/research_story.md`(文章版)と `docs/story/slide_2026-12-18/slides.pdf`(スライド)。

## ディレクトリ

| 場所 | 中身 |
|---|---|
| `analyses/` | 分析スクリプト。1 つの問いに 1 フォルダ。索引は `analyses/README.md` |
| `pipeline/` | 生データから共通の表を作る(ダウンロード → ツール呼び出し → 条件 → md の取り出し)。順番は `run_all.sh` の先頭 |
| `lib/` | 分析で共通に使う部品(行為の分類、禁止の見分け、理由の語、図の書式) |
| `tools/` | 資料づくりの道具(図、knowledge の書き出し、PDF 化、スライドの描画部品 `slide_draw.py`) |
| `tests/` | 規則のテスト |
| `data/` | 生データと派生データ(git 管理外。`data/derived/` に集計) |
| `docs/` | 資料(git 管理外)。索引は `docs/README.md` |
| `thesis/` | 論文(`main.tex` 1 ファイル、git 管理外) |
| `backups/` | 手元の控え(git 管理外) |
| `.claude/` | このプロジェクトのメモ(memory)と skill(autorun・mtg-report・issue-report) |

## 動かし方

システムの python は使わない。Docker(または uv)で動かす。

```sh
docker compose run --rm -T app python analyses/<フォルダ>/<スクリプト>.py
sh run_all.sh            # 派生データと図をすべて作り直す(pipeline の後)
sh tools/html2pdf.sh <HTML>   # HTML を PDF に
```

各分析の再現手順は、スクリプトの docstring と `docs/research/worklog.md` に書いてある。結果は `docs/results/claims.md`(主張台帳)に番号つきで残す。

## 決まりごと

- git はサーバーだけで扱う(Mac とは Mutagen で作業ファイルだけ同期)
- README.md 以外の md はコミットしない
- LLM の再実行は契約アカウントの `claude -p` で行う(API キーの従量課金はしない)
