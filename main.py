"""Dawa Finder - FastAPI application entry point."""
from contextlib import asynccontextmanager
from datetime import date

from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles

from app.config import APP_NAME, BASE_DIR, VERSION
from app.database import Base, SessionLocal, engine
from app.models import *  # noqa: F401,F403 - models must load before create_all
from app.routers import api_admin, api_ai, api_auth, api_pharmacy, api_public, pages
from app.seed import seed_if_empty


@asynccontextmanager
async def lifespan(app: FastAPI):
    # on startup: create tables + seed demo data (only if the DB is empty)
    Base.metadata.create_all(engine)
    db = SessionLocal()
    seed_if_empty(db)
    db.close()
    yield


app = FastAPI(
    title=APP_NAME,
    description="Pakistan Medicine Finder & Fair-Price API - pharmacies publish live "
                "stock and prices, users search nearby availability, AI modules detect "
                "overcharging and forecast medicine shortages.",
    version=VERSION,
    lifespan=lifespan,
)

app.include_router(pages.router)
app.include_router(api_public.router)
app.include_router(api_ai.router)
app.include_router(api_auth.router)
app.include_router(api_pharmacy.router)
app.include_router(api_admin.router)
app.mount("/static", StaticFiles(directory=BASE_DIR + "/static"), name="static")


@app.get("/favicon.ico", include_in_schema=False)
def favicon():
    return {"status": "ok"}
