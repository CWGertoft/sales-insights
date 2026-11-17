"""FastAPI application entry point."""

from fastapi import FastAPI

from app.api.routes import router

app = FastAPI(title="Solvigo Sales Insights")
app.include_router(router)
