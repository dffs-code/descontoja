"""
API Routes — Endpoints FastAPI para ações.

Endpoints:
  POST /pipeline/run — Executa pipeline
  POST /channels — Cria novo canal
"""

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.api.schemas import (
    ChannelCreate,
    ChannelResponse,
    PipelineRunRequest,
    PipelineRunResponse,
)
from app.db.models import Channel
from app.db.session import get_db

router = APIRouter()


# ── Pipeline ───────────────────────────────────────────────────────────────────

@router.post(
    "/pipeline/run",
    response_model=PipelineRunResponse,
    summary="Executar Pipeline",
    description="Executa o pipeline completo de coleta até publicação.",
)
async def run_pipeline(
    request: PipelineRunRequest,
    db: Session = Depends(get_db),
):
    """Executa pipeline de ofertas."""
    try:
        # Importar dentro da função para evitar dependências circulares
        from app.services import get_offer_pipeline
        
        pipeline = get_offer_pipeline(use_db=request.use_db)
        result = await pipeline.run(use_db=request.use_db)

        return PipelineRunResponse(**result)

    except Exception as e:
        raise HTTPException(
            status_code=500,
            detail=f"Erro ao executar pipeline: {str(e)}",
        )


# ── Channels ───────────────────────────────────────────────────────────────────

@router.post(
    "/channels",
    response_model=ChannelResponse,
    summary="Criar Canal",
    description="Cria um novo canal de publicação.",
    status_code=201,
)
async def create_channel(
    channel: ChannelCreate,
    db: Session = Depends(get_db),
):
    """Cria novo channel."""
    # Verificar se nome já existe
    existing = db.query(Channel).filter(Channel.name == channel.name).first()
    if existing:
        raise HTTPException(
            status_code=400,
            detail=f"Canal '{channel.name}' já existe",
        )

    # Criar
    db_channel = Channel(
        name=channel.name,
        channel_type=channel.channel_type,
        telegram_chat_id=channel.telegram_chat_id,
        active=channel.active,
        cooldown_minutes=channel.cooldown_minutes,
    )

    db.add(db_channel)
    db.commit()
    db.refresh(db_channel)

    return db_channel
