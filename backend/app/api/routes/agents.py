"""AI Agents (Phase 5): tool-calling orchestrator over calculators, unit conversion, document search,
extracted paper parameters and the equipment knowledge base. Runs are saved as 'agent' conversations."""

import uuid

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.api.deps import audit, get_current_user
from app.core.config import get_settings
from app.core.plans import enforce
from app.core.ratelimit import limiter
from app.db.session import SessionLocal, get_db
from app.models import Conversation, Message, UsageRecord, User, utcnow
from app.services.agents.orchestrator import run_agent
from app.services.agents.tools import TOOLS, ToolContext
from app.services.chat import sse
from app.services.llm import ChatMessage, LLMProvider, get_llm

router = APIRouter(prefix="/agents", tags=["agents"])

HISTORY_MESSAGES = 4


class AgentRunIn(BaseModel):
    content: str = Field(min_length=1, max_length=4000)
    conversation_id: uuid.UUID | None = None


def _agent_llm(user: User = Depends(get_current_user), llm: LLMProvider = Depends(get_llm)) -> LLMProvider:
    """Resolves the model only after authentication, so anonymous callers get 401, not configuration details."""
    return llm


@router.get("/tools")
def tools():
    return [{"name": t.name, "description": t.description, "arguments": t.signature} for t in TOOLS.values()]


@router.post("/run")
async def run(body: AgentRunIn, request: Request, user: User = Depends(get_current_user), db: Session = Depends(get_db), llm: LLMProvider = Depends(_agent_llm)):
    limiter.check(f"chat:{user.id}", get_settings().rate_limit_chat_per_min)
    enforce(db, user, "ai")
    question = body.content.strip()
    if body.conversation_id:
        conv = db.get(Conversation, body.conversation_id)
        if conv is None or conv.owner_id != user.id or conv.mode != "agent":
            raise HTTPException(404, "Agent conversation not found")
    else:
        conv = Conversation(owner_id=user.id, mode="agent", title=(question[:60] + "…") if len(question) > 60 else question)
        db.add(conv)
    db.flush()
    history = [ChatMessage(m.role, m.content) for m in conv.messages if m.role in ("user", "assistant")][-HISTORY_MESSAGES:]
    db.add(Message(conversation_id=conv.id, role="user", content=question))
    conv.updated_at = utcnow()
    audit(db, request, user.id, "agent_run", "conversation", conv.id)
    db.commit()
    conv_id, owner = conv.id, user.id

    async def stream():
        yield sse("start", {"conversation_id": str(conv_id)})
        sdb = SessionLocal()
        try:
            ctx = ToolContext(db=sdb, user_id=owner, sources=[])
            final = None
            async for kind, data in run_agent(llm, ctx, question, history):
                if kind == "final":
                    final = data
                yield sse(kind, data)
                if kind == "error":
                    return
            if final is None:
                return
            msg = Message(
                conversation_id=conv_id,
                role="assistant",
                content=final["answer"],
                citations={**final["citations"], "trace": final["trace"], "ungrounded_numbers": final["ungrounded_numbers"]},
                provider=llm.name,
                model=llm.last_model,
                tokens_in=final["usage"]["tokens_in"],
                tokens_out=final["usage"]["tokens_out"],
            )
            sdb.add(msg)
            sdb.add(UsageRecord(user_id=owner, kind="agent", provider=llm.name, model=llm.last_model, tokens_in=final["usage"]["tokens_in"], tokens_out=final["usage"]["tokens_out"]))
            c = sdb.get(Conversation, conv_id)
            if c is not None:
                c.updated_at = utcnow()
            sdb.commit()
            yield sse("done", {"message_id": str(msg.id), "conversation_id": str(conv_id)})
        finally:
            sdb.close()

    return StreamingResponse(stream(), media_type="text/event-stream", headers={"Cache-Control": "no-cache, no-transform", "X-Accel-Buffering": "no"})
