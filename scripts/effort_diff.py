"""v1 → v2 の業務定義変更で、各方式の知識成果物がどれだけ変わるかを数える（変更試験の機械的な工数指標）。

人の作業時間やレビュー件数は results/effort_log.csv に手で記録する。D・E の Catalog 側の変更量は
scripts/catalog_snapshot.py の前後比較で数える（ここでは登録文書の差分だけを数える）。
使い方: uv run python scripts/effort_diff.py [--out results/smoke/effort_artifact_diff.csv]
"""
from __future__ import annotations

import argparse
import csv
import difflib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
IMPL = ROOT / "implementations"
ARTIFACTS = {
    "B": ["b-prompt/generated/{v}/knowledge_prompt.md"],
    "C": ["c-agent-skills/generated/{v}/.claude/skills/minato-retail-analytics/SKILL.md",
          "c-agent-skills/generated/{v}/.claude/skills/minato-retail-analytics/references/definitions.md"],
    "D": ["d-semantic-catalog/generated/{v}/catalog-documents/glossary.md"],
    "E": ["e-skills-plus-catalog/generated/{v}/.claude/skills/minato-retail-analytics/SKILL.md",
          "d-semantic-catalog/generated/{v}/catalog-documents/glossary.md"],
}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out")
    a = ap.parse_args()
    rows = []
    for m, paths in ARTIFACTS.items():
        for p in paths:
            old = (IMPL / p.format(v="v1")).read_text().splitlines()
            new = (IMPL / p.format(v="v2")).read_text().splitlines()
            # 生成ヘッダーと rule-version 行は変更に数えない
            norm = lambda ls: [l for l in ls if "rule-version" not in l]  # noqa: E731
            d = list(difflib.unified_diff(norm(old), norm(new), lineterm="", n=0))
            add = sum(1 for l in d if l.startswith("+") and not l.startswith("+++"))
            rem = sum(1 for l in d if l.startswith("-") and not l.startswith("---"))
            rows.append({"method": m, "artifact": p.format(v="<v>"), "changed": int(add + rem > 0),
                         "lines_added": add, "lines_removed": rem})
    for r in rows:
        print(f"{r['method']}  +{r['lines_added']:<2} -{r['lines_removed']:<2} {r['artifact']}")
    if a.out:
        Path(a.out).parent.mkdir(parents=True, exist_ok=True)
        with open(a.out, "w", newline="") as f:
            w = csv.DictWriter(f, fieldnames=list(rows[0]))
            w.writeheader()
            w.writerows(rows)


if __name__ == "__main__":
    main()
