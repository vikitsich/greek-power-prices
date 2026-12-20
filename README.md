# Greek power prices

A small, end-to-end data platform for the Greek electricity market: daily
ingestion of official day-ahead market results, a ClickHouse warehouse, a
semantic layer and a dashboard. Everything runs locally with Docker Compose.

> **Status:** work in progress. Ingestion and the ClickHouse warehouse work.
> Orchestration, modelling, the semantic layer and the dashboard are next
> (see the [roadmap](#roadmap)).

## What it shows

From the daily results of the Hellenic Energy Exchange (HEnEx) day-ahead market:

- **Price** for every 15-minute slot of the day, today and tomorrow
- **Generation mix**: natural gas, renewables, lignite, hydro, storage
- **Demand** by voltage level, plus Crete
- **Cross-border flows** with Albania, Bulgaria, Italy, North Macedonia and Turkey

Together with hourly **weather** from Open-Meteo at points that stand for
demand (Athens, Thessaloniki), solar (Thessaly, West Macedonia, Central
Greece, Peloponnese) and wind (Evia, Thrace, Achaia). Weather forecasts are
also saved as issued each day, so a next-day price model can be trained on
what was actually known at the time.

Questions it should answer: how often do midday solar hours push prices to zero?
How does the share of renewables move the price? What does an evening peak cost
compared to noon?

## Architecture

```
ENTSO-E, HEnEx,   ──► Parquet archive ──► ClickHouse ──► dbt ──► Cube ──► Dashboard
Open-Meteo           (data/, updated    raw tables     marts   semantic
                      by GitHub Actions)                       layer
```

| Layer          | Tool        | Status |
| -------------- | ----------- | ------ |
| Ingestion      | Python      | done   |
| Archive        | Parquet in git, daily GitHub Actions run | done |
| Warehouse      | ClickHouse  | done   |
| Orchestration  | Airflow     | next   |
| Transformation | dbt         | planned |
| Semantic layer | Cube        | planned |
| Dashboard      | React       | planned |

## Quick start

You need Docker (Docker Desktop, Colima or OrbStack), Python 3.11+ and a free
[ENTSO-E API token](https://transparency.entsoe.eu) in `.env` (see `.env.example`).

```bash
make setup     # virtualenv + package
make up        # start ClickHouse
make henex     # archive the day-ahead results HEnEx currently lists
make fetch     # archive recent ENTSO-E data, weather and today's forecast
make load      # load the archive into ClickHouse
make sql       # open a SQL shell
```

Then, for example:

```sql
-- Daily price statistics
SELECT delivery_day, round(avg(price_eur_mwh), 2) AS avg, min(price_eur_mwh) AS min, max(price_eur_mwh) AS max
FROM v_dam_price
GROUP BY delivery_day
ORDER BY delivery_day;

-- Generation mix for one day, in MWh
SELECT classification, round(sum(volume_mw * mtu_minutes / 60)) AS mwh
FROM dam_results FINAL
WHERE side = 'Sell' AND asset NOT LIKE '%-GR' AND delivery_day = today()
GROUP BY classification
ORDER BY mwh DESC;
```

## Data sources

| Source | Data | Access |
| ------ | ---- | ------ |
| [HEnEx](https://www.enexgroup.gr/web/guest/markets-publications-el-day-ahead-market) | Day-ahead prices, generation mix, demand, flows | Public files. Refuses requests from cloud runners, so it is archived from a local machine. |
| [Open-Meteo](https://open-meteo.com) | Hourly weather and forecasts | Free API, [CC BY 4.0](https://open-meteo.com/en/license). Archived daily by GitHub Actions. |
| [ENTSO-E](https://transparency.entsoe.eu) | Day-ahead prices (Greece, Bulgaria, South Italy), actual and forecast load, actual generation by fuel, solar and wind forecasts | Free API with a token. History from January 2025. Not redistributed in this repository. |

## Data notes

- **Source:** [HEnEx day-ahead market publications](https://www.enexgroup.gr/web/guest/markets-publications-el-day-ahead-market),
  file `YYYYMMDD_EL-DAM_Results_EN_vNN.xlsx`. The page lists only recent days.
- **15-minute resolution:** the European day-ahead market moved from hourly to
  15-minute products on 1 October 2025.
- **Time zone:** delivery times in the files are in market time (CET/CEST),
  not Greek time. The pipeline stores UTC, computed from the delivery day and
  the MTU index, so daylight-saving days (92 or 100 slots) come out right.
- **Units:** prices in EUR/MWh; volumes are average power over the slot, in MW.
  Energy in MWh is `volume_mw * mtu_minutes / 60`.
- **Idempotent loads:** `dam_results` is a `ReplacingMergeTree` keyed by day,
  side, classification, asset and slot, so reloading a day does not duplicate
  it. Query with `FINAL` (or through the views) to see deduplicated rows.

## Roadmap

- [x] Ingest HEnEx day-ahead results into ClickHouse
- [x] Hourly weather and as-issued forecasts, archived daily in the cloud
- [x] ENTSO-E prices, load and generation
- [ ] Airflow DAG for daily runs and historical backfill
- [ ] dbt models: prices, generation mix, demand, flows
- [ ] Cube semantic layer with pre-aggregations
- [ ] Dashboard
- [ ] Next-day price forecast model
- [ ] Public demo

## License

Code under the [MIT License](LICENSE).

- Market data belongs to HEnEx and is not redistributed here: the archive in
  `data/dam_results/` is git-ignored and built locally from the official source.
- ENTSO-E data (`data/entsoe_*`) is not redistributed here either; it is
  git-ignored and fetched with your own token.
- Weather data in `data/weather_*` is from [Open-Meteo](https://open-meteo.com),
  licensed under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).
