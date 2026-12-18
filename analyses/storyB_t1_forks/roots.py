"""T1-9 の下ごしらえ: clone 済みのリポジトリごとに、最初の commit(親の無い commit)を全部取る。
フォーク・同じプロジェクトの別名は最初の commit を共有する。git は Docker の中で呼ぶ(ホストの git 1.8 は部分クローンを扱えない)。
出力: data/derived/storyB_t1_repo_roots.csv(repo_id・root)
再現: docker compose run --rm -T app python analyses/storyB_t1_forks/roots.py"""
import subprocess
import pandas as pd
st = pd.read_csv("data/repos/_status.csv")
st = st[st.status == "ok"]
rows = []
for r in st.itertuples():
    try:
        out = subprocess.run(["git", "--git-dir", r.path, "rev-list", "--max-parents=0", "--all"], capture_output=True, text=True, timeout=300)
        roots = sorted(set(out.stdout.split()))
    except Exception as e:  # noqa: BLE001
        roots = []
    if not roots:
        rows.append(dict(repo_id=r.repo_id, root=None))
    for x in roots:
        rows.append(dict(repo_id=r.repo_id, root=x))
d = pd.DataFrame(rows)
d.to_csv("data/derived/storyB_t1_repo_roots.csv", index=False)
print("リポジトリ", st.repo_id.nunique(), "root を取れた", d.dropna().repo_id.nunique(), "root の数", d.root.nunique())
