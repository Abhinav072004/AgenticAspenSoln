"""Copilot orchestration: history + optional document grounding + streaming + citation checks."""

import json
import logging
import uuid
from collections.abc import AsyncIterator

from sqlalchemy import select
from sqlalchemy.orm import Session
from starlette.concurrency import run_in_threadpool

from app.core.config import get_settings
from app.db.session import SessionLocal
from app.models import Conversation, ConversationDocument, Message, UsageRecord, utcnow
from app.services.embeddings import build_embedder
from app.services.llm import ChatMessage, LLMError, LLMProvider
from app.services.prompts import system_prompt
from app.services.rag.citations import build_context, normalize_citations, source_payload, verify_citations
from app.services.rag.retrieval import RetrievedChunk, retrieve

log = logging.getLogger(__name__)


def sse(event: str, data: dict | str) -> str:
    payload = data if isinstance(data, str) else json.dumps(data, default=str)
    return f"event: {event}\ndata: {payload}\n\n"


def conversation_document_ids(db: Session, conversation_id: uuid.UUID) -> list[uuid.UUID]:
    return list(
        db.scalars(select(ConversationDocument.document_id).where(ConversationDocument.conversation_id == conversation_id))
    )


def build_history(conv: Conversation, turns: int) -> list[ChatMessage]:
    msgs = [m for m in conv.messages if m.role in ("user", "assistant") and m.content.strip()]
    return [ChatMessage(m.role, m.content) for m in msgs[-2 * turns :]]


REVIEW_MAX_SOURCES = 14  # keeps a multi-paper review prompt within small free-tier rate limits


def retrieval_k(mode: str, n_docs: int, default: int) -> int:
    """A literature review needs evidence from every attached paper, so it retrieves more excerpts."""
    if mode == "review":
        return max(default, min(REVIEW_MAX_SOURCES, 2 * n_docs + 2))
    return default


def _retrieve_sync(owner_id: uuid.UUID, query: str, doc_ids: list[uuid.UUID], mode: str = "general") -> list[RetrievedChunk]:
    s = get_settings()
    db = SessionLocal()
    try:
        k = retrieval_k(mode, len(doc_ids), s.retrieval_top_k)
        return retrieve(db, owner_id=owner_id, query=query, document_ids=doc_ids, embedder=build_embedder(s), top_k=k)
    finally:
        db.close()


def _title_from(text: str) -> str:
    t = " ".join(text.split())
    return (t[:60] + "…") if len(t) > 60 else t or "New conversation"


async def stream_reply(
    *,
    llm: LLMProvider,
    owner_id: uuid.UUID,
    conversation_id: uuid.UUID,
    user_text: str,
    doc_ids: list[uuid.UUID],
) -> AsyncIterator[str]:
    """Yields SSE events: sources → delta* → done | error. Persists the assistant message."""
    settings = get_settings()

    # Load history and save the user message (own session: this runs after the request returns).
    db = SessionLocal()
    try:
        conv = db.get(Conversation, conversation_id)
        if conv is None or conv.owner_id != owner_id:
            yield sse("error", {"message": "Conversation not found."})
            return
        history = build_history(conv, settings.llm_history_turns)
        mode = conv.mode
        db.add(Message(conversation_id=conv.id, role="user", content=user_text))
        if conv.title in ("", "New conversation"):
            conv.title = _title_from(user_text)
        conv.updated_at = utcnow()
        db.commit()
    finally:
        db.close()

    sources: list[RetrievedChunk] = []
    if doc_ids:
        try:
            sources = await run_in_threadpool(_retrieve_sync, owner_id, user_text, doc_ids, mode)
        except Exception:  # noqa: BLE001
            log.exception("retrieval failed")
            yield sse("error", {"message": "Document retrieval failed. Please try again."})
            return
    yield sse("sources", {"sources": source_payload(sources), "documents_attached": len(doc_ids)})

    prompt_text = user_text
    if doc_ids and sources:
        prompt_text = f"{build_context(sources)}\n\nQuestion: {user_text}"
    elif doc_ids:
        prompt_text = (
            "No relevant passages were retrieved from the attached documents for this question. "
            "Say so explicitly before answering from general engineering knowledge, labeled as such.\n\n"
            f"Question: {user_text}"
        )

    parts: list[str] = []
    tin = tout = 0
    try:
        async for chunk in llm.stream(
            system_prompt(mode, bool(doc_ids)),
            [*history, ChatMessage("user", prompt_text)],
            max_tokens=settings.llm_max_tokens,
            temperature=settings.llm_temperature,
        ):
            if chunk.text:
                parts.append(chunk.text)
                yield sse("delta", {"text": chunk.text})
            if chunk.done:
                tin, tout = chunk.tokens_in, chunk.tokens_out
    except LLMError as exc:
        log.warning("llm error: %s", exc)
        yield sse("error", {"message": exc.public_message})
        return

    answer = normalize_citations("".join(parts).strip(), len(sources))
    check = verify_citations(answer, len(sources))
    payload = source_payload(sources)
    citations = {
        "sources": [s for s in payload if s["marker"] in check.used] if sources else [],
        "retrieved": len(sources),
        "invalid": check.invalid,
    }

    db = SessionLocal()
    try:
        msg = Message(
            conversation_id=conversation_id,
            role="assistant",
            content=answer,
            citations=citations,
            provider=llm.name,
            model=llm.last_model,
            tokens_in=tin,
            tokens_out=tout,
        )
        db.add(msg)
        db.add(UsageRecord(user_id=owner_id, kind="chat", provider=llm.name, model=llm.last_model, tokens_in=tin, tokens_out=tout))
        conv = db.get(Conversation, conversation_id)
        if conv:
            conv.updated_at = utcnow()
        db.commit()
        msg_id = str(msg.id)
    finally:
        db.close()

    yield sse("done", {"message_id": msg_id, "citations": citations, "model": llm.model, "provider": llm.name})
