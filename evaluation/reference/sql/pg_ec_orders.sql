-- 参照SQL（PostgreSQL）: 出荷済み EC 注文1件ごとの税抜純額（明細値引き・クーポン控除後、返品控除前）
SELECT o.order_id,
       c.member_id,
       CAST(s.shipped_at_utc + INTERVAL '9 hours' AS date) AS sale_date,
       CAST(o.ordered_at_utc + INTERVAL '9 hours' AS date) AS order_date,
       li.amount - COALESCE(cp.discount_amount, 0)          AS net_amount,
       li.line_discount + COALESCE(cp.discount_amount, 0)   AS discount_amount
FROM ec_orders o
JOIN shipments s     ON s.order_id = o.order_id
JOIN ec_customers c  ON c.ec_customer_id = o.ec_customer_id
JOIN (SELECT order_id, SUM(unit_price * quantity - line_discount) AS amount, SUM(line_discount) AS line_discount
      FROM ec_order_items GROUP BY order_id) li ON li.order_id = o.order_id
LEFT JOIN ec_order_coupons cp ON cp.order_id = o.order_id
WHERE o.status = 'shipped'
