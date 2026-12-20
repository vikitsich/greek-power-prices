-- ENTSO-E Transparency Platform data. Times are UTC starts of each interval.
CREATE TABLE IF NOT EXISTS power.entsoe_prices
(
    time           DateTime('UTC'),
    zone           LowCardinality(String) COMMENT 'GR, BG, IT_SUD',
    resolution_min UInt8                  COMMENT '60 before Oct 2025, 15 after',
    price_eur_mwh  Float64,
    ingested_at    DateTime DEFAULT now()
)
ENGINE = ReplacingMergeTree(ingested_at)
PARTITION BY toYYYYMM(time)
ORDER BY (zone, time);

CREATE TABLE IF NOT EXISTS power.entsoe_load
(
    time           DateTime('UTC'),
    zone           LowCardinality(String),
    kind           LowCardinality(String) COMMENT 'actual or day_ahead_forecast',
    resolution_min UInt8,
    mw             Float64,
    ingested_at    DateTime DEFAULT now()
)
ENGINE = ReplacingMergeTree(ingested_at)
PARTITION BY toYYYYMM(time)
ORDER BY (zone, kind, time);

CREATE TABLE IF NOT EXISTS power.entsoe_generation
(
    time           DateTime('UTC'),
    zone           LowCardinality(String),
    psr_type       LowCardinality(String) COMMENT 'ENTSO-E production type code, e.g. B16',
    fuel           LowCardinality(String) COMMENT 'e.g. solar, gas, lignite',
    direction      LowCardinality(String) COMMENT 'generation, or consumption for storage',
    resolution_min UInt8,
    mw             Float64,
    ingested_at    DateTime DEFAULT now()
)
ENGINE = ReplacingMergeTree(ingested_at)
PARTITION BY toYYYYMM(time)
ORDER BY (zone, psr_type, direction, time);

CREATE TABLE IF NOT EXISTS power.entsoe_res_forecast
(
    time           DateTime('UTC'),
    zone           LowCardinality(String),
    psr_type       LowCardinality(String),
    fuel           LowCardinality(String),
    resolution_min UInt8,
    mw             Float64,
    ingested_at    DateTime DEFAULT now()
)
ENGINE = ReplacingMergeTree(ingested_at)
PARTITION BY toYYYYMM(time)
ORDER BY (zone, psr_type, time);
