from __future__ import annotations

from pathlib import Path
import pandas as pd


def _make_serie_id(df: pd.DataFrame, group_cols: list[str]) -> pd.Series:
    """
    Constrói serie_id concatenando as colunas do grupo (exceto data_ref).
    Ex.: ["item_dre_novo"] -> "RECEITA BRUTA"
         ["regional","item_dre_novo"] -> "CENTRO-OESTE__RECEITA BRUTA"
    """
    parts = [df[c].astype("string") for c in group_cols]
    if len(parts) == 1:
        return parts[0]
    return parts[0].str.cat(parts[1:], sep="__")


def build_monthly_series(
    df_stg: pd.DataFrame,
    *,
    group_cols: list[str],          # ex.: ["item_dre_novo"]
    date_col: str = "data_ref",
    y_col: str = "valor",
    fill_missing_with_zero: bool = True,
) -> pd.DataFrame:
    """
    Cria dataset mensal model-ready:
    - Agrega por (data_ref + group_cols)
    - Cria serie_id concatenando group_cols
    - Garante frequência mensal contínua dentro de cada serie_id
    - Preenche meses faltantes com 0 (default) ou mantém NaN
    """
    if not group_cols:
        raise ValueError("group_cols não pode ser vazio.")

    df = df_stg.copy()

    # valida colunas
    needed = [date_col, y_col] + group_cols
    missing = [c for c in needed if c not in df.columns]
    if missing:
        raise ValueError(f"Colunas ausentes no staging para build_series: {missing}")

    # data_ref deve ser datetime e mês inicial (você já garantiu no staging)
    df[date_col] = pd.to_datetime(df[date_col], errors="coerce")
    if df[date_col].isna().any():
        raise ValueError("data_ref contém NaT no staging.")

    # agrega (mensal por chaves)
    g = (
        df.groupby([date_col] + group_cols, as_index=False)[y_col]
        .sum()
        .rename(columns={y_col: "y"})
    )

    # cria serie_id
    g["serie_id"] = _make_serie_id(g, group_cols)

    # mantém só o necessário para modelagem
    g = g[[date_col, "serie_id", "y"]].copy()

    # completa meses faltantes por serie_id
    out = []
    for serie_id, gserie in g.groupby("serie_id", sort=False):
        gserie = gserie.sort_values(date_col)

        start = gserie[date_col].min()
        end = gserie[date_col].max()

        full_index = pd.date_range(start=start, end=end, freq="MS")  # Month Start
        gserie = gserie.set_index(date_col).reindex(full_index)
        gserie.index.name = date_col
        gserie = gserie.reset_index()

        gserie["serie_id"] = serie_id
        if fill_missing_with_zero:
            gserie["y"] = gserie["y"].fillna(0.0)

        out.append(gserie)

    result = pd.concat(out, ignore_index=True)
    result = result.sort_values(["serie_id", date_col]).reset_index(drop=True)

    return result


def save_curated_series(df_model_ready: pd.DataFrame, out_path: Path) -> Path:
    out_path.parent.mkdir(parents=True, exist_ok=True)
    df_model_ready.to_parquet(out_path, index=False)
    return out_path
