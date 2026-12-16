-- 参照SQL（MySQL）: 店舗返品1件ごと（返品日・元の購入日・税抜返金額）
SELECT r.return_id, k.member_id, p.store_id, DATE(r.returned_at) AS return_date, DATE(p.purchased_at) AS original_date,
       r.refund_incl_tax * 100 / (100 + i.tax_rate * 100) AS refund_amount
FROM store_returns r
JOIN store_purchases p      ON p.purchase_id = r.purchase_id AND p.status = 'completed'
JOIN store_purchase_items i ON i.purchase_id = r.purchase_id AND i.line_no = r.line_no
LEFT JOIN pos_cards k       ON k.card_no = p.card_no
