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

Questions it should answer: how often do midday solar hours push prices to zero?
How does the share of renewables move the price? What does an evening peak cost
compared to noon?

## Architecture

```
HEnEx DAM files ──► Python ingestion ──► ClickHouse ──► dbt ──► Cube ──► Dashboard
                    (Airflow DAG)        raw tables     marts   semantic
                                                                layer
```

| Layer          | Tool        | Status |
| -------------- | ----------- | ------ |
| Ingestion      | Python      | done   |
| Warehouse      | ClickHouse  | done   |
| Orchestration  | Airflow     | next   |
| Transformation | dbt         | planned |
| Semantic layer | Cube        | planned |
| Dashboard      | React       | planned |

## Quick start

You need Docker (Docker Desktop, Colima or OrbStack) and Python 3.11+.

```bash
make setup     # virtualenv + package
make up        # start ClickHouse
make ingest    # load every day HEnEx currently lists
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
- [ ] Airflow DAG for daily runs and historical backfill
- [ ] dbt models: prices, generation mix, demand, flows
- [ ] Cube semantic layer with pre-aggregations
- [ ] Dashboard
- [ ] Neighbouring markets and actual generation (ENTSO-E)
- [ ] Public demo

## License

Code under the [MIT License](LICENSE). The market data belongs to HEnEx and is
not redistributed in this repository; the pipeline downloads it from the
official source.
