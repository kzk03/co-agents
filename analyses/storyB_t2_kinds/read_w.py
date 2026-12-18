"""T2-4 書けそう(W)で名前がどこかに出た 36 件を読んだ判定(2026-12-15、トラック 2。Claude 1 人)。
判定: 書かれている(人の判断と同じ中身。設定に選択が表れているものを含む)/ 逆(そこに書かれたやり方を人が止めた)/ 無い(名前が別の文脈)
再現: dump_w.py の後に docker compose run --rm -T app python analyses/storyB_t2_kinds/read_w.py
"""
import pandas as pd

OUT = "data/derived"
WR = {2: "skill", 5: "doc", 6: "md", 14: "md", 17: "md", 19: "md", 20: "md", 23: "md", 26: "md", 32: "config"}  # 行番号 → 書かれていた置き場所
REV = {29: "doc", 30: "md", 33: "md"}
d = pd.read_csv(f"{OUT}/audit_samples/storyB_t2_kinds_w_written.tsv", sep="\t")
d["判定"] = ["書かれている" if i in WR else "逆" if i in REV else "無い" for i in range(len(d))]
d["置き場所"] = [WR.get(i, REV.get(i, "")) for i in range(len(d))]
d.to_csv(f"{OUT}/audit_samples/storyB_t2_kinds_w_written.tsv", sep="\t", index=False)
A = pd.read_csv(f"{OUT}/storyB_t2_kinds.csv")
W = A[(A.ok == 1) & A.W]
print(f"W {len(W)}(人 {W.user_id.nunique()})・名前がどこかに出て読んだ {len(d)}: " + "・".join(f"{k} {v}" for k, v in d["判定"].value_counts().items()))
w = d[d["判定"] == "書かれている"]
print(f"  書かれていた {len(w)}(人 {w.user_id.nunique()})置き場所 {w['置き場所'].value_counts().to_dict()}")
print(f"  W のうち書かれていた {len(w)}/{len(W)} = {len(w)/len(W)*100:.1f}%・md に {int((w['置き場所'] == 'md').sum())}/{len(W)} = {(w['置き場所'] == 'md').mean()*len(w)/len(W)*100:.1f}%")
