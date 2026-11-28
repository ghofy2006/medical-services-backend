from sqlalchemy import create_engine
from sqlalchemy.orm import DeclarativeBase, sessionmaker
from app.core.config import settings

# connect_timeout bounds how long psycopg waits for the TCP handshake. Without it,
# a database that is down but whose port is still accepted (for example a dead
# Docker Desktop port proxy) blocks the request for minutes. FastAPI runs sync
# endpoints in a 40-thread pool, so a handful of blocked requests starves it and
# every database-backed endpoint degrades into a 500. /health must fail fast
# instead of hanging.
engine = create_engine(
    settings.database_url,
    connect_args={"connect_timeout": 5},
    pool_pre_ping=True,
    pool_size=20,
    max_overflow=40,
    pool_timeout=10,
)
SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False)

class Base(DeclarativeBase):
    pass

def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
