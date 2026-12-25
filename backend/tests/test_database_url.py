from sqlalchemy.engine import make_url

from app.db import normalize_async_url


def test_neon_connection_url_uses_asyncpg_and_removes_libpq_channel_binding():
    url = (
        "postgresql://app:secret@example.neon.tech/appdb"
        "?sslmode=require&channel_binding=require"
    )

    normalized = make_url(normalize_async_url(url))

    assert normalized.drivername == "postgresql+asyncpg"
    assert normalized.query["sslmode"] == "require"
    assert "channel_binding" not in normalized.query
    assert normalized.password == "secret"


def test_alembic_psycopg_url_is_normalized_for_runtime():
    normalized = make_url(normalize_async_url("postgresql+psycopg://app:secret@db/appdb"))

    assert normalized.drivername == "postgresql+asyncpg"
