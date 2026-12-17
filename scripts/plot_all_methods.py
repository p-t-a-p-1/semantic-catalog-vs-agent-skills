"""A〜C の run と D・E の run を方式ごとに合わせ、版（v1・v2）ごとに判定内訳の図と表を1つ作る。

  uv run --with matplotlib python scripts/plot_all_methods.py            # D・E は2回目の条件（r2）の run
  uv run --with matplotlib python scripts/plot_all_methods.py --de first # D・E は初回の条件の run
  uv run --with matplotlib python scripts/plot_all_methods.py --de both  # D・E の初回と r2 を並べる

出力: results/figures/outcomes_all_<v>.{png,svg,csv}（--de first は outcomes_all_<v>_de-first.*、both は _de-both.*）
配色・順序・ラベルは scripts/plot_pilot.py と同じ。A〜C と D・E は別の日・別の run である点を図の注に書く。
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

sys.path.insert(0, str(Path(__file__).resolve().parent))
from plot_pilot import GRID, METHOD_LABELS, OUTCOMES, TEXT, TEXT2  # noqa: E402

plt.rcParams["font.family"] = ["Hiragino Sans", "Hiragino Kaku Gothic Pro", "Noto Sans CJK JP", "IPAexGothic", "sans-serif"]
ROOT = Path(__file__).resolve().parents[1]
# 方式 → run。A〜C は既存の run、D・E は Semantic Catalog の構築・レビュー後の run
# D・E の run は2つの条件がある（docs/constraints-and-open-issues.md の P3〜P13）。
#   first: 初回の条件（2026-12-16、Haiku の Generator、定義のみの用語集、フックなし）
#   r2:    2回目の条件（2026-12-17、Sonnet の Generator、定義＋手順の用語集、Bash のフックあり）。既定
ABC = {"v1": "pilot-haiku-abc-v1-r2", "v2": "main-haiku-abc-v2"}
DE = {"first": {"v1": "main-haiku-de-v1", "v2": "main-haiku-de-v2"},
      "r2": {"v1": "main-haiku-de-v1-r2", "v2": "main-haiku-de-v2-r2"}}
DE_LABEL = {"first": "初回", "r2": "r2"}


def runs_for(ver: str, de: str) -> list[tuple[str, str, str]]:
    """(表示キー, 方式, run) の並び。both のときは D・E を初回と r2 の2行ずつにする。"""
    out = [(m, m, ABC[ver]) for m in "ABC"]
    for m in "DE":
        if de == "both":
            out += [(f"{m}:{c}", m, DE[c][ver]) for c in ("first", "r2")]
        else:
            out.append((m, m, DE[de][ver]))
    return out


def rows_for(run: str, method: str) -> list[dict]:
    p = ROOT / "results/runs" / run / "results.csv"
    if not p.exists():
        return []
    return [r for r in csv.DictReader(p.open(encoding="utf-8")) if r["method"] == method]


def label_of(key: str) -> str:
    m, _, cond = key.partition(":")
    return METHOD_LABELS[m] + (f"（{DE_LABEL[cond]}）" if cond else "")


def plot(ver: str, de: str = "r2") -> None:
    table, runs_used = [], {}
    for key, m, run in runs_for(ver, de):
        rs = rows_for(run, m)
        if not rs:
            continue
        runs_used[key] = run
        c = Counter(r["outcome"] for r in rs)
        lat = [int(r["latency_ms"]) for r in rs if r["latency_ms"]]
        tin = [int(r["input_tokens"]) for r in rs if r["input_tokens"]]
        tout = [int(r["output_tokens"]) for r in rs if r["output_tokens"]]
        table.append({"method": key, "run": run, "n": len(rs), **{k: c.get(k, 0) for k, _, _ in OUTCOMES},
                      "latency_median_s": round(st.median(lat) / 1000, 1) if lat else None,
                      "input_tokens_median": int(st.median(tin)) if tin else None,
                      "output_tokens_median": int(st.median(tout)) if tout else None})
    out = ROOT / "results/figures"
    out.mkdir(parents=True, exist_ok=True)
    stem = f"outcomes_all_{ver}" + ("" if de == "r2" else f"_de-{de}")
    with (out / f"{stem}.csv").open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(table[0]))
        w.writeheader()
        w.writerows(table)

    methods = [t["method"] for t in table]
    present = {t2 for t in table for t2 in (k for k, _, _ in OUTCOMES) if t[t2]}
    outcomes = [o for o in OUTCOMES if o[0] in present]
    fig, ax = plt.subplots(figsize=(8, 0.62 * len(methods) + 1.8), dpi=200)
    y = list(range(len(methods)))[::-1]
    for i, (key, label, color) in enumerate(outcomes):
        lefts = [sum(t[k] for k, _, _ in outcomes[:i]) for t in table]
        vals = [t[key] for t in table]
        ax.barh(y, vals, left=lefts, height=0.56, color=color, edgecolor="white", linewidth=2, label=label)
        for yi, l, v in zip(y, lefts, vals):
            if v >= 2:
                ax.text(l + v / 2, yi, str(v), ha="center", va="center", fontsize=10, color=TEXT)
    ax.set_yticks(y, [label_of(m) for m in methods], fontsize=10, color=TEXT)
    n = max(t["n"] for t in table)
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
    abc = sorted({r for m, r in runs_used.items() if m[0] in "ABC"})
    de_runs = sorted({r for m, r in runs_used.items() if m[0] in "DE"})
    fig.text(0.01, 0.035, f"ルール {ver}、試行のモデルは Haiku 5.5、各質問1回。A〜C: {', '.join(abc)}　D・E: {', '.join(de_runs) or '未実行'}",
             fontsize=7.5, color=TEXT2)
    cond = {"r2": "D・E は2回目の条件（Sonnet の Generator で構築し AI が owner を代行してレビューした Catalog、Bash フックあり）。",
            "first": "D・E は初回の条件（Haiku の Generator、定義のみの用語集、Bash フックなし）。",
            "both": "D・E の初回と r2 は条件が違う（Generator・用語集・Bash フック）。"}[de]
    fig.text(0.01, 0.005, "A〜C と D・E は別の日の別 run。" + cond + "少数試行のため一般化しない。",
             fontsize=7.5, color=TEXT2)
    fig.tight_layout(rect=(0, 0.07, 1, 1))
    for ext in ("png", "svg"):
        fig.savefig(out / f"{stem}.{ext}", facecolor="white")
    print(f"wrote {out}/{stem}.png, .svg, .csv")


if __name__ == "__main__":
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument("versions", nargs="*", default=["v1", "v2"])
    ap.add_argument("--de", choices=["r2", "first", "both"], default="first", help="D・E に使う run（既定 first。r2 は構築途中で中断したため未実行）")
    a = ap.parse_args()
    for v in a.versions:
        plot(v, a.de)
