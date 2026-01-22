from __future__ import annotations

from pathlib import Path

from src.extract.extract import extract_dre_timeseries_to_landing
from src.db.db import project_root


def step_01_extract(
    *,
    sql_rel_path: str = "sql/extract_dre.sql",
    landing_dir_rel_path: str = "data/00_landing/dre_raw",
) -> Path:
    """
    Step 01 — Extrai a série do DW e salva em LANDING (parquet).
    Retorna o caminho do arquivo gerado.
    """
    out_path = extract_dre_timeseries_to_landing(
        sql_rel_path=sql_rel_path,
        out_dir_rel_path=landing_dir_rel_path,
    )
    return out_path


if __name__ == "__main__":
    root = project_root()

    print("=== STEP 01 | EXTRACT -> LANDING ===")
    out_path = step_01_extract()

    rel = out_path.relative_to(root) if out_path.is_absolute() else out_path
    print("Step 01 finalizado")
    print(f"Arquivo gerado: {rel}")
