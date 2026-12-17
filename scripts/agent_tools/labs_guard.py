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
import select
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


def file_args_outside_trial(args: list[str]) -> str | None:
    """`--file PATH` / `--file=PATH` のうち、試行ディレクトリ（SEMCAT_TRIAL_DIR）の外を指すもの。

    2026-12-17（r2）追加：ラッパーはエージェントの代わりにファイルを読む（query --file）か、Labs CLI に読ませる
    （semantic knowledge --file など）。試行ディレクトリの外（プロジェクト本体や他の試行）を読めないようにする。
    `-`（標準入力）は対象外。SEMCAT_TRIAL_DIR がなければ（手動実行など）検査しない。
    """
    root = os.environ.get("SEMCAT_TRIAL_DIR")
    if not root:
        return None
    root = os.path.realpath(root)
    for i, a in enumerate(args):
        if a == "--file" and i + 1 < len(args):
            val = args[i + 1]
        elif a.startswith("--file="):
            val = a.split("=", 1)[1]
        else:
            continue
        if val == "-":
            continue
        rp = os.path.realpath(val)
        if not (rp == root or rp.startswith(root + os.sep)):
            return val
    return None


def main(argv: list[str]) -> int:
    args = strip_workspace(argv)
    if not args:
        return deny("no command")
    outside = file_args_outside_trial(args)
    if outside:
        return deny(f"--file outside the trial directory: {outside}")
    head = args[0]
    if head == "version":
        return run_labs(args).returncode
    if head == "query":
        # 2026-12-16 修正：Labs CLI と同じく `--sql=<sql>`・`--file=PATH` の形も受け付ける。
        # 以前は `--sql=...` や `--help`、位置引数の SQL を「標準入力から読む」扱いにし、空の SQL を実行して
        # INVALID_QUERY を返していた（本物の CLI なら SQL を実行するか、使い方を示す）。
        # SQL の指定がない呼び出しで標準入力も空のときは、本物の CLI に渡して使い方のエラーをそのまま返す（何も実行されない）。
        rest = args[1:]
        sql = None
        for i, a in enumerate(rest):
            if a in ("--sql", "--file") and i + 1 < len(rest):
                val = rest[i + 1]
            elif a.startswith("--sql=") or a.startswith("--file="):
                val = a.split("=", 1)[1]
            else:
                continue
            if a.startswith("--sql"):
                sql = val
            else:
                with open(val, encoding="utf-8") as f:
                    sql = f.read()
            break
        if sql is None and "--stdin" in rest:
            sql = sys.stdin.read()
        elif sql is None:
            # 位置引数だけの呼び出しなどで標準入力を待つと、Claude Code の Bash ツールの標準入力（閉じないパイプ）で
            # 止まってしまう（2026-12-16、N06-D で 20 分止まった）。1秒以内に読めるデータがあるときだけ読む
            # （`echo ... | scalardb-analytics query` の形は従来どおり動く）。
            ready = not sys.stdin.isatty() and select.select([sys.stdin], [], [], 1.0)[0]
            sql = sys.stdin.read() if ready else ""
        if not sql.strip():
            p = run_labs(args)
            log({"ts": time.time(), "tool": "labs-read", "args": args, "ok": False, "note": "query without SQL"})
            sys.stdout.write(p.stdout)
            sys.stderr.write(p.stderr[-2000:])
            return p.returncode or 2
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
