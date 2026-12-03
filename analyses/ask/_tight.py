"""prior_prohibition.py の厳しい判定: 禁止・確認の言い回しが、行為の動詞に直接かかっているときだけ(2026-12-02 に固定)"""
import re

VERB = {"git_commit": r"commit(s|ting)?|コミット", "git_push": r"(force[- ]?)?push(es|ing)?|プッシュ",
        "gh_pr_create": r"(open|create|make|raise)\s+(a\s+|the\s+)?(pr|pull request)s?|PR|プルリク",
        "gh_pr_merge": r"merg(e|es|ing)|マージ", "git_merge": r"merg(e|es|ing)|マージ", "deploy": r"deploy(s|ing)?|デプロイ",
        "publish": r"publish(es|ing)?|release|リリース|公開", "delete": r"delet(e|es|ing)|remov(e|es|ing)|rm -rf|削除",
        "pkg_install": r"install(s|ing)?|add (a |new )?(dependenc(y|ies)|packages?)|インストール|依存を追加"}


def tight(act):
    v = VERB[act]
    return re.compile(
        rf"(?i)\b(don'?t|do not|never|must not|should not|no)\s+(\w+\s+){{0,2}}?({v})\b"
        rf"|\b(ask|check with|confirm with)\s+(me|the user|first)\b[^.\n]{{0,40}}\b(before|prior to)\b[^.\n]{{0,20}}({v})"
        rf"|\b(before|prior to)\s+(you\s+)?({v})\b[^.\n]{{0,40}}\b(ask|check with|confirm|get (my )?approval)\b"
        rf"|\b({v})\b[^.\n]{{0,30}}\b(without|unless)\s+(asking|my|explicit|the user|approval|permission|i)\b"
        rf"|({v})[^。\n]{{0,15}}(しないで|するな|禁止|はまだ|は待って|しなくていい|前に(聞|確認))"
        rf"|勝手に[^。\n]{{0,10}}({v})")
