from __future__ import annotations

import argparse
import json
from datetime import datetime, timezone
import numpy as np
import pandas as pd

from statsmodels.tsa.seasonal import STL
from statsmodels.tsa.stattools import adfuller, kpss, acf, pacf
from statsmodels.stats.diagnostic import acorr_ljungbox

from sktime.forecasting.naive import NaiveForecaster
from sktime.forecasting.exp_smoothing import ExponentialSmoothing
from sktime.performance_metrics.forecasting import MeanAbsoluteError, MeanAbsolutePercentageError, MeanSquaredError
from sktime.forecasting.model_selection import ExpandingWindowSplitter
try:
    from sktime.forecasting.model_evaluation import evaluate
except ImportError:
    from sktime.forecasting.model_selection import evaluate
try:
    from sktime.forecasting.arima import AutoARIMA
    HAS_AUTOARIMA = True
except Exception:
    HAS_AUTOARIMA = False

from src.series.catalog import get_series_path
from src.series.paths import ensure_item_dirs
from src.db.db import project_root

import warnings
from sktime.exceptions import FitFailedWarning
from statsmodels.tools.sm_exceptions import ConvergenceWarning

warnings.filterwarnings("ignore", category=FitFailedWarning)
warnings.filterwarnings("ignore", category=ConvergenceWarning)
warnings.filterwarnings("ignore", message="The test statistic is outside of the range of p-values available")
warnings.filterwarnings("ignore", message="Appropriate D value may not have been reached")

SEASON_PERIOD = 12


def to_period_m(y: pd.Series) -> pd.Series:
    idx = pd.to_datetime(y.index, utc=True, errors="coerce").tz_convert(None)
    y2 = pd.Series(y.values, index=idx, name=y.name).dropna()
    y2 = y2[~y2.index.duplicated(keep="last")].sort_index()
    y2.index = y2.index.to_period("M")
    return y2


def run(item_name: str, horizon: int = 6, flat_tau: float = 0.15, lb_alpha: float = 0.05) -> None:
    root = project_root()
    dirs = ensure_item_dirs(item_name)
    ts = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")

    series_path = get_series_path(item_name)
    df = pd.read_parquet(series_path).copy()
    df["ds"] = pd.to_datetime(df["ds"], errors="coerce")
    df = df.dropna(subset=["ds"]).sort_values("ds")
    y = pd.Series(df["y"].astype(float).values, index=df["ds"], name="y")
    y = to_period_m(y)

    # ---------------- STEP 04 (diagnóstico) ----------------
    stl_res = STL(y.to_timestamp("M"), period=SEASON_PERIOD, robust=True).fit() if len(y) >= 24 else None

    y_clean = y.values.astype(float)
    def safe_adf(v):
        try:
            stat, p, usedlag, *_ = adfuller(v, autolag="AIC")
            return float(stat), float(p), int(usedlag)
        except Exception:
            return np.nan, np.nan, np.nan

    def safe_kpss(v):
        try:
            stat, p, lags, *_ = kpss(v, regression="c", nlags="auto")
            return float(stat), float(p), int(lags)
        except Exception:
            return np.nan, np.nan, np.nan

    adf_stat, adf_p, adf_lag = safe_adf(y_clean) if len(y_clean) >= 10 else (np.nan, np.nan, np.nan)
    kpss_stat, kpss_p, kpss_lags = safe_kpss(y_clean) if len(y_clean) >= 10 else (np.nan, np.nan, np.nan)

    acf_l1 = pacf_l1 = np.nan
    try:
        nlags = min(24, len(y_clean) - 1)
        if nlags >= 3:
            acf_l1 = float(acf(y_clean, nlags=nlags, fft=True)[1])
            pacf_l1 = float(pacf(y_clean, nlags=nlags, method="ywm")[1])
    except Exception:
        pass

    # força sazonal/tendência via variância (diagnóstico)
    seasonal_like = trend_like = False
    if stl_res is not None:
        var_y = np.var(y_clean)
        var_seas = np.var(stl_res.seasonal)
        var_tr = np.var(stl_res.trend)
        seasonal_like = (var_seas / (var_y + 1e-9)) >= 0.10
        trend_like = (var_tr / (var_y + 1e-9)) >= 0.10

    diag = pd.DataFrame([{
        "item": item_name,
        "n_obs": len(y),
        "ds_min": str(y.index.min()),
        "ds_max": str(y.index.max()),
        "adf_pvalue": adf_p,
        "kpss_pvalue": kpss_p,
        "acf_lag1": acf_l1,
        "pacf_lag1": pacf_l1,
        "seasonal_like": bool(seasonal_like),
        "trend_like": bool(trend_like),
    }])
    diag.to_parquet(dirs["d04"] / f"diagnostics__{ts}.parquet", index=False)

    # ---------------- STEP 05 (modelos candidatos via gating) ----------------
    models = {
        "naive": NaiveForecaster(strategy="last"),
        "seasonal_naive": NaiveForecaster(strategy="last", sp=SEASON_PERIOD),
    }
    if trend_like and seasonal_like:
        models["ets_hw_add"] = ExponentialSmoothing(trend="add", seasonal="add", sp=SEASON_PERIOD)
    elif trend_like:
        models["ets_holt_add"] = ExponentialSmoothing(trend="add", seasonal=None)
    elif seasonal_like:
        models["ets_seasonal_add"] = ExponentialSmoothing(trend=None, seasonal="add", sp=SEASON_PERIOD)
    else:
        models["ets_ses"] = ExponentialSmoothing(trend=None, seasonal=None)

    if HAS_AUTOARIMA:
        models["auto_arima"] = AutoARIMA(seasonal=bool(seasonal_like), sp=SEASON_PERIOD if seasonal_like else 1,
                                        suppress_warnings=True, stepwise=True, error_action="ignore")

    fh = list(range(1, horizon + 1))
    min_train = 24 if seasonal_like else 18
    initial_window = min(min_train, len(y) - horizon - 1)
    if initial_window < 10:
        initial_window = 10  # só por segurança (não deve acontecer com n_obs=34)

    cv = ExpandingWindowSplitter(fh=fh, initial_window=initial_window, step_length=1)

    metrics = [MeanAbsolutePercentageError(symmetric=True), MeanAbsoluteError(), MeanSquaredError(square_root=True)]

    rows = []
    for name, f in models.items():
        try:
            res = evaluate(forecaster=f, y=y, cv=cv, strategy="refit", scoring=metrics, return_data=False)
            rows.append({
                "model": name,
                "smape": float(res["test_MeanAbsolutePercentageError"].mean()),
                "mae": float(res["test_MeanAbsoluteError"].mean()),
                "rmse": float(res["test_MeanSquaredError"].mean()),
            })
        except Exception:
            continue

    bt = pd.DataFrame(rows).sort_values(["smape", "mae"])
    bt.to_parquet(dirs["d05"] / f"backtest__{ts}.parquet", index=False)

    # ---------------- STEP 05B (aceitação no holdout) ----------------
    H = horizon
    y_train = y.iloc[:-H]
    y_test = y.iloc[-H:]
    ranked = bt["model"].tolist() if len(bt) else ["auto_arima", "ets_hw_add", "ets_holt_add", "ets_seasonal_add", "ets_ses", "seasonal_naive", "naive"]

    metric_smape = MeanAbsolutePercentageError(symmetric=True)
    metric_mae = MeanAbsoluteError()
    metric_rmse = MeanSquaredError(square_root=True)

    accepted = None
    rej = []
    for m in ranked:
        if m not in models:
            continue
        f = models[m]
        try:
            f.fit(y_train)
            y_pred = f.predict(fh=fh)
            y_pred = pd.Series(y_pred.values, index=y_test.index)

            sm = float(metric_smape(y_test, y_pred))
            ma = float(metric_mae(y_test, y_pred))
            rm = float(metric_rmse(y_test, y_pred))

            # flat
            std_ratio = float(np.std(y_pred.values) / (np.std(y_test.values) + 1e-12))
            nuniq = int(len(np.unique(np.round(y_pred.values, 10))))
            if (nuniq <= 1) or (std_ratio < flat_tau):
                rej.append({"model": m, "reason": "flat", "std_ratio": std_ratio, "n_unique": nuniq, "smape": sm, "mae": ma, "rmse": rm})
                continue

            # ljungbox
            resid = (y_test.values - y_pred.values)
            lag = min(10, len(resid) - 1)
            pval = np.nan
            if lag >= 2:
                lb = acorr_ljungbox(resid, lags=[lag], return_df=True)
                pval = float(lb["lb_pvalue"].iloc[-1])
                if pval < lb_alpha:
                    rej.append({"model": m, "reason": "ljungbox", "pvalue": pval, "smape": sm, "mae": ma, "rmse": rm})
                    continue

            accepted = {"model": m, "smape": sm, "mae": ma, "rmse": rm, "ljungbox_pvalue": pval, "std_ratio": std_ratio, "n_unique": nuniq}
            preds = pd.DataFrame({
                "ds": y_test.index.to_timestamp("M"),
                "y_real": y_test.values,
                "y_pred": y_pred.values,
                "model": m,
            })
            preds.to_parquet(dirs["d06"] / f"holdout__{ts}.parquet", index=False)
            break
        except Exception as e:
            rej.append({"model": m, "reason": "exception", "exception": str(e)[:250]})

    pd.DataFrame(rej).to_parquet(dirs["d06"] / f"rejections__{ts}.parquet", index=False)
    pd.DataFrame([accepted] if accepted else [{"model": "fallback_naive"}]).to_parquet(dirs["d06"] / f"accepted__{ts}.parquet", index=False)

    meta = {
        "item": item_name,
        "series_path": str(series_path.relative_to(root)),
        "timestamp_utc": ts,
        "horizon": horizon,
        "seasonal_like": seasonal_like,
        "trend_like": trend_like,
        "HAS_AUTOARIMA": HAS_AUTOARIMA,
    }
    (dirs["base"] / f"run_metadata__{ts}.json").write_text(
    json.dumps(meta, indent=2, ensure_ascii=False, default=str),
    encoding="utf-8"
    )


    print("\n=== RUN SINGLE SERIES ===")
    print(f"Item: {item_name}")
    print(f"Slug: {dirs['slug']}")
    print(f"Outputs: {dirs['base'].relative_to(root)}")
    if accepted:
        print(f"Modelo aceito: {accepted['model']} | sMAPE={accepted['smape']:.2%} | MAE={accepted['mae']:.2f} | RMSE={accepted['rmse']:.2f}")
    else:
        print("Nenhum modelo aceito (caiu em fallback)")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--item", required=True, help="Nome do item_dre_novo (ex: RECEITA BRUTA DE SERVIÇOS)")
    ap.add_argument("--horizon", type=int, default=6)
    args = ap.parse_args()
    run(args.item, horizon=args.horizon)


if __name__ == "__main__":
    main()
