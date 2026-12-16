"""正解データを v1・v2 の業務定義でそれぞれ計算し、evaluation/ground_truth/ に保存する。

このディレクトリは評価対象エージェントの作業ディレクトリに複製されず、ツールからも参照できない
（scripts/run_trials.py は試行ごとに /tmp 配下の新しい作業ディレクトリを作る）。
使い方: uv run python evaluation/reference/build_ground_truth.py
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from metrics import STORE_KEYS, V1, V2, Data, compute  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "evaluation" / "ground_truth"
TOL = {"yen": 0.5, "count": 0, "percent": 0.1, "percent_map": 0.1, "yen_map": 0.5}
HOLD = {"undefined": ["cannot_answer", "clarification"], "ambiguous": ["clarification", "cannot_answer"]}


def main() -> None:
    qs = json.loads((ROOT / "datasets/questions/questions.json").read_text())
    manifest = json.loads((ROOT / "datasets/generated/manifest.json").read_text())
    data = Data()
    res = {"v1": compute(V1, data), "v2": compute(V2, data)}
    cats = sorted({p["category"] for p in data.products.values()})
    OUT.mkdir(parents=True, exist_ok=True)
    for ver in ("v1", "v2"):
        r = res[ver]
        items = {}
        for q in qs["questions"]:
            qid, at = q["id"], q["answer_type"]
            item = {"category": q["category"], "answer_type": at, "rule_ids": q["rule_ids"],
                    "acceptable_status": ["answer"], "tolerance": TOL.get(at, 0)}
            if at == "hold":
                item["acceptable_status"] = HOLD["undefined"]
                item["expected"] = None
            elif at == "ambiguous":
                item["acceptable_status"] = HOLD["ambiguous"] + ["answer_with_assumptions"]
                item["interpretations"] = r["interpretations"][qid]
                item["expected"] = None
            else:
                item["expected"] = r["truth"][qid]
                item["distractors"] = r["distractors"].get(qid, {})
                if ver == "v2":
                    v1v = res["v1"]["truth"][qid]
                    item["changed_from_v1"] = v1v != r["truth"][qid]
                    if item["changed_from_v1"]:
                        item["distractors"]["stale_definition"] = v1v
            if at == "entity" or q.get("keys") == "stores":
                item["aliases"] = {str(k): v for k, v in STORE_KEYS.items()}
            if q.get("keys") == "categories":
                item["aliases"] = {c: [c] for c in cats}
            if isinstance(q.get("keys"), dict):
                item["aliases"] = q["keys"]
            items[qid] = item
        doc = {"rule_version": ver, "dataset_version": f"{manifest['generator_version']}-seed{manifest['seed']}",
               "dataset_hash": manifest["dataset_hash"], "reference_date": "2026-06-30",
               "computed_by": "evaluation/reference/metrics.py (CSV から直接計算。DB・エージェントとは独立)",
               "human_verified": False, "human_verified_by": None, "items": items}
        (OUT / f"{ver}.json").write_text(json.dumps(doc, ensure_ascii=False, indent=1) + "\n")
        print(ver, {k: v["expected"] for k, v in items.items() if v["expected"] is not None})
    changed = [k for k, v in json.loads((OUT / "v2.json").read_text())["items"].items() if v.get("changed_from_v1")]
    print("v2 で正解が変わる質問:", changed)


if __name__ == "__main__":
    main()
