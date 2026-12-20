"""SQLite bağlantısı ve oturum yönetimi."""
from __future__ import annotations

import os
from pathlib import Path

from sqlalchemy import create_engine, event
from sqlalchemy.orm import DeclarativeBase, sessionmaker

DB_URL = os.environ.get("SMARTHERITAGE_DB", "sqlite:///data/smartheritage.db")


class Base(DeclarativeBase):
    pass


def make_engine(url: str = DB_URL, **kwargs):
    prefix = "sqlite:///"
    if url.startswith(prefix) and ":memory:" not in url:
        Path(url[len(prefix):]).parent.mkdir(parents=True, exist_ok=True)
    engine = create_engine(url, connect_args={"check_same_thread": False}, **kwargs)

    @event.listens_for(engine, "connect")
    def _enable_foreign_keys(dbapi_connection, _record):
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()

    return engine


engine = make_engine()
SessionLocal = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)


class SchemaMismatch(RuntimeError):
    pass


def check_schema(bind=None) -> None:
    """Eski sürümle oluşturulmuş bir veritabanını anlaşılır bir mesajla durdurur.

    SQLite'ta tablolar yalnızca yoksa oluşturulur; var olan tabloya yeni sütun eklenmez.
    """
    from sqlalchemy import inspect

    inspector = inspect(bind or engine)
    for table in Base.metadata.sorted_tables:
        if not inspector.has_table(table.name):
            continue
        existing = {c["name"] for c in inspector.get_columns(table.name)}
        missing = [c.name for c in table.columns if c.name not in existing]
        if missing:
            raise SchemaMismatch(
                f"Veritabanı eski bir sürümle oluşturulmuş ('{table.name}' tablosunda eksik sütun: "
                f"{', '.join(missing)}). Örnek veriyi yeniden yüklemek için: "
                "python -m scripts.seed_demo --reset"
            )


def init_db() -> None:
    from app import models  # noqa: F401  (tabloların kaydedilmesi için)

    check_schema()
    Base.metadata.create_all(engine)


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
