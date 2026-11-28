import os
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text
from sqlalchemy.orm import sessionmaker

from app.db import Base, get_db
from app.main import app

# Tests must run against a dedicated PostGIS database supplied via TEST_DATABASE_URL.
# There is deliberately no fallback: SQLite cannot compile the PostgreSQL
# ExcludeConstraint in app/models.py, so the old `sqlite://` default turned a
# configuration mistake into 13 confusing fixture errors instead of one clear
# message. bootstrap.ps1 creates medical_services_test and exports this variable.
TEST_DATABASE_URL = os.getenv("TEST_DATABASE_URL")
if not TEST_DATABASE_URL:
    raise RuntimeError(
        "TEST_DATABASE_URL is not set.\n"
        "Tests need an isolated PostGIS database (never the application database).\n"
        "Run .\\bootstrap.ps1, or set it explicitly, for example:\n"
        "  $env:TEST_DATABASE_URL = "
        "'postgresql+psycopg://medical:<password>@localhost:5432/medical_services_test'"
    )
if TEST_DATABASE_URL.startswith("sqlite"):
    raise RuntimeError(
        "TEST_DATABASE_URL points at SQLite, which cannot compile the PostgreSQL "
        "ExcludeConstraint in app/models.py. Point it at a PostGIS database instead."
    )

engine = create_engine(TEST_DATABASE_URL, connect_args={"prepare_threshold": None})
TestingSession = sessionmaker(bind=engine, autoflush=False, autocommit=False)

@pytest.fixture()
def client():
    with engine.begin() as connection:
        connection.execute(text("CREATE EXTENSION IF NOT EXISTS postgis"))
        connection.execute(text("CREATE EXTENSION IF NOT EXISTS btree_gist"))
    Base.metadata.create_all(bind=engine)
    def override_db():
        db = TestingSession()
        try: yield db
        finally: db.close()
    app.dependency_overrides[get_db] = override_db
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()
    Base.metadata.drop_all(bind=engine)


@pytest.fixture()
def db_session():
    with engine.begin() as connection:
        connection.execute(text("CREATE EXTENSION IF NOT EXISTS postgis"))
        connection.execute(text("CREATE EXTENSION IF NOT EXISTS btree_gist"))
    Base.metadata.create_all(bind=engine)
    db = TestingSession()
    try:
        yield db
    finally:
        db.close()
        Base.metadata.drop_all(bind=engine)
