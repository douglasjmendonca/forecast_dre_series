from __future__ import annotations

import numpy as np
import pandas as pd

from src.modeling.fit_predict import forecast_model
from src.modeling.metrics import wape, mae, rmse, mse, mape, smape
from src.modeling.regression_lags_direct import fit_and_forecast_reg_lags_direct
from src.modeling.gating import choose_predictive_candidates


PREDICTIVE_MODELS = {"ets_level", "ets_trend", "ets_damped", "ets_seasonal", "reg_lags_direct"}


def _minmax_norm(s: pd.Series) -> pd.Series:
    vmin = s.min()
    vmax = s.max()
    if pd.isna(vmin) or pd.isna(vmax) or vmax == vmin:
        return s * 0.0
    return (s - vmin) / (vmax - vmin)


def _weighted_score(row: pd.Series) -> float:
    # menor é melhor
    return float(
        0.60 * row["wape"] +
        0.25 * row["smape"] +
        0.15 * row["rmse_norm"]
    )


def _predict(model_name: str, y_train: np.ndarray, dates_train: np.ndarray, test_dates: np.ndarray) -> np.ndarray:
    if model_name == "reg_lags_direct":
        return fit_and_forecast_reg_lags_direct(
            y_train=y_train,
            dates_train=dates_train,
            future_dates=test_dates,
            alpha_grid=[0.1, 1.0, 10.0, 100.0],
        )
    return forecast_model(model_name, y_train, horizon=len(test_dates))


def holdout_evaluate_series(
    y: np.ndarray,
    dates: np.ndarray,
    model_name: str,
    *,
    test_size: int = 10,
) -> dict:
    y = np.asarray(y, dtype=float)
    dates = pd.to_datetime(dates)

    if len(y) <= test_size:
        return {"status": "too_short"}

    y_train = y[:-test_size]
    y_test = y[-test_size:]
    dates_train = dates[:-test_size]
    dates_test = dates[-test_size:]

    try:
        y_pred = _predict(model_name, y_train, dates_train, dates_test)
        y_pred = np.asarray(y_pred, dtype=float)
    except Exception as e:
        return {"status": "failed", "error": str(e)}

    return {
        "status": "ok",
        "y_test": y_test,
        "y_pred": y_pred,
        "wape": wape(y_test, y_pred),
        "mae": mae(y_test, y_pred),
        "rmse": rmse(y_test, y_pred),
        "mse": mse(y_test, y_pred),
        "mape": mape(y_test, y_pred),
        "smape": smape(y_test, y_pred),
    }


def run_holdout_predictive_only(
    df_model_ready: pd.DataFrame,
    df_diag: pd.DataFrame,
    *,
    date_col: str = "data_ref",
    y_col: str = "y",
    test_size: int = 10,
    # Critérios mínimos de aceitação (ajustáveis)
    max_wape_accept: float = 0.35,
    max_smape_accept: float = 0.45,
) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    """
    Holdout real (24->10), SOMENTE modelos preditivos.

    Retorna:
      1) df_vs: Real x Previsto (10 meses) por série e modelo (somente preditivos)
      2) df_metrics: métricas por (serie_id, modelo)
      3) df_best: melhor modelo por série (se passar critérios), senão status "rejected"
      4) df_comp: comparativo agregado por modelo
    """
    required = {"serie_id", date_col, y_col}
    missing = required - set(df_model_ready.columns)
    if missing:
        raise ValueError(f"Colunas ausentes no model-ready: {sorted(missing)}")

    if "serie_id" not in df_diag.columns:
        raise ValueError("Diagnóstico precisa ter coluna 'serie_id'.")

    df = df_model_ready.copy()
    df[date_col] = pd.to_datetime(df[date_col], errors="coerce")
    if df[date_col].isna().any():
        raise ValueError("data_ref contém NaT no model-ready.")

    diag_map = df_diag.set_index("serie_id").to_dict(orient="index")

    forecast_rows = []
    metric_rows = []
    best_rows = []

    for serie_id, g in df.groupby("serie_id"):
        g = g.sort_values(date_col)
        y = g[y_col].astype(float).to_numpy()
        dates = g[date_col].to_numpy()
        n_obs = int(len(y))

        if n_obs <= test_size:
            best_rows.append({
                "serie_id": serie_id,
                "status": "skipped_too_short",
                "chosen_model": None,
                "reason": f"Série com {n_obs} obs <= test_size={test_size}.",
            })
            continue

        diag_row = pd.Series(diag_map.get(serie_id, {}))
        candidates, gating_reason = choose_predictive_candidates(diag_row, n_obs=n_obs)

        test_dates = pd.to_datetime(dates[-test_size:])
        y_test = y[-test_size:]

        series_metrics = []

        for model_name in candidates:
            if model_name not in PREDICTIVE_MODELS:
                continue

            res = holdout_evaluate_series(y, dates, model_name, test_size=test_size)

            if res.get("status") != "ok":
                metric_rows.append({
                    "serie_id": serie_id,
                    "model": model_name,
                    "status": res.get("status", "failed"),
                    "error": res.get("error", None),
                    "gating_reason": gating_reason,
                    "wape": np.inf, "smape": np.inf, "mape": np.inf,
                    "mae": np.inf, "rmse": np.inf, "mse": np.inf,
                })
                continue

            y_pred = res["y_pred"]

            # Real x Previsto (10 meses)
            for dt, yt, yp in zip(test_dates, y_test, y_pred):
                forecast_rows.append({
                    "serie_id": serie_id,
                    "data_ref": pd.to_datetime(dt),
                    "model": model_name,
                    "y_true": float(yt),
                    "y_pred": float(yp),
                    "abs_error": float(abs(yt - yp)),
                })

            row = {
                "serie_id": serie_id,
                "model": model_name,
                "status": "ok",
                "gating_reason": gating_reason,
                "wape": float(res["wape"]),
                "smape": float(res["smape"]),
                "mape": float(res["mape"]),
                "mae": float(res["mae"]),
                "rmse": float(res["rmse"]),
                "mse": float(res["mse"]),
            }
            series_metrics.append(row)
            metric_rows.append(row)

        df_m = pd.DataFrame(series_metrics)
        if df_m.empty:
            best_rows.append({
                "serie_id": serie_id,
                "status": "no_predictive_models_ok",
                "chosen_model": None,
                "reason": "Nenhum modelo preditivo conseguiu gerar previsão no holdout.",
                "gating_reason": gating_reason,
            })
            continue

        df_m["rmse_norm"] = _minmax_norm(df_m["rmse"])
        df_m["score"] = df_m.apply(_weighted_score, axis=1)

        best = df_m.sort_values(["score", "wape", "smape", "rmse"], ascending=True).iloc[0]

        # critérios mínimos de aceitação (governança)
        accepted = (best["wape"] <= max_wape_accept) and (best["smape"] <= max_smape_accept)

        if not accepted:
            best_rows.append({
                "serie_id": serie_id,
                "status": "rejected",
                "chosen_model": str(best["model"]),
                "reason": (
                    f"Melhor preditivo não passou critérios mínimos: "
                    f"WAPE={best['wape']:.3f} (limite {max_wape_accept}), "
                    f"sMAPE={best['smape']:.3f} (limite {max_smape_accept}). "
                    f"Gating: {gating_reason}"
                ),
                "gating_reason": gating_reason,
                "score": float(best["score"]),
                "wape": float(best["wape"]),
                "smape": float(best["smape"]),
                "mape": float(best["mape"]),
                "mae": float(best["mae"]),
                "rmse": float(best["rmse"]),
                "mse": float(best["mse"]),
            })
            continue

        best_rows.append({
            "serie_id": serie_id,
            "status": "ok_predictive",
            "chosen_model": str(best["model"]),
            "reason": (
                "Holdout real (24->10): escolhido por score entre modelos preditivos. "
                f"Modelo={best['model']} | score={best['score']:.4f}, WAPE={best['wape']:.4f}, sMAPE={best['smape']:.4f}. "
                f"Gating: {gating_reason}"
            ),
            "gating_reason": gating_reason,
            "score": float(best["score"]),
            "wape": float(best["wape"]),
            "smape": float(best["smape"]),
            "mape": float(best["mape"]),
            "mae": float(best["mae"]),
            "rmse": float(best["rmse"]),
            "mse": float(best["mse"]),
        })

    df_vs = pd.DataFrame(forecast_rows).sort_values(["serie_id", "data_ref", "model"])
    df_metrics = pd.DataFrame(metric_rows).sort_values(["serie_id", "model"])
    df_best = pd.DataFrame(best_rows).sort_values(["status", "serie_id"])

    ok = df_metrics[df_metrics["status"] == "ok"].copy()
    df_comp = (
        ok.groupby("model", as_index=False)
        .agg(
            series_count=("serie_id", "nunique"),
            avg_wape=("wape", "mean"),
            avg_smape=("smape", "mean"),
            avg_mae=("mae", "mean"),
            avg_rmse=("rmse", "mean"),
        )
        .sort_values(["avg_wape", "avg_smape"], ascending=True)
    )

    return df_vs, df_metrics, df_best, df_comp
