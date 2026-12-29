"""/v1 compatibility routes for the portal, which sends a legacy role name with each search.

The legacy role names map to sets of realm roles. The caller must hold at least one realm role in the set,
so a token cannot ask for a role it does not carry. Search results and the document list are then filtered
by the mapped set, which reproduces the legacy visibility rules (see seed.GOLDEN).
"""
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy.ext.asyncio import AsyncSession

from c2o_common.security import Principal, require_roles
from knowledge import service
from knowledge.api import SEARCH_ROLES, _session
from knowledge.models import Document

router = APIRouter(prefix="/v1", tags=["legacy-v1"])
SessionDep = Annotated[AsyncSession, Depends(_session)]
LEGACY_ROLE_SETS = {
    "customer_service": frozenset({"customer_service_representative"}),
    "commercial_manager": frozenset({"commercial_manager"}),
    "operations": frozenset({"warehouse_operator", "warehouse_manager", "transportation_planner"}),
}


class LegacySearchIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    query: str = Field(min_length=2, max_length=1000)
    role: Literal["customer_service", "commercial_manager", "operations"]


def _mapped(principal: Principal, legacy_role: str) -> frozenset[str]:
    mapped = LEGACY_ROLE_SETS[legacy_role]
    if not frozenset(principal.roles) & mapped:
        raise HTTPException(403, "Your token does not carry a role for this search")
    return mapped


@router.get("/documents")
async def legacy_documents(session: SessionDep, principal: Annotated[Principal, Depends(require_roles(*SEARCH_ROLES))],
                           role: Literal["customer_service", "commercial_manager", "operations"]) -> list[dict]:
    mapped = _mapped(principal, role)
    rows, _ = await service.list_documents(session, tenant_id=principal.tenant_id, roles=mapped, curator=False, kind=None,
                                           status=None, q=None, page=1, page_size=100)
    return [{"id": d.id, "title": d.title, "version": d.version} for d in rows]


@router.post("/search")
async def legacy_search(payload: LegacySearchIn, request: Request, principal: Annotated[Principal, Depends(require_roles(*SEARCH_ROLES))]) -> dict:
    mapped = _mapped(principal, payload.role)
    async with request.app.state.session_factory() as session, session.begin():
        hits = await service.search(session, tenant_id=principal.tenant_id, roles=mapped, actor=principal.username or principal.subject,
                                    query=payload.query, top_k=5)
        results = []
        for hit in hits:
            document = await session.get(Document, hit["document_id"])
            results.append({"document_id": hit["document_id"], "title": hit["title"], "version": hit["version"],
                            "excerpt": document.content, "score": hit["score"], "citation": hit["citation"]})
    return {"retrieval_type": service.SEARCH_METHOD, "results": results}
