import httpx
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.ai_agent.agent import PaymentAgent
from app.api.payments import get_current_user
from app.config import settings
from app.database import get_db
from app.models.user import User

router = APIRouter(prefix="/agent", tags=["agent"])
agent = PaymentAgent()


class CommandRequest(BaseModel):
    command: str


@router.post("/command")
async def process_command(
    request: CommandRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    try:
        result = await agent.process_command(request.command, user, db)
    except httpx.HTTPError as e:
        raise HTTPException(
            status_code=503,
            detail=f"Ollama not reachable at {settings.OLLAMA_BASE_URL}: {e}",
        )
    return result
