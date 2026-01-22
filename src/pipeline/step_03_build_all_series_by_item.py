from __future__ import annotations

from pathlib import Path
from datetime import datetime, timezone
import pandas as pd
import numpy as np

from src.db.db import project_root
from src.pipeline._series_utils import safe_slug, ensure_dir


def _latest_parquet_in(dir_path: Path) -> Path:
    files = sorted(dir_path.glob("*.parquet"), key=lambda p: p.stat().st_mtime, reverse=True)
    if not files:
        raise FileNotFoundError(f"Nenhum parquet encontrado em: {dir_path}")
    return files[0]


def _infer_run_id(path: Path) -> str:
    name = path.name
    token = "run-"
    if token in name:
        return name.split(token, 1)[1].split(".", 1)[0]
    return "unknown"


def _norm_text(s: pd.Series) -> pd.Series:
    return (
        s.astype(str)
         .str.strip()
         .str.upper()
         .str.replace(r"\s+", " ", regex=True)
    )


def step_03_build_all_series_by_item(
    *,
    staging_path: Path | None = None,
    staging_dir_rel_path: str = "data/01_staging/dre_stg",
    curated_root_rel_path: str = "data/02_curated/series_by_item",
    catalog_rel_path: str = "data/02_curated/series_catalog",
    fill_missing_months_with_zero: bool = True,
) -> Path:
    """
    Step 03 — Gera UMA série (ds,y) para CADA item_dre_novo e salva separadamente.

    Entrada (Step 02 - staging):
      - data_ref (datetime)
      - item_dre_novo (str)
      - valor (numérico)

    Saídas:
      - data/02_curated/series_by_item/<item_slug>/series__{ts}__run-<run_id>.parquet
      - data/02_curated/series_catalog/series_catalog__{ts}__run-<run_id>.parquet
    """
    root = project_root()

    staging_dir = root / staging_dir_rel_path
    curated_root = ensure_dir(root / curated_root_rel_path)
    catalog_dir = ensure_dir(root / catalog_rel_path)

    if staging_path is None:
        staging_path = _latest_parquet_in(staging_dir)
    else:
        staging_path = (root / staging_path) if not staging_path.is_absolute() else staging_path

    df = pd.read_parquet(staging_path).copy()

    required = {"data_ref", "item_dre_novo", "valor"}
    if not required.issubset(df.columns):
        raise ValueError(f"Staging inválido. Esperado {required}. Encontrado: {set(df.columns)}")

    # normaliza data e texto
    df["data_ref"] = pd.to_datetime(df["data_ref"], utc=True, errors="coerce").dt.tz_convert(None)
    df = df.dropna(subset=["data_ref"])

    df["item_norm"] = _norm_text(df["item_dre_novo"])

    # lista únicos (normalizados)
    items = sorted(df["item_norm"].dropna().unique().tolist())

    run_id = _infer_run_id(staging_path)
    ts = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")

    print("\n=== STEP 03 | ITENS ÚNICOS EM item_dre_novo ===")
    print(f"Total de itens: {len(items)}")
    for i, it in enumerate(items[:30], 1):
        print(f"{i:>2}. {it}")
    if len(items) > 30:
        print(f"... +{len(items) - 30} itens (não exibidos)")

    catalog_rows = []
    saved = 0

    for item in items:
        slug = safe_slug(item)
        out_dir = ensure_dir(curated_root / slug)

        g = df[df["item_norm"] == item].copy()
        series = (
            g.groupby("data_ref", as_index=False)["valor"]
             .sum()
             .rename(columns={"data_ref": "ds", "valor": "y"})
             .sort_values("ds")
        )

        # força mensal (fim do mês)
        series["ds"] = series["ds"].dt.to_period("M").dt.to_timestamp("M")

        # preencher meses faltantes (opcional)
        if fill_missing_months_with_zero and len(series) > 0:
            full_idx = pd.date_range(series["ds"].min(), series["ds"].max(), freq="M")
            series = (
                series.set_index("ds")
                      .reindex(full_idx)
                      .rename_axis("ds")
                      .reset_index()
            )
            series["y"] = series["y"].fillna(0.0)

        out_path = out_dir / f"series__{ts}__run-{run_id}.parquet"
        series.to_parquet(out_path, index=False)
        saved += 1

        catalog_rows.append({
            "item_norm": item,
            "item_slug": slug,
            "file_path": str(out_path.relative_to(root)),
            "n_obs": int(len(series)),
            "ds_min": series["ds"].min() if len(series) else pd.NaT,
            "ds_max": series["ds"].max() if len(series) else pd.NaT,
            "abs_sum_y": float(np.abs(series["y"]).sum()) if len(series) else 0.0,
            "mean_abs_y": float(np.abs(series["y"]).mean()) if len(series) else 0.0,
        })

    catalog = pd.DataFrame(catalog_rows).sort_values("abs_sum_y", ascending=False)

    catalog_path = catalog_dir / f"series_catalog__{ts}__run-{run_id}.parquet"
    catalog.to_parquet(catalog_path, index=False)

    print("\n=== STEP 03 | SÉRIES GERADAS ===")
    print(f"Staging: {staging_path.relative_to(root)}")
    print(f"Séries salvas: {saved}")
    print(f"Curated root: {curated_root.relative_to(root)}")
    print(f"Catálogo: {catalog_path.relative_to(root)}")
    print("\nTop 10 por relevância (abs_sum_y):")
    top = catalog.head(10)[["item_norm", "n_obs", "abs_sum_y", "file_path"]]
    for _, r in top.iterrows():
        print(f"- {r['item_norm']} | n_obs={int(r['n_obs'])} | abs_sum_y={r['abs_sum_y']:.2f}")

    return catalog_path


if __name__ == "__main__":
    print("=== STEP 03 | BUILD ALL SERIES BY ITEM ===")
    out = step_03_build_all_series_by_item()
    print("Step 03 finalizado")
    print(f"Catálogo gerado: {out}")
