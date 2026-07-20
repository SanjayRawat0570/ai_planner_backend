"""Database engine and session factory.

Chooses SQLite or PostgreSQL based on settings. `check_same_thread` is only
relevant for SQLite; for Postgres a normal pooled engine is used.
"""
from __future__ import annotations

from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import settings

_uri = settings.sqlalchemy_database_uri
_connect_args = {"check_same_thread": False} if _uri.startswith("sqlite") else {}

engine = create_engine(_uri, connect_args=_connect_args, pool_pre_ping=True, future=True)

SessionLocal = sessionmaker(bind=engine, autocommit=False, autoflush=False, class_=Session)
