"""架空小売企業「みなとマート」の決定的シードデータ生成器。

同じシードからは常に同じ CSV が出る（random.Random(seed) のみを使い、反復順序はすべて固定）。
出力:
  datasets/generated/csv/postgres/*.csv  （EC・会員, PostgreSQL 用）
  datasets/generated/csv/mysql/*.csv     （店舗・商品, MySQL 用）
  datasets/generated/manifest.json       （行数と SHA-256）
NULL は \\N で表す（PostgreSQL COPY と MySQL LOAD DATA の両方で NULL として読まれる）。

使い方: uv run python datasets/generator/generate.py [--seed 20261130]
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import math
import random
from datetime import date, datetime, time, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "datasets" / "generated"
GENERATOR_VERSION = "ds1"

START = date(2024, 7, 1)          # サービス開始日（これより前の購入は存在しない）
END = date(2026, 6, 30)           # 基準日。データはこの日の 23:59:59 JST まで
JST_OFFSET = timedelta(hours=9)
NULL = "\\N"

STORES = [
    (1, "渋谷店", "関東", date(2024, 7, 1)),
    (2, "横浜店", "関東", date(2024, 7, 1)),
    (3, "梅田店", "関西", date(2024, 7, 1)),
    (4, "名古屋栄店", "中部", date(2024, 7, 1)),
    (5, "福岡天神店", "九州", date(2025, 4, 1)),
]
CATEGORIES = [  # (カテゴリ, 税率, 価格帯)
    ("食品", "0.08", (200, 1500)),
    ("飲料", "0.08", (150, 800)),
    ("日用品", "0.10", (300, 3000)),
    ("衣料", "0.10", (1500, 12000)),
    ("家電", "0.10", (3000, 40000)),
    ("化粧品", "0.10", (800, 8000)),
]
PREFS = ["東京都", "神奈川県", "大阪府", "愛知県", "福岡県", "埼玉県", "千葉県", "兵庫県"]


def round50(x: float) -> int:
    return max(50, int(round(x / 50.0)) * 50)


def season(d: date) -> float:
    """成長（年+8%）と季節性（12月・3月増）。最大 1.6 程度。"""
    years = (d - START).days / 365.0
    m = {12: 1.35, 3: 1.12, 7: 1.05, 8: 0.92, 2: 0.9}.get(d.month, 1.0)
    return (1.0 + 0.08 * years) * m


def rand_date(rng: random.Random, a: date, b: date) -> date:
    return a + timedelta(days=rng.randint(0, (b - a).days))


def poisson_dates(rng: random.Random, a: date, b: date, monthly_rate: float) -> list[date]:
    """[a, b] の期間に、季節性で間引いたポアソン過程の購入日を作る。"""
    out: list[date] = []
    if b < a or monthly_rate <= 0:
        return out
    lam_max = monthly_rate * 1.6 / 30.4  # 1日あたり
    t = 0.0
    span = (b - a).days + 1
    while True:
        t += rng.expovariate(lam_max)
        if t >= span:
            break
        d = a + timedelta(days=int(t))
        if rng.random() < season(d) / 1.6:
            out.append(d)
    return out


def generate(seed: int) -> dict[str, list[dict]]:
    rng = random.Random(seed)

    # ---- 商品マスタ（MySQL） ----
    products = []
    pc = 1
    for cat, rate, (lo, hi) in CATEGORIES:
        n = 8 if cat in ("食品", "日用品") else 6
        for i in range(n):
            price = round50(math.exp(rng.uniform(math.log(lo), math.log(hi))))
            products.append(dict(product_code=f"P{pc:04d}", product_name=f"{cat}{i + 1:02d}",
                                 category=cat, tax_rate=rate, list_price=price))
            pc += 1
    # 購入頻度の重み（安い食品・飲料・日用品ほど多い）
    pweights = [{"食品": 5, "飲料": 5, "日用品": 3, "衣料": 1.2, "家電": 0.4, "化粧品": 1.5}[p["category"]]
                for p in products]

    # ---- 会員（PostgreSQL） ----
    members = []
    profiles = {}
    for i in range(1, 1501):
        mid = f"M{i:05d}"
        joined = rand_date(rng, START, date(2026, 6, 20))
        withdrawn = None
        if rng.random() < 0.07:
            w = joined + timedelta(days=rng.randint(30, 600))
            if w < END:
                withdrawn = w
        channel = rng.choices(["ec", "store", "both"], [0.35, 0.35, 0.30])[0]
        rate = rng.choices([0.12, 0.35, 0.9, 2.2], [0.40, 0.35, 0.20, 0.05])[0]
        spend = rng.choices([0.8, 1.0, 1.6, 3.0], [0.3, 0.4, 0.2, 0.1])[0]
        home = rng.choice([1, 1, 2, 2, 3, 3, 4, 5])
        members.append(dict(member_id=mid, email=f"user{i:05d}@example.com", joined_on=joined.isoformat(),
                            withdrawn_on=withdrawn.isoformat() if withdrawn else NULL,
                            birth_year=rng.randint(1950, 2006), prefecture=rng.choice(PREFS)))
        profiles[mid] = dict(joined=joined, withdrawn=withdrawn, channel=channel, rate=rate,
                             spend=spend, home=home)

    # ---- EC 顧客アカウント（会員アカウント + 一部の重複アカウント + ゲスト） ----
    ec_customers = []
    accounts_of: dict[str, list[int]] = {}
    cid = 100001
    for m in members:
        p = profiles[m["member_id"]]
        if p["channel"] in ("ec", "both"):
            n_acc = 2 if rng.random() < 0.06 else 1
            for k in range(n_acc):
                created = datetime.combine(p["joined"] + timedelta(days=k * rng.randint(20, 200)),
                                           time(rng.randint(0, 23), rng.randint(0, 59))) - JST_OFFSET
                email = m["email"] if k == 0 else m["email"].replace("@", f"+{k}@")
                ec_customers.append(dict(ec_customer_id=cid, member_id=m["member_id"], email=email,
                                         created_at_utc=created.isoformat(sep=" ")))
                accounts_of.setdefault(m["member_id"], []).append(cid)
                cid += 1
    guests = []
    for g in range(450):
        created = rand_date(rng, START, date(2026, 6, 25))
        ec_customers.append(dict(ec_customer_id=cid, member_id=NULL, email=f"guest{g:04d}@example.net",
                                 created_at_utc=(datetime.combine(created, time(rng.randint(0, 23), 5)) - JST_OFFSET).isoformat(sep=" ")))
        guests.append((cid, created))
        cid += 1

    # ---- POS 会員カード（MySQL） ----
    pos_cards = []
    card_of: dict[str, str] = {}
    for m in members:
        p = profiles[m["member_id"]]
        if p["channel"] in ("store", "both"):
            card = f"C{int(m['member_id'][1:]) * 7 + 300000:09d}"
            pos_cards.append(dict(card_no=card, member_id=m["member_id"], issued_on=p["joined"].isoformat()))
            card_of[m["member_id"]] = card

    # ---- EC 注文 ----
    raw_orders = []  # (ordered_at_jst, ec_customer_id, spend)
    for m in members:
        mid = m["member_id"]
        p = profiles[mid]
        if mid not in accounts_of:
            continue
        last = (p["withdrawn"] - timedelta(days=1)) if p["withdrawn"] else END
        r = p["rate"] * (1.0 if p["channel"] == "ec" else 0.55)
        for d in poisson_dates(rng, p["joined"], last, r):
            acc = rng.choice(accounts_of[mid])
            t = datetime.combine(d, time(rng.randint(0, 23), rng.randint(0, 59), rng.randint(0, 59)))
            raw_orders.append((t, acc, p["spend"]))
    for gcid, created in guests:
        for _ in range(rng.choice([1, 1, 1, 2, 3])):
            d = rand_date(rng, created, min(END, created + timedelta(days=300)))
            t = datetime.combine(d, time(rng.randint(0, 23), rng.randint(0, 59), rng.randint(0, 59)))
            raw_orders.append((t, gcid, 1.0))
    raw_orders.sort(key=lambda x: (x[0], x[1]))

    ec_orders, ec_items, coupons, shipments, ec_returns = [], [], [], [], []
    oid, sid, rid = 5000001, 7000001, 9000001
    for ordered_jst, acc, spend in raw_orders:
        n_lines = rng.choices([1, 2, 3, 4], [0.4, 0.3, 0.2, 0.1])[0]
        lines = []
        for ln in range(1, n_lines + 1):
            prod = rng.choices(products, pweights)[0]
            qty = rng.choices([1, 2, 3], [0.65, 0.25, 0.10])[0]
            if spend >= 3.0 and rng.random() < 0.3:
                prod = rng.choice([p for p in products if p["category"] in ("家電", "衣料")])
            unit = prod["list_price"]
            unit_disc = round50(unit * 0.1) if (rng.random() < 0.2 and unit >= 500) else 0
            lines.append(dict(order_id=oid, line_no=ln, product_code=prod["product_code"], quantity=qty,
                              unit_price=unit, tax_rate=prod["tax_rate"], line_discount=qty * unit_disc))
        subtotal = sum(l["unit_price"] * l["quantity"] - l["line_discount"] for l in lines)
        status = "shipped"
        ship_jst = None
        if rng.random() < 0.04:
            status = "cancelled"
        else:
            ship_day = ordered_jst.date() + timedelta(days=rng.choice([0, 1, 1, 2, 2, 3, 4]))
            if rng.random() < 0.30:   # 深夜バッチ出荷（UTC では前日になる）
                st = time(rng.randint(0, 2), rng.randint(10, 59))
            else:
                st = time(rng.randint(10, 17), rng.randint(0, 59))
            ship_jst = datetime.combine(ship_day, st)
            if ship_jst <= ordered_jst:
                ship_jst = ordered_jst + timedelta(hours=3)
            if ship_jst.date() > END:
                status = "pending"
                ship_jst = None
        ec_orders.append(dict(order_id=oid, ec_customer_id=acc,
                              ordered_at_utc=(ordered_jst - JST_OFFSET).isoformat(sep=" "), status=status))
        ec_items.extend(lines)
        if subtotal >= 3000 and rng.random() < 0.12:
            coupons.append(dict(order_id=oid, coupon_code=rng.choice(["WELCOME500", "SPRING1000", "APP500"]),
                                discount_amount=1000 if subtotal >= 8000 and rng.random() < 0.5 else 500))
        if ship_jst is not None:
            shipments.append(dict(shipment_id=sid, order_id=oid,
                                  shipped_at_utc=(ship_jst - JST_OFFSET).isoformat(sep=" "),
                                  carrier=rng.choice(["ヤマト", "佐川", "日本郵便"])))
            sid += 1
            for l in lines:
                if rng.random() < 0.05:
                    rq = rng.randint(1, l["quantity"])
                    ret_jst = datetime.combine(ship_jst.date() + timedelta(days=rng.randint(3, 20)),
                                               time(rng.randint(0, 23), rng.randint(0, 59)))
                    if ret_jst.date() <= END:
                        unit_net = l["unit_price"] - l["line_discount"] // l["quantity"]
                        ec_returns.append(dict(return_id=rid, order_id=oid, line_no=l["line_no"], quantity=rq,
                                               refund_amount=rq * unit_net,
                                               returned_at_utc=(ret_jst - JST_OFFSET).isoformat(sep=" ")))
                        rid += 1
        oid += 1
    ec_returns.sort(key=lambda r: r["return_id"])

    # ---- 店舗購入 ----
    raw_purchases = []  # (purchased_at, store_id, card_no or None, spend)
    for m in members:
        mid = m["member_id"]
        if mid not in card_of:
            continue
        p = profiles[mid]
        last = (p["withdrawn"] - timedelta(days=1)) if p["withdrawn"] else END
        r = p["rate"] * (1.0 if p["channel"] == "store" else 0.6) * 1.3
        for d in poisson_dates(rng, p["joined"], last, r):
            store = p["home"] if rng.random() < 0.8 else rng.choice([1, 2, 3, 4, 5])
            if d < STORES[store - 1][3]:
                store = p["home"] if d >= STORES[p["home"] - 1][3] else 1
            t = datetime.combine(d, time(rng.randint(10, 20), rng.randint(0, 59), rng.randint(0, 59)))
            raw_purchases.append((t, store, card_of[mid], p["spend"]))
    for st_id, _, _, opened in STORES:
        for d in poisson_dates(rng, opened, END, 2.2 * 30.4 / 1.0 * 0.9):
            t = datetime.combine(d, time(rng.randint(10, 20), rng.randint(0, 59), rng.randint(0, 59)))
            raw_purchases.append((t, st_id, None, 1.0))
    raw_purchases.sort(key=lambda x: (x[0], x[1], x[2] or ""))

    purchases, p_items, s_returns = [], [], []
    pid, srid = 30000001, 60000001
    for t, store, card, spend in raw_purchases:
        status = "voided" if rng.random() < 0.02 else "completed"
        purchases.append(dict(purchase_id=pid, store_id=store, card_no=card if card else NULL,
                              purchased_at=t.isoformat(sep=" "), status=status))
        n_lines = rng.choices([1, 2, 3, 4, 5], [0.3, 0.3, 0.2, 0.12, 0.08])[0]
        for ln in range(1, n_lines + 1):
            prod = rng.choices(products, pweights)[0]
            if spend >= 3.0 and rng.random() < 0.25:
                prod = rng.choice([p for p in products if p["category"] in ("家電", "衣料")])
            qty = rng.choices([1, 2, 3], [0.6, 0.28, 0.12])[0]
            unit = prod["list_price"]
            unit_disc = round50(unit * 0.15) if (rng.random() < 0.15 and unit >= 500) else 0
            rate = prod["tax_rate"]
            mul = 110 if rate == "0.10" else 108
            net_excl = qty * (unit - unit_disc)
            p_items.append(dict(purchase_id=pid, line_no=ln, product_code=prod["product_code"], quantity=qty,
                                amount_incl_tax=net_excl * mul // 100,
                                discount_incl_tax=qty * unit_disc * mul // 100, tax_rate=rate))
            if status == "completed" and rng.random() < 0.03:
                rq = rng.randint(1, qty)
                rt = datetime.combine(t.date() + timedelta(days=rng.randint(1, 14)),
                                      time(rng.randint(10, 20), rng.randint(0, 59)))
                if rt.date() <= END:
                    s_returns.append(dict(return_id=srid, purchase_id=pid, line_no=ln, quantity=rq,
                                          refund_incl_tax=rq * (unit - unit_disc) * mul // 100,
                                          returned_at=rt.isoformat(sep=" ")))
                    srid += 1
        pid += 1

    stores = [dict(store_id=s, store_name=n, region=r, opened_on=o.isoformat()) for s, n, r, o in STORES]
    return {
        "postgres/members": members, "postgres/ec_customers": ec_customers, "postgres/ec_orders": ec_orders,
        "postgres/ec_order_items": ec_items, "postgres/ec_order_coupons": coupons,
        "postgres/shipments": shipments, "postgres/ec_returns": ec_returns,
        "mysql/stores": stores, "mysql/products": products, "mysql/pos_cards": pos_cards,
        "mysql/store_purchases": purchases, "mysql/store_purchase_items": p_items,
        "mysql/store_returns": s_returns,
    }


def write(tables: dict[str, list[dict]], seed: int) -> dict:
    manifest = {"generator_version": GENERATOR_VERSION, "seed": seed,
                "reference_date": END.isoformat(), "tables": {}}
    for name, rows in tables.items():
        path = OUT / "csv" / f"{name}.csv"
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("w", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, fieldnames=list(rows[0].keys()), lineterminator="\n")
            w.writeheader()
            w.writerows(rows)
        manifest["tables"][name] = {"rows": len(rows),
                                    "sha256": hashlib.sha256(path.read_bytes()).hexdigest()}
    digest = hashlib.sha256(json.dumps(manifest["tables"], sort_keys=True).encode()).hexdigest()[:12]
    manifest["dataset_hash"] = digest
    (OUT / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n")
    return manifest


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--seed", type=int, default=20261130)
    a = ap.parse_args()
    m = write(generate(a.seed), a.seed)
    for k, v in m["tables"].items():
        print(f"{k:32s} {v['rows']:>7d}")
    print("dataset_hash", m["dataset_hash"])


if __name__ == "__main__":
    main()
