from __future__ import annotations

import pandas as pd


PREDICTIVE_MODELS = ["ets_level", "ets_trend", "ets_damped", "ets_seasonal", "reg_lags_direct"]


def choose_predictive_candidates(diag_row: pd.Series, n_obs: int) -> tuple[list[str], str]:
    """
    Retorna (candidates, justificativa) com SOMENTE modelos preditivos.
    Nada de naive/seasonal_naive/moving_avg.

    Regras simples:
    - sempre tenta ets_level e ets_damped (robustos)
    - ets_trend só se houver tendência clara
    - ets_seasonal só se sazonalidade moderada/forte e n_obs>=24
    - reg_lags_direct só se houver estrutura temporal e n_obs>=24 (pode desligar se quiser)
    """
    seasonality = str(diag_row.get("seasonality_interpretation", "")).lower()
    trend = str(diag_row.get("trend_interpretation", "")).lower()
    stationarity = str(diag_row.get("stationarity_interpretation", "")).lower()
    autocorr = str(diag_row.get("autocorrelation_interpretation", "")).lower()

    candidates = []
    rules = []

    # mínimo preditivo
    candidates += ["ets_level", "ets_damped"]
    rules.append("Sempre testar ETS level e ETS damped (robustos e não repetitivos).")

    # tendência
    if ("tendência" in trend) and ("clara" in trend):
        candidates.append("ets_trend")
        rules.append("Tendência clara detectada => testar ETS trend.")
    else:
        rules.append("Sem tendência clara => ETS trend não é priorizado.")

    # sazonalidade
    if n_obs >= 24 and (("sazonalidade forte" in seasonality) or ("sazonalidade moderada" in seasonality)):
        candidates.append("ets_seasonal")
        rules.append("Sazonalidade moderada/forte e histórico >=24 => testar ETS seasonal (Holt-Winters).")
    else:
        rules.append("ETS seasonal não incluído (sem sazonalidade suficiente ou histórico <24).")

    # regressão com lags (opcional)
    if n_obs >= 24 and ("autocorrelação significativa" in autocorr or "não estacionária" in stationarity or ("tendência" in trend)):
        candidates.append("reg_lags_direct")
        rules.append("Estrutura temporal detectada e histórico >=24 => testar reg_lags_direct (multi-horizonte).")
    else:
        rules.append("reg_lags_direct não incluído (sem evidência forte ou histórico insuficiente).")

    # remover duplicados
    out = []
    seen = set()
    for c in candidates:
        if c not in seen:
            out.append(c)
            seen.add(c)

    return out, " ".join(rules)
