from __future__ import annotations

import re
import hashlib
from pathlib import Path


def safe_slug(text: str, max_len: int = 80) -> str:
    text = str(text).strip().upper()
    text = re.sub(r'[<>:"/\\|?*\n\r\t]+', "_", text)
    text = re.sub(r"\s+", " ", text)
    text = re.sub(r"_+", "_", text).strip(" _.")

    if not text:
        text = "ITEM"

    h = hashlib.md5(text.encode("utf-8")).hexdigest()[:8]

    if len(text) > max_len:
        text = text[:max_len].rstrip(" _.-")

    return f"{text}__{h}"


def ensure_dir(p: Path) -> Path:
    p.mkdir(parents=True, exist_ok=True)
    return p
