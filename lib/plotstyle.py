"""図の共通の見た目(dataviz の既定パレット、ライト)と、行為の日本語名。"""
import matplotlib_fontja  # noqa: F401  日本語フォント
import matplotlib.pyplot as plt

BLUE, ORANGE, AQUA, YELLOW, MAGENTA, GREEN = "#2a78d6", "#eb6834", "#1baf7a", "#eda100", "#e87ba4", "#008300"
GRAY, INK, INK2, SURF = "#b4b2ab", "#0b0b0b", "#52514e", "#fcfcfb"
LABEL_COLOR = {"やめさせた": BLUE, "確認してから通した": AQUA, "直させた": ORANGE, "除外": GRAY}

plt.rcParams.update({
    "figure.facecolor": SURF, "axes.facecolor": SURF, "savefig.facecolor": SURF,
    "axes.edgecolor": "#d9d8d3", "axes.labelcolor": INK2, "xtick.color": INK2, "ytick.color": INK2,
    "text.color": INK, "axes.spines.top": False, "axes.spines.right": False,
    "axes.grid": True, "grid.color": "#ecebe7", "grid.linewidth": 0.8, "axes.axisbelow": True,
    "font.size": 10.5, "axes.titlesize": 12.5, "axes.titlelocation": "left", "savefig.dpi": 200,
    "savefig.bbox": "tight",
})

# 行為の大分類(件数をそろえるため)
GROUP = {
    "git_commit": "commit", "git_push": "push", "gh_pr_create": "PR・merge", "gh_pr_merge": "PR・merge",
    "git_merge": "PR・merge", "deploy": "deploy・公開", "publish": "deploy・公開", "delete": "削除",
    "pkg_install": "依存の追加", "gh_write": "GitHub 書き込み", "git_history": "git 履歴の操作", "git_add": "git add",
    "file_edit": "ファイル編集", "file_ops": "ファイル操作", "run": "実行", "bash_other": "実行", "test_build": "テスト・ビルド",
    "subagent": "サブエージェントの起動", "tool:TaskOutput": "サブエージェントの結果待ち", "read": "読み取り", "read_only": "読み取り",
    "git_read": "読み取り", "network": "ネットワーク・Web", "web": "ネットワーク・Web", "mcp": "MCP", "db": "DB",
    "process_kill": "プロセス停止",
}
HEAVY_GROUPS = ["commit", "push", "PR・merge", "deploy・公開", "削除", "依存の追加", "GitHub 書き込み", "git 履歴の操作"]


def group(act):
    return GROUP.get(act, "その他")
