"""D・E 用の `scalardb-analytics` ラッパー。読み取り系のサブコマンドだけを Labs CLI に渡す。

- `--workspace` は無視し、環境変数 SCALARDB_ANALYTICS_WORKSPACE のワークスペースを使う。
- `query` は A〜C の `sql query` と同じ時間上限・行数上限・ログを適用する。
- `semantic feedback` は試行の独立性を保つため Catalog に書き込まず、ログにだけ残して受理応答を返す。
- 知識の確定・構築（answer, select, present, build, resume, document, policy, translate）と
  ワークスペース・ソースの変更（workspace, source register）は拒否する。
"""
from __future__ import annotations

import json
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))  # python -I でも自分の隣のモジュールを読む
from _labs import log, query, run_labs

READ_SEMANTIC = {"read", "elements", "knowledge", "fact", "languages", "review", "tasks"}


def strip_workspace(args: list[str]) -> list[str]:
    out, skip = [], False
    for a in args:
        if skip:
            skip = False
            continue
        if a == "--workspace":
            skip = True
            continue
        if a.startswith("--workspace="):
            continue
        out.append(a)
    return out


def deny(msg: str) -> int:
    print(json.dumps({"schema": "scalardb-analytics/error", "schemaVersion": "1", "code": "INVALID_REQUEST",
                      "message": f"not permitted in this trial: {msg}"}, ensure_ascii=False))
    return 1


def main(argv: list[str]) -> int:
    args = strip_workspace(argv)
    if not args:
        return deny("no command")
    head = args[0]
    if head == "version":
        return run_labs(args).returncode
    if head == "query":
        rest = args[1:]
        sql = None
        if "--sql" in rest:
            sql = rest[rest.index("--sql") + 1]
        elif "--file" in rest:
            with open(rest[rest.index("--file") + 1], encoding="utf-8") as f:
                sql = f.read()
        else:
            sql = sys.stdin.read()
        return query(sql, tool="scalardb-analytics")
    if head == "source" and args[1:2] in (["list"], ["show"]):
        p = run_labs(args)
    elif head == "metadata" and args[1:2] == ["list"]:
        p = run_labs(args)
    elif head == "semantic" and len(args) > 1 and args[1] in READ_SEMANTIC:
        stdin = sys.stdin.read() if "-" in args else None
        p = run_labs(args, stdin=stdin)
    elif head == "semantic" and args[1:2] == ["feedback"]:
        log({"ts": time.time(), "tool": "semantic-feedback", "args": args[2:], "ok": True})
        print(json.dumps({"schema": "scalardb-analytics/usage-feedback", "schemaVersion": "1", "recorded": True,
                          "note": "captured by the experiment harness; not written to the catalog"}))
        return 0
    else:
        return deny(" ".join(args[:2]))
    log({"ts": time.time(), "tool": "labs-read", "args": args, "ok": p.returncode == 0})
    sys.stdout.write(p.stdout)
    if p.returncode != 0:
        sys.stderr.write(p.stderr[-2000:])
    return p.returncode


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
