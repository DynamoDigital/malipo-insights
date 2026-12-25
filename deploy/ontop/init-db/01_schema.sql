-- Malipo KG — relational schema for the real checkout export.
-- Runs automatically when the MariaDB container first starts (before 02_data.sql).
--
-- The real Malipo platform is multi-domain group-payments (chama contributions,
-- lending, fundraising/harambee, merchant/retail, events, insurance). Each row is a
-- Checkout belonging to a `tenant` (the scope boundary) and a `transaction_domain`
-- (the business line). Items are normalized out of the source JSON array by the ETL
-- (deploy/ontop/etl/build_seed.py) so Ontop maps clean columns — no JSON functions
-- (MariaDB 10.4 has no JSON_TABLE).

CREATE DATABASE IF NOT EXISTS malipo CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
USE malipo;

CREATE TABLE checkouts (
  checkout_id         VARCHAR(64)  NOT NULL,          -- short business key (IRI key)
  source_id           VARCHAR(64)  NULL,              -- original numeric id
  tenant              VARCHAR(64)  NOT NULL,          -- scope boundary (org/circle operator)
  biller_id           VARCHAR(64)  NULL,              -- the payee collecting
  biller_type         VARCHAR(32)  NULL,              -- CIRCLE | MERCHANT | USER
  transaction_domain  VARCHAR(64)  NULL,              -- e.g. CHAMA_CONTRIBUTION
  domain_theme        VARCHAR(32)  NULL,              -- CHAMA|LENDING|FUNDRAISING|MERCHANT|EVENTS|INSURANCE
  checkout_type       VARCHAR(32)  NULL,
  checkout_audience   VARCHAR(32)  NULL,
  checkout_life_cycle VARCHAR(32)  NULL,
  checkout_status     VARCHAR(32)  NULL,
  transaction_cost    DECIMAL(18,2) NULL,
  transaction_ref     VARCHAR(128) NULL,
  title               VARCHAR(255) NULL,
  created_on          DATETIME     NULL,
  context_type        VARCHAR(32)  NULL,              -- loan|policy|fundraiser_pledge|reservation|circle|merchant|...
  context_ref         VARCHAR(64)  NULL,              -- the referenced id (stub link target)
  payer_name          VARCHAR(255) NULL,
  PRIMARY KEY (checkout_id),
  KEY ix_checkouts_tenant (tenant),
  KEY ix_checkouts_biller (biller_id),
  KEY ix_checkouts_domain (transaction_domain)
);

CREATE TABLE checkout_items (
  checkout_item_id VARCHAR(64)  NOT NULL,             -- IRI key
  checkout_id      VARCHAR(64)  NOT NULL,
  name             TEXT         NULL,
  quantity         INT          NULL,
  unit_price       DECIMAL(18,2) NULL,
  sub_total        DECIMAL(18,2) NULL,
  description      TEXT         NULL,
  created_on       DATETIME     NULL,
  PRIMARY KEY (checkout_item_id),
  KEY ix_items_checkout (checkout_id),
  CONSTRAINT fk_items_checkout FOREIGN KEY (checkout_id)
    REFERENCES checkouts (checkout_id) ON DELETE CASCADE
);

-- ML-loop output tables (item clustering + price anomalies). Empty until the
-- clusterer (deploy/ml/cluster_items.py) populates them; the clusterer OWNS
-- these and rebuilds them each run, so this is just the fresh-boot shape.
-- LineItem no longer REQUIRES a cluster.
CREATE TABLE clusters (
  cluster_code INT           NOT NULL,
  is_active    TINYINT(1)    NOT NULL DEFAULT 1,
  label        VARCHAR(128)  NULL,              -- most frequent item name in the cluster
  method       VARCHAR(32)   NULL,              -- e.g. 'tfidf-agglomerative'
  item_count   INT           NULL,
  avg_price    DECIMAL(18,2) NULL,              -- :hasAveragePrice (reference price)
  median_price DECIMAL(18,2) NULL,
  price_lo     DECIMAL(18,2) NULL,              -- IQR lower fence (anomaly bound)
  price_hi     DECIMAL(18,2) NULL,              -- IQR upper fence (anomaly bound)
  PRIMARY KEY (cluster_code)
);

CREATE TABLE item_clusters (
  checkout_item_id VARCHAR(64) NOT NULL,
  cluster_code     INT         NOT NULL,
  clustered_at     DATETIME    NULL,
  PRIMARY KEY (checkout_item_id),
  KEY ix_itemclusters_cluster (cluster_code)
);

-- Per-item price-anomaly flags (annex code 1001). One row per flagged item.
CREATE TABLE anomalies (
  anomaly_id          VARCHAR(80)  NOT NULL,    -- {checkout_item_id}-{code}
  checkout_item_id    VARCHAR(64)  NOT NULL,
  anomaly_code        VARCHAR(8)   NOT NULL,    -- 1001 = Price anomaly
  anomaly_description VARCHAR(128) NULL,        -- e.g. 'Price anomaly (high)'
  detail              VARCHAR(255) NULL,        -- unit price vs cluster fences
  detected_at         DATETIME     NULL,
  PRIMARY KEY (anomaly_id),
  KEY ix_anomaly_item (checkout_item_id)
);
