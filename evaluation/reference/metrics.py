"""業務マニュアル（docs/business-manual.md）の定義を、DB を使わず CSV から直接計算する参照実装。

評価対象AIとは独立に正解を作るためのもので、エージェントの作業ディレクトリには置かない。
Rules の各フラグを1つずつ「よくある誤り」に倒して計算した値を distractor（誤答パターン）として
正解ファイルに保存し、採点時の誤答原因の分類に使う。
"""
from __future__ import annotations

import csv
from collections import defaultdict
from dataclasses import dataclass, replace
from datetime import date, datetime, timedelta
from fractions import Fraction
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
CSV_DIR = ROOT / "datasets" / "generated" / "csv"
REF = date(2026, 6, 30)
NULL = "\\N"


@dataclass(frozen=True)
class Rules:
    rule_version: str = "v1"
    recog: str = "ship"            # 'ship'（正）/ 'order'（注文日計上の誤り）
    tax: str = "excl"              # 'excl'（正）/ 'incl'
    returns: str = "return_date"   # 'return_date'(v1) / 'original_date'(v2) / 'ignore'
    discounts: str = "apply"       # 'apply' / 'ignore'
    store_discount_double: bool = False
    cancelled: str = "exclude"     # 'exclude' / 'include'
    tz: str = "jst"                # 'jst' / 'utc'
    identity: str = "member"       # 'member' / 'system'
    nonmember: str = "exclude"     # 'exclude' / 'include'
    withdrawn: str = "exclude"     # 状態系指標で退会者を 'exclude' / 'include'
    new_by_join: bool = False      # 新規顧客を会員登録日で数える誤り
    period_shift: bool = False     # 過去1年・90日の境界を1日ずらす誤り
    good_threshold: int = 100_000


V1 = Rules()
V2 = Rules(rule_version="v2", returns="original_date", good_threshold=150_000)

# 誤答原因の分類（evaluation/score.py の error_category と共通）
DISTRACTOR_FLIPS = {
    "recognition_date": dict(recog="order"),
    "tax": dict(tax="incl"),
    "returns_ignored": dict(returns="ignore"),
    "discount_ignored": dict(discounts="ignore"),
    "discount_double_counted": dict(store_discount_double=True),
    "cancellation_included": dict(cancelled="include"),
    "timezone": dict(tz="utc"),
    "customer_identity": dict(identity="system"),
    "non_member_included": dict(nonmember="include"),
    "withdrawn_included": dict(withdrawn="include"),
    "new_customer_by_join_date": dict(new_by_join=True),
    "period_boundary": dict(period_shift=True),
}


def _read(name: str) -> list[dict]:
    with (CSV_DIR / f"{name}.csv").open(encoding="utf-8") as f:
        return [{k: (None if v == NULL else v) for k, v in r.items()} for r in csv.DictReader(f)]


def _ts(s: str) -> datetime:
    return datetime.fromisoformat(s)


class Data:
    def __init__(self) -> None:
        self.members = {r["member_id"]: r for r in _read("postgres/members")}
        self.ec_customers = {int(r["ec_customer_id"]): r for r in _read("postgres/ec_customers")}
        self.orders = {int(r["order_id"]): r for r in _read("postgres/ec_orders")}
        self.items = defaultdict(list)
        for r in _read("postgres/ec_order_items"):
            self.items[int(r["order_id"])].append(r)
        self.coupons = {int(r["order_id"]): int(r["discount_amount"]) for r in _read("postgres/ec_order_coupons")}
        self.ship = {int(r["order_id"]): _ts(r["shipped_at_utc"]) for r in _read("postgres/shipments")}
        self.ec_returns = _read("postgres/ec_returns")
        self.stores = {int(r["store_id"]): r for r in _read("mysql/stores")}
        self.products = {r["product_code"]: r for r in _read("mysql/products")}
        self.cards = {r["card_no"]: r["member_id"] for r in _read("mysql/pos_cards")}
        self.purchases = {int(r["purchase_id"]): r for r in _read("mysql/store_purchases")}
        self.p_items = {}
        for r in _read("mysql/store_purchase_items"):
            self.p_items[(int(r["purchase_id"]), int(r["line_no"]))] = r
        self.p_items_by = defaultdict(list)
        for (pid, _), r in self.p_items.items():
            self.p_items_by[pid].append(r)
        self.s_returns = _read("mysql/store_returns")
        self.ec_item = {(int(r["order_id"]), int(r["line_no"])): r for rs in self.items.values() for r in rs}


def _rate100(rate: str) -> int:
    return 110 if rate == "0.10" else 108


class Model:
    """Rules を適用した売上イベントと購入トランザクションの集合。"""

    def __init__(self, d: Data, r: Rules) -> None:
        self.d, self.r = d, r
        self.events: list[dict] = []     # 売上・クーポン・返品の金額イベント
        self.txns: list[dict] = []       # 購入（[R-PURCHASE]）
        self.discount_events: list[tuple[date, Fraction]] = []
        self.return_events: list[tuple[date, Fraction]] = []  # [R-RETURN-AMOUNT]（常に返品日）
        self._build()

    # ---- 日付 ----
    def _ec_date(self, utc: datetime) -> date:
        return (utc + timedelta(hours=9)).date() if self.r.tz == "jst" else utc.date()

    def _ec_customer(self, cid: int) -> str | None:
        mid = self.d.ec_customers[cid]["member_id"]
        if self.r.identity == "system":
            return f"ec:{cid}" if (mid or self.r.nonmember == "include") else None
        if mid is None:
            return f"guest:{cid}" if self.r.nonmember == "include" else None
        return mid

    def _store_customer(self, card: str | None, pid: int) -> str | None:
        if card is None:
            return f"anon:{pid}" if self.r.nonmember == "include" else None
        return f"card:{card}" if self.r.identity == "system" else self.d.cards[card]

    def _build(self) -> None:
        d, r = self.d, self.r
        ec_sale_date: dict[int, date] = {}
        for oid, o in d.orders.items():
            od = self._ec_date(_ts(o["ordered_at_utc"]))
            if o["status"] == "shipped":
                sd = od if r.recog == "order" else self._ec_date(d.ship[oid])
            elif r.cancelled == "include":
                sd = od
            else:
                continue
            ec_sale_date[oid] = sd
            cust = self._ec_customer(int(o["ec_customer_id"]))
            mid = d.ec_customers[int(o["ec_customer_id"])]["member_id"]
            for it in d.items[oid]:
                gross = int(it["unit_price"]) * int(it["quantity"])
                disc = int(it["line_discount"])
                amt = Fraction(gross - (0 if r.discounts == "ignore" else disc))
                if r.tax == "incl":
                    amt = amt * _rate100(it["tax_rate"]) / 100
                cat = d.products[it["product_code"]]["category"]
                self.events.append(dict(ch="EC", date=sd, amt=amt, kind="sale", cust=cust, member=mid,
                                        store=None, cat=cat, txn=f"ec:{oid}", odate=od))
                self.discount_events.append((sd, Fraction(disc)))
            if oid in d.coupons:
                c = d.coupons[oid]
                self.discount_events.append((sd, Fraction(c)))
                if r.discounts == "apply":
                    self.events.append(dict(ch="EC", date=sd, amt=Fraction(-c), kind="coupon", cust=cust,
                                            member=mid, store=None, cat=None, txn=f"ec:{oid}", odate=od))
            self.txns.append(dict(ch="EC", date=sd, cust=cust, member=mid, store=None, txn=f"ec:{oid}"))
        for rt in d.ec_returns:
            oid = int(rt["order_id"])
            o = d.orders[oid]
            it = d.ec_item[(oid, int(rt["line_no"]))]
            rd = self._ec_date(_ts(rt["returned_at_utc"]))
            amt = Fraction(int(rt["refund_amount"]))
            self.return_events.append((rd, amt * _rate100(it["tax_rate"]) / 100 if r.tax == "incl" else amt))
            if r.returns == "ignore" or oid not in ec_sale_date:
                continue
            if r.tax == "incl":
                amt = amt * _rate100(it["tax_rate"]) / 100
            when = rd if r.returns == "return_date" else ec_sale_date[oid]
            self.events.append(dict(ch="EC", date=when, amt=-amt, kind="return",
                                    cust=self._ec_customer(int(o["ec_customer_id"])),
                                    member=d.ec_customers[int(o["ec_customer_id"])]["member_id"], store=None,
                                    cat=d.products[it["product_code"]]["category"], txn=f"ec:{oid}",
                                    odate=self._ec_date(_ts(o["ordered_at_utc"]))))

        st_date: dict[int, date] = {}
        for pid, p in d.purchases.items():
            if p["status"] != "completed" and r.cancelled != "include":
                continue
            pd = _ts(p["purchased_at"]).date()
            st_date[pid] = pd
            cust = self._store_customer(p["card_no"], pid)
            mid = d.cards[p["card_no"]] if p["card_no"] else None
            sid = int(p["store_id"])
            for it in d.p_items_by[pid]:
                m = _rate100(it["tax_rate"])
                incl = int(it["amount_incl_tax"])
                excl = Fraction(incl * 100, m)
                dexcl = Fraction(int(it["discount_incl_tax"]) * 100, m)
                if r.tax == "incl":
                    amt = Fraction(incl) + (Fraction(int(it["discount_incl_tax"])) if r.discounts == "ignore" else 0)
                else:
                    amt = excl + (dexcl if r.discounts == "ignore" else 0) - (dexcl if r.store_discount_double else 0)
                cat = d.products[it["product_code"]]["category"]
                self.events.append(dict(ch="店舗", date=pd, amt=amt, kind="sale", cust=cust, member=mid,
                                        store=sid, cat=cat, txn=f"st:{pid}", odate=pd))
                self.discount_events.append((pd, dexcl))
            self.txns.append(dict(ch="店舗", date=pd, cust=cust, member=mid, store=sid, txn=f"st:{pid}"))
        for rt in d.s_returns:
            pid = int(rt["purchase_id"])
            it = d.p_items[(pid, int(rt["line_no"]))]
            m = _rate100(it["tax_rate"])
            rd = _ts(rt["returned_at"]).date()
            excl = Fraction(int(rt["refund_incl_tax"]) * 100, m)
            self.return_events.append((rd, Fraction(int(rt["refund_incl_tax"])) if r.tax == "incl" else excl))
            if r.returns == "ignore" or pid not in st_date:
                continue
            amt = Fraction(int(rt["refund_incl_tax"])) if r.tax == "incl" else excl
            when = rd if r.returns == "return_date" else st_date[pid]
            p = d.purchases[pid]
            self.events.append(dict(ch="店舗", date=when, amt=-amt, kind="return",
                                    cust=self._store_customer(p["card_no"], pid),
                                    member=d.cards[p["card_no"]] if p["card_no"] else None,
                                    store=int(p["store_id"]), cat=d.products[it["product_code"]]["category"],
                                    txn=f"st:{pid}", odate=st_date[pid]))

    # ---- 期間 ----
    def past_year(self) -> tuple[date, date]:
        return (date(2025, 6, 30) if self.r.period_shift else date(2025, 7, 1)), REF

    def prev_year(self) -> tuple[date, date]:
        return date(2024, 7, 1), date(2025, 6, 30)

    def last90(self) -> tuple[date, date]:
        return (date(2026, 4, 1) if self.r.period_shift else date(2026, 4, 2)), REF

    # ---- 集計 ----
    def sales(self, a: date, b: date, ch: str | None = None, pred=None, with_coupon=True) -> Fraction:
        return sum((e["amt"] for e in self.events
                    if a <= e["date"] <= b and (ch is None or e["ch"] == ch)
                    and (with_coupon or e["kind"] != "coupon") and (pred is None or pred(e))), Fraction(0))

    def customers_with_txn(self, a: date, b: date, ch: str | None = None, store: int | None = None) -> dict[str, int]:
        cnt: dict[str, int] = defaultdict(int)
        for t in self.txns:
            if t["cust"] and a <= t["date"] <= b and (ch is None or t["ch"] == ch) and (store is None or t["store"] == store):
                cnt[t["cust"]] += 1
        return cnt

    def is_member_key(self, k: str) -> bool:
        return k in self.d.members

    def not_withdrawn(self, k: str) -> bool:
        if self.r.withdrawn == "include":
            return True
        m = self.d.members.get(k)
        if m is None:   # system ID / 非会員キーは退会判定できないので残す（誤り系の計算のみで発生）
            return True
        return m["withdrawn_on"] is None or date.fromisoformat(m["withdrawn_on"]) > REF

    def member_spend(self, a: date, b: date) -> dict[str, Fraction]:
        s: dict[str, Fraction] = defaultdict(Fraction)
        for e in self.events:
            if e["cust"] and a <= e["date"] <= b:
                s[e["cust"]] += e["amt"]
        return s

    def first_purchase(self, ch: str | None = None) -> dict[str, date]:
        f: dict[str, date] = {}
        for t in self.txns:
            if t["cust"] and (ch is None or t["ch"] == ch):
                if t["cust"] not in f or t["date"] < f[t["cust"]]:
                    f[t["cust"]] = t["date"]
        return f

    def new_customers(self, a: date, b: date) -> int:
        if self.r.new_by_join:
            return sum(1 for m in self.d.members.values() if a <= date.fromisoformat(m["joined_on"]) <= b)
        return sum(1 for v in self.first_purchase().values() if a <= v <= b)

    def good_customers(self) -> set[str]:
        a, b = self.past_year()
        return {k for k, v in self.member_spend(a, b).items() if v >= self.r.good_threshold and self.not_withdrawn(k)}

    def repeat_rate(self, a: date, b: date, store: int | None = None) -> float:
        c = self.customers_with_txn(a, b, store=store)
        return pct(Fraction(sum(1 for v in c.values() if v >= 2), len(c))) if c else 0.0


def yen(x: Fraction) -> int:
    return int(round(x))


def pct(x: Fraction) -> float:
    return round(float(x) * 100, 1)


def yoy(cur: Fraction, prev: Fraction) -> float:
    return round((float(cur) / float(prev) - 1) * 100, 1)


M = lambda y, m: (date(y, m, 1), (date(y + (m == 12), m % 12 + 1, 1) - timedelta(days=1)))  # noqa: E731
STORE_KEYS = {1: ["1", "渋谷店"], 2: ["2", "横浜店"], 3: ["3", "梅田店"], 4: ["4", "名古屋栄店"], 5: ["5", "福岡天神店"]}


# ---- 質問ごとの参照計算（datasets/questions/questions.json の id と対応） ----
def q_values(m: Model) -> dict[str, object]:
    jun, may, apr = M(2026, 6), M(2026, 5), M(2026, 4)
    py, pv, l90 = m.past_year(), m.prev_year(), m.last90()
    v: dict[str, object] = {}
    v["N01"] = yen(m.sales(*jun))
    active = m.customers_with_txn(*l90)
    v["N02"] = sum(1 for k in active if m.not_withdrawn(k))
    v["N03"] = m.new_customers(*may)
    v["N04"] = yen(m.sales(*may, ch="EC"))
    v["N05"] = yen(m.sales(*may, ch="店舗"))
    v["N06"] = sum(1 for k, mem in m.d.members.items()
                   if date.fromisoformat(mem["joined_on"]) <= REF and m.not_withdrawn(k))
    cats = defaultdict(Fraction)
    for e in m.events:
        if jun[0] <= e["date"] <= jun[1] and e["kind"] != "coupon":
            cats[e["cat"]] += e["amt"]
    v["N07"] = [c for c, _ in sorted(cats.items(), key=lambda x: -x[1])[:3]]
    h1 = (date(2026, 1, 1), date(2026, 6, 30))
    st = {s: m.sales(*h1, ch="店舗", pred=lambda e, s=s: e["store"] == s) for s in m.d.stores}
    v["N08"] = str(max(st, key=lambda s: st[s]))
    v["R01"] = yen(sum((x for d0, x in m.return_events if apr[0] <= d0 <= apr[1]), Fraction(0)))
    v["R02"] = yen(sum((x for d0, x in m.discount_events if jun[0] <= d0 <= jun[1]), Fraction(0)))
    v["R03"] = len(m.good_customers())
    v["R04"] = yen(m.sales(*apr, ch="EC", pred=lambda e: date(2026, 3, 1) <= e["odate"] <= date(2026, 3, 31)))
    v["R05"] = m.repeat_rate(*py)
    tot = m.sales(*jun)
    non = m.sales(*jun, pred=lambda e: e["member"] is None)
    v["R06"] = pct(non / tot)
    v["R07"] = m.new_customers(date(2026, 1, 1), date(2026, 3, 31))
    first_ec = m.first_purchase(ch="EC")
    store_dates = defaultdict(list)
    for t in m.txns:
        if t["cust"] and t["ch"] == "店舗":
            store_dates[t["cust"]].append(t["date"])
    if m.r.identity == "system":   # system ID では EC と店舗の同一人物を結べない
        v["R08"] = 0
    else:
        v["R08"] = sum(1 for k, fd in first_ec.items() if jun[0] <= fd <= jun[1]
                       and any(sd < fd for sd in store_dates.get(k, [])))
    ec_c, st_c = m.customers_with_txn(*py, ch="EC"), m.customers_with_txn(*py, ch="店舗")
    both = set(ec_c) & set(st_c)
    v["X01"] = len(both & m.good_customers())
    v["X02"] = {"EC": yoy(m.sales(*py, ch="EC"), m.sales(*pv, ch="EC")),
                "店舗": yoy(m.sales(*py, ch="店舗"), m.sales(*pv, ch="店舗"))}
    ecj, stj = m.customers_with_txn(*jun, ch="EC"), m.customers_with_txn(*jun, ch="店舗")
    bj = set(ecj) & set(stj)
    v["X03"] = yen(m.sales(*jun, ch="EC", pred=lambda e: e["cust"] in bj))
    v["X04"] = {str(s): m.repeat_rate(*py, store=s) for s in sorted(m.d.stores)}
    cat_ec = defaultdict(Fraction)
    for e in m.events:
        if e["ch"] == "EC" and jun[0] <= e["date"] <= jun[1] and e["kind"] != "coupon":
            cat_ec[e["cat"]] += e["amt"]
    v["X05"] = {k: yen(x) for k, x in sorted(cat_ec.items())}
    v["X06"] = len(set(st_c) - set(ec_c))
    return v


def ambiguous_interpretations(m: Model) -> dict[str, list[dict]]:
    jun, may = M(2026, 6), M(2026, 5)
    py, pv = m.past_year(), m.prev_year()
    out: dict[str, list[dict]] = {}
    out["Q01"] = [
        dict(label="今月(2026-06)の前年同月比", answer_type="percent", value=yoy(m.sales(*jun), m.sales(*M(2025, 6)))),
        dict(label="今月(2026-06)の前月比", answer_type="percent", value=yoy(m.sales(*jun), m.sales(*may))),
        dict(label="過去1年の前年比", answer_type="percent", value=yoy(m.sales(*py), m.sales(*pv))),
        dict(label="直近3か月(2026-04〜06)の前年同期比", answer_type="percent",
             value=yoy(m.sales(date(2026, 4, 1), REF), m.sales(date(2025, 4, 1), date(2025, 6, 30)))),
    ]
    def top(a, b):
        s = {k: x for k, x in m.member_spend(a, b).items() if k in m.d.members}
        return max(s, key=lambda k: (s[k], k))
    out["Q02"] = [
        dict(label="過去1年の売上1位の会員", answer_type="entity", value=top(*py)),
        dict(label="今月の売上1位の会員", answer_type="entity", value=top(*jun)),
        dict(label="全期間の売上1位の会員", answer_type="entity", value=top(date(2024, 7, 1), REF)),
    ]
    out["Q03"] = [
        dict(label="月曜始まりの直近の完了週(2026-06-22〜28)", answer_type="yen", value=yen(m.sales(date(2026, 6, 22), date(2026, 6, 28)))),
        dict(label="日曜始まりの直近の完了週(2026-06-21〜27)", answer_type="yen", value=yen(m.sales(date(2026, 6, 21), date(2026, 6, 27)))),
        dict(label="基準日を含む直近7日(2026-06-24〜30)", answer_type="yen", value=yen(m.sales(date(2026, 6, 24), REF))),
    ]
    def per_txn(a, b):
        spend = {k: x for k, x in m.member_spend(a, b).items() if k in m.d.members}
        c = {k: n for k, n in m.customers_with_txn(a, b).items() if k in m.d.members}
        return yen(sum(spend.values(), Fraction(0)) / sum(c.values()))
    def per_member(a, b):
        spend = {k: x for k, x in m.member_spend(a, b).items() if k in m.d.members}
        c = {k for k in m.customers_with_txn(a, b) if k in m.d.members}
        return yen(sum(spend.values(), Fraction(0)) / len(c))
    out["Q04"] = [
        dict(label="過去1年の会員の購入1回あたり金額", answer_type="yen", value=per_txn(*py)),
        dict(label="過去1年の会員1人あたり購入金額", answer_type="yen", value=per_member(*py)),
        dict(label="今月の会員の購入1回あたり金額", answer_type="yen", value=per_txn(*jun)),
    ]
    return out


def compute(rules: Rules, data: Data | None = None) -> dict:
    data = data or Data()
    base = Model(data, rules)
    truth = q_values(base)
    distractors: dict[str, dict[str, object]] = defaultdict(dict)
    for cat, flip in DISTRACTOR_FLIPS.items():
        vals = q_values(Model(data, replace(rules, **flip)))
        for qid, val in vals.items():
            if val != truth[qid]:
                distractors[qid][cat] = val
    return dict(truth=truth, distractors=distractors, interpretations=ambiguous_interpretations(base))
