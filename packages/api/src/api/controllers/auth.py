"""
Auth API routes for the optional shared auth token.
"""

from core.settings import settings
from litestar import Router, get

from ..guards.auth import require_auth
from ..presentation.dto.responses import AuthConfigResponse, TokenVerificationResponse


@get("/config", tags=["Auth"], summary="Auth Configuration")
async def get_auth_config() -> AuthConfigResponse:
    """
    Whether the API currently requires authentication.

    Always public, since the Web UI needs to know whether to show the
    login page before it has (or needs) a token of its own.

    """
    return AuthConfigResponse(enabled=bool(settings.auth_token))


@get("/verify", tags=["Auth"], summary="Verify Token", guards=[require_auth])
async def verify_token() -> TokenVerificationResponse:
    """
    Confirm a bearer token is valid.

    Only reached if the guard already accepted the Authorization header;
    a missing/invalid token never reaches this handler.

    """
    return TokenVerificationResponse(valid=True)


auth_router = Router(path="/auth", route_handlers=[get_auth_config, verify_token])
