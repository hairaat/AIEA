import os
import shutil
import tempfile
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event
from sqlalchemy.orm import sessionmaker

from app.api.deps import get_db
from app.core import config as app_config
from app.main import create_application
from app.models import Base

PROJECT_ROOT = Path(__file__).resolve().parents[1]
BACKEND_DIR = PROJECT_ROOT

_temp_dir = Path(tempfile.mkdtemp(prefix="ai-inbox-tests-"))
_test_db_path = _temp_dir / "test.db"
DATABASE_URL = f"sqlite+pysqlite:///{_test_db_path}"

os.environ["DATABASE_URL"] = DATABASE_URL
os.environ.setdefault("JWT_SECRET_KEY", "test-jwt-secret-key-1234567890")
os.environ.setdefault("ENCRYPTION_KEY", "g9UJ0k_yZ6N6Xn1HULICwhf66A1VpzwuNFuIBqmoeJc=")
os.environ.setdefault("COOKIE_SECURE", "False")

app_config.get_settings.cache_clear()
settings = app_config.get_settings()

alembic_cfg = Config(str(BACKEND_DIR / "alembic.ini"))
alembic_cfg.set_main_option("sqlalchemy.url", settings.sqlalchemy_database_uri)
alembic_cfg.set_main_option("script_location", str(BACKEND_DIR / "migrations"))
command.upgrade(alembic_cfg, "head")

engine_kwargs: dict[str, object] = {"future": True}
if settings.sqlalchemy_database_uri.startswith("sqlite"):
    engine_kwargs["connect_args"] = {"check_same_thread": False}

engine = create_engine(settings.sqlalchemy_database_uri, **engine_kwargs)

if settings.sqlalchemy_database_uri.startswith("sqlite"):
    @event.listens_for(engine, "connect")
    def _sqlite_pragma(dbapi_connection, connection_record) -> None:  # pragma: no cover
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()

    Base.metadata.create_all(bind=engine)

SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False, future=True, expire_on_commit=False)


@pytest.fixture(scope="session", autouse=True)
def _cleanup_tmp_dir() -> None:
    yield
    shutil.rmtree(_temp_dir, ignore_errors=True)


@pytest.fixture()
def db_session():
    connection = engine.connect()
    transaction = connection.begin()
    session = SessionLocal(bind=connection)

    try:
        yield session
    finally:
        session.close()
        transaction.rollback()
        connection.close()


@pytest.fixture()
def client(db_session):
    app = create_application()

    def _get_db_override():
        try:
            yield db_session
        finally:
            pass

    app.dependency_overrides[get_db] = _get_db_override

    with TestClient(app) as test_client:
        yield test_client

    app.dependency_overrides.pop(get_db, None)
