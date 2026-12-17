"""D・E 用ワークスペースの Semantic Catalog の状態を記録する（構築・レビュー・変更試験の前後で実行）。

Labs CLI の `semantic read --recursive`（ルートの counts と catalogSnapshot）、`semantic review`、
`semantic tasks --state created|running|failed` の出力を、解釈せずにそのまま
results/catalog_snapshots.jsonl に追記する（出力フィールドの詳細は製品側で変わりうるため）。
使い方: uv run python scripts/catalog_snapshot.py --label after-build-v1
"""
from __future__ import annotations

import argparse
import json
import os
import subprocess
import time
import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def labs(args: list[str], env: dict) -> object:
    p = subprocess.run([env["SEMCAT_LABS_BIN"], *args], capture_output=True, text=True, env=env, timeout=300)
    lines = [l for l in p.stdout.splitlines() if l.strip()]
    try:
        return [json.loads(l) for l in lines] if len(lines) > 1 else json.loads(lines[0])
    except (ValueError, IndexError):
        return {"exit": p.returncode, "stdout_tail": p.stdout[-500:], "stderr_tail": p.stderr[-500:]}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--label", required=True)
    a = ap.parse_args()
    cfg = tomllib.loads((ROOT / "config/experiment.toml").read_text())
    out = subprocess.run(["bash", "-c", "source scripts/labs_env.sh && env -0"], cwd=ROOT, capture_output=True)
    env = dict(kv.split("=", 1) for kv in out.stdout.decode().split("\0") if "=" in kv)
    ws = str(ROOT / cfg["labs"]["semantic_workspace"])
    env["SCALARDB_ANALYTICS_WORKSPACE"] = ws
    read = labs(["semantic", "read", "--recursive", "--unconfirmed"], env)
    root = read[0] if isinstance(read, list) else read
    rec = {"ts": time.strftime("%Y-%m-%dT%H:%M:%S%z"), "label": a.label,
           "catalogSnapshot": root.get("catalogSnapshot") if isinstance(root, dict) else None,
           "counts": (root.get("counts") or (root.get("level") or {}).get("counts")) if isinstance(root, dict) else None,
           "review": labs(["semantic", "review"], env),
           "tasks": {s: labs(["semantic", "tasks", "--state", s], env) for s in ("created", "running", "failed")}}
    path = ROOT / "results/catalog_snapshots.jsonl"
    with path.open("a", encoding="utf-8") as f:
        f.write(json.dumps(rec, ensure_ascii=False) + "\n")
    print(json.dumps({k: rec[k] for k in ("label", "catalogSnapshot", "counts")}, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
