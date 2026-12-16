"""変更試験の図: 業務ルールの変更で正解が変わった10問について、v1 と v2 の正答数を方式別に並べる。
  uv run --with matplotlib python scripts/plot_change_test.py
出力: results/figures/change_test.{png,svg,csv}
"""
import csv, json
from pathlib import Path
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
plt.rcParams["font.family"] = ["Hiragino Sans", "Hiragino Kaku Gothic Pro", "Noto Sans CJK JP", "IPAexGothic", "sans-serif"]  # Linux は Noto Sans CJK JP など
ROOT = Path(__file__).resolve().parents[1]
RUNS = {"v1": "pilot-haiku-abc-v1-r2", "v2": "main-haiku-abc-v2"}
LABELS = {"A": "A スキーマのみ", "B": "B プロンプト", "C": "C Agent Skills"}
COL = {"v1": "#84b9f3", "v2": "#1b64be"}  # 青の単色ランプ（同じ指標の新旧）
g1 = json.load(open(ROOT / "evaluation/ground_truth/v1.json"))["items"]
g2 = json.load(open(ROOT / "evaluation/ground_truth/v2.json"))["items"]
chg = [k for k in g1 if json.dumps(g1[k]["expected"], sort_keys=True) != json.dumps(g2[k]["expected"], sort_keys=True)]
res = {}
for v, run in RUNS.items():
    rows = {(r["question_id"], r["method"]): r for r in csv.DictReader(open(ROOT / f"results/runs/{run}/results.csv"))}
    for m in LABELS:
        res[(v, m)] = sum(rows[(q, m)]["outcome"] == "correct" for q in chg)
out = ROOT / "results/figures"; out.mkdir(parents=True, exist_ok=True)
with open(out / "change_test.csv", "w", newline="") as f:
    w = csv.writer(f); w.writerow(["method", "v1_correct", "v2_correct", "n_changed_questions"])
    for m in LABELS: w.writerow([m, res[("v1", m)], res[("v2", m)], len(chg)])
fig, ax = plt.subplots(figsize=(7, 3.2), dpi=200)
ms = list(LABELS); y = list(range(len(ms)))[::-1]; h = 0.34
for i, v in enumerate(["v1", "v2"]):
    ys = [yy + (h / 2 + 0.02) * (1 if v == "v1" else -1) for yy in y]
    vals = [res[(v, m)] for m in ms]
    ax.barh(ys, vals, height=h, color=COL[v], label=f"{v}（{'変更前' if v=='v1' else '変更後'}のルール）")
    for yy, val in zip(ys, vals):
        ax.text(val + 0.15, yy, str(val), va="center", fontsize=9, color="#191919")
ax.set_yticks(y, [LABELS[m] for m in ms], fontsize=10, color="#191919")
ax.set_xlim(0, len(chg) + 0.8); ax.set_xlabel(f"正答数（ルール変更で答えが変わる {len(chg)} 問）", fontsize=9, color="#666666")
ax.xaxis.grid(True, color="#e6e6e6"); ax.set_axisbelow(True)
for s in ("top", "right", "left"): ax.spines[s].set_visible(False)
ax.spines["bottom"].set_color("#e6e6e6"); ax.tick_params(axis="y", length=0); ax.tick_params(axis="x", colors="#666666", labelsize=8)
ax.legend(loc="lower left", bbox_to_anchor=(0, 1.0), ncol=2, frameon=False, fontsize=8.5)
fig.text(0.01, 0.01, "Haiku 5.5、各質問1回。v1 と v2 は別の試行。少数試行のため一般化しない。", fontsize=7.5, color="#666666")
fig.tight_layout(rect=(0, 0.05, 1, 1))
for ext in ("png", "svg"): fig.savefig(out / f"change_test.{ext}", facecolor="white")
print(open(out / "change_test.csv").read())
