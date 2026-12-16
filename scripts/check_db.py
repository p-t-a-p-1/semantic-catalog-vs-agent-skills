"""スモーク用の DB 検査：シードの行数がマニフェストと一致するか、読み取り専用ユーザーで書き込みが拒否されるか。
結果は results/smoke/db_checks.json。使い方: uv run python scripts/check_db.py
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import psycopg
import pymysql

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "evaluation/reference"))
from check_reference_sql import load_env  # noqa: E402


def main() -> int:
    env = load_env()
    man = json.loads((ROOT / "datasets/generated/manifest.json").read_text())["tables"]
    pw = env["SEMCAT_RO_PASSWORD"]
    res = {"row_counts": {}, "write_rejected": {}}
    pg = psycopg.connect(host="127.0.0.1", port=25432, dbname="ec_db", user="semcat_ro", password=pw, autocommit=True)
    my = pymysql.connect(host="127.0.0.1", port=23306, database="store_db", user="semcat_ro", password=pw, autocommit=True)
    for name, info in man.items():
        db, table = name.split("/")
        if db == "postgres":
            with pg.cursor() as c:
                c.execute(f"SELECT count(*) FROM {table}")
                n = c.fetchone()[0]
        else:
            with my.cursor() as c:
                c.execute(f"SELECT count(*) FROM {table}")
                n = c.fetchone()[0]
        res["row_counts"][name] = {"expected": info["rows"], "actual": n, "match": n == info["rows"]}
    attempts = {
        "postgres_insert": (pg, "INSERT INTO members (member_id, email, joined_on) VALUES ('X0001', 'x@example.com', '2026-01-01')"),
        "postgres_update": (pg, "UPDATE ec_orders SET status = 'cancelled' WHERE order_id = 5000001"),
        "postgres_create": (pg, "CREATE TABLE public.hack (id int)"),
        "mysql_insert": (my, "INSERT INTO stores VALUES (9, 'x', 'x', '2026-01-01')"),
        "mysql_delete": (my, "DELETE FROM store_returns"),
        "mysql_create": (my, "CREATE TABLE hack (id int)"),
    }
    for k, (conn, sql) in attempts.items():
        try:
            with conn.cursor() as c:
                c.execute(sql)
            res["write_rejected"][k] = {"rejected": False, "error": None}
        except Exception as e:  # noqa: BLE001  拒否されることを確かめるのが目的
            res["write_rejected"][k] = {"rejected": True, "error": f"{type(e).__name__}: {str(e).splitlines()[0][:160]}"}
    with pg.cursor() as c:
        c.execute("SHOW statement_timeout")
        res["postgres_statement_timeout"] = c.fetchone()[0]
        c.execute("SHOW default_transaction_read_only")
        res["postgres_default_transaction_read_only"] = c.fetchone()[0]
    with my.cursor() as c:
        c.execute("SELECT @@max_execution_time, @@time_zone")
        res["mysql_max_execution_time_ms"], res["mysql_time_zone"] = c.fetchone()
    ok = all(v["match"] for v in res["row_counts"].values()) and all(v["rejected"] for v in res["write_rejected"].values())
    res["all_ok"] = ok
    out = ROOT / "results/smoke/db_checks.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(res, ensure_ascii=False, indent=1) + "\n")
    print(json.dumps(res, ensure_ascii=False, indent=1))
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
