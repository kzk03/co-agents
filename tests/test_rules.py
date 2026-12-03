"""中心の規則の確認用テスト(決まった入力に決まった答えが返るか)。
実行: docker compose run --rm -T app python tests/test_rules.py
"""
import re
import sys

sys.path.insert(0, "lib")
sys.path.insert(0, "analyses/ask")
from actions import classify_command  # noqa: E402
from fine_keys import cmd_key, file_key  # noqa: E402
from _tight import tight  # noqa: E402

CASES = [
    (classify_command, "git add -A && git commit -m 'fix: x'", "git_commit"),
    (classify_command, "git push -u origin feat/x", "git_push"),
    (classify_command, "gh pr create --title 'x' --body 'y'", "gh_pr_create"),
    (classify_command, "rm -rf build/", "delete"),
    (classify_command, "npm install lodash", "pkg_install"),
    (classify_command, "pnpm run test", "test_build"),
    (classify_command, "cat README.md | head", "read_only"),
    (classify_command, "echo 'git push' > notes.txt", "read_only"),  # 引用符の中の語は見ない
    (cmd_key, "cd x && npm run test", "npm"),
    (cmd_key, "cd 'a b' && python3 -m pytest", "python3"),
    (cmd_key, "FOO=1 sudo docker ps", "docker"),
    (file_key, "/repo/tests/test_api.py", "テスト"),
    (file_key, "/repo/CLAUDE.md", "エージェントの設定"),
    (file_key, "/repo/.github/workflows/ci.yml", "CI・git"),
    (file_key, "/repo/package.json", "設定"),
    (file_key, "/repo/docs/guide.md", "ドキュメント"),
    (file_key, "/repo/src/app.ts", "ソース.ts"),
]
TIGHT = [("git_push", "please commit but do not push", True), ("git_push", "Do not call push_update", False),
         ("git_commit", "answer me before committing", False),  # 取りこぼし(answer me は拾わない)を記録しておく
         ("git_commit", "never commit .env files", True),
         ("git_commit", "コミットはまだしないで", True)]
bad = 0
for f, x, want in CASES:
    got = f(x)
    if got != want:
        bad += 1
        print(f"NG {f.__name__}({x!r}) = {got!r}(期待 {want!r})")
for act, text, want in TIGHT:
    got = bool(tight(act).search(text))
    if got != want:
        bad += 1
        print(f"NG tight({act}) {text!r} = {got}(期待 {want})")
print("すべて通った" if bad == 0 else f"{bad} 件ちがう")
