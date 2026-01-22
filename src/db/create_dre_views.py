"""
Script to create DRE realized vs forecast views in the database.
"""

from sqlalchemy import create_engine, text

from src.db.db import get_dw_config, build_sqlalchemy_url_dw, project_root


def _relation_exists(conn, relname: str) -> bool:
    result = conn.execute(text("SELECT to_regclass(:relname)"), {"relname": relname}).fetchone()
    return bool(result and result[0])


def _parse_sql_file(sql_path) -> tuple[list[str], list[str]]:
    raw = sql_path.read_text(encoding="utf-8")
    # Remove line comments before splitting, so CREATE isn't dropped with header comments.
    lines = [ln for ln in raw.splitlines() if not ln.strip().startswith("--")]
    sql_content = "\n".join(lines)
    statements = [s.strip() for s in sql_content.split(";") if s.strip()]
    create_statements = [s for s in statements if s.upper().startswith("CREATE")]
    comment_statements = [s for s in statements if s.upper().startswith("COMMENT")]
    return create_statements, comment_statements


def _run_sql_file(engine, sql_path, *, dependency: str | None = None, created_rel: str | None = None) -> None:
    if not sql_path.exists():
        print(f"[WARN] SQL file not found: {sql_path}")
        return

    with engine.connect() as conn:
        if dependency and not _relation_exists(conn, dependency):
            print(f"[WARN] Missing dependency: {dependency}. Create it first.")
            return

    print(f"Creating view from {sql_path.name}...")
    create_statements, comment_statements = _parse_sql_file(sql_path)

    # CREATE in its own transaction
    try:
        with engine.begin() as conn:
            for statement in create_statements:
                conn.execute(text(statement))
    except Exception as e:
        print(f"[WARN] Failed to create view from {sql_path.name}: {str(e)[:180]}")
        return

    # COMMENTS in isolated transactions to avoid rolling back CREATE
    if comment_statements:
        with engine.connect() as conn:
            if created_rel and not _relation_exists(conn, created_rel):
                print(f"[WARN] View not found after CREATE: {created_rel}. Skipping comments.")
                return

        for statement in comment_statements:
            try:
                with engine.begin() as conn:
                    conn.execute(text(statement))
            except Exception as e:
                print(f"  [WARN] Comment failed: {str(e)[:120]}")

    print(f"[OK] View created: {sql_path.name}")


def create_dre_views() -> None:
    """
    Creates all DRE realized vs forecast views.
    """
    root = project_root()
    sql_dir = root / "sql"

    cfg = get_dw_config()
    db_url = build_sqlalchemy_url_dw(cfg)
    engine = create_engine(db_url, pool_pre_ping=True)

    try:
        _run_sql_file(
            engine,
            sql_dir / "create_dre_realizado_previsto_view.sql",
            dependency="forecast.forecast_dre_latest",
            created_rel="forecast.dre_realizado_previsto",
        )
        _run_sql_file(
            engine,
            sql_dir / "create_dre_estruturada_view.sql",
            dependency="forecast.dre_realizado_previsto",
            created_rel="forecast.dre_estruturada",
        )
    finally:
        engine.dispose()


def create_dre_materialized_view() -> None:
    """
    Creates the materialized view for better performance.
    """
    root = project_root()
    sql_path = root / "sql" / "create_dre_realizado_previsto_mv.sql"

    cfg = get_dw_config()
    db_url = build_sqlalchemy_url_dw(cfg)
    engine = create_engine(db_url, pool_pre_ping=True)

    try:
        _run_sql_file(
            engine,
            sql_path,
            dependency="forecast.dre_realizado_previsto",
            created_rel="forecast.dre_realizado_previsto_mv",
        )
        with engine.connect() as conn:
            if _relation_exists(conn, "forecast.dre_realizado_previsto_mv"):
                print("Materialized view created. To refresh:")
                print("  REFRESH MATERIALIZED VIEW forecast.dre_realizado_previsto_mv;")
    finally:
        engine.dispose()


def refresh_dre_materialized_view() -> None:
    """
    Refreshes the materialized view.
    """
    cfg = get_dw_config()
    db_url = build_sqlalchemy_url_dw(cfg)
    engine = create_engine(db_url, pool_pre_ping=True)

    try:
        with engine.begin() as conn:
            if not _relation_exists(conn, "forecast.dre_realizado_previsto_mv"):
                print("[WARN] Missing dependency: forecast.dre_realizado_previsto_mv. Create it first.")
                return
            print("Refreshing materialized view forecast.dre_realizado_previsto_mv...")
            conn.execute(text("REFRESH MATERIALIZED VIEW forecast.dre_realizado_previsto_mv"))
            print("[OK] Materialized view refreshed")
    finally:
        engine.dispose()


if __name__ == "__main__":
    import sys

    if len(sys.argv) > 1 and sys.argv[1] == "--mv":
        create_dre_materialized_view()
    elif len(sys.argv) > 1 and sys.argv[1] == "--refresh":
        refresh_dre_materialized_view()
    else:
        create_dre_views()
        print("\n" + "=" * 60)
        print("To create the materialized view (better performance):")
        print("  python -m src.db.create_dre_views --mv")
        print("\nTo refresh the materialized view:")
        print("  python -m src.db.create_dre_views --refresh")
