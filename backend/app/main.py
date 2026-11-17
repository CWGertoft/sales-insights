"""FastAPI application entry point."""

from fastapi import FastAPI

from app.api.ai import router as ai_router
from app.api.dashboard import router as dashboard_router
from app.api.routes import router

app = FastAPI(title="Solvigo Sales Insights")
app.include_router(router)
app.include_router(ai_router)
app.include_router(dashboard_router)
