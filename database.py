import os

from dotenv import load_dotenv
from sqlalchemy import text
from sqlalchemy.pool import StaticPool
from sqlmodel import create_engine

from models.otp import EmailOTP  # noqa: F401
from models.users import User

load_dotenv()

database_url = os.environ.get("DATABASE_URL")
if not database_url:
    raise RuntimeError("DATABASE_URL must be set")

connect_args = {"check_same_thread": False} if database_url.startswith("sqlite") else {}
engine_options = {}
if database_url in {"sqlite://", "sqlite:///:memory:"}:
    engine_options["poolclass"] = StaticPool

engine = create_engine(
    database_url,
    connect_args=connect_args,
    pool_pre_ping=True,
    **engine_options,
)


def create_db_and_tables() -> None:
    User.__table__.metadata.create_all(engine)


def check_database_connection() -> None:
    with engine.connect() as connection:
        connection.execute(text("SELECT 1"))
