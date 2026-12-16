"""A〜C 用の読み取り専用 SQL ツール `sql`。

  sql query "<SELECT 文>"     （または標準入力から: sql query < file.sql）
  sql tables                 （登録ソースのテーブルと列）

実体は ScalarDB Analytics Labs の `query` / `metadata list`（Physical Catalog のみのワークスペース）。
Labs は SELECT 1文以外を DuckDB のパーサで拒否し、DB 側も読み取り専用ユーザーで接続している。
"""
from __future__ import annotations

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))  # python -I でも自分の隣のモジュールを読む
from _labs import query, run_labs

USAGE = 'usage: sql query "<SELECT ...>" | sql tables'


def main(argv: list[str]) -> int:
    if not argv:
        print(USAGE, file=sys.stderr)
        return 2
    cmd, rest = argv[0], argv[1:]
    if cmd == "query":
        sql = " ".join(rest) if rest else sys.stdin.read()
        if not sql.strip():
            print(USAGE, file=sys.stderr)
            return 2
        return query(sql, tool="sql")
    if cmd == "tables":
        rc = 0
        for src in ("ec", "store"):
            p = run_labs(["metadata", "list", "--source", src])
            sys.stdout.write(p.stdout)
            rc = rc or p.returncode
        return rc
    print(USAGE, file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
