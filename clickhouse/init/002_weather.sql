-- Observed hourly weather at points that stand for demand, solar and wind.
CREATE TABLE IF NOT EXISTS power.weather_history
(
    time                DateTime('UTC'),
    location            LowCardinality(String),
    role                LowCardinality(String) COMMENT 'demand, solar or wind',
    temperature_2m      Nullable(Float32)      COMMENT '°C',
    shortwave_radiation Nullable(Float32)      COMMENT 'W/m²',
    cloud_cover         Nullable(Float32)      COMMENT '%',
    wind_speed_100m     Nullable(Float32)      COMMENT 'km/h',
    ingested_at         DateTime DEFAULT now()
)
ENGINE = ReplacingMergeTree(ingested_at)
PARTITION BY toYYYYMM(time)
ORDER BY (location, time);

-- Weather forecasts as issued on each day (no look-ahead for forecasting models).
CREATE TABLE IF NOT EXISTS power.weather_forecast
(
    issued_on           Date,
    time                DateTime('UTC'),
    location            LowCardinality(String),
    role                LowCardinality(String),
    temperature_2m      Nullable(Float32),
    shortwave_radiation Nullable(Float32),
    cloud_cover         Nullable(Float32),
    wind_speed_100m     Nullable(Float32),
    ingested_at         DateTime DEFAULT now()
)
ENGINE = ReplacingMergeTree(ingested_at)
PARTITION BY toYYYYMM(issued_on)
ORDER BY (issued_on, location, time);
