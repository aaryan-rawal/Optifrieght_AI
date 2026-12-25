"""Lazy async PostgreSQL engine/session management.

Deferring engine construction lets health routes and OpenAPI load even before the
local PostgreSQL driver/service is installed; database access still fails clearly.
"""
from collections.abc import AsyncIterator
from functools import lru_cache
from sqlalchemy.engine import make_url
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from app.config import settings


def normalize_async_url(url: str) -> str:
    parsed = make_url(url)
    if parsed.drivername in {"postgresql", "postgresql+psycopg", "postgresql+psycopg2"}:
        parsed = parsed.set(drivername="postgresql+asyncpg")
        parsed = parsed.difference_update_query(["channel_binding"])
        return parsed.render_as_string(hide_password=False)
    return url


@lru_cache(maxsize=1)
def get_engine():
    return create_async_engine(normalize_async_url(settings.DATABASE_URL), pool_pre_ping=True, pool_recycle=1800)


@lru_cache(maxsize=1)
def get_sessionmaker():
    return async_sessionmaker(get_engine(), expire_on_commit=False, class_=AsyncSession)


async def get_db() -> AsyncIterator[AsyncSession]:
    async with get_sessionmaker()() as session:
        yield session


async def dispose_engine() -> None:
    if get_engine.cache_info().currsize:
        await get_engine().dispose()
        get_sessionmaker.cache_clear()
        get_engine.cache_clear()
