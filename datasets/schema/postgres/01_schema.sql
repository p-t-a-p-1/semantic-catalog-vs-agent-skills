-- EC・会員管理システム（PostgreSQL, database ec_db, schema public）
-- 列コメントは付けない（業務上の意味はスキーマ外の業務マニュアルにある、という前提を保つため）
CREATE TABLE members (
  member_id      varchar(8)  PRIMARY KEY,
  email          varchar(120) NOT NULL,
  joined_on      date        NOT NULL,
  withdrawn_on   date,
  birth_year     integer,
  prefecture     varchar(8)
);

CREATE TABLE ec_customers (
  ec_customer_id bigint      PRIMARY KEY,
  member_id      varchar(8)  REFERENCES members(member_id),
  email          varchar(120) NOT NULL,
  created_at_utc timestamp   NOT NULL
);

CREATE TABLE ec_orders (
  order_id       bigint      PRIMARY KEY,
  ec_customer_id bigint      NOT NULL REFERENCES ec_customers(ec_customer_id),
  ordered_at_utc timestamp   NOT NULL,
  status         varchar(12) NOT NULL   -- 'shipped' / 'cancelled' / 'pending'
);

CREATE TABLE ec_order_items (
  order_id       bigint      NOT NULL REFERENCES ec_orders(order_id),
  line_no        integer     NOT NULL,
  product_code   varchar(8)  NOT NULL,
  quantity       integer     NOT NULL,
  unit_price     numeric(10,0) NOT NULL,
  tax_rate       numeric(3,2)  NOT NULL,
  line_discount  numeric(10,0) NOT NULL DEFAULT 0,
  PRIMARY KEY (order_id, line_no)
);

CREATE TABLE ec_order_coupons (
  order_id        bigint      PRIMARY KEY REFERENCES ec_orders(order_id),
  coupon_code     varchar(16) NOT NULL,
  discount_amount numeric(10,0) NOT NULL
);

CREATE TABLE shipments (
  shipment_id    bigint      PRIMARY KEY,
  order_id       bigint      NOT NULL UNIQUE REFERENCES ec_orders(order_id),
  shipped_at_utc timestamp   NOT NULL,
  carrier        varchar(16) NOT NULL
);

CREATE TABLE ec_returns (
  return_id       bigint      PRIMARY KEY,
  order_id        bigint      NOT NULL,
  line_no         integer     NOT NULL,
  quantity        integer     NOT NULL,
  refund_amount   numeric(10,0) NOT NULL,
  returned_at_utc timestamp   NOT NULL,
  FOREIGN KEY (order_id, line_no) REFERENCES ec_order_items(order_id, line_no)
);
