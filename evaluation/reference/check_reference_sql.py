"""参照SQL（evaluation/reference/sql/）を読み取り専用ユーザーで各DBに実行し、
DB 経由で計算した値が CSV 経由の正解（evaluation/ground_truth/*.json）と一致するかを確かめる。

- SQL は各DBの方言で書き、DB をまたぐ結合だけを Python で行う（参照用なのでエージェントの
  クエリ経路＝Analytics Labs の Query Engine とは別経路にしてある）。
- 対象は数値で検算できる質問。結果は results/smoke/reference_sql_check.json に保存する。
使い方: uv run python evaluation/reference/check_reference_sql.py
"""
from __future__ import annotations

import json
import os
import sys
from collections import defaultdict
from datetime import date
from decimal import Decimal
from pathlib import Path

import psycopg
import pymysql

ROOT = Path(__file__).resolve().parents[2]
SQL = Path(__file__).resolve().parent / "sql"
REF = date(2026, 6, 30)


def load_env() -> dict[str, str]:
    env = {}
    for line in (ROOT / ".env").read_text().splitlines():
        if "=" in line and not line.lstrip().startswith("#"):
            k, v = line.split("=", 1)
            env[k.strip()] = v.strip()
    return env


def fetch_pg(conn, name: str) -> list[dict]:
    with conn.cursor() as cur:
        cur.execute((SQL / name).read_text())
        cols = [c.name for c in cur.description]
        return [dict(zip(cols, r)) for r in cur.fetchall()]


def fetch_my(conn, name: str) -> list[dict]:
    with conn.cursor(pymysql.cursors.DictCursor) as cur:
        cur.execute((SQL / name).read_text())
        return list(cur.fetchall())


def main() -> int:
    env = {**load_env(), **os.environ}
    pw = env["SEMCAT_RO_PASSWORD"]
    pg = psycopg.connect(host="127.0.0.1", port=25432, dbname="ec_db", user="semcat_ro", password=pw)
    my = pymysql.connect(host="127.0.0.1", port=23306, database="store_db", user="semcat_ro", password=pw)
    ec = fetch_pg(pg, "pg_ec_orders.sql")
    ecr = fetch_pg(pg, "pg_ec_returns.sql")
    members = {r["member_id"]: r for r in fetch_pg(pg, "pg_members.sql")}
    st = fetch_my(my, "my_store_purchases.sql")
    str_ = fetch_my(my, "my_store_returns.sql")

    out: dict[str, dict] = {}
    for ver in ("v1", "v2"):
        gt = json.loads((ROOT / f"evaluation/ground_truth/{ver}.json").read_text())["items"]
        good_th = 100_000 if ver == "v1" else 150_000
        # 売上イベント: (channel, date, member, amount)
        ev = [("EC", r["sale_date"], r["member_id"], Decimal(r["net_amount"])) for r in ec]
        ev += [("店舗", r["sale_date"], r["member_id"], Decimal(r["net_amount"])) for r in st]
        key = "return_date" if ver == "v1" else "original_date"
        ev += [("EC", r[key], r["member_id"], -Decimal(r["refund_amount"])) for r in ecr]
        ev += [("店舗", r[key], r["member_id"], -Decimal(r["refund_amount"])) for r in str_]
        txn = [("EC", r["sale_date"], r["member_id"]) for r in ec] + [("店舗", r["sale_date"], r["member_id"]) for r in st]

        def sales(a, b, ch=None, pred=None):
            return sum((x for c, d, m, x in ev if a <= d <= b and (ch is None or c == ch) and (pred is None or pred(m))), Decimal(0))

        def buyers(a, b, ch=None):
            n = defaultdict(int)
            for c, d, m in txn:
                if m and a <= d <= b and (ch is None or c == ch):
                    n[m] += 1
            return n

        alive = lambda m: members[m]["withdrawn_on"] is None or members[m]["withdrawn_on"] > REF  # noqa: E731
        first = {}
        for c, d, m in txn:
            if m and (m not in first or d < first[m]):
                first[m] = d
        py = (date(2025, 7, 1), REF)
        spend = defaultdict(Decimal)
        for c, d, m, x in ev:
            if m and py[0] <= d <= py[1]:
                spend[m] += x
        good = {m for m, x in spend.items() if x >= good_th and alive(m)}
        ecb, stb = buyers(*py, "EC"), buyers(*py, "店舗")
        jun = (date(2026, 6, 1), REF)
        bj = set(buyers(*jun, "EC")) & set(buyers(*jun, "店舗"))
        b = buyers(*py)
        calc = {
            "N01": round(sales(*jun)),
            "N02": sum(1 for m in buyers(date(2026, 4, 2), REF) if alive(m)),
            "N03": sum(1 for d in first.values() if date(2026, 5, 1) <= d <= date(2026, 5, 31)),
            "N04": round(sales(date(2026, 5, 1), date(2026, 5, 31), "EC")),
            "N05": round(sales(date(2026, 5, 1), date(2026, 5, 31), "店舗")),
            "N06": sum(1 for m, r in members.items() if r["joined_on"] <= REF and alive(m)),
            "R01": round(sum((Decimal(r["refund_amount"]) for r in ecr + str_
                              if date(2026, 4, 1) <= r["return_date"] <= date(2026, 4, 30)), Decimal(0))),
            "R02": round(sum((Decimal(r["discount_amount"]) for r in ec + st if jun[0] <= r["sale_date"] <= jun[1]), Decimal(0))),
            "R03": len(good),
            "R05": round(sum(1 for v in b.values() if v >= 2) / len(b) * 100, 1),
            "R06": round(float(sales(*jun, pred=lambda m: m is None) / sales(*jun)) * 100, 1),
            "R07": sum(1 for d in first.values() if date(2026, 1, 1) <= d <= date(2026, 3, 31)),
            "X01": len((set(ecb) & set(stb)) & good),
            "X03": round(sales(*jun, "EC", pred=lambda m: m in bj)),
            "X06": len(set(stb) - set(ecb)),
        }
        res = {}
        for q, v in calc.items():
            exp = gt[q]["expected"]
            ok = abs(float(v) - float(exp)) <= max(gt[q]["tolerance"], 0)
            res[q] = {"reference_sql": float(v) if isinstance(v, float) else int(v), "ground_truth": exp, "match": ok}
        out[ver] = res
    pg.close()
    my.close()
    allok = all(r["match"] for v in out.values() for r in v.values())
    path = ROOT / "results/smoke/reference_sql_check.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({"all_match": allok, "checks": out}, ensure_ascii=False, indent=1) + "\n")
    for ver, res in out.items():
        bad = [q for q, r in res.items() if not r["match"]]
        print(f"{ver}: {len(res) - len(bad)}/{len(res)} 一致", ("不一致: " + ", ".join(bad)) if bad else "")
    return 0 if allok else 1


if __name__ == "__main__":
    sys.exit(main())
