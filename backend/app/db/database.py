"""Engine and sessions. The connection string comes only from DATABASE_URL (RNF-8)."""

from collections.abc import Iterator
from contextlib import contextmanager

from sqlalchemy import Engine, create_engine, event
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool


def make_engine(url: str) -> Engine:
    if url.startswith("sqlite"):
        # In-memory SQLite (tests): one shared connection, otherwise every
        # connection would see an empty database.
        engine = create_engine(url, connect_args={"check_same_thread": False}, poolclass=StaticPool)
        # SQLite ignores foreign keys (and ON DELETE CASCADE) unless asked.
        event.listen(engine, "connect", lambda conn, _: conn.execute("PRAGMA foreign_keys=ON"))
        return engine
    # pool_pre_ping: MySQL closes idle connections after wait_timeout.
    return create_engine(url, pool_pre_ping=True, pool_recycle=3600)


def make_session_factory(engine: Engine) -> sessionmaker[Session]:
    return sessionmaker(engine, expire_on_commit=False)


@contextmanager
def transaction(factory: sessionmaker[Session]) -> Iterator[Session]:
    """A session that commits at the end of the block, or rolls back on error."""
    with factory() as session, session.begin():
        yield session
