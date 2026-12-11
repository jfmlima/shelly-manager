"""
Monitoring and health check API routes.
"""

from datetime import datetime

from litestar import get

from ..presentation.dto.responses import HealthResponse


@get("/health", tags=["Health"], summary="Health Check")
async def health_check() -> HealthResponse:
    """
    Service health check endpoint.

    Returns the current status of the API service including:
    - Service status
    - Current timestamp
    - API version
    - Service name
    """
    return HealthResponse(
        status="healthy",
        timestamp=datetime.now().isoformat(),
        version="1.0.0",
        service="shelly-manager-api",
    )
