from __future__ import annotations
from pathlib import Path
import re, hashlib
from src.db.db import project_root


def safe_slug(text: str, max_len: int = 70) -> str:
    text = str(text).strip().upper()
    text = re.sub(r'[<>:"/\\|?*\n\r\t]+', "_", text)
    text = re.sub(r"\s+", " ", text)
    text = re.sub(r"_+", "_", text).strip(" _.")
    h = hashlib.md5(text.encode("utf-8")).hexdigest()[:8]
    if len(text) > max_len:
        text = text[:max_len].rstrip(" _.-")
    return f"{text}__{h}"


def ensure_item_dirs(item_name: str) -> dict[str, Path]:
    root = project_root()
    slug = safe_slug(item_name)

    base = root / "data/03_artifacts" / "series_single" / slug
    d04 = base / "04_diagnostics"
    d05 = base / "05_backtest"
    d06 = base / "06_acceptance"
    d07 = base / "07_forecast"
    d08 = base / "08_plots"

    for p in [base, d04, d05, d06, d07, d08]:
        p.mkdir(parents=True, exist_ok=True)

    return {"slug": slug, "base": base, "d04": d04, "d05": d05, "d06": d06, "d07": d07, "d08": d08}
