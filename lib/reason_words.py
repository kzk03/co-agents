"""止めた理由の文を中身ごとに分ける決まった語の一覧(2026-12-02 に固定)。analyses/reasons/reason_types.py と analyses/interrupts/ で共通に使う。"""
import re

TYPES = {
    "先に別の作業": r"\b(test|tests|lint|build|typecheck|check|verify|review|first|before)\b|先に|まず|テスト|確認して|チェック",
    "対象の指定": r"\b(only|also|include|exclude|this file|these files|that file|those files|the other file|all files)\b|ファイル|だけ|も含め|以外",
    "場所の指定": r"\b(branch|main|master|origin|remote|repo|repository|worktree|directory|folder|path)\b|ブランチ|リポジトリ|ワークツリー|ディレクトリ|フォルダ",
    "文面の指定": r"\b(message|title|description|wording|co-?author|changelog|commit msg)\b|メッセージ|タイトル|説明文|文言",
    "やり方の指定": r"\b(use|using|instead|rather|via|don'?t use|switch to)\b|代わり|ではなく|じゃなく|使って|使う",
    "不要": r"\b(already|no need|not needed|unnecessary|skip|don'?t need|not necessary|redundant)\b|不要|いらない|必要ない|もう(ある|できて)",
    "待って・自分で": r"\b(wait|hold|later|not yet|myself|i'?ll do|let me|i will|i'?ll handle|pause)\b|待って|まって|後で|あとで|自分で|まだ",
    "誤りの指摘": r"\b(wrong|broken|doesn'?t work|not working|bug|incorrect|mistake|error|failed|fails)\b|違う|おかしい|間違|動かない|エラー",
    "質問": r"[?？]|\b(why|what|how|which|where|is it|are you|did you)\b|なぜ|なんで|どうして|ですか",
    "続けて": r"^\W*(continue|proceed|go ahead|go on|ok|okay|yes|keep going|carry on|resume|続けて|進めて|はい|ok)\W*$",
}
RX = {k: re.compile(v, re.I) for k, v in TYPES.items()}

# ---- 2026-12-03 改訂(JJJ1): 先に別の作業・対象の指定・場所の指定 を、語が操作に直接かかる形にした ----
# 元の判定(例を読むと 先に 5/10、場所 4/10、対象 2/10 しか当たらなかった)は TYPES_V1 に残す。改訂後は 先に・場所 が 8 割前後。
TYPES_V1 = dict(TYPES)
TYPES["先に別の作業"] = (r"\b(test|run|build|lint|check|verify|review|plan|ask|show|discuss|confirm|try|read|look at|explain)\b[^.?!\n]{0,40}\b(first|before)\b"
                     r"|\bbefore (you |we |i |doing |that |this |any )?(commit|push|merg|deploy|continu|proceed|go|run|start|implement|chang|mak|writ|do)"
                     r"|\b(first|please first|let'?s first)[, ]+(run|test|check|verify|review|make|create|build|fix|ask|show|read|look|plan|update|confirm)\b"
                     r"|\blet me (test|review|check|see|look|verify|try)\b"
                     r"|先に[^。]{0,15}(して|やって|確認|テスト|見せ|聞)|まず[^。]{0,15}(して|やって|確認|テスト|見せ|聞)|(確認|テスト)してから")
TYPES["対象の指定"] = (r"\b(this|that|these|those|the other|all) files?\b|\bonly (change|edit|modify|touch|update|commit|add|fix) (the |this |these )?[\w./-]+"
                   r"|\b(don'?t|do not|not) (touch|change|modify|edit|delete|remove) (the |this |that |any )?[\w./-]+\.\w{1,5}\b"
                   r"|\b(include|exclude)\b[^.\n]{0,25}\b(files?|folders?|directory|dir)\b|\bleave [^.\n]{0,30}\bout\b"
                   r"|ファイル(だけ|のみ|以外)|だけ(を)?(直|変|編集|コミット|触)|以外(は|を)?(触|変|編集)")
TYPES["場所の指定"] = (r"\b(on|in|to|from|into|onto|against) (the |a |this |that |our |my |new )?(\w+ )?(branch|main|master|worktree|remote|fork)\b"
                   r"|\b(branch|worktree) (named|called)\b|\b(in|into|under|inside) (the )?[`'\"]?[\w./-]+/[`'\"]? ?(directory|folder|dir)?\b"
                   r"|\b(wrong|different|other|another|separate|new) (branch|repo|repository|directory|folder|worktree)\b"
                   r"|ブランチ(で|に|へ|を切)|ディレクトリ(で|に|へ)|フォルダ(で|に|へ)|リポジトリ(で|に|へ)")
RX = {k: re.compile(v, re.I) for k, v in TYPES.items()}
