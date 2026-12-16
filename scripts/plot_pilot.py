"""試験運転の結果（results.csv）から、方式別の判定内訳の図と表を作る。

  uv run --with matplotlib python scripts/plot_pilot.py results/runs/pilot-haiku-abc-v1-r2

出力: <run>/figures/outcomes.{png,svg} と <run>/figures/outcomes.csv
配色は dataviz の参照パレット（青・アクア・オレンジ）。validate_palette.js で全項目合格を確認済み。
白地とのコントラストが 3:1 未満の色があるため、各区間に件数を直接書き、表も出力する。
"""
from __future__ import annotations

import csv
import statistics as st
import sys
from collections import Counter
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

plt.rcParams["font.family"] = ["Hiragino Sans", "Hiragino Kaku Gothic Pro", "Noto Sans CJK JP", "IPAexGothic", "sans-serif"]  # Linux は Noto Sans CJK JP など

METHOD_LABELS = {"A": "A スキーマのみ", "B": "B プロンプト", "C": "C Agent Skills",
                 "D": "D Semantic Catalog", "E": "E Skills＋Catalog"}
# 積み上げ順と色（隣接ペアで検査済み）。実行失敗は今回0件だが、出た場合に備えて末尾に置く。
OUTCOMES = [("correct", "正答", "#257de0"), ("clarification_ok", "適切な確認・保留", "#00b894"),
            ("incorrect", "誤答", "#f47230"), ("execution_failure", "実行失敗", "#6a4ce2")]
TEXT, TEXT2, GRID = "#191919", "#666666", "#e6e6e6"


def main(run_dir: Path) -> None:
    rows = list(csv.DictReader((run_dir / "results.csv").open(encoding="utf-8")))
    methods = [m for m in METHOD_LABELS if any(r["method"] == m for r in rows)]
    outcomes = [o for o in OUTCOMES if any(r["outcome"] == o[0] for r in rows)]
    table = []
    for m in methods:
        rs = [r for r in rows if r["method"] == m]
        c = Counter(r["outcome"] for r in rs)
        lat = [int(r["latency_ms"]) for r in rs if r["latency_ms"]]
        tin = [int(r["input_tokens"]) for r in rs if r["input_tokens"]]
        table.append({"method": m, "n": len(rs), **{k: c.get(k, 0) for k, _, _ in OUTCOMES},
                      "latency_median_s": round(st.median(lat) / 1000, 1) if lat else None,
                      "input_tokens_median": int(st.median(tin)) if tin else None})

    out = run_dir / "figures"
    out.mkdir(exist_ok=True)
    with (out / "outcomes.csv").open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(table[0]))
        w.writeheader()
        w.writerows(table)

    fig, ax = plt.subplots(figsize=(8, 0.62 * len(methods) + 1.6), dpi=200)
    y = list(range(len(methods)))[::-1]
    for (key, label, color) in outcomes:
        lefts = [sum(t[k] for k, _, _ in outcomes[: outcomes.index((key, label, color))]) for t in table]
        vals = [t[key] for t in table]
        ax.barh(y, vals, left=lefts, height=0.56, color=color, edgecolor="white", linewidth=2, label=label)
        for yi, l, v in zip(y, lefts, vals):
            if v >= 2:
                ax.text(l + v / 2, yi, str(v), ha="center", va="center", fontsize=10, color=TEXT)
    ax.set_yticks(y, [METHOD_LABELS[m] for m in methods], fontsize=10, color=TEXT)
    n = table[0]["n"]
    ax.set_xlim(0, n)
    ax.set_xlabel(f"質問数（各方式 {n} 問）", fontsize=9, color=TEXT2)
    ax.xaxis.grid(True, color=GRID, linewidth=0.8)
    ax.set_axisbelow(True)
    for s in ("top", "right", "left"):
        ax.spines[s].set_visible(False)
    ax.spines["bottom"].set_color(GRID)
    ax.tick_params(axis="x", colors=TEXT2, labelsize=9)
    ax.tick_params(axis="y", length=0)
    ax.legend(ncol=len(outcomes), loc="lower left", bbox_to_anchor=(0, 1.02), frameon=False, fontsize=9,
              handlelength=1.2, labelcolor=TEXT)
    model = rows[0]["model"].split(".")[-1]
    fig.text(0.01, 0.01, f"試験運転 {run_dir.name}（{model}、各質問1回）。少数試行のため一般化しない。",
             fontsize=7.5, color=TEXT2)
    fig.tight_layout(rect=(0, 0.04, 1, 1))
    for ext in ("png", "svg"):
        fig.savefig(out / f"outcomes.{ext}", facecolor="white")
    print(f"wrote {out}/outcomes.png, .svg, .csv")


if __name__ == "__main__":
    main(Path(sys.argv[1]))
