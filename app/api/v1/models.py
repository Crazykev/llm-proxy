from __future__ import annotations

from fastapi import APIRouter, Depends

from app.config import Settings, get_settings
from app.core.auth import require_bearer_token


router = APIRouter()


@router.get("/models")
def list_models(
    _: str = Depends(require_bearer_token),
    settings: Settings = Depends(get_settings),
):
    aliases = settings.get_model_aliases()
    models = sorted(set(list(aliases.keys()) + list(aliases.values())))
    return {
        "object": "list",
        "data": [{"id": m, "object": "model", "owned_by": "llm-proxy"} for m in models],
    }

