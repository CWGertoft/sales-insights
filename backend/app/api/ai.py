"""Protected transport for natural-language sales questions."""

import secrets

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from sqlalchemy.orm import Session

from app.ai.conversation import answer_question
from app.core.security import AuthContext, get_auth_context, require_local_origin
from app.db.database import get_db
from app.schemas.ai import QuestionRequest, QuestionResponse

router = APIRouter()


@router.post("/api/ai/ask", response_model=QuestionResponse)
def ask_question(
    body: QuestionRequest,
    request: Request,
    response: Response,
    auth: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
) -> QuestionResponse:
    require_local_origin(request)
    if not secrets.compare_digest(
        request.headers.get("x-csrf-token", ""), auth.session.csrf_token
    ):
        raise HTTPException(status_code=403, detail="Invalid CSRF token")
    response.headers["Cache-Control"] = "no-store"
    return answer_question(body, auth, db)
