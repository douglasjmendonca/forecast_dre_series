from __future__ import annotations

import numpy as np
import pandas as pd

from statsmodels.tsa.seasonal import STL
from statsmodels.tsa.stattools import adfuller, kpss
from statsmodels.stats.diagnostic import acorr_ljungbox


def _safe_float(x) -> float | None:
    try:
        return float(x)
    except Exception:
        return None


def _stl_strength(resid: np.ndarray, component: np.ndarray) -> float:
    """
    Força do componente (sazonal ou tendência) baseada em variações:
    strength = 1 - Var(resid) / Var(resid + component)

    Valores próximos de 1 => componente forte
    Valores próximos de 0 => componente fraco
    """
    denom = np.var(resid + component)
    if denom == 0:
        return 0.0
    return 1.0 - (np.var(resid) / denom)


def _interpret_seasonality(seasonal_strength: float | None, n_obs: int, min_obs: int) -> str:
    if seasonal_strength is None or np.isnan(seasonal_strength):
        return f"Sazonalidade não avaliada (série curta: {n_obs} obs; mínimo recomendado: {min_obs})"
    if seasonal_strength >= 0.60:
        return "Sazonalidade forte"
    if seasonal_strength >= 0.30:
        return "Sazonalidade moderada"
    return "Sazonalidade fraca"


def _interpret_trend(trend_strength: float | None, n_obs: int, min_obs: int) -> str:
    if trend_strength is None or np.isnan(trend_strength):
        return f"Tendência não avaliada (série curta: {n_obs} obs; mínimo recomendado: {min_obs})"
    if trend_strength >= 0.50:
        return "Presença clara de tendência"
    return "Tendência fraca ou inexistente"


def _interpret_stationarity(adf_p: float | None, kpss_p: float | None) -> str:
    """
    ADF: H0 = não estacionária (p<0.05 => rejeita H0 => estacionária)
    KPSS: H0 = estacionária (p<0.05 => rejeita H0 => não estacionária)
    """
    if adf_p is None or kpss_p is None or np.isnan(adf_p) or np.isnan(kpss_p):
        return "Estacionariedade não avaliada"

    if (adf_p < 0.05) and (kpss_p > 0.05):
        return "Série estacionária"
    if (adf_p > 0.05) and (kpss_p < 0.05):
        return "Série não estacionária"
    return "Estacionariedade inconclusiva"


def _interpret_autocorrelation(ljung_p: float | None) -> str:
    """
    Ljung-Box: H0 = não há autocorrelação (p<0.05 => há autocorrelação significativa)
    """
    if ljung_p is None or np.isnan(ljung_p):
        return "Autocorrelação não avaliada"
    return "Autocorrelação significativa" if ljung_p < 0.05 else "Sem autocorrelação relevante"


def diagnose_series(
    df_model_ready: pd.DataFrame,
    *,
    date_col: str = "data_ref",
    y_col: str = "y",
    seasonal_period: int = 12,
    min_obs_stl: int | None = None,
    ljung_lag: int | None = None,
) -> pd.DataFrame:
    """
    Diagnóstico técnico + interpretações por série.

    Entrada (model-ready):
      - data_ref (datetime, mês)
      - serie_id (str)
      - y (float)

    Saída:
      - métricas numéricas + colunas de interpretação textual.
    """
    if min_obs_stl is None:
        min_obs_stl = 2 * seasonal_period  # regra prática para STL com sazonalidade
    if ljung_lag is None:
        ljung_lag = seasonal_period

    required = {date_col, "serie_id", y_col}
    missing = required - set(df_model_ready.columns)
    if missing:
        raise ValueError(f"Colunas ausentes no model-ready: {sorted(missing)}")

    df = df_model_ready.copy()
    df[date_col] = pd.to_datetime(df[date_col], errors="coerce")
    if df[date_col].isna().any():
        raise ValueError("data_ref contém NaT no model-ready.")

    results: list[dict] = []

    for serie_id, g in df.groupby("serie_id"):
        g = g.sort_values(date_col)
        y = g[y_col].astype(float).to_numpy()

        n_obs = int(len(y))
        start_date = g[date_col].min()
        end_date = g[date_col].max()

        # --- STL (só se tiver dados suficientes) ---
        seasonal_strength = None
        trend_strength = None
        if n_obs >= min_obs_stl:
            try:
                stl = STL(y, period=seasonal_period, robust=True).fit()
                seasonal_strength = _stl_strength(stl.resid, stl.seasonal)
                trend_strength = _stl_strength(stl.resid, stl.trend)
            except Exception:
                seasonal_strength = None
                trend_strength = None

        # --- ADF ---
        adf_p = None
        try:
            adf_p = _safe_float(adfuller(y, autolag="AIC")[1])
        except Exception:
            adf_p = None

        # --- KPSS ---
        kpss_p = None
        try:
            kpss_p = _safe_float(kpss(y, nlags="auto")[1])
        except Exception:
            kpss_p = None

        # --- Ljung-Box ---
        ljung_p = None
        try:
            lb = acorr_ljungbox(y, lags=[ljung_lag], return_df=True)
            ljung_p = _safe_float(lb["lb_pvalue"].iloc[0])
        except Exception:
            ljung_p = None

        # --- Interpretações ---
        seasonality_txt = _interpret_seasonality(seasonal_strength, n_obs, min_obs_stl)
        trend_txt = _interpret_trend(trend_strength, n_obs, min_obs_stl)
        stationarity_txt = _interpret_stationarity(adf_p, kpss_p)
        autocorr_txt = _interpret_autocorrelation(ljung_p)

        results.append(
            {
                "serie_id": serie_id,
                "n_obs": n_obs,
                "start_date": start_date,
                "end_date": end_date,
                "seasonal_period": seasonal_period,
                "min_obs_stl": min_obs_stl,
                "seasonal_strength": seasonal_strength,
                "trend_strength": trend_strength,
                "adf_pvalue": adf_p,
                "kpss_pvalue": kpss_p,
                "ljungbox_lag": ljung_lag,
                "ljungbox_pvalue": ljung_p,
                "seasonality_interpretation": seasonality_txt,
                "trend_interpretation": trend_txt,
                "stationarity_interpretation": stationarity_txt,
                "autocorrelation_interpretation": autocorr_txt,
            }
        )

    return pd.DataFrame(results)
