-- 店舗POS・商品マスタ（MySQL, database store_db）
-- 日時は店舗の現地時刻（JST）で保存される
USE store_db;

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
  status       VARCHAR(12) NOT NULL,   -- 'completed' / 'voided'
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
