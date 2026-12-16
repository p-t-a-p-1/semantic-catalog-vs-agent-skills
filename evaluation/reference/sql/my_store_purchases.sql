-- 参照SQL（MySQL）: 完了した店舗購入1件ごとの税抜純額と値引き額（税抜）
SELECT p.purchase_id, k.member_id, p.store_id, DATE(p.purchased_at) AS sale_date,
       SUM(i.amount_incl_tax * 100 / (100 + i.tax_rate * 100))   AS net_amount,
       SUM(i.discount_incl_tax * 100 / (100 + i.tax_rate * 100)) AS discount_amount
FROM store_purchases p
JOIN store_purchase_items i ON i.purchase_id = p.purchase_id
LEFT JOIN pos_cards k       ON k.card_no = p.card_no
WHERE p.status = 'completed'
GROUP BY p.purchase_id, k.member_id, p.store_id, DATE(p.purchased_at)
