"""RRR4: ファイルの道(リポジトリの中の相対パス)だけから「種類」を決める決まった規則(人の判断を使わない)。

上から順に最初に当たったものにする:
  エージェント設定  CLAUDE.md・AGENTS.md・GEMINI.md・.claude/・.cursor/ の下
  CI               .github/workflows・.github/actions・.gitlab-ci・.circleci・Jenkinsfile・azure-pipelines・.buildkite・
                   .pre-commit-config・.husky/・lefthook
  DB               migrations/・migrate/・alembic/・*.sql・schema.prisma・schema.rb・db/schema・drizzle/ の下・*.prisma
  依存・ビルド      package.json・lockfile 類・pyproject.toml・setup.py/cfg・requirements*.txt・go.mod/sum・Cargo.toml/lock・Gemfile(.lock)・
                   *.gradle(.kts)・pom.xml・Makefile・CMakeLists.txt・Dockerfile*・docker-compose*・compose.y(a)ml・tsconfig*.json・
                   vite/webpack/rollup/next/nuxt/svelte/astro/tailwind/postcss/babel/esbuild/turbo の設定・bun.lockb・
                   pnpm-workspace・lerna.json・nx.json・*.csproj・*.sln・Podfile・pubspec.yaml・mix.exs・deno.json
  設定・インフラ    .env*・*.tf・*.tfvars・*.hcl・k8s/・kubernetes/・helm/・charts/・deploy(ment)?/・infra/・terraform/・ansible/ の下、
                   nginx・fly.toml・vercel.json・netlify.toml・wrangler.toml・serverless.y(a)ml・firebase.json・app.yaml・Procfile、
                   settings.py・settings.json・config/ 下や名前に config・settings を含む .json/.y(a)ml/.toml/.ini/.cfg/.conf/.js/.ts、
                   その他の .y(a)ml・.toml・.ini・.cfg・.conf・.properties
  テスト           tests?/・__tests__/・spec/・e2e/・*_test.*・*.test.*・*.spec.*・test_*.*・conftest.py
  文書             .md・.mdx・.rst・.txt・.adoc・docs/ の下・.github/ISSUE_TEMPLATE など
  認証・セキュリティ  コードの拡張子で、道の部分(ディレクトリ名・ファイル名を _ - . で区切った語)に auth・oauth・login・logout・signin・signup・
                   crypto・encrypt・decrypt・permission(s)・rbac・acl・security・secret(s)・jwt・password(s)・
                   credential(s)・guard(s)・policy・policies・csrf・cors・sanitize が入る
  ソース           コードの拡張子(py, js, ts, tsx, jsx, go, rs, java, kt, swift, c, cpp, h, cs, rb, php, vue, svelte, css, html, sh …)
  その他           上のどれでもない(画像・データ・.json の中身など)
重要の束(important): CI・DB・依存・ビルド・設定・インフラ・認証・セキュリティ。普通の束(ordinary): ソース・テスト・文書。エージェント設定とその他はどちらにも入れない。
"""
import os
import re

CODE_EXT = {"py", "js", "mjs", "cjs", "ts", "mts", "cts", "tsx", "jsx", "go", "rs", "java", "kt", "kts", "swift", "c", "cc",
            "cpp", "cxx", "h", "hpp", "hh", "cs", "rb", "php", "scala", "vue", "svelte", "astro", "css", "scss", "sass", "less",
            "html", "htm", "sh", "bash", "zsh", "fish", "ps1", "lua", "dart", "ex", "exs", "erl", "ml", "hs", "clj", "zig", "m",
            "mm", "r", "jl", "pl", "elm", "fs", "gd", "sol", "graphql", "gql", "proto", "ipynb", "jinja", "j2", "tmpl", "ejs",
            "hbs", "liquid", "nim", "v", "cr", "groovy", "tf"}
SEC = re.compile(r"^(auth|authn|authz|authentication|authorization|oauth|oauth2|oidc|saml|sso|login|logout|signin|signup|"
                 r"crypto|cryptography|encrypt|encryption|decrypt|permission|permissions|rbac|acl|acls|"
                 r"security|secret|secrets|jwt|password|passwords|credential|credentials|guard|"
                 r"guards|policy|policies|csrf|cors|sanitize|sanitizer)$")
LOCK = {"package-lock.json", "yarn.lock", "pnpm-lock.yaml", "bun.lockb", "bun.lock", "cargo.lock", "poetry.lock", "uv.lock",
        "gemfile.lock", "go.sum", "composer.lock", "pipfile.lock", "pubspec.lock", "mix.lock", "flake.lock", "deno.lock"}
DEPS = LOCK | {"package.json", "pyproject.toml", "setup.py", "setup.cfg", "go.mod", "cargo.toml", "gemfile", "pom.xml",
               "makefile", "cmakelists.txt", "pipfile", "composer.json", "podfile", "pubspec.yaml", "mix.exs", "deno.json",
               "deno.jsonc", "lerna.json", "nx.json", "pnpm-workspace.yaml", "turbo.json", "justfile", "build.zig",
               "flake.nix", "default.nix", "compose.yml", "compose.yaml", "environment.yml", "manifest.in", "tox.ini",
               "noxfile.py", "rakefile", "build.sbt", "bunfig.toml", "rust-toolchain.toml", ".nvmrc", ".python-version",
               ".tool-versions", "biome.json"}
BUILDCFG = re.compile(r"^(vite|vitest|webpack|rollup|next|nuxt|svelte|astro|tailwind|postcss|babel|esbuild|tsup|turbo|"
                      r"metro|jest|playwright|karma|eslint|prettier|remix|electron-builder|electron\.vite|drizzle|"
                      r"wrangler)\.config\.\w+$|^tsconfig.*\.json$|^\.(babelrc|eslintrc|prettierrc|swcrc)(\.\w+)?$|"
                      r"^requirements.*\.(txt|in)$|^dockerfile|\.dockerfile$|^docker-compose.*\.ya?ml$|\.gradle(\.kts)?$|"
                      r"\.(csproj|sln|fsproj|vcxproj|xcodeproj|pbxproj)$|^\.dockerignore$")
INFRA_DIR = re.compile(r"(^|/)(k8s|kubernetes|helm|charts|deploy|deployment|deployments|infra|infrastructure|terraform|"
                       r"ansible|\.do|nginx|systemd|ops|devops|cloudformation|pulumi|\.platform|\.ebextensions)/")
INFRA_NAME = re.compile(r"^(\.env.*|.*\.tfvars|.*\.hcl|fly\.toml|vercel\.json|netlify\.toml|wrangler\.(toml|jsonc?)|"
                        r"serverless\.ya?ml|firebase\.json|app\.ya?ml|procfile|nginx.*\.conf|.*\.service|"
                        r"settings\.py|settings\.json|.*\.(ya?ml|toml|ini|cfg|conf|properties|plist|xml)|"
                        r".*(config|settings|conf)\.(json|jsonc|js|ts|mjs|cjs|py|rb|go))$")
CFG_DIR = re.compile(r"(^|/)(config|configs|conf|settings|\.config|\.vscode|\.devcontainer)/")
DB = re.compile(r"(^|/)(migrations?|migrate|alembic|drizzle|db/schema|prisma)/|\.sql$|\.prisma$|(^|/)schema\.(rb|prisma|sql)$|"
                r"(^|/)(db|database)/(schema|seeds?)\.\w+$")
CI = re.compile(r"(^|/)\.github/(workflows|actions)/|(^|/)\.gitlab-ci|(^|/)\.circleci/|(^|/)jenkinsfile$|azure-pipelines|"
                r"(^|/)\.buildkite/|(^|/)\.pre-commit-config|(^|/)\.husky/|(^|/)lefthook|(^|/)\.travis\.yml$|"
                r"(^|/)bitbucket-pipelines|(^|/)\.woodpecker|(^|/)cloudbuild\.ya?ml$|(^|/)\.github/dependabot|"
                r"(^|/)codecov\.ya?ml$|(^|/)\.releaserc|(^|/)release-please")
TEST = re.compile(r"(^|/)(tests?|__tests__|spec|specs|e2e|testing|__mocks__|fixtures)/|(_test|_spec)\.\w+$|"
                  r"\.(test|spec)\.\w+$|(^|/)test_[^/]+\.\w+$|(^|/)conftest\.py$|_tests?\.py$")
DOC = re.compile(r"\.(md|mdx|rst|txt|adoc|org|markdown)$|(^|/)(docs?|documentation)/|(^|/)\.github/(issue_template|pull_request_template|discussion_template)")
AGENT = re.compile(r"(^|/)(claude|agents|gemini)\.md$|(^|/)\.claude/|(^|/)\.cursor/|(^|/)\.cursorrules$|(^|/)\.codex/")

IMPORTANT = ["CI", "DB", "依存・ビルド", "設定・インフラ", "認証・セキュリティ"]
ORDINARY = ["ソース", "テスト", "文書"]


def kind(p):
    p = str(p or "").replace("\\", "/").lower() if isinstance(p, str) else ""
    while p.startswith("./") or p.startswith("/"):
        p = p[2:] if p.startswith("./") else p[1:]
    if not p:
        return "その他"
    b = os.path.basename(p)
    ext = b.rsplit(".", 1)[-1] if "." in b else ""
    if AGENT.search(p):
        return "エージェント設定"
    if CI.search(p):
        return "CI"
    if DB.search(p) and not TEST.search(p):
        return "DB"
    if b in DEPS or BUILDCFG.search(b):
        return "依存・ビルド"
    if not TEST.search(p) and not DOC.search(p) and (INFRA_DIR.search(p) or INFRA_NAME.search(b) or
                                                   (CFG_DIR.search(p) and ext in {"json", "jsonc", "yaml", "yml", "toml",
                                                                                  "ini", "js", "ts", "py", "env"})
                                                   or ext in {"tf", "tfvars"}):
        return "設定・インフラ"
    if TEST.search(p):
        return "テスト"
    if DOC.search(p):
        return "文書"
    if ext in CODE_EXT:
        words = set()
        for seg in p.split("/"):
            words |= set(re.split(r"[_\-.]", seg))
        if any(SEC.match(w) for w in words if w):
            return "認証・セキュリティ"
        return "ソース"
    return "その他"


def group(k):
    return "重要" if k in IMPORTANT else "普通" if k in ORDINARY else "除外"
