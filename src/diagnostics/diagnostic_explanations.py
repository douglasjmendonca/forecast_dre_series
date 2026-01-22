from __future__ import annotations

import pandas as pd


def build_diagnostic_explanation(summary_row: pd.Series) -> pd.DataFrame:
    """
    Gera uma tabela didática explicando:
    - o que a métrica mede
    - como interpretar
    - o que significa o resultado observado no conjunto de séries
    - implicações para modelagem
    """
    total = int(summary_row["total_series"])

    def pct(x: int) -> str:
        if total == 0:
            return "0%"
        return f"{(x / total) * 100:.1f}%"

    strong_seas = int(summary_row["strong_seasonality"])
    non_stat = int(summary_row["non_stationary"])
    short = int(summary_row["short_series"])
    auto = int(summary_row["autocorr_significant"])

    explanations = []

    explanations.append({
        "metrica": "Força da sazonalidade (STL) | seasonal_strength",
        "o_que_mede": (
            "Mede quão consistente é um padrão que se repete no tempo (ex.: efeito de meses do ano). "
            "É estimado via decomposição STL (tendência, sazonalidade e resíduo)."
        ),
        "como_interpretar": (
            "Quanto maior, mais forte é a sazonalidade. Regra usada: "
            ">= 0.60 (forte), 0.30–0.59 (moderada), < 0.30 (fraca). "
            "Séries curtas podem não ser avaliadas."
        ),
        "resultado_observado": (
            f"{strong_seas} de {total} séries com sazonalidade forte ({pct(strong_seas)})."
        ),
        "o_que_significa": (
            "Se há sazonalidade forte em parte das séries, elas costumam se beneficiar de modelos "
            "que capturam repetição mensal (ETS sazonal / SARIMA sazonal)."
        ),
        "implicacao_para_modelagem": (
            "Priorizar ETS/SARIMA para séries com sazonalidade forte; "
            "usar modelos simples para séries sem padrão sazonal claro."
        )
    })

    explanations.append({
        "metrica": "Força da tendência (STL) | trend_strength",
        "o_que_mede": (
            "Mede quão presente é um movimento de longo prazo (crescimento/queda ao longo do tempo), "
            "estimado pela componente de tendência do STL."
        ),
        "como_interpretar": (
            "Quanto maior, mais forte é a tendência. Regra usada: >= 0.50 sugere tendência clara. "
            "Séries curtas podem não ser avaliadas."
        ),
        "resultado_observado": (
            "A força de tendência é reportada por série. Use a coluna trend_interpretation "
            "para entender caso a caso."
        ),
        "o_que_significa": (
            "Tendência clara indica necessidade de modelos que capturem nível + tendência "
            "(ETS com trend; ARIMA com diferenciação ou termos adequados)."
        ),
        "implicacao_para_modelagem": (
            "Quando houver tendência clara, considerar ETS com tendência ou ARIMA/SARIMA com diferenciação."
        )
    })

    explanations.append({
        "metrica": "Estacionariedade (ADF + KPSS)",
        "o_que_mede": (
            "Indica se a série mantém média/variância estáveis ao longo do tempo. "
            "É relevante porque modelos clássicos (ARIMA) assumem estacionariedade após transformações."
        ),
        "como_interpretar": (
            "ADF: H0 = não estacionária (p<0.05 favorece estacionária). "
            "KPSS: H0 = estacionária (p<0.05 favorece não estacionária). "
            "Combinação usada: ADF<0.05 e KPSS>0.05 => estacionária; "
            "ADF>0.05 e KPSS<0.05 => não estacionária; caso contrário inconclusiva."
        ),
        "resultado_observado": (
            f"{non_stat} séries classificadas como não estacionárias ({pct(non_stat)})."
        ),
        "o_que_significa": (
            "Séries não estacionárias frequentemente têm tendência/mudanças estruturais, "
            "exigindo diferenciação ou modelos com tendência."
        ),
        "implicacao_para_modelagem": (
            "Aplicar diferenciação (ARIMA) ou usar ETS com tendência, conforme o diagnóstico por série."
        )
    })

    explanations.append({
        "metrica": "Autocorrelação (Ljung-Box) em lag 12",
        "o_que_mede": (
            "Testa se existe dependência temporal: se valores atuais dependem de valores passados. "
            "Para séries mensais, o lag 12 é uma checagem útil (efeito anual)."
        ),
        "como_interpretar": (
            "H0 = não há autocorrelação. Se p<0.05, há autocorrelação significativa "
            "(série tem memória temporal)."
        ),
        "resultado_observado": (
            f"{auto} séries com autocorrelação significativa ({pct(auto)})."
        ),
        "o_que_significa": (
            "Autocorrelação significativa indica que modelos autorregressivos (ARIMA/SARIMA) "
            "tendem a capturar melhor a dinâmica da série."
        ),
        "implicacao_para_modelagem": (
            "Para séries com autocorrelação, incluir ARIMA/SARIMA como candidatos no backtest."
        )
    })

    explanations.append({
        "metrica": "Tamanho da série (n_obs)",
        "o_que_mede": (
            "Quantidade de observações disponíveis para treinar o modelo."
        ),
        "como_interpretar": (
            "Séries curtas (ex.: <24 meses) têm menos informação para estimar padrões complexos; "
            "modelos simples tendem a ser mais robustos."
        ),
        "resultado_observado": (
            f"{short} séries curtas (<24 obs) ({pct(short)})."
        ),
        "o_que_significa": (
            "Com pouca história, a previsão deve ser mais conservadora e baseada em baselines/ETS simples."
        ),
        "implicacao_para_modelagem": (
            "Priorizar naive/seasonal_naive/ETS simples para séries curtas; "
            "evitar modelos complexos."
        )
    })

    return pd.DataFrame(explanations)
