"""変更試験の図: 業務ルールの変更で正解が変わった10問について、v1 と v2 の正答数を方式別に並べる。
  uv run --with matplotlib python scripts/plot_change_test.py            # D・E は2回目の条件（r2）の run
  uv run --with matplotlib python scripts/plot_change_test.py --de first # D・E は初回の条件の run
  uv run --with matplotlib python scripts/plot_change_test.py --de both  # D・E の初回と r2 を並べる
出力: results/figures/change_test.{png,svg,csv}（first は change_test_de-first.*、both は change_test_de-both.*）

A〜C と D・E は別の run（D・E は Semantic Catalog を構築・レビューした後に実行）。各版で、
RUNS に並べた run を順に読み、方式ごとに最初に見つかった run の結果を使う。run が無い方式は図に出さない。
"""
import argparse, csv, json
from pathlib import Path
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
plt.rcParams["font.family"] = ["Hiragino Sans", "Hiragino Kaku Gothic Pro", "Noto Sans CJK JP", "IPAexGothic", "sans-serif"]  # Linux は Noto Sans CJK JP など
ROOT = Path(__file__).resolve().parents[1]
ap = argparse.ArgumentParser()
ap.add_argument("--de", choices=["r2", "first", "both"], default="first", help="D・E に使う run（既定 first。r2 は構築途中で中断したため未実行）")
DE_MODE = ap.parse_args().de
ABC = {"v1": "pilot-haiku-abc-v1-r2", "v2": "main-haiku-abc-v2"}
DE = {"first": {"v1": "main-haiku-de-v1", "v2": "main-haiku-de-v2"},          # 初回の条件
      "r2": {"v1": "main-haiku-de-v1-r2", "v2": "main-haiku-de-v2-r2"}}      # 2回目の条件（既定）
ALL_LABELS = {"A": "A スキーマのみ", "B": "B プロンプト", "C": "C Agent Skills",
              "D": "D Semantic Catalog", "E": "E Skills＋Catalog"}
if DE_MODE == "both":
    ALL_LABELS = {"A": ALL_LABELS["A"], "B": ALL_LABELS["B"], "C": ALL_LABELS["C"],
                  "D:first": "D Semantic Catalog（初回）", "D:r2": "D Semantic Catalog（r2）",
                  "E:first": "E Skills＋Catalog（初回）", "E:r2": "E Skills＋Catalog（r2）"}
# 版 → [(表示キー, 方式, run)]
RUNS = {v: [(m, m, ABC[v]) for m in "ABC"] +
           ([(f"{m}:{c}", m, DE[c][v]) for m in "DE" for c in ("first", "r2")] if DE_MODE == "both"
            else [(m, m, DE[DE_MODE][v]) for m in "DE"]) for v in ("v1", "v2")}
COL = {"v1": "#84b9f3", "v2": "#1b64be"}  # 青の単色ランプ（同じ指標の新旧）
g1 = json.load(open(ROOT / "evaluation/ground_truth/v1.json"))["items"]
g2 = json.load(open(ROOT / "evaluation/ground_truth/v2.json"))["items"]
chg = [k for k in g1 if json.dumps(g1[k]["expected"], sort_keys=True) != json.dumps(g2[k]["expected"], sort_keys=True)]


def load(v):
    rows = {}
    for key, m, run in RUNS[v]:
        p = ROOT / f"results/runs/{run}/results.csv"
        if not p.exists():
            continue
        for r in csv.DictReader(open(p, encoding="utf-8")):
            if r["method"] == m:
                rows.setdefault((r["question_id"], key), r)
    return rows


rows_v = {v: load(v) for v in RUNS}
LABELS = {m: l for m, l in ALL_LABELS.items() if all(any(k[1] == m for k in rows_v[v]) for v in RUNS)}
res = {}
for v in RUNS:
    for m in LABELS:
        res[(v, m)] = sum(rows_v[v][(q, m)]["outcome"] == "correct" for q in chg if (q, m) in rows_v[v])
out = ROOT / "results/figures"; out.mkdir(parents=True, exist_ok=True)
STEM = "change_test" + ("" if DE_MODE == "r2" else f"_de-{DE_MODE}")
with open(out / f"{STEM}.csv", "w", newline="") as f:
    w = csv.writer(f); w.writerow(["method", "v1_correct", "v2_correct", "n_changed_questions"])
    for m in LABELS: w.writerow([m, res[("v1", m)], res[("v2", m)], len(chg)])
fig, ax = plt.subplots(figsize=(7, 0.7 * len(LABELS) + 1.1), dpi=200)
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
note = "試行のモデルは Haiku 5.5、各質問1回。v1 と v2 は別の試行。少数試行のため一般化しない。"
if any(m[0] in "DE" for m in LABELS):
    note += {"r2": " D・E は A〜C と別の run（2回目の条件 r2：Sonnet の Generator、AI 代行レビューの Catalog）。",
             "first": " D・E は A〜C と別の run（初回の条件）。",
             "both": " D・E は A〜C と別の run。初回と r2 は条件が違う。"}[DE_MODE]
fig.text(0.01, 0.01, note, fontsize=7, color="#666666")
fig.tight_layout(rect=(0, 0.05, 1, 1))
for ext in ("png", "svg"): fig.savefig(out / f"{STEM}.{ext}", facecolor="white")
print(open(out / f"{STEM}.csv").read())
