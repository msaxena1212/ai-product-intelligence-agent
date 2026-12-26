from threading import Lock
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.api.analytics import _get_product_events, _get_product_or_404
from app.database.session import get_db
from app.llm import ollama
from app.schemas.analytics import AnswerResponse, AssistantStatus, QuestionRequest
from app.services.assistant import answer_question


router = APIRouter(tags=["AI Assistant"])

# One question at a time: a second would slow both down on a small computer.
_busy = Lock()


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
    request: QuestionRequest,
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
        return answer_question(request.question, events, names)
    except ollama.LLMError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=str(exc)
        ) from exc
    finally:
        _busy.release()
