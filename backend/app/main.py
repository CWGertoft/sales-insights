from fastapi import FastAPI
from fastapi.responses import JSONResponse
from pydantic import BaseModel

from app.database import database_is_available

app = FastAPI(title="Solvigo Sales Insights")


class HealthStatus(BaseModel):
    status: str
    database: str


@app.get("/api/health", response_model=HealthStatus)
def health() -> HealthStatus | JSONResponse:
    if not database_is_available():
        return JSONResponse(
            status_code=503,
            content=HealthStatus(status="error", database="unavailable").model_dump(),
        )
    return HealthStatus(status="ok", database="connected")
