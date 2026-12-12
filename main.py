from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException
from sqlalchemy.exc import SQLAlchemyError

from database import check_database_connection, create_db_and_tables
from routers.users import router as users_router


@asynccontextmanager
async def lifespan(app: FastAPI):
    create_db_and_tables()
    yield


app = FastAPI(title="Aeroservice API", lifespan=lifespan)
app.include_router(users_router)


@app.get("/")
def read_root() -> dict[str, str]:
    return {"message": "Aeroservice API is running"}


@app.get("/health")
def health_check() -> dict[str, str]:
    try:
        check_database_connection()
    except SQLAlchemyError as error:
        raise HTTPException(
            status_code=503,
            detail={"status": "unhealthy", "database": "unreachable"},
        ) from error

    return {"status": "healthy", "database": "reachable"}


@app.on_event("startup")
def startup_event() -> None:
    try:
        check_database_connection()
    except SQLAlchemyError as error:
        raise RuntimeError("Database connection failed during startup") from error
