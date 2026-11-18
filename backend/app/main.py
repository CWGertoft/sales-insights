"""FastAPI application entry point."""

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from sqlalchemy.exc import OperationalError

from app.api.ai import router as ai_router
from app.api.dashboard import router as dashboard_router
from app.api.routes import router

app = FastAPI(title="Solvigo Sales Insights")


@app.exception_handler(OperationalError)
async def database_unavailable(
    request: Request, error: OperationalError
) -> JSONResponse:
    # Never expose connection strings, SQL or driver error details to clients.
    return JSONResponse(
        status_code=503,
        content={
            "detail": "Database is temporarily unavailable. Please try again later."
        },
        headers={"Cache-Control": "no-store"},
    )


app.include_router(router)
app.include_router(ai_router)
app.include_router(dashboard_router)
