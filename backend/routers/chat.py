import logging

from fastapi import APIRouter, Query

from models.chat import (
    ChatRequest,
    ChatResponse,
    FeedbackRequest,
    GapUpdateRequest,
    SourceDoc,
)
from services import conversation, gaps, generation, retrieval

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api", tags=["chat"])


@router.post("/chat", response_model=ChatResponse)
async def chat(req: ChatRequest) -> ChatResponse:
    history = conversation.get_conversation(req.session_id)

    results = retrieval.search_knowledge_base(req.message)
    was_answered = retrieval.has_relevant_results(results)

    context_chunks = [r.snippet for r in results if r.snippet]
    source_docs = [SourceDoc(title=r.title, snippet=r.snippet) for r in results if r.snippet]

    response_text = generation.generate_response(
        query=req.message,
        context_chunks=context_chunks,
        conversation_history=history,
    )

    conversation.save_message(req.session_id, "user", req.message)
    conversation.save_message(req.session_id, "assistant", response_text)

    message_id = gaps.log_gap(
        session_id=req.session_id,
        question=req.message,
        was_answered=was_answered,
        bot_response=response_text,
        source_titles=[r.title for r in results],
    )

    return ChatResponse(
        response=response_text,
        session_id=req.session_id,
        message_id=message_id,
        sources=source_docs,
        was_answered=was_answered,
    )


@router.post("/feedback")
async def feedback(req: FeedbackRequest) -> dict:
    gaps.submit_feedback(req.message_id, req.feedback, req.notes)
    return {"status": "ok"}


@router.get("/gaps")
async def list_gaps(
    reviewed: bool | None = Query(None),
    flagged: bool | None = Query(None),
    was_answered: bool | None = Query(None),
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
) -> list[dict]:
    return gaps.list_gaps(
        reviewed=reviewed,
        flagged=flagged,
        was_answered=was_answered,
        limit=limit,
        offset=offset,
    )


@router.patch("/gaps/{gap_id}")
async def update_gap(gap_id: str, req: GapUpdateRequest) -> dict:
    updates = req.model_dump(exclude_none=True)
    if updates:
        gaps.update_gap(gap_id, updates)
    return {"status": "ok"}
