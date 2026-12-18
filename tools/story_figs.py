"""研究のストーリー(docs/story/research_story.md)用の説明図。数字は主張 217・225(確かめ用 340 場面)の丸めた値。例は説明用に作ったもの。
再現: docker compose run --rm -T -e MPLCONFIGDIR=/tmp/mpl app python tools/story_figs.py
出力: docs/mtg/figs/story_why_both.png・story_prior_work.png"""
import sys
from pathlib import Path

sys.path.insert(0, "lib")
from plotstyle import plt, BLUE, ORANGE  # noqa: E402
from matplotlib.patches import FancyBboxPatch  # noqa: E402

OUT = Path("docs/mtg/figs")
OUT.mkdir(parents=True, exist_ok=True)


def rbox(ax, x, y, w, h, fc, ec="#999", lw=1):
    ax.add_patch(FancyBboxPatch((x, y), w, h, boxstyle="round,pad=0.6", fc=fc, ec=ec, lw=lw))


def why_both():
    fig, ax = plt.subplots(figsize=(10.5, 6.2))
    ax.set_xlim(0, 100); ax.set_ylim(0, 100); ax.axis("off")
    # 場面
    ax.text(0, 99, "止めた場面(例)", fontsize=12.5, va="top")
    rbox(ax, 1, 79, 30, 12, "#fde8e1")
    ax.text(16, 89, "止められた案", fontsize=10, color="#555", ha="center", va="top")
    ax.text(16, 83.5, "xcodebuild -scheme App build", fontsize=10.5, ha="center", va="center", family="monospace")
    rbox(ax, 35, 79, 30, 12, "#fff6d6")
    ax.text(50, 89, "人の言葉", fontsize=10, color="#555", ha="center", va="top")
    ax.text(50, 83.5, "Skip the compilation,\njust run mise", fontsize=10.5, ha="center", va="center")
    rbox(ax, 69, 79, 30, 12, "#e1effd")
    ax.text(84, 89, "直した後の案", fontsize=10, color="#555", ha="center", va="top")
    ax.text(84, 83.5, "mise run lint", fontsize=10.5, ha="center", va="center", family="monospace")

    cols = [
        (1, "言葉だけで探す", "skip, compilation, just,\nrun, mise", "判断でない語も拾う", "1 割前後", "#888"),
        (35, "案の違いだけで探す", "xcodebuild, -scheme, App, build,\nmise, run, lint", "人が気にしていない違いも拾う。\n人が何も指していなくても何か出す", "1 割前後", "#888"),
        (69, "両方を突き合わせる", "mise", "違いの中で、言葉に出てくるものだけ", "7 割台", BLUE),
    ]
    for x, t, got, note, acc, c in cols:
        hl = c == BLUE
        rbox(ax, x, 6, 30, 62, "#e6f4e6" if hl else "#f4f4f4", "#7a7" if hl else "#bbb", 1.4 if hl else 1)
        ax.text(x + 15, 65, t, fontsize=12.5, ha="center", va="top", weight="bold")
        ax.text(x + 15, 56, "拾ったもの", fontsize=9.5, color="#777", ha="center", va="top")
        ax.text(x + 15, 50, got, fontsize=11, ha="center", va="top", color=ORANGE if hl else "#333")
        ax.text(x + 15, 36, note, fontsize=10, ha="center", va="top", color="#555")
        ax.text(x + 15, 21, "拾ったもののうち\n正解だった割合", fontsize=9.5, color="#777", ha="center", va="top")
        ax.text(x + 15, 12.5, acc, fontsize=17, ha="center", va="center", color=c)
    ax.text(100, 0, "例は説明用に作ったもの。割合は正解を付けた 340 場面での値", fontsize=9, color="#999", ha="right")
    fig.tight_layout()
    fig.savefig(OUT / "story_why_both.png")
    plt.close(fig)


def prior_work():
    rows = [
        ("人の修正を規則にする\n(TellOnce ほか)", [1, 0, 0, 0], "md に足す規則"),
        ("押し返しの分類\n(Tang ら)", [1, 0, 0, 0], "エージェントの失敗の種類"),
        ("確認の要否を学ぶ\n(Hedwig)", [0, 0, 0, 0], "人に聞くかどうか"),
        ("md の中身の調査\n(Agent READMEs ほか)", [0, 0, 0, 1], "md に書かれていること"),
        ("本研究", [1, 1, 1, 1], "人が下した判断の中身と、\nそれが md にあるか"),
    ]
    heads = ["人の言葉", "止められた案", "直した後の案\n(案の違い)", "md・スキル"]
    fig, ax = plt.subplots(figsize=(10.5, 5.2))
    ax.set_xlim(0, 100); ax.set_ylim(-6, 100); ax.axis("off")
    xs = [36, 47.5, 59, 70.5]
    ax.text(xs[0] - 5, 99, "主に使うもの", fontsize=11, color="#555", va="top")
    ax.text(80, 99, "出すもの", fontsize=11, color="#555", va="top")
    for x, h in zip(xs, heads):
        ax.text(x, 91, h, fontsize=10, ha="center", va="top")
    for i, (name, use, out) in enumerate(rows):
        y = 72 - i * 14.5
        me = name == "本研究"
        if me:
            ax.add_patch(FancyBboxPatch((0.5, y - 6), 99, 12, boxstyle="round,pad=0.4", fc="#e6f4e6", ec="#7a7"))
        ax.text(1.5, y, name, fontsize=10.5, va="center", weight="bold" if me else "normal")
        for x, u in zip(xs, use):
            ax.text(x, y, "●" if u else "–", fontsize=14 if u else 12, ha="center", va="center",
                    color=(BLUE if me else "#333") if u else "#bbb")
        ax.text(80, y, out, fontsize=10.5, va="center", color=BLUE if me else "#333")
    ax.text(1.5, -3, "Hedwig は「承認したか・却下したか」の記録だけを使う(言葉も案の中身も見ない)", fontsize=9, color="#888")
    fig.tight_layout()
    fig.savefig(OUT / "story_prior_work.png")
    plt.close(fig)


why_both()
prior_work()
print("ok")
