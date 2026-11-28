from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import text
from app.core.config import settings
from app.db import engine
from app.routers import router

app = FastAPI(title=settings.app_name, version="0.1.0", description="Hackathon MVP API for pharmacy discovery, doctor directory and appointments.")
app.add_middleware(CORSMiddleware, allow_origins=settings.cors_origin_list, allow_credentials=True, allow_methods=["*"], allow_headers=["*"])
app.include_router(router, prefix=settings.api_v1_prefix)

@app.get("/health", tags=["system"])
def health():
    try:
        with engine.connect() as connection:
            connection.execute(text("SELECT 1"))
        return {"status": "ok", "database": "connected"}
    except Exception:
        return {"status": "degraded", "database": "unavailable"}

@app.get("/", tags=["system"])
def root():
    return {"name": settings.app_name, "docs": "/docs", "health": "/health"}
from app.extended import router as extended_router
app.include_router(extended_router, prefix=settings.api_v1_prefix)

from app.chatbot_triage import router as triage_router
app.include_router(triage_router, prefix=settings.api_v1_prefix)
