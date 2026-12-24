from datetime import datetime, timezone
from threading import Lock
from time import monotonic
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import current_user
from app.core.config import settings
from app.database.session import get_db
from app.models import User
from app.services.provider_health import provider_statuses, verify_provider
from app.services.extraction import tesseract_available

router = APIRouter(tags=["system"])
_verify_lock = Lock()
_last_verify: dict[tuple[int, str], float] = {}


class ProviderCheck(BaseModel):
    provider: Literal["openai", "gemini", "tavily"]
    query: str | None = None


@router.get("/api/health")
def health(db: Session = Depends(get_db)):
    try:
        db.execute(select(1))
        return {"status": "ok", "database": "connected"}
    except Exception:
        raise HTTPException(status_code=503, detail="Database unavailable")


@router.get("/api/system/capabilities")
def capabilities():
    providers = provider_statuses()
    primary = settings.llm_provider.lower()
    llm_ready = primary in providers and providers[primary]["status"] == "VERIFIED"
    tavily_ready = providers["tavily"]["status"] == "VERIFIED"
    return {"llm_provider": primary, "llm_model": settings.gemini_model if primary == "gemini" else settings.llm_model,
            "llm_ready": llm_ready, "llm_status": providers.get(primary, {"status": "NOT CONFIGURED"})["status"],
            "web_research_ready": tavily_ready, "providers": providers,
            "mode": "full" if llm_ready and tavily_ready else "limited", "ocr_ready": tesseract_available()}


@router.post("/api/system/capabilities/verify")
async def verify_capability(payload: ProviderCheck, user: User = Depends(current_user)):
    key = (user.id, payload.provider)
    now = monotonic()
    with _verify_lock:
        last = _last_verify.get(key, 0)
        if now - last < 30:
            raise HTTPException(status_code=429, detail="Wait 30 seconds before verifying this provider again.")
        _last_verify[key] = now
    return await verify_provider(payload.provider, payload.query)
