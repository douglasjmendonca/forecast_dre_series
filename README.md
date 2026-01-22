# Forecast DRE Series

End-to-end pipeline to extract DRE data, build monthly time series by item, run forecasting for every item, and publish realized vs forecast data for BI consumption.

## What this project does
- Extracts monthly DRE facts from the DW into landing data.
- Stages and standardizes text/date fields.
- Builds one monthly series per `item_dre_novo` and a catalog.
- Runs diagnostics, backtest, acceptance, forecast, report, and plots per item.
- Stores forecasts in the database with full historical preservation.
- Exposes realized vs forecast views for BI.

## Repository structure
- `sql/`: SQL scripts for extraction and BI views.
- `src/db/`: DB connection, table creation, forecast persistence, views creation.
- `src/extract/`: DW extraction to landing parquet.
- `src/transform/`: staging and series building helpers.
- `src/series/`: catalog and per-item path helpers.
- `src/pipeline/`: pipeline steps and Prefect flow.
- `data/`: landing/staging/curated/artifacts (ignored by git).

## Requirements
- Python with required packages (pandas, sqlalchemy, sktime, statsmodels, prefect, matplotlib).
- PostgreSQL DW access configured via `.env` (ignored by git).

Example `.env` variables:
```
PG_HOST=...
PG_DB=...
PG_USER=...
PG_PASSWORD=...
PG_PORT=5432
PG_SCHEMA=controladoria
```

## One-shot full refresh (recommended)
This runs extract -> stage -> build series -> forecast all items -> create views/MV (optional).
```
python -m src.pipeline.prefect_flow
```

## Manual step-by-step
1) Extract
```
python -m src.pipeline.step_01_extract
```

2) Stage
```
python -m src.pipeline.step_02_stage
```

3) Build series + catalog
```
python -m src.pipeline.step_03_build_all_series_by_item
```

4) Run forecasting for all items
```
python -m src.pipeline.series_pipeline --all --min-obs 24
```

## Forecast persistence (historical)
Forecasts are stored in `forecast.forecast_dre` with history preserved.
The pipeline always:
- Keeps the original forecast for months that later become realized.
- Inserts forecasts for the next 6 months at each refresh.

This behavior is handled by `save_forecasts_with_history_logic()` and is called automatically in the pipeline.

## BI views
Create views:
```
python -m src.db.create_dre_views
```

Create MV (optional, for performance):
```
python -m src.db.create_dre_views --mv
```

Refresh MV:
```
python -m src.db.create_dre_views --refresh
```

Main objects:
- `forecast.forecast_dre` (raw forecasts with history)
- `forecast.forecast_dre_latest` (latest forecast by item/month)
- `forecast.dre_realizado_previsto` (realized + forecast view)
- `forecast.dre_estruturada` (BI-friendly view)
- `forecast.dre_realizado_previsto_mv` (materialized view)

## Notes
- The `.gitignore` excludes `.env`, data, artifacts, and sensitive files.
- The BI should read from `forecast.dre_realizado_previsto` or `forecast.dre_realizado_previsto_mv`.
