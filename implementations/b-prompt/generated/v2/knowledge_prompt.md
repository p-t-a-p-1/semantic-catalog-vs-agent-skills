<!-- 生成物: scripts/build_materials.py が docs/business-manual.md から作成（rule-version v2）。手で編集しない -->

# みなとマートの業務知識

## 業務定義

### 1.1 基準日・期間・日付境界

- [R-REFDATE] 基準日は 2026年6月30日（日本時間）です。データはサービス開始日 2024年7月1日から基準日 23:59:59（JST）までを含みます。サービス開始前の購入はありません。
- [R-TZ] 日付はすべて日本時間（JST, UTC+9）で判定します。EC の `ordered_at_utc`、`shipped_at_utc`、`returned_at_utc`、`created_at_utc` は UTC で保存されているため、9時間を足してから日付を取ります。店舗の `purchased_at`、`returned_at` は JST で保存されています。
- [R-PERIOD-MONTH] 「今月」は基準日の属する月（2026年6月1日〜30日）、「先月」は 2026年5月1日〜31日です。「YYYY年M月」は暦月の1日〜末日です。四半期と上半期・下半期は暦年で区切ります（第1四半期＝1〜3月、上半期＝1〜6月）。
- [R-PERIOD-YEAR] 「過去1年」「直近1年」は基準日を含む365日、すなわち 2025年7月1日〜2026年6月30日です。
- [R-PERIOD-90] 「直近90日」は基準日を含む90日、すなわち 2026年4月2日〜2026年6月30日です。
- [R-YOY] 前年比は「対象期間の値 ÷ 1年前の同じ長さの期間の値 − 1」を百分率で表したものです。期間の指定がない前年比は、過去1年（2025年7月1日〜2026年6月30日）とその前の1年（2024年7月1日〜2025年6月30日）を比べます。
- [R-UNDEFINED-PERIOD] 「週」「先週」「最近」「直近」（日数の指定なし）は定義していません。

### 1.2 売上

- [R-SALES] 「売上」は税抜の純売上（返品控除後、値引き控除後）です。チャネルの指定がなければ EC 売上と店舗売上の合計です。非会員の購入も売上に含めます。
- [R-EC-SALES] EC 売上は、`ec_orders.status = 'shipped'` で `shipments` に出荷記録がある注文が対象です。計上日は注文日ではなく出荷日（`shipped_at_utc` を JST にした日付）です。金額は明細の「`unit_price` × `quantity` − `line_discount`」の合計から、その注文のクーポン値引き（`ec_order_coupons.discount_amount`）を引いたものです。EC の `unit_price`、`line_discount`、`discount_amount`、`refund_amount` はすべて税抜です。
- [R-EC-EXCLUDE] `status = 'cancelled'`（キャンセル）と `status = 'pending'`（基準日時点で未出荷）の注文は売上に含めません。
- [R-STORE-SALES] 店舗売上は `store_purchases.status = 'completed'` の購入が対象で、計上日は購入日（`purchased_at` の日付）です。`store_purchase_items.amount_incl_tax` は値引き後の税込金額なので、税抜金額は `amount_incl_tax ÷ (1 + tax_rate)` です（データ上は必ず割り切れます）。`discount_incl_tax` は値引き額の参考値で、`amount_incl_tax` から既に差し引かれています。もう一度引いてはいけません。
- [R-STORE-EXCLUDE] `status = 'voided'`（取消）の店舗購入は売上に含めません。
- [R-RETURN] 返品は、返品額（税抜）を元の売上の計上日（EC は元の注文の出荷日、店舗は元の購入日）の属する期間の売上から控除します（遡及控除）。返品日の期間では控除しません。EC の `refund_amount` は税抜です。店舗の `refund_incl_tax` は税込なので、返品した明細の `tax_rate` で `refund_incl_tax ÷ (1 + tax_rate)` として税抜にします。
- [R-GROSS] 「返品控除前の売上」（総売上）は、[R-RETURN] の控除をしない金額です。単に「売上」と言えば純売上です。
- [R-RETURN-AMOUNT] 「返品額」は、期間内に返品日がある返品の税抜金額の合計（EC と店舗の合計）です。
- [R-DISCOUNT] 「値引き額」は税抜で、EC の `line_discount` とクーポン値引き `discount_amount`、店舗の `discount_incl_tax ÷ (1 + tax_rate)` の合計です。計上日は売上と同じです（EC は出荷日、店舗は購入日）。
- [R-CATEGORY] カテゴリ別・商品別の売上は、商品マスタ `store_db.products`（MySQL）の `category` で分類します。EC の明細も同じ商品マスタを `product_code` で参照します。クーポン値引きは注文単位の値引きなのでカテゴリには配分せず、カテゴリ別売上からは控除しません。返品は返品した商品のカテゴリから控除します。
- [R-STORE-BREAKDOWN] 店舗別の売上は店舗売上だけを店舗（`store_id`）ごとに集計します。EC 売上は店舗に配分しません。

### 1.3 顧客・会員

- [R-ID] 顧客はシステム固有のIDではなく、共通会員ID（`member_id`）で識別します。EC は `ec_customers.member_id` で会員に結びつきます。1人の会員が複数の EC アカウント（`ec_customer_id`）を持つことがあります。店舗は `store_purchases.card_no` → `pos_cards.member_id` で会員に結びつきます。
- [R-NONMEMBER] 非会員は、EC で `member_id` が NULL のアカウント（ゲスト購入）と、店舗で `card_no` が NULL の購入です。非会員の購入は売上には含めますが、顧客数・会員数・顧客に関する指標（新規顧客、優良顧客、リピート率、アクティブ会員など）には含めません。
- [R-PURCHASE] 「購入」は、EC の出荷済み注文1件（日付は出荷日）または店舗の `completed` の購入1件（日付は購入日）です。全額返品された購入も購入1回として数えます。キャンセル・未出荷・取消は購入に含めません。購入回数は EC と店舗の合計です。
- [R-WITHDRAWN] `members.withdrawn_on` が基準日以前の会員は退会済みです。状態を表す指標（会員数、アクティブ会員、優良顧客）は基準日時点で退会していない会員だけを数えます。行動を表す指標（新規顧客、リピート率、両チャネル利用者、店舗のみ利用者、購入者数）は退会したかどうかを問いません。
- [R-MEMBERS] 「会員数」は、`joined_on` が基準日以前で、基準日時点で退会していない会員の数です。
- [R-ACTIVE] 「アクティブ会員」は、退会していない会員のうち、直近90日（[R-PERIOD-90]）に購入（[R-PURCHASE]）がある会員です。
- [R-NEW] 「新規顧客」は、期間内に初回購入がある会員です。初回購入は EC と店舗を通算した最初の購入（[R-PURCHASE]）の日付で判定します。会員登録日（`joined_on`）ではありません。
- [R-GOOD] 「優良顧客」は、退会していない会員のうち、過去1年（[R-PERIOD-YEAR]）の購入金額が 150,000円以上の会員です。購入金額はその会員の EC と店舗の売上（[R-SALES] と同じ計算：税抜、値引き・クーポン控除後、返品は [R-RETURN] に従い控除）の合計です。
- [R-REPEAT] 「リピート率」は、期間内に購入した会員のうち、期間内の購入回数が2回以上の会員の割合（%）です。期間の指定がなければ過去1年です。店舗別のリピート率は、その店舗での購入だけで購入者と購入回数を判定します。
- [R-BOTH] 「EC と店舗の両方を利用している会員」（両チャネル利用者）は、対象期間に EC と店舗の両方で購入がある会員です。期間の指定がなければ過去1年です。
- [R-STORE-ONLY] 「店舗のみで購入している会員」は、対象期間に店舗で購入があり、EC で購入がない会員です。期間の指定がなければ過去1年です。

### 1.4 定義していない指標

- [R-NOT-DEFINED] 次の用語・指標は社内で定義していません：離脱リスク（チャーン）、休眠会員、顧客生涯価値（LTV）、粗利・粗利率（原価データはありません）、客単価・購入単価、「好調」「不調」の判定基準、「トップの顧客」の判定基準。これらを問われたら、定義がないことを示し、定義の確認を求めます。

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
