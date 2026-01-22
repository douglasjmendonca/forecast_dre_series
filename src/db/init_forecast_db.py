"""
Script para inicializar a tabela de previsões no banco de dados.
Execute este script uma vez para criar a tabela e a view.
"""

from src.db.forecast_db import create_forecast_table
from pathlib import Path
from sqlalchemy import create_engine, text

from src.db.db import get_dw_config, build_sqlalchemy_url_dw, project_root


def init_forecast_database() -> None:
    """
    Inicializa o banco de dados criando a tabela e a view de previsões.
    """
    print("Criando schema forecast e tabela forecast.forecast_dre...")
    create_forecast_table()
    print("✓ Schema forecast e tabela forecast.forecast_dre criados com sucesso")
    
    # Cria a view
    root = project_root()
    view_sql_path = root / "sql" / "create_forecast_view.sql"
    
    if view_sql_path.exists():
        print("Criando view forecast.forecast_dre_latest...")
        sql_content = view_sql_path.read_text(encoding="utf-8")
        
        cfg = get_dw_config()
        db_url = build_sqlalchemy_url_dw(cfg)
        engine = create_engine(db_url, pool_pre_ping=True)
        
        try:
            with engine.connect() as conn:
                for statement in sql_content.split(";"):
                    statement = statement.strip()
                    if statement:
                        conn.execute(text(statement))
                conn.commit()
            print("✓ View forecast.forecast_dre_latest criada com sucesso")
        finally:
            engine.dispose()
    else:
        print(f"⚠ Arquivo de view não encontrado: {view_sql_path}")


if __name__ == "__main__":
    init_forecast_database()
