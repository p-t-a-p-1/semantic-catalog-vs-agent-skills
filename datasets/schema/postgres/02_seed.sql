-- datasets/generator/generate.py が出力した CSV（NULL は \N）を読み込む
COPY members          FROM '/seed/members.csv'          WITH (FORMAT csv, HEADER true, NULL '\N');
COPY ec_customers     FROM '/seed/ec_customers.csv'     WITH (FORMAT csv, HEADER true, NULL '\N');
COPY ec_orders        FROM '/seed/ec_orders.csv'        WITH (FORMAT csv, HEADER true, NULL '\N');
COPY ec_order_items   FROM '/seed/ec_order_items.csv'   WITH (FORMAT csv, HEADER true, NULL '\N');
COPY ec_order_coupons FROM '/seed/ec_order_coupons.csv' WITH (FORMAT csv, HEADER true, NULL '\N');
COPY shipments        FROM '/seed/shipments.csv'        WITH (FORMAT csv, HEADER true, NULL '\N');
COPY ec_returns       FROM '/seed/ec_returns.csv'       WITH (FORMAT csv, HEADER true, NULL '\N');
ANALYZE;
