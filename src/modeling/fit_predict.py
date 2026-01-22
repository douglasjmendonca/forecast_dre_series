from __future__ import annotations

import numpy as np
from statsmodels.tsa.holtwinters import SimpleExpSmoothing, Holt, ExponentialSmoothing


def forecast_naive(y_train: np.ndarray, horizon: int) -> np.ndarray:
    y_train = np.asarray(y_train, dtype=float)
    last = float(y_train[-1])
    return np.full(horizon, last, dtype=float)


def forecast_moving_avg(y_train: np.ndarray, horizon: int, window: int = 3) -> np.ndarray:
    y_train = np.asarray(y_train, dtype=float)
    w = min(window, len(y_train))
    val = float(np.mean(y_train[-w:]))
    return np.full(horizon, val, dtype=float)


def forecast_seasonal_naive(y_train: np.ndarray, horizon: int, season_length: int = 12) -> np.ndarray:
    y_train = np.asarray(y_train, dtype=float)
    if len(y_train) < season_length:
        return forecast_naive(y_train, horizon)

    out = []
    for h in range(horizon):
        idx = -season_length + (h % season_length)
        out.append(float(y_train[idx]))
    return np.array(out, dtype=float)


def forecast_ets_level(y_train: np.ndarray, horizon: int) -> np.ndarray:
    y_train = np.asarray(y_train, dtype=float)
    model = SimpleExpSmoothing(y_train, initialization_method="estimated")
    fit = model.fit(optimized=True)
    return np.asarray(fit.forecast(horizon), dtype=float)


def forecast_ets_trend(y_train: np.ndarray, horizon: int) -> np.ndarray:
    y_train = np.asarray(y_train, dtype=float)
    model = Holt(y_train, initialization_method="estimated")
    fit = model.fit(optimized=True)
    return np.asarray(fit.forecast(horizon), dtype=float)


def forecast_ets_damped(y_train: np.ndarray, horizon: int) -> np.ndarray:
    """
    Holt com tendência amortecida (damped trend).
    Ajuda MUITO quando Holt extrapola demais e piora no holdout.
    """
    y_train = np.asarray(y_train, dtype=float)
    # statsmodels suporta Holt(..., damped_trend=True) em versões recentes
    model = Holt(y_train, damped_trend=True, initialization_method="estimated")
    fit = model.fit(optimized=True)
    return np.asarray(fit.forecast(horizon), dtype=float)


def forecast_ets_seasonal(y_train: np.ndarray, horizon: int, season_length: int = 12) -> np.ndarray:
    y_train = np.asarray(y_train, dtype=float)
    # Não fazer fallback silencioso aqui (evita “ets_seasonal virar baseline”)
    if len(y_train) < 2 * season_length:
        raise ValueError("ets_seasonal requer pelo menos 24 observações (mensal).")

    model = ExponentialSmoothing(
        y_train,
        trend="add",
        seasonal="add",
        seasonal_periods=season_length,
        initialization_method="estimated",
    )
    fit = model.fit(optimized=True)
    return np.asarray(fit.forecast(horizon), dtype=float)


def forecast_model(model_name: str, y_train: np.ndarray, horizon: int) -> np.ndarray:
    if horizon <= 0:
        raise ValueError("horizon deve ser > 0")

    if model_name == "naive":
        return forecast_naive(y_train, horizon)
    if model_name == "moving_avg_3":
        return forecast_moving_avg(y_train, horizon, window=3)
    if model_name == "seasonal_naive":
        return forecast_seasonal_naive(y_train, horizon, season_length=12)
    if model_name == "ets_level":
        return forecast_ets_level(y_train, horizon)
    if model_name == "ets_trend":
        return forecast_ets_trend(y_train, horizon)
    if model_name == "ets_damped":
        return forecast_ets_damped(y_train, horizon)
    if model_name == "ets_seasonal":
        return forecast_ets_seasonal(y_train, horizon, season_length=12)

    raise ValueError(f"Modelo não suportado: {model_name}")
