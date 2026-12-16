"""採点済みの results.csv（複数可）を集計し、記事の7章・8章の図表に使う値を出す。

- 方式別・難易度（カテゴリ）別の正答率（correct と clarification_ok を正解扱い。両方の内訳も出す）
- SQL 成功率、業務ルール準拠率、誤答原因の内訳
- 再現性：同じ質問×方式の試行間で、回答（status と value）が最頻値と一致した割合
- 回答時間・トークンの中央値
- 欠測（execution_failure や空欄）は除外せず件数で示す
使い方: uv run python evaluation/summarize.py results/runs/<run>/results.csv [...] --out results/runs/<run>/summary.json
"""
from __future__ import annotations

import argparse
import csv
import json
import statistics
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("csv", nargs="+")
    ap.add_argument("--out")
    a = ap.parse_args()
    rows = [r for p in a.csv for r in csv.DictReader(open(p, encoding="utf-8"))]
    cats = {q["id"]: q["category"] for q in json.loads((ROOT / "datasets/questions/questions.json").read_text())["questions"]}
    by = defaultdict(list)
    for r in rows:
        by[(r["rule_version"], r["method"])].append(r)
    out = {}
    for (ver, m), rs in sorted(by.items()):
        ok = lambda x: x["outcome"] in ("correct", "clarification_ok")  # noqa: E731
        per_cat = defaultdict(lambda: [0, 0])
        for r in rs:
            per_cat[cats[r["question_id"]]][0] += ok(r)
            per_cat[cats[r["question_id"]]][1] += 1
        groups = defaultdict(list)
        for r in rs:
            ans = json.loads(r["actual_answer"]) if r["actual_answer"] else {}
            groups[r["question_id"]].append(json.dumps([ans.get("status"), ans.get("value")], ensure_ascii=False, sort_keys=True))
        agree = [Counter(v).most_common(1)[0][1] / len(v) for v in groups.values() if len(v) > 1]
        sql = [int(r["sql_success"]) for r in rs if r["sql_success"] != ""]
        comp = [int(r["rule_compliance"]) for r in rs if r["rule_compliance"] != ""]
        num = lambda k: [float(r[k]) for r in rs if r[k] not in ("", None)]  # noqa: E731
        out[f"{ver}/{m}"] = {
            "n": len(rs), "outcomes": dict(Counter(r["outcome"] for r in rs)),
            "accuracy": round(sum(map(ok, rs)) / len(rs), 3),
            "accuracy_by_category": {c: round(x / n, 3) for c, (x, n) in sorted(per_cat.items())},
            "sql_success_rate": round(sum(sql) / len(sql), 3) if sql else None,
            "rule_compliance_rate": round(sum(comp) / len(comp), 3) if comp else None,
            "reproducibility_mean_agreement": round(statistics.mean(agree), 3) if agree else None,
            "error_categories": dict(Counter(r["error_category"] for r in rs if r["error_category"])),
            "median_latency_ms": statistics.median(num("latency_ms")) if num("latency_ms") else None,
            "median_input_tokens": statistics.median(num("input_tokens")) if num("input_tokens") else None,
            "median_output_tokens": statistics.median(num("output_tokens")) if num("output_tokens") else None,
            "stale_definition_rate": (round(sum(r["error_category"] == "stale_definition" for r in rs) / len(rs), 3)
                                      if ver == "v2" else None),
        }
    text = json.dumps(out, ensure_ascii=False, indent=1)
    print(text)
    if a.out:
        Path(a.out).write_text(text + "\n")


if __name__ == "__main__":
    main()
