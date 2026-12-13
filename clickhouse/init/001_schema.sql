CREATE DATABASE IF NOT EXISTS power;

-- Raw HEnEx day-ahead market results: one row per side / classification / asset / MTU.
-- Re-ingesting a day is idempotent: ReplacingMergeTree keeps the highest file version.
CREATE TABLE IF NOT EXISTS power.dam_results
(
    delivery_day   Date                   COMMENT 'Delivery day in market time (CET/CEST)',
    mtu_start      DateTime('UTC')        COMMENT 'Start of the market time unit, UTC',
    mtu_minutes    UInt8                  COMMENT 'MTU length in minutes (15 since Oct 2025)',
    bidding_zone   LowCardinality(String),
    side           LowCardinality(String) COMMENT 'Buy or Sell',
    classification LowCardinality(String) COMMENT 'e.g. Natural Gas, RES, Lignite, LV, Imports',
    asset          LowCardinality(String) COMMENT 'e.g. SUPPLY, LOAD, or interconnector like GR-BG',
    mcp_eur_mwh    Decimal(10, 2)         COMMENT 'Market clearing price, EUR/MWh',
    volume_mw      Float64                COMMENT 'Average traded power during the MTU, MW',
    published_at   DateTime               COMMENT 'Publication time as stated in the file',
    version        UInt8,
    source_file    String,
    ingested_at    DateTime DEFAULT now()
)
ENGINE = ReplacingMergeTree(version)
PARTITION BY toYYYYMM(delivery_day)
ORDER BY (delivery_day, side, classification, asset, mtu_start);

-- Clearing price per MTU (the price is the same for every row of an MTU).
CREATE VIEW IF NOT EXISTS power.v_dam_price AS
SELECT
    mtu_start,
    any(delivery_day) AS delivery_day,
    any(mtu_minutes)  AS mtu_minutes,
    any(mcp_eur_mwh)  AS price_eur_mwh
FROM power.dam_results FINAL
GROUP BY mtu_start;
