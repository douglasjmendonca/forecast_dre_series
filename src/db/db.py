from __future__ import annotations

import os
from pathlib import Path
from urllib.parse import quote_plus

from dotenv import load_dotenv


def project_root() -> Path:
    """
    Retorna a raiz do projeto independente de onde o comando foi executado.
    Estrutura esperada:
      forecast_dre/
        src/
          db/
            db.py   <-- este arquivo
    db.py -> db -> src -> project root
    """
    return Path(__file__).resolve().parents[2]


def load_env() -> None:
    """
    Carrega o .env da raiz do projeto, independente de onde o comando foi executado.
    """
    env_path = project_root() / ".env"
    if env_path.exists():
        load_dotenv(dotenv_path=env_path, override=False)
    else:
        # fallback: tenta carregar do diretório atual
        load_dotenv(override=False)


def get_dw_config() -> dict:
    """
    Lê variáveis do DW a partir do .env:
      PG_HOST, PG_DB, PG_USER, PG_PASSWORD,
      PG_PORT (opcional),
      PG_SCHEMA (opcional),
      PG_STATEMENT_TIMEOUT_MS (opcional),
      PG_APP_NAME (opcional)

    Observação:
    - search_path é aplicado via options no PostgreSQL.
    - statement_timeout evita queries travadas indefinidamente.
    - application_name ajuda a rastrear conexões no Postgres.
    """
    load_env()

    schema = os.getenv("PG_SCHEMA", "public")

    # extras (opcionais, recomendados em produção)
    statement_timeout_ms = int(os.getenv("PG_STATEMENT_TIMEOUT_MS", "600000"))  # 10 min
    application_name = os.getenv("PG_APP_NAME", "forecast_dre")

    cfg = {
        "host": os.getenv("PG_HOST"),
        "database": os.getenv("PG_DB"),
        "user": os.getenv("PG_USER"),
        "password": os.getenv("PG_PASSWORD"),
        "port": int(os.getenv("PG_PORT", "5432")),
        "schema": schema,
        "statement_timeout_ms": statement_timeout_ms,
        "application_name": application_name,
    }

    missing = [k for k in ["host", "database", "user", "password"] if not cfg[k]]
    if missing:
        # mantém sua lógica de mensagem, só garantindo nomes PG_*
        mapped = []
        for m in missing:
            if m == "database":
                mapped.append("PG_DB")
            else:
                mapped.append(f"PG_{m.upper()}")
        raise OSError("Variáveis do DW ausentes no .env: " + ", ".join(mapped))

    # options vai no querystring (config do servidor)
    cfg["options"] = (
        f"-c search_path={schema} "
        f"-c statement_timeout={statement_timeout_ms} "
        f"-c application_name={application_name}"
    )

    return cfg


def build_sqlalchemy_url_dw(cfg: dict) -> str:
    """
    Monta URL SQLAlchemy para Postgres (psycopg2) com options/search_path.

    Exemplo:
      postgresql+psycopg2://user:pwd@host:5432/db?options=-c%20search_path=...
    """
    user = quote_plus(cfg["user"])
    pwd = quote_plus(cfg["password"])
    host = cfg["host"]
    port = cfg["port"]
    db = cfg["database"]

    options = quote_plus(cfg.get("options", ""))

    return f"postgresql+psycopg2://{user}:{pwd}@{host}:{port}/{db}?options={options}"
