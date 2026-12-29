"""Sales order endpoints. Authorization comes from the bearer token; tenant is never a parameter."""
from typing import Annotated

from fastapi import APIRouter, Depends, Header, HTTPException, Request, Response
from sqlalchemy.ext.asyncio import AsyncSession

from c2o_common.context import accept_correlation_id, current_correlation_id
from c2o_common.security import Principal, require_roles
from erp.schemas import SalesOrderCreate, SalesOrderOut
from erp.service import create_sales_order, get_sales_order, money
from erp.models import SalesOrder

router = APIRouter(prefix="/v2/sales-orders", tags=["sales-orders"])

SALES_ROLES = ("sales_representative", "commercial_manager")
READ_ROLES = ("sales_representative", "commercial_manager", "finance_analyst", "executive_viewer")


def _to_out(order: SalesOrder) -> SalesOrderOut:
    return SalesOrderOut(
        id=order.id,
        customer_id=order.customer_id,
        product_sku=order.product_sku,
        quantity=order.quantity,
        unit_price=str(order.unit_price),
        total_amount=money(order.total_amount),
        currency=order.currency,
        status=order.status,
        created_at=order.created_at,
    )


async def _session(request: Request):
    async with request.app.state.session_factory() as session:
        yield session


SessionDep = Annotated[AsyncSession, Depends(_session)]


@router.post(
    "",
    status_code=201,
    response_model=SalesOrderOut,
    summary="Create a draft sales order (idempotent on Idempotency-Key)",
    responses={200: {"description": "Repeated Idempotency-Key: original order returned"}},
)
async def create(
    payload: SalesOrderCreate,
    request: Request,
    response: Response,
    idempotency_key: Annotated[str, Header(alias="Idempotency-Key", min_length=1, max_length=200)],
    principal: Annotated[Principal, Depends(require_roles(*SALES_ROLES))],
) -> SalesOrderOut:
    correlation = current_correlation_id() or accept_correlation_id(None)
    async with request.app.state.session_factory() as session, session.begin():
        order, created = await create_sales_order(
            session,
            tenant_id=principal.tenant_id,
            idempotency_key=idempotency_key,
            correlation_id=correlation,
            data=payload,
        )
    response.status_code = 201 if created else 200
    return _to_out(order)


@router.get("/{order_id}", response_model=SalesOrderOut, summary="Read a sales order in the caller's tenant")
async def read(
    order_id: str,
    session: SessionDep,
    principal: Annotated[Principal, Depends(require_roles(*READ_ROLES))],
) -> SalesOrderOut:
    order = await get_sales_order(session, tenant_id=principal.tenant_id, order_id=order_id)
    if order is None:
        raise HTTPException(404, "Sales order not found")
    return _to_out(order)
