-- 参照SQL（PostgreSQL）: EC 返品1件ごと（返品日・元の出荷日・税抜返金額）
SELECT r.return_id, c.member_id,
       CAST(r.returned_at_utc + INTERVAL '9 hours' AS date) AS return_date,
       CAST(s.shipped_at_utc + INTERVAL '9 hours' AS date)  AS original_date,
       CAST(o.ordered_at_utc + INTERVAL '9 hours' AS date)  AS order_date,
       r.refund_amount
FROM ec_returns r
JOIN ec_orders o    ON o.order_id = r.order_id AND o.status = 'shipped'
JOIN shipments s    ON s.order_id = r.order_id
JOIN ec_customers c ON c.ec_customer_id = o.ec_customer_id
