"""
MTG 報告用の、ごく単純なグループ比較図(docs/mtg/<M-D>/figs/ に置く)。
週ごとに関数を 1 つ足す。引数で週を選ぶ(省略時は全部)。

12-9 : 元の数字は docs/results/claims.md・data/derived/oversight_hazard_calib.csv・parallel_budget_table.csv から。
       出力 docs/mtg/12-9/figs/fig_hazard_simple.png・fig_parallel_simple.png
12-16: fig_md_skill_similarity.png(md_file_similarity_repo_own.csv・skills_similarity_file.csv、主張 234・254)、
       fig_extract_flow.png(抽出のやり方の説明図。数字は確かめ用 340 場面の精度 74%・再現率 49%。報告では未使用)
12-16-idea: fig_stop_idea.png(INPROGRESS のイメージ図、数字なし)
12-16-method: fig_extract_method.png(抽出の規則の図、数字なし)

再現: docker compose run --rm -T -e MPLCONFIGDIR=/tmp/mpl app python tools/mtg_fig_simple.py [12-9|12-16|12-16-idea|12-16-method]
"""
import sys
from pathlib import Path

sys.path.insert(0, "lib")
from plotstyle import plt, BLUE, ORANGE, GRAY  # noqa: E402


def outdir(week):
    out = Path(f"docs/mtg/{week}/figs")
    out.mkdir(parents=True, exist_ok=True)
    return out


def bars(ax, labels, values, title, fmt, colors=None):
    colors = colors or [BLUE, ORANGE, GRAY][: len(values)]
    bs = ax.bar(labels, values, color=colors, width=0.5)
    for b, v in zip(bs, values):
        ax.text(b.get_x() + b.get_width() / 2, v, fmt.format(v), ha="center", va="bottom", fontsize=11)
    ax.set_title(title)
    ax.set_ylim(0, max(values) * 1.3)


two_bar = bars  # 旧名


def fig_12_9():
    out = outdir("12-9")
    # 図1: 失敗しにくいと見分けた場面・失敗しやすいと見分けた場面
    fig, ax = plt.subplots(1, 2, figsize=(7.5, 3.3))
    labels1 = ["起きにくいと\n見分けた場面", "起きやすいと\n見分けた場面"]
    bars(ax[0], labels1, [5.0, 73.4], "実際に失敗した割合(%)", "{:.0f}%")
    bars(ax[1], labels1, [1.52, 0.93], "エージェントが拒否された回数\n(1000回あたり)", "{:.1f}")
    fig.suptitle("「失敗しやすい場面」を見分けられても、人はそこで多く拒否してはいない", fontsize=12)
    fig.tight_layout()
    fig.savefig(out / "fig_hazard_simple.png")
    plt.close(fig)
    print("fig_hazard_simple.png")

    # 図2: 1 本だけ動かしているとき・複数本同時に動かしているとき
    fig, ax = plt.subplots(1, 2, figsize=(7.5, 3.3))
    labels2 = ["1 本だけ\n動かしているとき", "2〜3 本同時に\n動かしているとき"]
    bars(ax[0], labels2, [1.14, 1.91], "人が発言・停止した回数\n(10分あたり)", "{:.1f}")
    bars(ax[1], labels2, [14.7, 31.1], "エージェントへの呼び出し回数\n(10分あたり)", "{:.1f}")
    fig.suptitle("同時に動かす本数が増えると、エージェントへの呼び出しの方が\n人の発言・停止より速く増える", fontsize=12)
    fig.tight_layout()
    fig.savefig(out / "fig_parallel_simple.png")
    plt.close(fig)
    print("fig_parallel_simple.png")


def fig_12_16():
    out = outdir("12-16")
    import pandas as pd
    # 図0b: よそ(持ち主の違うリポジトリ)でいちばん似ているものとの近さ(TF-IDF)の帯ごとの割合。
    # md はリポジトリ単位(data/derived/md_file_similarity_repo_own.csv の word_max_other、434 本)、
    # スキル等はファイル単位(data/derived/skills_similarity_file.csv の max_other、3,388 本、主張 254)
    # md は同じプロジェクトの写し(読んだ分類 same、25 本)を除く。スキル等は skills_similarity.py で同じ写しを先に除いている
    om = pd.read_csv("data/derived/md_file_similarity_repo_own.csv")
    o = om[om["読んだ分類"] != "same"]["word_max_other"]
    kf = pd.read_csv("data/derived/skills_similarity_file.csv")
    k = kf["max_other"]
    def band(x):
        return [100 * (x < .3).mean(), 100 * ((x >= .3) & (x < .7)).mean(), 100 * (x >= .7).mean()]
    KN = {"skill": "スキル", "command": "スラッシュコマンド", "agent": "サブエージェント定義"}
    rows = [(f"md\n(リポジトリ {len(o)} 本)", band(o))] + [
        (f"{KN[c]}\n(ファイル {int((kf.kind == c).sum())} 本)", band(kf[kf.kind == c]["max_other"])) for c in ["skill", "command", "agent"]]
    fig, ax = plt.subplots(figsize=(8.4, 4.0))
    segs = [("よそと似ていない", BLUE), ("一部似ている", GRAY), ("ほぼ同じ(配られたもの・道具の決まった文面)", ORANGE)]
    for i, (name, v) in enumerate(rows[::-1]):
        left = 0
        for (lab, c), x in zip(segs, v):
            ax.barh(i, x, left=left, color=c, height=0.55, label=lab if i == 0 else None)
            if x >= 5:
                ax.text(left + x / 2, i, f"{x:.0f}%", ha="center", va="center", color="white", fontsize=12)
            left += x
    ax.set_yticks(range(len(rows)), [r[0] for r in rows[::-1]])
    ax.set_xlim(0, 100)
    ax.set_xlabel("割合(%)。よそ(持ち主の違うリポジトリ)でいちばん似ているものとの近さで分けた")
    ax.legend(loc="upper center", bbox_to_anchor=(0.5, 1.17), ncol=3, frameon=False, fontsize=10)
    ax.grid(False)
    fig.tight_layout()
    fig.savefig(out / "fig_md_skill_similarity.png")
    plt.close(fig)
    print("fig_md_skill_similarity.png")

    # 図3: 抽出のやり方(説明用の作った例。実際の記録ではない)と、正解との比べ方(主張 217 系の確かめ用 340 場面: 精度 74%・再現率 49%)
    from matplotlib.patches import FancyBboxPatch
    fig, ax = plt.subplots(figsize=(9.6, 5.6))
    ax.set_xlim(0, 100); ax.set_ylim(0, 100); ax.axis("off")

    def box(x, y, w, h, title, body, fc):
        ax.add_patch(FancyBboxPatch((x, y), w, h, boxstyle="round,pad=0.6", fc=fc, ec="#888", lw=1))
        ax.text(x + 1.2, y + h - 2.2, title, fontsize=10.5, color="#444", va="top")
        ax.text(x + 1.2, y + h - 8.5, body, fontsize=13, va="top", family=None)

    def arrow(x0, y0, x1, y1, label=""):
        ax.annotate("", xy=(x1, y1), xytext=(x0, y0), arrowprops=dict(arrowstyle="->", lw=1.6, color="#555"))
        if label:
            ax.text((x0 + x1) / 2 + 1, (y0 + y1) / 2, label, fontsize=10.5, color="#555", va="center")

    ax.text(0, 99, "① 人が止めた場面に残っている 3 つ", fontsize=12.5, weight="bold", va="top")
    box(1, 70, 29, 20, "エージェントの最初の案(止められた)", "npm install axios", "#fde8e1")
    box(35.5, 70, 29, 20, "人の言葉", "「npm じゃなくて\n pnpm 使って」", "#fff6d6")
    box(70, 70, 29, 20, "直した後の案(通った)", "pnpm add axios", "#e1effd")

    ax.text(0, 61, "② 2 つの案の違いのうち、人の言葉に名前が出てくるものだけを残す", fontsize=12.5, weight="bold", va="top")
    ax.text(3, 52, "案の違い:", fontsize=12, va="center")
    ax.text(16, 52, "npm → pnpm", fontsize=13, va="center", color=ORANGE, weight="bold")
    ax.text(33, 52, "言葉に出てくる → 残す", fontsize=11, va="center", color=ORANGE)
    ax.text(16, 45, "install → add", fontsize=13, va="center", color="#999")
    ax.text(33, 45, "言葉に出てこない → 捨てる", fontsize=11, va="center", color="#999")
    arrow(58, 52, 66, 52)
    box(68, 43, 31, 13, "抽出した判断", "使う道具:npm ではなく pnpm", "#e6f4e6")

    ax.text(0, 33, "③ 正しく抽出できているかの確かめ", fontsize=12.5, weight="bold", va="top")
    ax.text(3, 24, "340 場面について、人が何を指していたかを別に読んで正解として付けておき、\n抽出した結果と照らし合わせた", fontsize=11.5, va="center")
    ax.text(3, 10, "抽出したもののうち正解だった割合:", fontsize=12, va="center")
    ax.text(48, 10, "74%", fontsize=16, va="center", color=BLUE, weight="bold")
    ax.text(58, 10, "正解のうち抽出できた割合:", fontsize=12, va="center")
    ax.text(90, 10, "約半分", fontsize=16, va="center", color=BLUE, weight="bold")
    ax.text(100, 1, "例は説明用に作ったもの", fontsize=9, color="#999", ha="right")
    fig.tight_layout()
    fig.savefig(out / "fig_extract_flow.png")
    plt.close(fig)
    print("fig_extract_flow.png")


def fig_12_16_idea():
    """INPROGRESS 用のイメージ図(数字なし)。止めた会話の前後を見比べて判断を抽出する、という方針だけを示す。例は説明用に作ったもの。"""
    out = outdir("12-16")
    from matplotlib.patches import FancyBboxPatch
    fig, ax = plt.subplots(figsize=(9.6, 4.4))
    ax.set_xlim(0, 100); ax.set_ylim(0, 100); ax.axis("off")

    def box(x, y, w, h, who, body, fc):
        ax.add_patch(FancyBboxPatch((x, y), w, h, boxstyle="round,pad=0.8", fc=fc, ec="#999", lw=1))
        ax.text(x + w / 2, y + h - 4, who, fontsize=11, color="#555", ha="center", va="top")
        ax.text(x + w / 2, y + h / 2 - 5, body, fontsize=13, ha="center", va="center")

    def arrow(x0, y0, x1, y1):
        ax.annotate("", xy=(x1, y1), xytext=(x0, y0), arrowprops=dict(arrowstyle="-|>", lw=1.8, color="#666"))

    ax.text(50, 98, "会話の流れ", fontsize=11, color="#777", ha="center", va="top")
    box(2, 58, 27, 30, "エージェント", "npm で入れます", "#fde8e1")
    box(36.5, 58, 27, 30, "人(止める)", "「npm じゃなくて\npnpm 使って」", "#fff6d6")
    box(71, 58, 27, 30, "エージェント", "pnpm で入れます", "#e1effd")
    arrow(30.5, 73, 35.5, 73)
    arrow(65, 73, 70, 73)
    ax.plot([5, 5, 95, 95], [52, 47, 47, 52], color="#888", lw=1.2)
    ax.text(50, 42, "前後を見比べる", fontsize=11.5, color="#555", ha="center", va="top")
    arrow(50, 33, 50, 25)
    ax.add_patch(FancyBboxPatch((25, 3), 50, 18, boxstyle="round,pad=0.8", fc="#e6f4e6", ec="#7a7", lw=1.2))
    ax.text(50, 15.5, "人の判断:使う道具は pnpm", fontsize=14, ha="center", va="center")
    ax.text(50, 6.5, "(md に書かれていたか、どんな種類の判断かを見る)", fontsize=10.5, color="#666", ha="center", va="center")
    ax.text(100, 0, "例は説明用に作ったもの", fontsize=9, color="#999", ha="right")
    fig.tight_layout()
    fig.savefig(out / "fig_stop_idea.png")
    plt.close(fig)
    print("fig_stop_idea.png")


def fig_12_16_method():
    """INPROGRESS 用の、抽出の規則の図(数字なし)。例は説明用に作ったもの。
    規則は analyses/triples/elements.py(部品に分ける)と prompt_corrections_lib.anchor2(言葉と照らす)。"""
    out = outdir("12-16")
    from matplotlib.patches import FancyBboxPatch
    fig, ax = plt.subplots(figsize=(10, 5.6))
    ax.set_xlim(0, 100); ax.set_ylim(0, 100); ax.axis("off")

    def rbox(x, y, w, h, fc, ec="#999"):
        ax.add_patch(FancyBboxPatch((x, y), w, h, boxstyle="round,pad=0.6", fc=fc, ec=ec, lw=1))

    def arrow(x0, y0, x1, y1):
        ax.annotate("", xy=(x1, y1), xytext=(x0, y0), arrowprops=dict(arrowstyle="-|>", lw=1.6, color="#666"))

    # 列見出し
    ax.text(14, 98, "① 案を部品に分ける", fontsize=12.5, va="top", ha="center")
    ax.text(50, 98, "② 片方にしか無い部品\n(案の違い)", fontsize=12.5, va="top", ha="center")
    ax.text(86, 98, "③ 人の言葉に名前が\n出てくる部品だけ残す", fontsize=12.5, va="top", ha="center")

    # ① 止められた案・直した後の案
    rbox(1, 53, 26, 33, "#fde8e1")
    ax.text(14, 83, "止められた案", fontsize=10.5, color="#555", ha="center", va="top")
    ax.text(14, 76, "npm install axios", fontsize=12, ha="center", va="top", family="monospace")
    ax.text(4, 68, "プログラム: npm\nサブコマンド: install\n対象: axios", fontsize=10.5, va="top", linespacing=1.5)
    rbox(1, 12, 26, 34, "#e1effd")
    ax.text(14, 43, "直した後の案", fontsize=10.5, color="#555", ha="center", va="top")
    ax.text(14, 36, "pnpm add axios", fontsize=12, ha="center", va="top", family="monospace")
    ax.text(4, 28, "プログラム: pnpm\nサブコマンド: add\n対象: axios", fontsize=10.5, va="top", linespacing=1.5)

    arrow(29, 71, 36, 60)
    arrow(29, 31, 36, 45)

    # ② 違い
    rbox(37, 30, 26, 44, "#f4f4f4")
    rows = [("npm", True), ("install", False), ("pnpm", True), ("add", False)]
    for i, (w, keep) in enumerate(rows):
        ax.text(50, 68 - i * 9, w, fontsize=13, ha="center", va="top", family="monospace")
    ax.text(50, 27, "axios は両方にあるので外す", fontsize=10, color="#888", ha="center", va="top")

    # 人の言葉
    rbox(37, 3, 26, 13, "#fff6d6")
    ax.text(50, 13, "人の言葉", fontsize=10, color="#555", ha="center", va="top")
    ax.text(50, 7.5, "「npm じゃなくて pnpm 使って」", fontsize=11, ha="center", va="top")

    arrow(65, 52, 72, 52)
    arrow(64, 10, 72, 40)

    # ③ 残る
    rbox(73, 30, 26, 44, "#e6f4e6", "#7a7")
    ax.text(86, 68, "npm", fontsize=13, ha="center", va="top", family="monospace", color=ORANGE)
    ax.text(86, 61, "言葉に出る → 残す", fontsize=10, ha="center", va="top", color=ORANGE)
    ax.text(86, 52, "pnpm", fontsize=13, ha="center", va="top", family="monospace", color=ORANGE)
    ax.text(86, 45, "言葉に出る → 残す", fontsize=10, ha="center", va="top", color=ORANGE)
    ax.text(86, 37, "install・add は言葉に\n出ないので捨てる", fontsize=10, ha="center", va="top", color="#888")
    ax.text(86, 22, "抽出した判断:\nnpm ではなく pnpm", fontsize=12, ha="center", va="top")

    ax.text(100, 0, "LLM は使わない(決まった規則だけ)。例は説明用に作ったもの", fontsize=9, color="#999", ha="right")
    fig.tight_layout()
    fig.savefig(out / "fig_extract_method.png")
    plt.close(fig)
    print("fig_extract_method.png")


WEEKS = {"12-9": fig_12_9, "12-16": fig_12_16, "12-16-idea": fig_12_16_idea, "12-16-method": fig_12_16_method}

if __name__ == "__main__":
    for w in (sys.argv[1:] or WEEKS):
        WEEKS[w]()
