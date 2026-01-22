from __future__ import annotations

from datetime import datetime, timezone
import argparse
import json
from pathlib import Path

import numpy as np
import pandas as pd
import matplotlib.pyplot as plt

from sktime.forecasting.naive import NaiveForecaster
from sktime.forecasting.exp_smoothing import ExponentialSmoothing
try:
    from sktime.forecasting.arima import AutoARIMA
    HAS_AUTOARIMA = True
except Exception:
    HAS_AUTOARIMA = False

from src.db.db import project_root
from src.db.forecast_db import (
    create_forecast_table,
    save_forecasts_with_history_logic,
)
from src.series.catalog import latest_catalog, get_series_path
from src.series.paths import ensure_item_dirs
from src.series.run_single import run as run_single


SEASON_PERIOD = 12


def _latest_file(dir_path: Path, pattern: str) -> Path:
    files = sorted(dir_path.glob(pattern), key=lambda p: p.stat().st_mtime, reverse=True)
    if not files:
        raise FileNotFoundError(f"No files found in {dir_path} with pattern {pattern}")
    return files[0]


def _to_period_m(df: pd.DataFrame) -> pd.Series:
    df = df.copy()
    df["ds"] = pd.to_datetime(df["ds"], errors="coerce")
    df = df.dropna(subset=["ds"]).sort_values("ds")
    y = pd.Series(df["y"].astype(float).values, index=df["ds"], name="y")
    y.index = pd.to_datetime(y.index, utc=True).tz_convert(None).to_period("M")
    return y


def _build_model(model_name: str, seasonal_like: bool = True):
    if model_name == "naive":
        return NaiveForecaster(strategy="last")
    if model_name == "seasonal_naive":
        return NaiveForecaster(strategy="last", sp=SEASON_PERIOD)
    if model_name == "ets_hw_add":
        return ExponentialSmoothing(trend="add", seasonal="add", sp=SEASON_PERIOD)
    if model_name == "ets_holt_add":
        return ExponentialSmoothing(trend="add", seasonal=None)
    if model_name == "ets_seasonal_add":
        return ExponentialSmoothing(trend=None, seasonal="add", sp=SEASON_PERIOD)
    if model_name == "ets_ses":
        return ExponentialSmoothing(trend=None, seasonal=None)
    if model_name == "auto_arima" and HAS_AUTOARIMA:
        return AutoARIMA(
            seasonal=bool(seasonal_like),
            sp=SEASON_PERIOD if seasonal_like else 1,
            suppress_warnings=True,
            stepwise=True,
            error_action="ignore",
        )
    return NaiveForecaster(strategy="last")


def step_forecast(item_name: str, horizon: int = 6) -> Path:
    root = project_root()
    dirs = ensure_item_dirs(item_name)
    ts = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")

    series_path = get_series_path(item_name)
    y = _to_period_m(pd.read_parquet(series_path))

    acc_path = _latest_file(dirs["d06"], "accepted__*.parquet")
    acc = pd.read_parquet(acc_path).iloc[0].to_dict()
    model_name = acc.get("model", "naive")

    try:
        diag_path = _latest_file(dirs["d04"], "diagnostics__*.parquet")
        diag = pd.read_parquet(diag_path).iloc[0].to_dict()
        seasonal_like = bool(diag.get("seasonal_like", False))
    except Exception:
        diag_path = None
        seasonal_like = True

    forecaster = _build_model(model_name, seasonal_like=seasonal_like)
    fh = list(range(1, horizon + 1))
    forecaster.fit(y)
    y_pred = forecaster.predict(fh=fh)

    future_idx = y.index[-1].to_timestamp("M") + pd.offsets.MonthEnd(1)
    future_dates = pd.date_range(future_idx, periods=horizon, freq="M")

    out = pd.DataFrame(
        {
            "ds": future_dates,
            "y_pred": y_pred.values,
            "model": model_name,
            "item": item_name,
        }
    )

    out_path = dirs["d07"] / f"forecast_future__{ts}.parquet"
    out.to_parquet(out_path, index=False)

    # Identifica o último mês com dados históricos
    last_historical_date = y.index[-1].to_timestamp("MS")

    # Salva previsões no banco de dados
    try:
        # Garante que a tabela existe
        create_forecast_table()
        
        # Salva previsões aplicando lógica de histórico
        records_saved = save_forecasts_with_history_logic(
            df_forecasts=out,
            last_historical_date=last_historical_date,
        )
        db_status = "ok"
        db_message = f"{records_saved} registros salvos no banco"
    except Exception as e:
        db_status = "error"
        db_message = f"Erro ao salvar no banco: {str(e)[:200]}"
        print(f"AVISO: {db_message}")

    meta = {
        "step": "06",
        "item": item_name,
        "timestamp_utc": ts,
        "series_path": str(series_path.relative_to(root)),
        "accepted_path": str(acc_path.relative_to(root)),
        "diagnostics_path": str(diag_path.relative_to(root)) if diag_path else None,
        "model": model_name,
        "horizon": horizon,
        "last_historical_date": str(last_historical_date),
        "db_status": db_status,
        "db_message": db_message,
    }
    (dirs["d07"] / f"metadata__{ts}.json").write_text(
        json.dumps(meta, indent=2, ensure_ascii=False, default=str),
        encoding="utf-8",
    )

    return out_path


def step_report(item_name: str) -> Path:
    root = project_root()
    dirs = ensure_item_dirs(item_name)
    ts = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")

    diag_path = _latest_file(dirs["d04"], "diagnostics__*.parquet")
    bt_path = _latest_file(dirs["d05"], "backtest__*.parquet")
    acc_path = _latest_file(dirs["d06"], "accepted__*.parquet")
    holdout_path = _latest_file(dirs["d06"], "holdout__*.parquet")
    fc_path = _latest_file(dirs["d07"], "forecast_future__*.parquet")

    diag = pd.read_parquet(diag_path).iloc[0].to_dict()
    acc = pd.read_parquet(acc_path).iloc[0].to_dict()
    holdout = pd.read_parquet(holdout_path)

    y = holdout["y_real"].astype(float).values
    yhat = holdout["y_pred"].astype(float).values
    wape = float(np.abs(y - yhat).sum() / (np.abs(y).sum() + 1e-12))
    igap = float(1.0 - wape)

    report = {
        "item": item_name,
        "final_model": acc.get("model"),
        "holdout_horizon": int(len(holdout)),
        "smape_holdout": float(acc.get("smape")) if acc.get("smape") == acc.get("smape") else None,
        "mae_holdout": float(acc.get("mae")) if acc.get("mae") == acc.get("mae") else None,
        "rmse_holdout": float(acc.get("rmse")) if acc.get("rmse") == acc.get("rmse") else None,
        "wape_holdout_global": wape,
        "igap_holdout_global": igap,
        "diagnostics": {
            "seasonal_like": bool(diag.get("seasonal_like", False)),
            "trend_like": bool(diag.get("trend_like", False)),
            "adf_pvalue": float(diag.get("adf_pvalue")) if diag.get("adf_pvalue") == diag.get("adf_pvalue") else None,
            "kpss_pvalue": float(diag.get("kpss_pvalue")) if diag.get("kpss_pvalue") == diag.get("kpss_pvalue") else None,
        },
        "message": (
            f"Holdout de {len(holdout)} meses com modelo {acc.get('model')}: "
            f"IGAP={igap:.2%} (WAPE={wape:.2%})."
        ),
        "files": {
            "diagnostics": str(diag_path.relative_to(root)),
            "backtest": str(bt_path.relative_to(root)),
            "accepted": str(acc_path.relative_to(root)),
            "holdout": str(holdout_path.relative_to(root)),
            "forecast_future": str(fc_path.relative_to(root)),
        },
    }

    out_json = dirs["d08"] / f"report__{ts}.json"
    out_json.write_text(
        json.dumps(report, indent=2, ensure_ascii=False, default=str),
        encoding="utf-8",
    )

    out_parquet = dirs["d08"] / f"report__{ts}.parquet"
    pd.DataFrame(
        [
            {
                "item": item_name,
                "model": report["final_model"],
                "wape": wape,
                "igap": igap,
                "smape": report["smape_holdout"],
                "mae": report["mae_holdout"],
                "rmse": report["rmse_holdout"],
                "message": report["message"],
            }
        ]
    ).to_parquet(out_parquet, index=False)

    return out_json


def step_plots(item_name: str) -> Path:
    root = project_root()
    dirs = ensure_item_dirs(item_name)

    ts = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    out_dir = dirs["base"] / "08_plots"
    out_dir.mkdir(parents=True, exist_ok=True)

    holdout_path = _latest_file(dirs["d06"], "holdout__*.parquet")
    forecast_path = _latest_file(dirs["d07"], "forecast_future__*.parquet")

    series_path = get_series_path(item_name)
    series_df = pd.read_parquet(series_path).copy()
    if not {"ds", "y"}.issubset(series_df.columns):
        raise ValueError(f"Invalid series in {series_path}. Expected columns ds,y.")

    series_df["ds"] = pd.to_datetime(series_df["ds"], errors="coerce")
    series_df = series_df.dropna(subset=["ds"]).sort_values("ds")

    holdout = pd.read_parquet(holdout_path).copy()
    holdout["ds"] = pd.to_datetime(holdout["ds"], errors="coerce")
    holdout = holdout.dropna(subset=["ds"]).sort_values("ds")

    forecast = pd.read_parquet(forecast_path).copy()
    forecast["ds"] = pd.to_datetime(forecast["ds"], errors="coerce")
    forecast = forecast.dropna(subset=["ds"]).sort_values("ds")

    model_name = str(holdout["model"].iloc[0]) if "model" in holdout.columns and len(holdout) else "unknown"

    fig = plt.figure(figsize=(11, 4))
    plt.plot(holdout["ds"], holdout["y_real"], marker="o", linewidth=1.6, label="Real")
    plt.plot(holdout["ds"], holdout["y_pred"], marker="o", linewidth=1.6, label="Predicted")
    plt.title(f"HOLDOUT | {item_name} | Model: {model_name}")
    plt.xlabel("Month")
    plt.ylabel("Value")
    plt.legend()
    plt.tight_layout()
    out1 = out_dir / f"01_holdout_real_vs_pred__{ts}.png"
    fig.savefig(out1, dpi=170)
    plt.close(fig)

    fig = plt.figure(figsize=(11, 4))
    plt.plot(series_df["ds"], series_df["y"], linewidth=1.6, label="History")
    plt.plot(forecast["ds"], forecast["y_pred"], marker="o", linewidth=1.6, label="Forecast")
    cut = series_df["ds"].max()
    plt.axvline(cut, linestyle="--", linewidth=1.2)
    plt.title(f"HISTORY + FORECAST | {item_name} | Model: {model_name}")
    plt.xlabel("Month")
    plt.ylabel("Value")
    plt.legend()
    plt.tight_layout()
    out2 = out_dir / f"02_history_plus_forecast__{ts}.png"
    fig.savefig(out2, dpi=170)
    plt.close(fig)

    fig = plt.figure(figsize=(11, 4))
    plt.plot(series_df["ds"], series_df["y"], linewidth=1.4, label="History")
    plt.plot(holdout["ds"], holdout["y_real"], marker="o", linewidth=1.8, label="Holdout real")
    plt.plot(holdout["ds"], holdout["y_pred"], marker="o", linewidth=1.8, label="Holdout predicted")
    plt.plot(forecast["ds"], forecast["y_pred"], marker="o", linewidth=1.8, label="Future predicted")
    plt.axvline(cut, linestyle="--", linewidth=1.2)
    plt.title(f"FULL VIEW | {item_name} | Model: {model_name}")
    plt.xlabel("Month")
    plt.ylabel("Value")
    plt.legend()
    plt.tight_layout()
    out3 = out_dir / f"03_full_view__{ts}.png"
    fig.savefig(out3, dpi=170)
    plt.close(fig)

    return out_dir


def run_item_full(
    item_name: str,
    *,
    horizon: int = 6,
    flat_tau: float = 0.15,
    lb_alpha: float = 0.05,
) -> dict:
    run_single(item_name, horizon=horizon, flat_tau=flat_tau, lb_alpha=lb_alpha)
    forecast_path = step_forecast(item_name, horizon=horizon)
    report_path = step_report(item_name)
    plots_dir = step_plots(item_name)
    return {
        "item": item_name,
        "forecast_path": str(forecast_path),
        "report_path": str(report_path),
        "plots_dir": str(plots_dir),
    }


def run_all_items(
    *,
    min_obs: int = 24,
    min_abs_sum_y: float = 0.0,
    limit: int | None = None,
    horizon: int = 6,
    flat_tau: float = 0.15,
    lb_alpha: float = 0.05,
) -> Path:
    root = project_root()
    ts = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    out_dir = root / "data/03_artifacts/series_all_runs" / f"run_{ts}"
    out_dir.mkdir(parents=True, exist_ok=True)

    catalog_path = latest_catalog()
    catalog = pd.read_parquet(catalog_path)

    if min_obs > 0:
        catalog = catalog[catalog["n_obs"] >= min_obs]
    if min_abs_sum_y > 0:
        catalog = catalog[catalog["abs_sum_y"] >= min_abs_sum_y]

    if "abs_sum_y" in catalog.columns:
        catalog = catalog.sort_values("abs_sum_y", ascending=False)

    items = catalog["item_norm"].tolist()
    if limit is not None:
        items = items[: int(limit)]

    results = []
    for item_name in items:
        try:
            out = run_item_full(
                item_name,
                horizon=horizon,
                flat_tau=flat_tau,
                lb_alpha=lb_alpha,
            )
            results.append({"item": item_name, "status": "ok", **out})
        except Exception as e:
            results.append(
                {
                    "item": item_name,
                    "status": "error",
                    "error": str(e)[:300],
                }
            )

    summary = pd.DataFrame(results)
    summary_path = out_dir / "summary.parquet"
    summary.to_parquet(summary_path, index=False)

    meta = {
        "timestamp_utc": ts,
        "catalog_path": str(catalog_path.relative_to(root)),
        "items_total": int(len(items)),
        "min_obs": min_obs,
        "min_abs_sum_y": min_abs_sum_y,
        "limit": limit,
        "horizon": horizon,
        "flat_tau": flat_tau,
        "lb_alpha": lb_alpha,
        "summary_path": str(summary_path.relative_to(root)),
    }
    (out_dir / "summary.json").write_text(
        json.dumps(meta, indent=2, ensure_ascii=False, default=str),
        encoding="utf-8",
    )

    return out_dir


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--item", help="Item name (item_dre_novo) to run a single series")
    ap.add_argument("--all", action="store_true", help="Run all series from the latest catalog")
    ap.add_argument("--min-obs", type=int, default=24)
    ap.add_argument("--min-abs-sum-y", type=float, default=0.0)
    ap.add_argument("--limit", type=int, default=None)
    ap.add_argument("--horizon", type=int, default=6)
    ap.add_argument("--flat-tau", type=float, default=0.15)
    ap.add_argument("--lb-alpha", type=float, default=0.05)
    args = ap.parse_args()

    if args.all:
        run_all_items(
            min_obs=args.min_obs,
            min_abs_sum_y=args.min_abs_sum_y,
            limit=args.limit,
            horizon=args.horizon,
            flat_tau=args.flat_tau,
            lb_alpha=args.lb_alpha,
        )
        return

    if args.item:
        run_item_full(
            args.item,
            horizon=args.horizon,
            flat_tau=args.flat_tau,
            lb_alpha=args.lb_alpha,
        )
        return

    ap.error("Provide --item or --all.")


if __name__ == "__main__":
    main()
