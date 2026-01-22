from __future__ import annotations

from pathlib import Path
from datetime import datetime, timezone
import uuid

import pandas as pd
from sqlalchemy import create_engine, text

from src.db.db import project_root, get_dw_config, build_sqlalchemy_url_dw


def _read_sql_file(sql_path: Path) -> str:
    if not sql_path.exists():
        raise FileNotFoundError(f"SQL não encontrado: {sql_path}")
    return sql_path.read_text(encoding="utf-8").strip()


def extract_dre_timeseries_to_landing(
    *,
    sql_rel_path: str = "sql/extract_dre.sql",
    out_dir_rel_path: str = "data/00_landing/dre_raw",
    out_filename: str | None = None,
    run_id: str | None = None,
) -> Path:
    """
    Executa a query SQL no DW e salva o resultado em Parquet (LANDING).
    - LANDING = snapshot bruto da extração (1:1 com a query).
    """
    root = project_root()
    sql_path = root / sql_rel_path
    out_dir = root / out_dir_rel_path
    out_dir.mkdir(parents=True, exist_ok=True)

    sql_query = _read_sql_file(sql_path)

    # identificadores de execução
    if run_id is None:
        run_id = uuid.uuid4().hex[:8]
    ts = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")

    if out_filename is None:
        out_filename = f"dre_raw__{ts}__run-{run_id}.parquet"

    out_path = out_dir / out_filename

    cfg = get_dw_config()
    db_url = build_sqlalchemy_url_dw(cfg)

    engine = create_engine(db_url, pool_pre_ping=True)

    try:
        with engine.connect() as conn:
            df = pd.read_sql_query(text(sql_query), conn)
    finally:
        engine.dispose()

    # Garantias mínimas para TS
    expected = {"data_ref", "regional", "item_dre_novo", "conta", "valor"}
    missing_cols = expected - set(df.columns)
    if missing_cols:
        raise ValueError(f"Colunas esperadas ausentes na extração: {sorted(missing_cols)}")

    # data_ref como datetime (dia 1 do mês)
    df["data_ref"] = pd.to_datetime(df["data_ref"], errors="coerce")
    if df["data_ref"].isna().any():
        raise ValueError("data_ref contém valores inválidos (NaT). Verifique a query/joins.")

    if (df["data_ref"].dt.day != 1).any():
        raise ValueError("data_ref não está no dia 1 do mês para todas as linhas.")

    # checar duplicidade de chave (evita TS com linhas “abrindo”)
    key_cols = ["data_ref", "regional", "item_dre_novo", "conta"]
    dup = int(df.duplicated(subset=key_cols).sum())
    if dup:
        raise ValueError(f"Encontradas {dup} linhas duplicadas para a chave {key_cols}.")

    df = df.sort_values(key_cols).reset_index(drop=True)

    df.to_parquet(out_path, index=False)

    print("Extração concluída (DW -> LANDING)")
    print(f"Schema (search_path): {cfg.get('schema')}")
    print(f"Run ID: {run_id}")
    print(f"Arquivo: {out_path}")
    print(f"Linhas: {len(df):,}".replace(",", "."))
    print(f"Colunas: {list(df.columns)}")
    if len(df) > 0:
        print(f"data_ref (min/max): {df['data_ref'].min()} -> {df['data_ref'].max()}")

    return out_path
