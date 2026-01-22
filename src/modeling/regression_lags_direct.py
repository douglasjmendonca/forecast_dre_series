from __future__ import annotations

import numpy as np
import pandas as pd


def _ridge_fit(X: np.ndarray, y: np.ndarray, alpha: float) -> np.ndarray:
    X = np.asarray(X, dtype=float)
    y = np.asarray(y, dtype=float)
    I = np.eye(X.shape[1], dtype=float)
    beta = np.linalg.solve(X.T @ X + alpha * I, X.T @ y)
    return beta


def _month_sin_cos(dt: pd.Timestamp) -> tuple[float, float]:
    m = int(dt.month)
    # ciclo anual
    ang = 2.0 * np.pi * (m - 1) / 12.0
    return float(np.sin(ang)), float(np.cos(ang))


def _features_at_time(y_hist: np.ndarray, dt: pd.Timestamp) -> np.ndarray:
    """
    Features (explicáveis e robustas):
      - intercept
      - lag1
      - lag12
      - ma3
      - sin_month
      - cos_month
    """
    lag1 = float(y_hist[-1])
    lag12 = float(y_hist[-12])
    ma3 = float(np.mean(y_hist[-3:]))

    s, c = _month_sin_cos(dt)
    return np.array([1.0, lag1, lag12, ma3, s, c], dtype=float)


def _build_direct_dataset(y: np.ndarray, dates: np.ndarray, horizon: int) -> tuple[np.ndarray, np.ndarray]:
    """
    Dataset direto:
    X_t = features no tempo t
    y_target = y_{t+h}
    """
    y = np.asarray(y, dtype=float)
    dates = pd.to_datetime(dates)

    max_lag = 12
    if len(y) <= max_lag + horizon:
        raise ValueError("Série curta demais para reg_lags_direct (precisa >= 12 + horizon + 1).")

    X_rows = []
    y_rows = []

    # t precisa ter pelo menos 12 lags disponíveis e também t+h dentro da série
    for t in range(max_lag, len(y) - horizon):
        y_hist = y[t - 12 : t]  # 12 pontos anteriores ao t
        # mas features dependem de lag1/lag12/ma3 do histórico completo até t
        y_prefix = y[:t]  # usado para extrair lag1 etc.
        dt = pd.Timestamp(dates[t])

        x = _features_at_time(y_prefix, dt)
        X_rows.append(x)
        y_rows.append(float(y[t + horizon]))

    return np.vstack(X_rows), np.array(y_rows, dtype=float)


def _tune_alpha_one_step(y_train: np.ndarray, dates_train: np.ndarray, alpha_grid: list[float]) -> float:
    """
    Tuning simples e robusto:
    - escolhe alpha que minimiza MAE em validação interna 1-step (últimos 6 pontos do treino)
    """
    y_train = np.asarray(y_train, dtype=float)
    dates_train = pd.to_datetime(dates_train)

    # validação interna (últimos 6 pontos, mas mantendo lags)
    val_size = 6
    if len(y_train) < 24:
        val_size = 4
    if len(y_train) < 18:
        val_size = 3

    best_alpha = alpha_grid[0]
    best_mae = float("inf")

    # para 1-step, horizon=1 no dataset direto
    X_all, y_all = _build_direct_dataset(y_train, dates_train, horizon=1)

    # separa validação no fim
    n = len(y_all)
    split = max(1, n - val_size)
    X_tr, y_tr = X_all[:split], y_all[:split]
    X_va, y_va = X_all[split:], y_all[split:]

    for a in alpha_grid:
        beta = _ridge_fit(X_tr, y_tr, alpha=float(a))
        pred = X_va @ beta
        mae = float(np.mean(np.abs(y_va - pred)))
        if mae < best_mae:
            best_mae = mae
            best_alpha = float(a)

    return best_alpha


def fit_and_forecast_reg_lags_direct(
    y_train: np.ndarray,
    dates_train: np.ndarray,
    future_dates: np.ndarray,
    *,
    alpha_grid: list[float] | None = None,
) -> np.ndarray:
    """
    Previsão direta multi-horizonte:
    - treina um ridge por horizonte h=1..H usando targets diretos y_{t+h}
    - não é recursivo (reduz explosão de erro)
    """
    y_train = np.asarray(y_train, dtype=float)
    dates_train = pd.to_datetime(dates_train)
    future_dates = pd.to_datetime(future_dates)

    H = len(future_dates)
    if H <= 0:
        raise ValueError("future_dates vazio.")

    if alpha_grid is None:
        alpha_grid = [0.1, 1.0, 10.0, 100.0]

    # tuning de alpha no 1-step
    alpha = _tune_alpha_one_step(y_train, dates_train, alpha_grid)

    preds = []
    for h in range(1, H + 1):
        X, y_target = _build_direct_dataset(y_train, dates_train, horizon=h)

        beta = _ridge_fit(X, y_target, alpha=alpha)

        # features para prever h passos à frente:
        # usamos apenas info do final do treino (sem recursão)
        # o dt usado é a "data futura" correspondente ao horizonte
        x_future = _features_at_time(y_train, pd.Timestamp(future_dates[h - 1]))
        yhat_h = float(x_future @ beta)
        preds.append(yhat_h)

    return np.array(preds, dtype=float)
