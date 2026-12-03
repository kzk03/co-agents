"""読み込まれた中身(CLAUDE.md・メモリ・指示)に、ある言及への「禁止」が書いてあるかの判定(FFF3〜6 で共通、2026-12-02 改訂)。

最初の判定(言及の前 120 字・後 60 字に打ち消しの語)は、「never commit .env; commit messages end with Co-Authored-By」のように
別の文の打ち消しを拾い、表記を求める規則まで禁止と数えていた。改訂後は、打ち消しが言及に直接かかるものだけ:
  英語: 言及の直前 40 字以内に打ち消しの語があり、その間に文の区切り(. ; 改行 ・ 箇条の記号)が無い
  日本語・中国語: 言及の直後 25 字以内に打ち消しの語があり、その間に文の区切りが無い
"""
import re

NEG_BEFORE = re.compile(r"(?i)\b(no|not|never|don'?t|do not|without|omit|remove|exclude|avoid|skip|strip|drop|disable|nor)\b[^.;\n•]{0,40}$")
NEG_AFTER = re.compile(r"^[^。.;\n]{0,25}(いらない|不要|しない|入れない|禁止|含めない|付けない|つけない|書かない|使わない|不需要|不要|禁止|去掉|删除)")


def banned(text, say):
    # JSON に埋まった改行(\\n)を戻し、箇条・空行でない折り返しの改行は空白にする
    text = re.sub(r"\n(?![\n\-\*\d#])", " ", text.replace("\\n", "\n"))
    sr = re.compile(say) if isinstance(say, str) else say
    for m in sr.finditer(text):
        if NEG_BEFORE.search(text[max(0, m.start() - 60): m.start()]) or NEG_AFTER.search(text[m.end(): m.end() + 30]):
            return True
    return False
