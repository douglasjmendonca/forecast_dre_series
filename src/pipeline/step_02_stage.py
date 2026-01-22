from __future__ import annotations

from pathlib import Path
from datetime import datetime, timezone

from src.db.db import project_root
from src.transform.stage_dre import stage_dre_from_landing, infer_run_id_from_filename


def _latest_parquet_in(dir_path: Path) -> Path:
    files = sorted(dir_path.glob("*.parquet"), key=lambda p: p.stat().st_mtime, reverse=True)
    if not files:
        raise FileNotFoundError(f"Nenhum parquet encontrado em: {dir_path}")
    return files[0]


def step_02_stage(
    *,
    landing_path: Path | None = None,
    landing_dir_rel_path: str = "data/00_landing/dre_raw",
    staging_dir_rel_path: str = "data/01_staging/dre_stg",
) -> Path:
    """
    Step 02 — LANDING -> STAGING
    - Lê o parquet do landing (ou pega o mais recente)
    - Padroniza tipos e textos
    - Salva o parquet no staging com naming padrão
    """
    root = project_root()

    landing_dir = root / landing_dir_rel_path
    staging_dir = root / staging_dir_rel_path
    staging_dir.mkdir(parents=True, exist_ok=True)

    if landing_path is None:
        landing_path = _latest_parquet_in(landing_dir)
    else:
        # permite passar caminho relativo
        landing_path = (root / landing_path) if not landing_path.is_absolute() else landing_path

    df = stage_dre_from_landing(landing_path)

    run_id = infer_run_id_from_filename(landing_path) or "unknown"
    ts = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    out_name = f"dre_stg__{ts}__run-{run_id}.parquet"
    out_path = staging_dir / out_name

    df.to_parquet(out_path, index=False)

    print("STAGING concluído (LANDING -> STAGING)")
    print(f"Landing: {landing_path.relative_to(root) if landing_path.is_absolute() else landing_path}")
    print(f"Arquivo: {out_path.relative_to(root)}")
    print(f"Linhas: {len(df):,}".replace(",", "."))
    print(f"Colunas: {list(df.columns)}")
    if len(df) > 0:
        print(f"data_ref (min/max): {df['data_ref'].min()} -> {df['data_ref'].max()}")
    print(f"Run ID: {run_id}")

    return out_path


if __name__ == "__main__":
    print("=== STEP 02 | LANDING -> STAGING ===")
    out_path = step_02_stage()
    print("Step 02 finalizado")
    print(f"Arquivo gerado: {out_path}")
