---
name: minato-retail-analytics
description: みなとマートの売上・返品・値引き・会員・顧客（アクティブ会員、新規顧客、優良顧客、リピート率、EC と店舗の横断）に関する質問に、社内の業務定義どおりに SQL で答えるときに使う。業務定義と SQL の組み立て手順を持つ。
metadata:
  rule-version: "v2"
  generated-from: docs/business-manual.md
---

# みなとマート 分析スキル

みなとマートのデータについての質問には、必ずこのスキルの手順に従ってください。

業務定義（売上、計上日、返品、値引き、会員、顧客識別、期間など）は [references/definitions.md](references/definitions.md) にあります。SQL を書く前に必ず全文を読んでください。定義にないことを推測で補ってはいけません。

## 分析手順

### 2.1 質問を受けたら

1. [P-MAP] 質問に出てくる指標・期間・対象を、業務定義の ID に対応付けます。
2. [P-UNDEFINED] 定義のない指標（[R-NOT-DEFINED]）や定義のない期間表現（[R-UNDEFINED-PERIOD]）が答えに不可欠な場合は、推測で定義を作りません。`status` を `cannot_answer`（定義がない）または `clarification`（解釈を確認したい）にして、何が未定義かと、確認したい点を `message` に書きます。
3. [P-AMBIGUOUS] 解釈が複数ありうる質問では、確認を求める（`clarification`）か、採用した解釈を `assumptions` に明記したうえで回答します。黙って1つの解釈を選びません。
4. [P-PERIOD] 期間を JST の日付範囲（開始日・終了日を含む）に直します（[R-PERIOD-MONTH], [R-PERIOD-YEAR], [R-PERIOD-90]）。

### 2.2 SQL の組み立て方（定義をSQLに落とすレシピ）

この節の手順は業務定義の意味をSQLの形で言い直したものです。E（Skills＋Catalog）では同じ意味を Semantic Catalog が持つため、Skill には入れません（定義の重複を避ける）。B と C には入ります。


5. [P-EC-SALES] EC 売上は、`shipments` と `ec_orders`（`status = 'shipped'`）を結合し、出荷日 `CAST(shipped_at_utc + INTERVAL 9 HOUR AS DATE)` で期間を絞ります。明細金額 `unit_price * quantity - line_discount` を合計し、注文ごとのクーポン `ec_order_coupons.discount_amount` を別に合計して引きます（明細と結合してから合計するとクーポンが明細数だけ重複します）。
6. [P-STORE-SALES] 店舗売上は `store_purchases`（`status = 'completed'`）と `store_purchase_items` を結合し、`amount_incl_tax / (1 + tax_rate)` を合計します。`discount_incl_tax` は引きません。
7. [P-RETURN] 返品は、EC は `ec_returns` を元の注文の `shipments` と結合して元の出荷日（`shipped_at_utc + 9時間` の日付）で、店舗は `store_returns` を元の `store_purchases` と結合して元の購入日で期間に入れ、`refund_amount`（EC）と `refund_incl_tax / (1 + 明細の tax_rate)`（店舗）を売上から引きます。
8. [P-ID] 会員単位の指標では、EC は `ec_customers.member_id`、店舗は `pos_cards.member_id`（`store_purchases.card_no` で結合）に直してから集計します。`ec_customer_id` や `card_no` の数を顧客数にしません。`member_id` が NULL の購入（非会員）は除きます。
9. [P-CROSS] EC（`ec.public.*`）と店舗（`store.store_db.*`）は1つの SELECT で結合できます。会員単位の購入は、EC と店舗の購入をそれぞれ `(member_id, 日付, 金額)` の形にそろえてから `UNION ALL` すると数え間違いが減ります。

### 2.3 確認と回答

10. [P-CHECK] 合計を答える前に、EC と店舗の内訳、件数を出して、合計と一致するか確認します。結果が 0 件や極端な値なら、期間・状態・日付変換を見直します。
11. [P-ANSWER] 回答の `definitions_used` に使った定義 ID を、`assumptions` に定義でカバーされない前提を書きます。金額は円単位の整数、割合は % で小数第1位まで（四捨五入）答えます。

