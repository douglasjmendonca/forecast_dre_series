from __future__ import annotations
from pathlib import Path
import pandas as pd
from src.db.db import project_root


def latest_catalog() -> Path:
    root = project_root()
    d = root / "data/02_curated/series_catalog"
    files = sorted(d.glob("series_catalog__*.parquet"), key=lambda p: p.stat().st_mtime, reverse=True)
    if not files:
        raise FileNotFoundError(f"Nenhum catálogo encontrado em: {d}")
    return files[0]


def get_series_path(item_name: str, catalog_path: Path | None = None) -> Path:
    root = project_root()
    if catalog_path is None:
        catalog_path = latest_catalog()

    cat = pd.read_parquet(catalog_path)
    target = str(item_name).strip().upper()

    row = cat[cat["item_norm"] == target]
    if row.empty:
        row = cat[cat["item_norm"].str.contains(target, na=False)]
    if row.empty:
        raise ValueError(f"Item não encontrado no catálogo: {item_name}")

    return root / row.iloc[0]["file_path"]
