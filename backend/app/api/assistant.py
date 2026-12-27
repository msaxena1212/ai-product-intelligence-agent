from threading import Lock
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy.orm import Session

from app.api.analytics import _get_product_events, _get_product_or_404
from app.api.auth import current_account
from app.database.session import get_db
from app.llm import ollama
from app.models.account import Account
from app.schemas.analytics import AnswerResponse, AssistantStatus, QuestionRequest
from app.services.assistant import answer_question
from app.services.auth import AttemptLimiter


router = APIRouter(tags=["AI Assistant"])

# One question at a time: a second would slow both down on a small computer.
_busy = Lock()

# Visitors share the computer's time, so each address gets a limited number.
visitor_questions = AttemptLimiter()


@router.get("/assistant/status", response_model=AssistantStatus)
def get_assistant_status():
    try:
        ollama.check_ready()
    except ollama.LLMError as exc:
        return AssistantStatus(ready=False, model=ollama.model_name(), reason=str(exc))
    return AssistantStatus(ready=True, model=ollama.model_name())


@router.post("/products/{product_id}/ask", response_model=AnswerResponse)
def ask_question(
    product_id: UUID,
    body: QuestionRequest,
    request: Request,
    account: Account | None = Depends(current_account),
    db: Session = Depends(get_db),
):
    names = _get_product_or_404(product_id, db).event_names
    events = _get_product_events(product_id, db)
    db.close()  # don't hold a database connection while the model works

    if not _busy.acquire(blocking=False):
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Another question is being answered. Try again when it's done.",
        )
    try:
        ollama.check_ready()
        address = request.client.host if request.client else ""
        if account is None and not visitor_questions.allow(("visitor", address)):
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail="You've asked a lot of questions. Wait 15 minutes, then try again.",
            )
        return answer_question(body.question, events, names)
    except ollama.LLMError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=str(exc)
        ) from exc
    finally:
        _busy.release()
