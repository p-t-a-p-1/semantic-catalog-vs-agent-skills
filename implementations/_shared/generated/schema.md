# スキーマ
DDL から生成したテーブル定義です（列の意味の説明はありません）。

## ソース `ec`（PostgreSQL、名前空間 `public`）

SQL では `ec.public.<テーブル名>` で参照します。

```sql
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
  status         varchar(12) NOT NULL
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
```

## ソース `store`（MySQL、名前空間 `store_db`）

SQL では `store.store_db.<テーブル名>` で参照します。

```sql
CREATE TABLE stores (
  store_id    INT          PRIMARY KEY,
  store_name  VARCHAR(40)  NOT NULL,
  region      VARCHAR(20)  NOT NULL,
  opened_on   DATE         NOT NULL
);
CREATE TABLE products (
  product_code VARCHAR(8)   PRIMARY KEY,
  product_name VARCHAR(80)  NOT NULL,
  category     VARCHAR(20)  NOT NULL,
  tax_rate     DECIMAL(3,2) NOT NULL,
  list_price   INT          NOT NULL
);
CREATE TABLE pos_cards (
  card_no    VARCHAR(12) PRIMARY KEY,
  member_id  VARCHAR(8)  NOT NULL,
  issued_on  DATE        NOT NULL
);
CREATE TABLE store_purchases (
  purchase_id  BIGINT      PRIMARY KEY,
  store_id     INT         NOT NULL,
  card_no      VARCHAR(12) NULL,
  purchased_at DATETIME    NOT NULL,
  status       VARCHAR(12) NOT NULL,
  FOREIGN KEY (store_id) REFERENCES stores(store_id)
);
CREATE TABLE store_purchase_items (
  purchase_id       BIGINT       NOT NULL,
  line_no           INT          NOT NULL,
  product_code      VARCHAR(8)   NOT NULL,
  quantity          INT          NOT NULL,
  amount_incl_tax   INT          NOT NULL,
  discount_incl_tax INT          NOT NULL DEFAULT 0,
  tax_rate          DECIMAL(3,2) NOT NULL,
  PRIMARY KEY (purchase_id, line_no),
  FOREIGN KEY (purchase_id) REFERENCES store_purchases(purchase_id)
);
CREATE TABLE store_returns (
  return_id       BIGINT   PRIMARY KEY,
  purchase_id     BIGINT   NOT NULL,
  line_no         INT      NOT NULL,
  quantity        INT      NOT NULL,
  refund_incl_tax INT      NOT NULL,
  returned_at     DATETIME NOT NULL,
  FOREIGN KEY (purchase_id, line_no) REFERENCES store_purchase_items(purchase_id, line_no)
);
```
