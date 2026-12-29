"""/v2 endpoints. Authorization comes from the bearer token; tenant is never a request parameter."""
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Header, HTTPException, Query, Request, Response
from sqlalchemy.ext.asyncio import AsyncSession

from c2o_common.context import accept_correlation_id, current_correlation_id
from c2o_common.security import Principal, require_roles
from erp import service
from erp.models import SalesOrder
from erp.schemas import (
    CancelIn,
    CustomerOut,
    CustomerSortField,
    DashboardOut,
    InvoiceOut,
    InvoiceSortField,
    LineOut,
    OrderSortField,
    Page,
    ProductOut,
    ProductSortField,
    SalesOrderCreate,
    SalesOrderOut,
    SalesOrderSummary,
    SortOrder,
)

router = APIRouter(prefix="/v2", tags=["v2"])

READ_ROLES = (
    "sales_representative",
    "commercial_manager",
    "finance_analyst",
    "finance_approver",
    "customer_service_representative",
    "executive_viewer",
    "enterprise_administrator",
)
SALES_ROLES = ("sales_representative", "commercial_manager")
APPROVAL_ROLES = ("commercial_manager",)
FINANCE_ROLES = ("finance_analyst", "finance_approver", "commercial_manager", "executive_viewer", "enterprise_administrator")

PageSize = Annotated[int, Query(ge=1, le=100)]
PageNumber = Annotated[int, Query(ge=1, le=10_000)]


async def _session(request: Request):
    async with request.app.state.session_factory() as session:
        yield session


SessionDep = Annotated[AsyncSession, Depends(_session)]


def _correlation() -> str:
    return current_correlation_id() or accept_correlation_id(None)


async def _order_out(session: AsyncSession, order: SalesOrder) -> SalesOrderOut:
    names = await service.customer_name_for(session, order.tenant_id, order.customer_id)
    descriptions = await service.product_descriptions(session, order.tenant_id, {line.product_sku for line in order.lines})
    return SalesOrderOut(
        id=order.id,
        customer_id=order.customer_id,
        customer_name=names,
        customer_po_ref=order.customer_po_ref,
        status=order.status,
        currency=order.currency,
        requested_delivery=order.requested_delivery,
        subtotal_amount=service.money(order.subtotal_amount),
        total_amount=service.money(order.total_amount),
        approved_at=order.approved_at,
        approved_by=order.approved_by,
        cancelled_at=order.cancelled_at,
        cancel_reason=order.cancel_reason,
        created_at=order.created_at,
        lines=[
            LineOut(
                line_no=line.line_no,
                product_sku=line.product_sku,
                description=descriptions.get(line.product_sku, ""),
                uom=line.uom,
                quantity=line.quantity,
                unit_price=str(line.unit_price),
                line_total=service.money(line.line_total),
            )
            for line in order.lines
        ],
    )


def _domain_guard(error: service.DomainError) -> HTTPException:
    return HTTPException(error.status, {"code": error.code, "message": error.message})


# ---------- sales orders ----------

@router.get("/sales-orders", response_model=Page[SalesOrderSummary], summary="List sales orders (paginated, sortable)")
async def list_sales_orders(
    session: SessionDep,
    principal: Annotated[Principal, Depends(require_roles(*READ_ROLES))],
    status: Literal["draft", "confirmed", "processing", "fulfilled", "cancelled"] | None = None,
    customer_id: str | None = Query(default=None, max_length=64),
    q: str | None = Query(default=None, max_length=80),
    sort: OrderSortField = "created_at",
    direction: SortOrder = "desc",
    page: PageNumber = 1,
    page_size: PageSize = 25,
) -> Page[SalesOrderSummary]:
    rows, total = await service.list_orders(
        session, tenant_id=principal.tenant_id, status=status, customer_id=customer_id, search=q,
        sort=sort, direction=direction, page=page, page_size=page_size,
    )
    items = [
        SalesOrderSummary(
            id=order.id, customer_id=order.customer_id, customer_name=name, customer_po_ref=order.customer_po_ref,
            status=order.status, currency=order.currency, requested_delivery=order.requested_delivery,
            total_amount=service.money(order.total_amount), line_count=len(order.lines), created_at=order.created_at,
        )
        for order, name in rows
    ]
    return Page[SalesOrderSummary](items=items, total=total, page=page, page_size=page_size)


@router.post("/sales-orders", status_code=201, response_model=SalesOrderOut, summary="Create a draft order (idempotent on Idempotency-Key)")
async def create_sales_order(
    payload: SalesOrderCreate,
    request: Request,
    response: Response,
    idempotency_key: Annotated[str, Header(alias="Idempotency-Key", min_length=1, max_length=200)],
    principal: Annotated[Principal, Depends(require_roles(*SALES_ROLES))],
) -> SalesOrderOut:
    async with request.app.state.session_factory() as session, session.begin():
        try:
            order, created = await service.create_order(
                session, tenant_id=principal.tenant_id, idempotency_key=idempotency_key,
                correlation_id=_correlation(), data=payload,
            )
        except service.DomainError as error:
            raise _domain_guard(error) from error
        out = await _order_out(session, order)
    response.status_code = 201 if created else 200
    return out


@router.get("/sales-orders/{order_id}", response_model=SalesOrderOut)
async def read_sales_order(order_id: str, session: SessionDep, principal: Annotated[Principal, Depends(require_roles(*READ_ROLES))]) -> SalesOrderOut:
    order = await service.get_order(session, tenant_id=principal.tenant_id, order_id=order_id)
    if order is None:
        raise HTTPException(404, {"code": "order_not_found", "message": "Sales order not found"})
    return await _order_out(session, order)


@router.post("/sales-orders/{order_id}/approve", response_model=SalesOrderOut, summary="Approve a draft order (commercial manager)")
async def approve_sales_order(
    order_id: str, request: Request, principal: Annotated[Principal, Depends(require_roles(*APPROVAL_ROLES))]
) -> SalesOrderOut:
    async with request.app.state.session_factory() as session, session.begin():
        try:
            order = await service.approve_order(
                session, tenant_id=principal.tenant_id, order_id=order_id,
                approver=principal.username or principal.subject, correlation_id=_correlation(),
            )
        except service.DomainError as error:
            raise _domain_guard(error) from error
        return await _order_out(session, order)


@router.post("/sales-orders/{order_id}/cancel", response_model=SalesOrderOut, summary="Cancel a draft or confirmed order")
async def cancel_sales_order(
    order_id: str, payload: CancelIn, request: Request, principal: Annotated[Principal, Depends(require_roles(*SALES_ROLES))]
) -> SalesOrderOut:
    async with request.app.state.session_factory() as session, session.begin():
        try:
            order = await service.cancel_order(
                session, tenant_id=principal.tenant_id, order_id=order_id, reason=payload.reason, correlation_id=_correlation()
            )
        except service.DomainError as error:
            raise _domain_guard(error) from error
        return await _order_out(session, order)


# ---------- masters ----------

@router.get("/customers", response_model=Page[CustomerOut])
async def list_customers(
    session: SessionDep,
    principal: Annotated[Principal, Depends(require_roles(*READ_ROLES))],
    q: str | None = Query(default=None, max_length=80),
    sort: CustomerSortField = "name",
    direction: SortOrder = "asc",
    page: PageNumber = 1,
    page_size: PageSize = 25,
) -> Page[CustomerOut]:
    rows, total = await service.list_customers(session, tenant_id=principal.tenant_id, search=q, sort=sort, direction=direction, page=page, page_size=page_size)
    items = [
        CustomerOut(id=c.id, name=c.name, segment=c.segment, tier=c.tier, region=c.region,
                    credit_limit=service.money(c.credit_limit), payment_terms_days=c.payment_terms_days)
        for c in rows
    ]
    return Page[CustomerOut](items=items, total=total, page=page, page_size=page_size)


@router.get("/customers/{customer_id}", response_model=CustomerOut)
async def read_customer(customer_id: str, session: SessionDep, principal: Annotated[Principal, Depends(require_roles(*READ_ROLES))]) -> CustomerOut:
    c = await service.get_customer(session, tenant_id=principal.tenant_id, customer_id=customer_id)
    if c is None:
        raise HTTPException(404, {"code": "customer_not_found", "message": "Customer not found"})
    return CustomerOut(id=c.id, name=c.name, segment=c.segment, tier=c.tier, region=c.region,
                       credit_limit=service.money(c.credit_limit), payment_terms_days=c.payment_terms_days)


@router.get("/products", response_model=Page[ProductOut])
async def list_products(
    session: SessionDep,
    principal: Annotated[Principal, Depends(require_roles(*READ_ROLES))],
    q: str | None = Query(default=None, max_length=80),
    sort: ProductSortField = "sku",
    direction: SortOrder = "asc",
    page: PageNumber = 1,
    page_size: PageSize = 25,
) -> Page[ProductOut]:
    rows, total = await service.list_products(session, tenant_id=principal.tenant_id, search=q, sort=sort, direction=direction, page=page, page_size=page_size)
    items = [ProductOut(sku=p.sku, description=p.description, uom=p.uom, list_price=service.money(p.list_price), category=p.category) for p in rows]
    return Page[ProductOut](items=items, total=total, page=page, page_size=page_size)


# ---------- finance ----------

@router.get("/invoices", response_model=Page[InvoiceOut])
async def list_invoices(
    session: SessionDep,
    principal: Annotated[Principal, Depends(require_roles(*FINANCE_ROLES))],
    status: Literal["open", "partially_paid", "paid"] | None = None,
    order_id: str | None = Query(default=None, max_length=40),
    sort: InvoiceSortField = "due_date",
    direction: SortOrder = "asc",
    page: PageNumber = 1,
    page_size: PageSize = 25,
) -> Page[InvoiceOut]:
    rows, total = await service.list_invoices(session, tenant_id=principal.tenant_id, status=status, order_id=order_id, sort=sort, direction=direction, page=page, page_size=page_size)
    items = [_invoice_out(i) for i in rows]
    return Page[InvoiceOut](items=items, total=total, page=page, page_size=page_size)


def _invoice_out(invoice) -> InvoiceOut:
    return InvoiceOut(
        id=invoice.id, order_id=invoice.order_id, customer_id=invoice.customer_id,
        amount=service.money(invoice.amount), paid_amount=service.money(invoice.paid_amount),
        outstanding=service.money(invoice.amount - invoice.paid_amount), currency=invoice.currency,
        status=invoice.status, issued_on=invoice.issued_on, due_date=invoice.due_date,
    )


@router.get("/dashboard", response_model=DashboardOut, summary="Executive ERP dashboard aggregates")
async def dashboard(request: Request, principal: Annotated[Principal, Depends(require_roles(*READ_ROLES))]) -> DashboardOut:
    async with request.app.state.session_factory() as session:
        data = await service.dashboard(session, tenant_id=principal.tenant_id, as_of=request.app.state.settings.as_of)
    return DashboardOut(**data)

