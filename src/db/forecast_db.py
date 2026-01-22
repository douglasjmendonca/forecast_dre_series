from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

import pandas as pd
from sqlalchemy import create_engine, text
from sqlalchemy.exc import IntegrityError

from src.db.db import get_dw_config, build_sqlalchemy_url_dw, project_root


def create_forecast_table(include_view: bool = True) -> None:
    """
    Cria a tabela forecast.forecast_dre no schema forecast do banco de dados se ela não existir.
    
    Args:
        include_view: Se True, também cria a view forecast.forecast_dre_latest
    """
    root = project_root()
    sql_path = root / "sql" / "create_forecast_table.sql"
    
    if not sql_path.exists():
        raise FileNotFoundError(f"Arquivo SQL não encontrado: {sql_path}")
    
    sql_content = sql_path.read_text(encoding="utf-8")
    
    cfg = get_dw_config()
    db_url = build_sqlalchemy_url_dw(cfg)
    engine = create_engine(db_url, pool_pre_ping=True)
    
    try:
        with engine.connect() as conn:
            # Executa o SQL (pode ter múltiplas statements)
            for statement in sql_content.split(";"):
                statement = statement.strip()
                if statement:
                    conn.execute(text(statement))
            conn.commit()
            
            # Cria a view se solicitado
            if include_view:
                view_sql_path = root / "sql" / "create_forecast_view.sql"
                if view_sql_path.exists():
                    view_sql_content = view_sql_path.read_text(encoding="utf-8")
                    for statement in view_sql_content.split(";"):
                        statement = statement.strip()
                        if statement:
                            conn.execute(text(statement))
                    conn.commit()
    finally:
        engine.dispose()


def save_forecasts_to_db(
    df_forecasts: pd.DataFrame,
    *,
    last_historical_date: Optional[pd.Timestamp] = None,
) -> int:
    """
    Salva previsões no banco de dados, mantendo histórico.
    
    Lógica:
    - Identifica o último mês com dados históricos
    - Mantém a previsão do mês dos dados novos (para comparação futura)
    - Insere/atualiza previsões para os próximos 6 meses
    
    Args:
        df_forecasts: DataFrame com colunas: ds, y_pred, model, item
        last_historical_date: Última data com dados históricos (opcional, será inferida se None)
    
    Returns:
        Número de registros inseridos/atualizados
    """
    required_cols = {"ds", "y_pred", "model", "item"}
    if not required_cols.issubset(df_forecasts.columns):
        missing = required_cols - set(df_forecasts.columns)
        raise ValueError(f"Colunas obrigatórias ausentes: {missing}")
    
    # Prepara DataFrame para inserção
    df = df_forecasts.copy()
    df["ds"] = pd.to_datetime(df["ds"], errors="coerce")
    df = df.dropna(subset=["ds"])
    
    # Garante que data_ref seja o primeiro dia do mês
    # data_ref uses month start to match realized data (make_date(..., 1))
    df["data_ref"] = df["ds"].dt.to_period("M").dt.to_timestamp("MS")
    
    # Timestamp da previsão (agora)
    data_previsao = datetime.now(timezone.utc)
    
    # Prepara dados para inserção
    records = []
    for _, row in df.iterrows():
        records.append({
            "data_ref": row["data_ref"].date(),
            "item": str(row["item"]),
            "valor_previsto": float(row["y_pred"]),
            "modelo": str(row["model"]),
            "data_previsao": data_previsao,
        })
    
    if not records:
        return 0
    
    # Conecta ao banco
    cfg = get_dw_config()
    db_url = build_sqlalchemy_url_dw(cfg)
    engine = create_engine(db_url, pool_pre_ping=True)
    
    inserted = 0
    try:
        with engine.connect() as conn:
            # Usa INSERT ... ON CONFLICT para evitar duplicatas
            # Mantém histórico: se já existe previsão para o mesmo item/data_ref/data_previsao,
            # atualiza; caso contrário, insere nova
            for record in records:
                stmt = text("""
                    INSERT INTO forecast.forecast_dre (data_ref, item, valor_previsto, modelo, data_previsao)
                    VALUES (:data_ref, :item, :valor_previsto, :modelo, :data_previsao)
                    ON CONFLICT (item, data_ref, data_previsao) 
                    DO UPDATE SET
                        valor_previsto = EXCLUDED.valor_previsto,
                        modelo = EXCLUDED.modelo,
                        data_ultima_atualizacao = CURRENT_TIMESTAMP
                """)
                conn.execute(stmt, record)
                inserted += 1
            conn.commit()
    except Exception as e:
        raise RuntimeError(f"Erro ao salvar previsões no banco: {e}") from e
    finally:
        engine.dispose()
    
    return inserted


def get_latest_forecast_date(item: str) -> Optional[pd.Timestamp]:
    """
    Retorna a última data prevista para um item específico.
    
    Args:
        item: Nome do item DRE
    
    Returns:
        Timestamp da última data prevista ou None se não houver previsões
    """
    cfg = get_dw_config()
    db_url = build_sqlalchemy_url_dw(cfg)
    engine = create_engine(db_url, pool_pre_ping=True)
    
    try:
        with engine.connect() as conn:
            stmt = text("""
                SELECT MAX(data_ref) as max_data_ref
                FROM forecast.forecast_dre
                WHERE item = :item
            """)
            result = conn.execute(stmt, {"item": item})
            row = result.fetchone()
            if row and row[0]:
                return pd.Timestamp(row[0])
            return None
    finally:
        engine.dispose()


def cleanup_old_forecasts(
    item: str,
    keep_months: int = 12,
) -> int:
    """
    Remove previsões antigas, mantendo apenas as mais recentes.
    
    Para cada mês, mantém apenas a previsão mais recente feita antes daquele mês.
    Remove previsões muito antigas (acima de keep_months meses).
    
    Args:
        item: Nome do item DRE
        keep_months: Número de meses de histórico a manter
    
    Returns:
        Número de registros removidos
    """
    cfg = get_dw_config()
    db_url = build_sqlalchemy_url_dw(cfg)
    engine = create_engine(db_url, pool_pre_ping=True)
    
    try:
        with engine.connect() as conn:
            # Remove previsões muito antigas
            cutoff_date = datetime.now(timezone.utc) - pd.DateOffset(months=keep_months)
            stmt = text("""
                DELETE FROM forecast.forecast_dre
                WHERE item = :item
                AND data_previsao < :cutoff_date
            """)
            result = conn.execute(stmt, {"item": item, "cutoff_date": cutoff_date})
            deleted = result.rowcount
            conn.commit()
            return deleted
    finally:
        engine.dispose()


def get_existing_forecasts(
    item: str,
    data_refs: list[pd.Timestamp],
) -> dict[pd.Timestamp, pd.Timestamp]:
    """
    Retorna um dicionário mapeando data_ref para a data_previsao mais recente
    de previsões existentes que foram feitas ANTES do mês previsto.
    
    Isso identifica previsões que devem ser mantidas (feitas antes do mês ter realizado).
    
    Args:
        item: Nome do item DRE
        data_refs: Lista de datas de referência a verificar
    
    Returns:
        Dicionário {data_ref: data_previsao} para previsões que devem ser mantidas
    """
    if not data_refs:
        return {}
    
    cfg = get_dw_config()
    db_url = build_sqlalchemy_url_dw(cfg)
    engine = create_engine(db_url, pool_pre_ping=True)
    
    result = {}
    try:
        with engine.connect() as conn:
            for data_ref in data_refs:
                # Busca a previsão mais recente feita ANTES do mês previsto
                # Isso garante que mantemos a previsão feita quando o mês ainda era futuro
                # data_ref é o primeiro dia do mês, então comparamos com timestamp do início do mês
                data_ref_timestamp = pd.Timestamp(data_ref).to_pydatetime()
                stmt = text("""
                    SELECT MAX(data_previsao) as max_data_previsao
                    FROM forecast.forecast_dre
                    WHERE item = :item
                    AND data_ref = :data_ref
                    AND data_previsao < :data_ref_timestamp
                """)
                row = conn.execute(
                    stmt,
                    {
                        "item": item,
                        "data_ref": data_ref.date(),
                        "data_ref_timestamp": data_ref_timestamp,
                    }
                ).fetchone()
                
                if row and row[0]:
                    result[data_ref] = pd.Timestamp(row[0])
    finally:
        engine.dispose()
    
    return result


def save_forecasts_with_history_logic(
    df_forecasts: pd.DataFrame,
    last_historical_date: pd.Timestamp,
) -> int:
    """
    Salva previsões aplicando a lógica de histórico:
    - Mantém a previsão do mês dos dados novos (feita antes do mês ter realizado)
    - Atualiza previsões para meses futuros (que ainda não têm realizado)
    
    Lógica:
    1. Identifica o primeiro mês previsto (mês seguinte ao último histórico)
    2. Para cada mês previsto:
       - Se já existe uma previsão feita ANTES daquele mês, mantém a anterior
       - Se não existe ou a existente foi feita DEPOIS, insere/atualiza
    3. Isso garante que previsões de meses que agora têm realizado sejam preservadas
    
    Args:
        df_forecasts: DataFrame com colunas: ds, y_pred, model, item
        last_historical_date: Última data com dados históricos (último mês com dados reais)
    
    Returns:
        Número de registros inseridos/atualizados
    """
    # Garante que last_historical_date seja o primeiro dia do mês
    last_historical_period = pd.Period(last_historical_date, freq="M")
    last_historical_date = last_historical_period.to_timestamp("MS")
    
    # Prepara DataFrame
    df = df_forecasts.copy()
    df["ds"] = pd.to_datetime(df["ds"], errors="coerce")
    df = df.dropna(subset=["ds"])
    df["data_ref"] = df["ds"].dt.to_period("M").dt.to_timestamp("MS")
    
    # Identifica o primeiro mês previsto (deve ser o mês seguinte ao último histórico)
    first_forecast_month = last_historical_period + 1
    first_forecast_date = first_forecast_month.to_timestamp("MS")
    
    # Filtra previsões que são do mês dos dados novos ou futuras
    df_filtered = df[df["data_ref"] >= first_forecast_date].copy()
    
    if df_filtered.empty:
        return 0
    
    # Obtém item (deve ser único no DataFrame)
    items = df_filtered["item"].unique()
    if len(items) != 1:
        raise ValueError(f"DataFrame deve conter previsões de apenas um item. Encontrados: {items}")
    item = str(items[0])
    
    # Verifica previsões existentes que devem ser mantidas
    data_refs = df_filtered["data_ref"].unique().tolist()
    existing_forecasts = get_existing_forecasts(item, data_refs)
    
    # Filtra previsões a inserir:
    # - Inserir apenas se não existe previsão anterior (feita antes do mês)
    # - Ou se a previsão existente foi feita depois do mês (atualizar)
    data_previsao_atual = datetime.now(timezone.utc)
    df_to_insert = df_filtered.copy()
    
    # Remove meses que já têm previsão anterior (feita antes do mês)
    # Esses devem ser mantidos para comparação com realizado
    if existing_forecasts:
        months_to_keep = set(existing_forecasts.keys())
        df_to_insert = df_to_insert[~df_to_insert["data_ref"].isin(months_to_keep)].copy()
    
    if df_to_insert.empty:
        return 0
    
    # Salva apenas as previsões que devem ser inseridas/atualizadas
    return save_forecasts_to_db(df_to_insert, last_historical_date=last_historical_date)
