# Forecast DRE Series | End-to-End Financial Forecasting Pipeline

Designed and implemented a scalable end-to-end pipeline to automate the extraction, transformation, and forecasting of financial statement data (DRE), enabling advanced analytics and decision-making through BI integration.

This project focuses on building monthly time series per financial item and generating reliable forecasts, with full historical tracking and seamless consumption by business intelligence tools.

## Key Responsibilities & Achievements
Developed an end-to-end data pipeline covering extraction, transformation, modeling, and delivery layers
Extracted structured financial data (DRE) directly from a Data Warehouse into a controlled data pipeline
Standardized and prepared time series data at a granular level (per financial item)
Built and maintained individual forecasting models for each financial component
Implemented diagnostics, backtesting, and model validation to ensure forecast accuracy
Designed a historical persistence strategy to preserve forecast versions over time
Automated forecast generation for future periods (rolling horizon approach)
Delivered integrated datasets combining realized vs. forecast data for BI consumption
Created optimized database views and materialized views to support scalable analytics

## Technical Highlights
Modular pipeline architecture with clear separation of concerns (extract, transform, series, pipeline)
Orchestration using Prefect for automation, reliability, and scalability
Forecasting models built using statistical approaches (e.g., ETS via statsmodels, sktime framework)
Data storage and serving via PostgreSQL with structured schemas for analytics
Output designed for seamless integration with BI tools (e.g., Power BI, dashboards)

## Architecture & Stack
Languages & Libraries: Python (pandas, statsmodels, sktime, SQLAlchemy, matplotlib)
Orchestration: Prefect
Database: PostgreSQL (Data Warehouse + forecast layer)
Data Storage: Parquet (multi-layered pipeline: landing, staging, curated, artifacts)
BI Integration: Views and materialized views for optimized querying

## Business Impact
Enabled automated financial forecasting at scale across multiple DRE components
Improved decision-making with reliable and continuously updated projections
Eliminated manual spreadsheet-based processes, increasing efficiency and data governance
Provided a robust foundation for financial analytics and strategic planning
- `forecast.dre_realizado_previsto_mv` (materialized view)

## Notes
- The `.gitignore` excludes `.env`, data, artifacts, and sensitive files.
- The BI should read from `forecast.dre_realizado_previsto` or `forecast.dre_realizado_previsto_mv`.
