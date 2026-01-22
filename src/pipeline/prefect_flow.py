from __future__ import annotations

from typing import Optional

from prefect import flow, task

from src.pipeline.step_01_extract import step_01_extract
from src.pipeline.step_02_stage import step_02_stage
from src.pipeline.step_03_build_all_series_by_item import step_03_build_all_series_by_item
from src.pipeline.series_pipeline import run_all_items
from src.db.init_forecast_db import init_forecast_database
from src.db.create_dre_views import (
    create_dre_views,
    create_dre_materialized_view,
    refresh_dre_materialized_view,
)


@task
def t_extract() -> str:
    out_path = step_01_extract()
    return str(out_path)


@task
def t_stage() -> str:
    out_path = step_02_stage()
    return str(out_path)


@task
def t_build_series() -> str:
    out_path = step_03_build_all_series_by_item()
    return str(out_path)


@task
def t_run_all_items(
    *,
    min_obs: int,
    min_abs_sum_y: float,
    limit: Optional[int],
    horizon: int,
    flat_tau: float,
    lb_alpha: float,
) -> str:
    out_dir = run_all_items(
        min_obs=min_obs,
        min_abs_sum_y=min_abs_sum_y,
        limit=limit,
        horizon=horizon,
        flat_tau=flat_tau,
        lb_alpha=lb_alpha,
    )
    return str(out_dir)


@flow(name="dre_forecast_full_refresh", log_prints=True)
def dre_forecast_full_refresh(
    *,
    min_obs: int = 24,
    min_abs_sum_y: float = 0.0,
    limit: Optional[int] = None,
    horizon: int = 6,
    flat_tau: float = 0.15,
    lb_alpha: float = 0.05,
    init_db: bool = True,
    create_views: bool = True,
    create_mv: bool = False,
    refresh_mv: bool = False,
) -> dict:
    """
    Orchestrates the full update:
      1) Extract -> landing
      2) Stage -> staging
      3) Build all series + catalog
      4) Run all items (diagnostics, backtest, acceptance, forecast, report, plots)
      5) (Optional) init DB and create BI views
    """
    if init_db:
        init_forecast_database()

    extract_path = t_extract()
    stage_path = t_stage()
    catalog_path = t_build_series()

    run_dir = t_run_all_items(
        min_obs=min_obs,
        min_abs_sum_y=min_abs_sum_y,
        limit=limit,
        horizon=horizon,
        flat_tau=flat_tau,
        lb_alpha=lb_alpha,
    )

    if create_views:
        create_dre_views()
    if create_mv:
        create_dre_materialized_view()
    if refresh_mv:
        refresh_dre_materialized_view()

    return {
        "extract_path": extract_path,
        "stage_path": stage_path,
        "catalog_path": catalog_path,
        "run_dir": run_dir,
    }


if __name__ == "__main__":
    dre_forecast_full_refresh()
