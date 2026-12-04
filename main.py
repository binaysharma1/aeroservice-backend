from contextlib import asynccontextmanager

from fastapi import FastAPI

from database import create_db_and_tables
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
    return {"status": "healthy"}
