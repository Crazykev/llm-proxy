from __future__ import annotations


class ProxyError(Exception):
    def __init__(
        self,
        message: str,
        *,
        status_code: int = 500,
        error_type: str = "server_error",
        code: str | None = None,
        param: str | None = None,
    ) -> None:
        super().__init__(message)
        self.message = message
        self.status_code = status_code
        self.error_type = error_type
        self.code = code
        self.param = param


class AuthenticationError(ProxyError):
    def __init__(self, message: str = "Invalid authentication credentials") -> None:
        super().__init__(message, status_code=401, error_type="authentication_error", code="invalid_api_key")


class InvalidRequestError(ProxyError):
    def __init__(self, message: str, *, param: str | None = None, code: str | None = None) -> None:
        super().__init__(message, status_code=400, error_type="invalid_request_error", code=code, param=param)


class RateLimitError(ProxyError):
    def __init__(self, message: str = "Rate limit exceeded") -> None:
        super().__init__(message, status_code=429, error_type="rate_limit_error", code="rate_limit_exceeded")

