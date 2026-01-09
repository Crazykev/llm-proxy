from __future__ import annotations

from fastapi import APIRouter

from app.api.v1 import chat, models, responses


router = APIRouter(prefix="/v1")
router.include_router(chat.router, tags=["chat"])
router.include_router(responses.router, tags=["responses"])
router.include_router(models.router, tags=["models"])

