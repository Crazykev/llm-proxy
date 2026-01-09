from __future__ import annotations

import secrets

from fastapi import Depends
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from app.config import Settings, get_settings
from app.core.exceptions import AuthenticationError


bearer_scheme = HTTPBearer(auto_error=False)


def require_bearer_token(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    settings: Settings = Depends(get_settings),
) -> str:
    keys = settings.get_api_keys()
    if not keys:
        raise AuthenticationError("LLM proxy is not configured with any API keys")

    token = credentials.credentials if credentials else ""
    if not token:
        raise AuthenticationError()

    for allowed in keys:
        if secrets.compare_digest(token, allowed):
            return token

    raise AuthenticationError()

