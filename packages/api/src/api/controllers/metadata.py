"""
Metadata API routes describing what the API itself accepts.
"""

from core.domain.entities.config_snapshot import (
    CONFIGURABLE_COMPONENT_TYPES,
    EXPORTABLE_COMPONENT_TYPES,
    NETWORK_TYPES,
)
from litestar import Router, get

from ..presentation.dto.responses import ComponentTypesResponse


@get("/component-types", tags=["Metadata"], summary="List Component Type Vocabulary")
async def list_component_types() -> ComponentTypesResponse:
    """
    List the component types the configuration endpoints accept.

    The same sets the bulk export and bulk apply validators enforce.

    Each list is sorted.
    """
    return ComponentTypesResponse(
        exportable=sorted(EXPORTABLE_COMPONENT_TYPES),
        configurable=sorted(CONFIGURABLE_COMPONENT_TYPES),
        network=sorted(NETWORK_TYPES),
    )


metadata_router = Router(
    path="/metadata",
    route_handlers=[list_component_types],
)
