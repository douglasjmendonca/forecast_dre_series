from __future__ import annotations

import re
from pathlib import Path
import pandas as pd


EXPECTED_COLS = ["data_ref", "regional", "item_dre_novo", "conta", "valor"]
KEY_COLS = ["data_ref", "regional", "item_dre_novo", "conta"]


def _normalize_text(s: pd.Series) -> pd.Series:
    # string -> trim -> colapsa espaços -> upper
    s = s.astype("string")
    s = s.str.strip()
    s = s.str.replace(r"\s+", " ", regex=True)
    return s.str.upper()


def stage_dre_from_landing(landing_path: Path) -> pd.DataFrame:
    """
    Lê o landing parquet e aplica padronizações mínimas (staging).
    Não altera granularidade, não agrega, não cria meses faltantes.
    """
    if not landing_path.exists():
        raise FileNotFoundError(f"Landing não encontrado: {landing_path}")

    df = pd.read_parquet(landing_path)

    # valida colunas
    missing = [c for c in EXPECTED_COLS if c not in df.columns]
    if missing:
        raise ValueError(f"Colunas esperadas ausentes no landing: {missing}")

    # tipos essenciais
    df["data_ref"] = pd.to_datetime(df["data_ref"], errors="coerce")
    if df["data_ref"].isna().any():
        raise ValueError("data_ref contém valores inválidos (NaT) no landing.")

    if (df["data_ref"].dt.day != 1).any():
        raise ValueError("data_ref não está no dia 1 do mês para todas as linhas.")

    # texto padronizado
    df["regional"] = _normalize_text(df["regional"])
    df["item_dre_novo"] = _normalize_text(df["item_dre_novo"])
    df["conta"] = _normalize_text(df["conta"])

    # valor numérico
    df["valor"] = pd.to_numeric(df["valor"], errors="coerce")
    if df["valor"].isna().any():
        raise ValueError("valor contém valores inválidos (NaN) após conversão numérica.")

    # duplicidade de chave (não deveria existir; se existir, é problema no extract/join)
    dup = int(df.duplicated(subset=KEY_COLS).sum())
    if dup:
        raise ValueError(f"Encontradas {dup} linhas duplicadas para a chave {KEY_COLS} no staging.")

    # ordena para consistência
    df = df.sort_values(KEY_COLS).reset_index(drop=True)

    return df


def infer_run_id_from_filename(path: Path) -> str | None:
    """
    Extrai run_id do padrão: ...__run-XXXXXXXX.parquet
    """
    m = re.search(r"__run-([a-zA-Z0-9]+)\.parquet$", path.name)
    return m.group(1) if m else None
