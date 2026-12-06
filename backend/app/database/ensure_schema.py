"""Tiny, safe auto-migration so new columns appear on an existing production DB
without running Alembic by hand. Only ADDs missing columns; never drops anything."""
import logging

from sqlalchemy import inspect, text

from app.database.session import engine

logger = logging.getLogger("craftloop.schema")

# table -> {column: SQL type}
NEW_COLUMNS: dict[str, dict[str, str]] = {
    "tasks": {"selected_agents": "VARCHAR(64)", "detail_level": "VARCHAR(16)"},
}


def _apply(sync_conn) -> list[str]:
    insp = inspect(sync_conn)
    added: list[str] = []
    for table, cols in NEW_COLUMNS.items():
        if not insp.has_table(table):
            continue  # fresh DB: tables are created by Alembic / create_all with the column already
        existing = {c["name"] for c in insp.get_columns(table)}
        for name, sql_type in cols.items():
            if name not in existing:
                sync_conn.execute(text(f'ALTER TABLE {table} ADD COLUMN {name} {sql_type}'))
                added.append(f"{table}.{name}")
    return added


def _create_new_tables(sync_conn) -> None:
    from app.models.domain import Chatbot
    Chatbot.__table__.create(sync_conn, checkfirst=True)


async def ensure_schema() -> None:
    try:
        async with engine.begin() as conn:
            await conn.run_sync(_create_new_tables)
            added = await conn.run_sync(_apply)
        if added:
            logger.warning("Added missing DB columns: %s", ", ".join(added))
    except Exception:
        logger.exception("ensure_schema failed (continuing startup)")
