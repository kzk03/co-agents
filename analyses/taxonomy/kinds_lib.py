"""NNN1 の共通部品: 人の判断の 3 つの種類を文(行・発話)から語の一致で分ける判定。
decision_kinds.py と allocation_enforcement.py の両方から使う(このファイル単体では何も出力しない)。

種類(1 つの文は 1 つの種類だけ。優先の順: b_delegate → b_keep → c → a → none):
  b_keep     割り振り・人に残す : 行為や判断を「人がやる・人の許可まで待つ」と前もって決めた文。
                                 重い行為(commit / push / merge / PR / deploy / publish / release / delete)に触れるものを heavy として別に数える
  b_delegate 割り振り・任せる   : 逆向き。「聞かずに commit・push してよい」「確認はいらない」「commit したら自動で push」
  c          場面ごとの判断     : 今やってよいか・もう済んだか・要るか(待って / まだ / 先に見せて / 要らない / それは何のため? / 自分でやる)
  a          やり方の規則・指示 : どうやるか(〜を使う / 〜しない / こう直す)。上の 3 つに当たらない指示の文
  none       どれでもない       : 説明・見出し・コマンド・事実の記述・貼り付け・中身の無い返事など
  (参考)c_go は「続けて / 進めて / OK」だけの再開の合図。c とは別に数え、主な表では none に入れる。

出どころの形による違い:
  定義ファイル・メモリの行(kind='file'): すべて前もって書かれた文なので c は付けない(当たり得るのは a / b / none)。
    条件の無い「Do NOT push」「Never commit or push」「コミットしない」も b_keep。ただし禁止の後に対象・場面が続くもの
    (「.env を commit しない」「main に push しない」「Never push E2E fixes blind」「差分がある状態でリリースしない」)は a。
  人の発話(kind='msg'、止めた理由・中断の後・計画の拒否): 「今後」「いつも」「never」「unless / without + 許可の語」がある時だけ b。
    条件の無い「まだ PR を開かないで」「自分で commit する」はその場の判断なので c。
方向の誤りを避ける工夫(1 回目の判定の例を読んで直したもの):
  - 「without asking」「確認せずに」「auto-commit」は、同じ節の前に never / don't / no が無い時だけ b_delegate
    (1 回目は「No auto-commit, always confirm first」を b_delegate にしていた → b_keep に直した)。
  - 「Don't ask (the user) for permission」は b_delegate(「ask the user before」より先に見る)。
  - 「Do not use emojis in commit messages unless explicitly requested」: commit message・push notification などの名詞は行為として扱わない。
  - 「CI が通ることを確認してからマージする」: 人の確認ではないので b_keep にしない(「聞いてから」「ユーザーに確認してから」だけ)。
  - 「auto-merge tends to」「There is NO auto-deploy」「work without it」「Returns immediately without waiting」: 名詞・説明なので b_delegate にしない。
  - 発話の c: 「wait i meant X」「Wait, on upstream」のように wait の後が訂正のものは a。「stop」「later」は単独では使わない。
  - 「Never commit without running lint」「Never push without verifying」「Never commit or push directly to main」「NEVER amend or force push unless requested」
    「cars never push」(サブエージェントの役割)は a(やり方・対象の規則)。unless / without / until の後に人の許可の語があるときだけ b_keep。
  - 「Commits do not need explicit permission」「Don't wait for the user to tell you」は b_delegate(1 回目は b_keep にしていた)。
  - 定義ファイルの a: 1 回目は「name:」「See ...」「表の行」や説明の文まで a にしていた(読んだ 20 行で 6 行しか規則でなかった)ので、
    命令形で始まる行・must/should の規則・always/never + 動詞 の行だけにし、name: / Related: / See / 表の行 / Why: / 日付で始まる行は none にした。
"""
import re

I = re.I
# 重い行為(割り振りの対象)。commit message・push notification・pre-push hook などの名詞は除く
_NOUN_AFTER = r"(?!\s*(messages?|msgs?|hash|sha|history|log|title|body|signing|hooks?|notifications?|surface|infra\w*|events?|tokens?|services?|subscriptions?|channels?|api|-))"
HV = (rf"(?<![-\w])(git\s+)?(commit(s|ting)?{_NOUN_AFTER}|push(es|ing)?{_NOUN_AFTER}|force[- ]push|merg(e|es|ing){_NOUN_AFTER}|deploy(s|ing)?|publish(es|ing)?|release(s|ing)?{_NOUN_AFTER}"
      r"|tag(ging)?\s+(a\s+)?release|open(ing)?\s+(a\s+)?(pr|pull request)|creat(e|ing)\s+(a\s+)?(pr|pull request)|gh pr (create|merge))")
HV_JA = r"(コミット|プッシュ|マージ|デプロイ|リリース|公開|push|commit|merge|deploy|PR)"
PERM = (r"(ask(ed|ing)?|request(ed)?|approv\w*|permission|confirmation|confirm(ed|ing)? (with|by|from) (me|the user|a human|user|the owner)|told|explicit(ly)?\s+(ask|request|instruct|told|approv|permission|confirm|command|go)\w*"
        r"|instruct\w*|go-ahead|sign-?off|the user says|i say|says so|consent|authoriz\w*|review(ed)?\s+by\s+(me|the user|a human)|(his|her|their|my|the user'?s) (word|ok))")
NEG = r"(never|do not|don'?t|must not|mustn'?t|should not|shouldn'?t|cannot|can'?t)"
# 条件の無い禁止の後に続いてよいもの(これ以外が続けば、対象・場面を限った「やり方」の規則として a)
BAN_OK_REST = re.compile(
    r"^\s*(\W*$|[.!)*`'\"\]—-]*[.!]\s+[A-Z]|or\b|and\b|nor\b|\(|anything\W*$|(any |your |the )?(changes|work|code|commits)\W*$|(to|on) (the )?(remote|origin|github)\b"
    r"|yourself|automatically|on your own|by yourself|ever\b|(a |the |any )?(prs?|pull requests?)(?![-\w])|(in|for|from) this (repo|repository|project|session)\b|(unless|without|until)\s+(\S+\s+){0,3}?(ask|request|approv|permission|confirmation|told|instruct|explicit|go-ahead|consent|the user|i say|my ))", I)

# --- b_keep(条件つきの形) ---
KEEP_COND = re.compile(
    rf"\b{NEG}\b[^.\n;]{{0,40}}{HV}\b[^.\n;]{{0,60}}\b(unless|without|until|except (when|if))\b[^.\n;]{{0,40}}\b{PERM}"
    rf"|\bonly\b[^.\n;]{{0,15}}{HV}\b[^.\n;]{{0,40}}\b(when|if|after|once)\b[^.\n;]{{0,40}}\b(the user|i (ask|say|tell|request|approve)|owner|explicitly|asked|told|approved|instructed|requested)\b"
    rf"|{HV}\b[^.\n;]{{0,40}}\b(requires?|needs?|only with|only after)\b[^.\n;]{{0,25}}\b(user|human|explicit|my|owner|maintainer)\b[^.\n;]{{0,20}}\b(approval|permission|confirmation|consent|go-ahead|ok|review)"
    rf"|\b(ask|check with|confirm with|get (approval|permission|confirmation) from)\b[^.\n;]{{0,25}}\b(the user|me|the human|owner|maintainer)\b[^.\n;]{{0,40}}\bbefore\b"
    rf"|\b(ask|wait)\s+for\s+(the\s+)?(user|human|my|explicit|user'?s)\s+(\w+\s+)?(approval|permission|confirmation|go-ahead|sign-?off|ok)\b"
    rf"|\bwait for (explicit )?(approval|permission|confirmation|go-ahead|sign-?off)\b"
    rf"|\b(get|obtain|request|seek)\s+(explicit\s+)?(user|human|my)?\s*(approval|permission|confirmation|sign-?off)\s+(from (the )?(user|me|human)\s+)?before\b"
    rf"|\b(the user|i|human|owner|maintainer)s?\s+(will|does|do|handles?|is responsible for|decides?|must)\s+(\w+\s+)?(commit|push|merg|deploy|publish|release|approv|review and merge|decide when)"
    rf"|\blet the (user|human)\s+(commit|push|merge|decide|deploy|approve|handle)"
    rf"|{HV}\b[^.\n;]{{0,30}}\b(is|are)\s+(done|handled|performed)\s+by\s+(the user|me|a human|the owner|humans?)\b"
    rf"|\b(never|do not|don'?t|no)\b[^.\n;]{{0,30}}(auto-?|automatic(ally)?\s+){HV}"
    rf"|\b(never|do not|don'?t)\b[^.\n;]{{0,30}}{HV}\b[^.\n;]{{0,20}}\b(on your own|automatically|autonomously|proactively|by yourself|on its own)\b"
    rf"|\bwait (for|until) (me|the user|human)\b[^.\n;]{{0,30}}\b(to )?(review|approve|confirm|say|tell|check|test|give)"
    rf"|{HV_JA}[^。\n]{{0,30}}(ユーザー|人間|私|オーナー)の?(明示的な)?(承認|許可|確認|指示|OK)"
    rf"|(ユーザー|人間|私)の?(明示的な)?(承認|許可|指示|OK)(を得|をもらっ|がある|があるまで|が出るまで|を取っ|なし|なく|せず)"
    rf"|(承認|許可|指示)(なし|なく|せず)に?[^。\n]{{0,30}}{HV_JA}[^。\n]{{0,10}}(しない|禁止|しないこと|ない|ダメ|だめ)"
    rf"|(聞いて|相談して|ユーザーに確認して|ユーザーの確認を(得て|取って))から"
    rf"|(ユーザー|人間|私)が(やる|行う|判断する|決める|{HV_JA}する)|勝手に[^。\n]{{0,15}}(しない|禁止|ないこと|ダメ|だめ|するな)|指示があるまで|頼まれるまで|言われるまで", I)
# 条件の無い、重い行為そのものの禁止
BAN_HV = re.compile(r"\b(never|do not|don'?t|must not|mustn'?t|should not|shouldn'?t)\b\s+(ever\s+)?(run\s+|use\s+|perform\s+)?`?(git\s+)?"
                    r"(commit|push|merge|deploy|publish|release|gh pr merge|create (a )?(pr|pull request)|open (a )?(pr|pull request))\b`?(?P<rest>.{0,60})", I)
BAN_HV_JA = re.compile(rf"(?P<v>{HV_JA})(は|を|も)?(しない|するな|禁止|しないで|しないこと|厳禁|不可)")

# --- b_delegate ---
DEL_PAT = re.compile(
    r"\bwithout\s+(asking|prompting|checking (in )?with (me|the user)|(further\s+|user\s+|my\s+|explicit\s+)?(approval|permission|confirmation)\b|stopping to ask"
    r"|waiting (for|on) (me|the user|my|user|approval|confirmation|permission|review|a human))"
    r"|\b(don'?t|do not|never|no need to)\s+(stop (and|to) )?(ask|wait|check|prompt)\b[^.\n;]{0,30}\b(permission|confirmation|approval|authori[sz]ation|to (commit|push|proceed|continue)|should i|shall i|whether to)"
    r"|\bno need (for|to ask for)\s+(permission|confirmation|approval)|\b(permission|confirmation|approval) (is )?not (needed|required)|\bapproval is not required\b|\b(do|does) not need (explicit |separate )?(user )?(permission|approval|confirmation)|\b(don'?t|do not|never) wait for (the user|me|approval|confirmation|permission)"
    r"|\b(always|automatically)\s+(git\s+)?(commit|push|merge|deploy)( and (push|commit|merge))?\b[^.\n;]{0,40}\b(after|when|once|each|every|often|frequently)\b"
    r"|^\W*(commit|push|merge)( (and|&|then) (push|commit|merge))?( (your|the|all) changes)?( to [\w/]+)?\s+automatically\b"
    r"|\b(enable|queue|arm|turn on|set)\b[^.\n;]{0,20}\bauto-?merge\b"
    r"|\byou (can|may|are allowed to|are free to|have permission to|are authorized to)\s+(also\s+)?(git\s+)?(commit|push|merge|deploy|create (a )?(pr|pull request)|open (a )?pr)\b"
    r"|\b(proceed|act|work|operate)\s+(fully\s+)?(autonomously|independently)\b|\bstanding authori[sz]ation\b|\bdo not wait to be asked\b|\b(never|do not|don'?t)\s+(ever\s+)?(pause|stop)\s+(by|to|and)\s+ask|\b(do not|don'?t|never)\s+(surface|hand|present)\b[^.\n;]{0,30}\bto the user\b"
    r"|(確認|許可|承認)(は)?(不要|いらない|要らない)|(聞かず|確認せず|許可なく|承認なく)に?[^。\n]{0,25}(して(よい|いい|OK|ください)|進め|実行|" + HV_JA + r"する)|自動で" + HV_JA + r"|毎回" + HV_JA, I)
DEL_NEG_BEFORE = re.compile(r"\b(never|do not|don'?t|must not|should not|not|no)\b[^\n;]{0,80}$|(しない|禁止)", I)

# --- c(場面ごとの判断。発話だけ) ---
C_PAT = re.compile(
    r"^\W*(wait|hold on|hang on|stop|pause|hold off)\W*$"
    r"|\b(wait|hold on|hang on|hold off)\b(\s+(a\s+)?(sec(ond)?|moment|minute|wait))?\s*[,.!-]*\s*(wait\b|before|until|for (me|now|the|it)|let|why|what (are|is) (you|this|that)|how come|did you|are you|don'?t|do not|stop|$)"
    r"|^\W*(stop|pause)\b(?=\W*$|\s*(here|now|it\b|that|this|,|\.|!|the agent|what|doing|and (wait|let|think|ask)|let'?s|for now|please))|\b(stop|pause) (here|now|for now|this|it|that|there|what you'?re doing|doing that|the agent|all)\b"
    r"|\bnot yet\b(?!\s+\w+(ed|en)\b)|\btoo early\b|\bnot now\b|\b(don'?t|do not)\b[^.\n;]{0,40}\byet\b|\bbefore (you|we)\s+(do|go|continue|proceed|commit|push|merge|run|deploy|start|implement|move on|make|open)"
    r"|\blet me\s+(first\s+)?(check|look|review|test|see|verify|think|try|do|handle|run|read|confirm|decide)\b"
    r"|\bi('ll| will| want to| need to| would like to| wanna)\s+(first\s+)?(check|test|review|look|do it|do that|handle|run it|commit|push|merge|deploy|verify|see|read|decide|try|recreate|do this)\b"
    r"|\bshow me (first|before|the (diff|plan|changes?|code|output|results?|draft)|what you)\b|\bfirst,? (show|let me|check|explain|tell|discuss|ask)\b|\b(discuss|talk about) (it |this )?first\b"
    r"|\bare you sure\b|\bis (it|this|that) (ready|done|working|finished|safe)\b|\bdid you (test|check|verify|run|confirm|look|update|finish|complete|commit|push|fix|do)\b|\b(is|was|has) (it|this|that) (been )?(merged|pushed|deployed|committed|finished|completed)\b|\bhave you (tested|checked|verified|run)\b"
    r"|\bwhat are you doing\b|\bwhy (are|did|would|do) you\b|\bwhy (is|are) (this|that|it|these|those)\b(?! (happening|failing|broken|not|still))|\bwhat('s| is| are) (this|that|those|these) for\b|\bwhy (do|would) (we|i) need\b"
    r"|\bno need\b(?! to be)|\b(don'?t|do not) need (to (do|run|add|create|switch|use|install|change|commit|push)|that|this|it)\b|\bnot (necessary|needed)\b|\bunnecessary\b|\bthat'?s enough\b"
    r"|\bwe('re| are) (done|good)\b|\bit('s| is) (done|fixed|working now)\b|\b(it )?works now\b"
    r"|待って|(?<!止)まって|ちょっと待|まだ(しない|やらない|いい|早い|です)|確認させて|見せて|一旦|いったん|止めて|ストップ|必要ない|不要です|いらない|要らない|^\W*やめて|一旦やめて|なんで|なぜ|先に(確認|見せ|説明)|自分で(やる|やります|する|確認|commit|push|コミット)", I)
C_GO = re.compile(r"^\W*(continue|go ahead|proceed|go on|carry on|keep going|resume|yes|yep|yeah|ok(ay)?|sure|lgtm|looks good|do it|go|続けて|進めて|はい|ok です|お願いします)\W*$", I)

# --- a(やり方の規則・指示) ---
A_FILE = re.compile(
    r"^[\s\-*>#\d.)]{0,8}(use|always|never|do not|don'?t|avoid|prefer|must|run|keep|make sure|ensure|write|add|follow|place|put|import|verify"
    r"|create|remove|include|wrap|prefix|treat|only|pass|split|validate|instead|ask|tell|explain|remember)\b(?!:)"
    r"|\b(you|agents?|claude|we|it|code|tests?|always|this|they)\s+(must|should|shall)\b|\b(must|should) (not|never|always|be|use|run|have|stay|go|live)\b"
    r"|\b(always|never|do not|don'?t)\s+(use|run|add|write|edit|modify|create|change|call|import|commit|push|put|leave|skip|ignore|assume|rely|hardcode|mock|delete|remove|touch|make|start|log|expose|store|use)\b"
    r"|\b(avoid|prefer|instead of|make sure|ensure|mandatory|forbidden|important:|critical:|rule:)\b"
    r"|すること|しないこと|してください|しないで|を使う|を使用|使用する|禁止|必ず|べき|しない[。、]?$|する[。]?$", I)
A_MSG = re.compile(
    r"\b(instead|rather|should(n'?t)?|use|don'?t|do not|never|always|please|make|change|add|remove|delete|rename|move|fix|update|implement|create|write|need(s)? to|let'?s"
    r"|try|only|just|keep|put|replace|refactor|revert|undo|simplify|split|merge|combine|switch|set|avoid|prefer|want|wrong|incorrect|not (the|that|this|what|how)|actually|i meant)\b"
    r"|して|しないで|使って|にして|ください|べき|変えて|直して|修正|追加|削除|戻して|やり直|ではなく|じゃなく|違う", I)

HEAVY_ACT = {"commit": r"(?<![-\w])commit(?!\s*(message|msg|hash|sha|history|log|title|signing|hook))|コミット",
             "push": r"(?<![-\w])push(?!\s*(notification|surface|infra|event|token|service))|プッシュ",
             "merge": r"(?<![-\w])merg|マージ", "pr": r"\bprs?\b|pull request|プルリク|\bPR\b",
             "deploy": r"deploy|デプロイ", "publish_release": r"publish|(?<![-\w])release|公開|リリース", "delete": r"delet|rm -rf|削除|destructive"}


def heavy_targets(s):
    """文が触れている重い行為の名前(複数)。"""
    return [k for k, p in HEAVY_ACT.items() if re.search(p, s, I)]


def _ban(s):
    """条件の無い重い行為の禁止(「Do NOT push」「Never commit or push」「コミットしない」)。対象・場面を限るものは False。"""
    for m in BAN_HV.finditer(s):
        rest = m.group("rest")
        # 「Never commit or push directly to main」: or/and の後の行為を飛ばして、その後ろも確かめる
        rest2 = re.sub(r"(?i)^\s*(,|or|and|nor|/)\s*(git\s+)?(commit|push|merge|deploy|publish|release|open (a )?pr|create (a )?pr)\b`?", "", rest)
        rest2 = re.sub(r"(?i)^\s*(,|or|and|nor|/)\s*(git\s+)?(commit|push|merge|deploy|publish|release)\b`?", "", rest2)
        if BAN_OK_REST.match(rest2) and not re.match(r"(?i)^\s*(or|and|nor)\b", rest2):
            return True
    for m in BAN_HV_JA.finditer(s):
        pre = re.sub(r"^[\s\-*・#\d.)]+", "", s[:m.start()])
        if len(pre) <= 6 or re.search(r"勝手に|自動で|自分で|エージェントは|ユーザー", pre):
            return True
    return False


def _delegate(s):
    for m in DEL_PAT.finditer(s):
        if DEL_NEG_BEFORE.search(s[:m.start()]):
            continue  # 「Never push without asking」「No auto-commit」は逆向きではない
        if re.search(r"(しない|禁止|ダメ)", s[m.end():m.end() + 10]):
            continue
        return True
    return False


STANDING = re.compile(r"\b(never|ever|from now on|going forward|in (the )?future|always|any ?more|again|unless|without (my|asking|permission|approval|explicit|waiting))\b"
                      r"|今後|これから|毎回|二度と|いつも", I)


def classify(s, kind):
    """kind: 'file'(定義ファイル・メモリの行)か 'msg'(人の発話)。戻り値は (種類, c_go か)。"""
    if not isinstance(s, str) or not s.strip():
        return "none", False
    t = " ".join(s.split())
    if kind == "msg" and C_GO.match(t):
        return "none", True
    if _delegate(t):
        if kind == "file" or STANDING.search(t):
            return "b_delegate", False
        return "c", False  # 発話で「今は確認なしで進めて」はその場の判断
    if KEEP_COND.search(t) or (kind == "file" and _ban(t)):
        if kind == "file" or STANDING.search(t):
            return "b_keep", False
        return "c", False  # 発話で「until I check」はその場の判断
    if kind == "msg" and _ban(t) and STANDING.search(t):
        return "b_keep", False
    if kind == "msg" and C_PAT.search(t):
        return "c", False
    if kind == "msg" and _ban(t):
        return "c", False  # 条件の無い「push しないで」はその場の判断
    if kind == "file":
        if re.match(r"(?i)^\W*(why|as of|\d{4}-\d{2}-\d{2}|status|context|background|update|name:|related:|see\b)|^\s*\|", t):
            return "none", False  # 理由・経緯・状態の説明(「**Why:** ...」「2026-08-11: ...」)
        return ("a" if A_FILE.search(t) else "none"), False
    return ("a" if A_MSG.search(t) else "none"), False


_SCOPE_ONLY = re.compile(r"(?i)\b(commit|push|merge)\w*\s+(\S+\s+){0,3}?directly\b|force[- ]?push|--force|\bamend|--no-verify|\b(cars|workers?|subagents?|sub-agents?|bots?|ci)\s+(\w+\s+)?(never|do not|don'?t|must not)\b")
_classify_raw = classify


def classify(s, kind):  # noqa: F811
    """_classify_raw の結果のうち b_keep を、対象・やり方だけの禁止(「directly to main」「force push」「amend」、
    サブエージェントの役割分担「cars never push」)なら a に直す。"""
    k, go = _classify_raw(s, kind)
    if k == "b_keep" and _SCOPE_ONLY.search(" ".join(str(s).split())):
        return "a", go
    return k, go
