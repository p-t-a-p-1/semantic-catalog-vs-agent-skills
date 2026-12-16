"""エージェント用ツールの共通部分。標準ライブラリだけを使う（python -I で実行される）。

Analytics Labs CLI を呼び、結果の行数を SEMCAT_MAX_ROWS で切り詰め、実行ログを SEMCAT_SQL_LOG
（試行の作業ディレクトリの外）に JSON Lines で残す。
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
import time

LABS = os.environ["SEMCAT_LABS_BIN"]
MAX_ROWS = int(os.environ.get("SEMCAT_MAX_ROWS", "200"))
TIME_LIMIT = os.environ.get("SEMCAT_TIME_LIMIT", "30")
LOG = os.environ.get("SEMCAT_SQL_LOG")


def log(rec: dict) -> None:
    if LOG:
        with open(LOG, "a", encoding="utf-8") as f:
            f.write(json.dumps(rec, ensure_ascii=False) + "\n")


def run_labs(args: list[str], stdin: str | None = None, timeout: int = 120) -> subprocess.CompletedProcess:
    return subprocess.run([LABS, *args], input=stdin, capture_output=True, text=True, timeout=timeout)


def cap_rows(stdout: str) -> tuple[str, dict]:
    """query-result の JSON を行数上限で切り詰める。"""
    info = {"rows": None, "truncated": None}
    try:
        doc = json.loads(stdout.strip().splitlines()[-1])
    except (ValueError, IndexError):
        return stdout, info
    if doc.get("schema") == "scalardb-analytics/query-result":
        rows = doc.get("rows", [])
        info["rows"] = len(rows)
        if len(rows) > MAX_ROWS:
            doc["rows"] = rows[:MAX_ROWS]
            doc["truncated"] = True
        info["truncated"] = doc.get("truncated")
        return json.dumps(doc, ensure_ascii=False) + "\n", info
    return stdout, info


def query(sql: str, tool: str) -> int:
    t0 = time.time()
    try:
        p = run_labs(["query", "--time-limit-seconds", TIME_LIMIT, "--stdin"], stdin=sql,
                     timeout=int(TIME_LIMIT) + 60)
    except subprocess.TimeoutExpired:
        log({"ts": t0, "tool": tool, "sql": sql, "ok": False, "error": "WRAPPER_TIMEOUT",
             "elapsed_ms": int((time.time() - t0) * 1000)})
        print(json.dumps({"schema": "scalardb-analytics/error", "code": "TIME_LIMIT_EXCEEDED",
                          "message": "query did not finish"}))
        return 1
    out, info = cap_rows(p.stdout)
    ok = p.returncode == 0 and '"scalardb-analytics/query-result"' in p.stdout
    err = None
    if not ok:
        try:
            err = json.loads(p.stdout.strip().splitlines()[-1]).get("code")
        except (ValueError, IndexError):
            err = f"exit {p.returncode}"
    log({"ts": t0, "tool": tool, "sql": sql, "ok": ok, "error": err, **info,
         "elapsed_ms": int((time.time() - t0) * 1000)})
    sys.stdout.write(out)
    if p.stderr.strip() and not ok:
        sys.stderr.write(p.stderr[-2000:])
    return p.returncode
