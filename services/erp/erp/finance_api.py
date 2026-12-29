"""/v2 finance and procurement endpoints. Authorization comes from the bearer token only.

Roles: finance_analyst records payments, requests refunds and posts goods receipts; finance_approver decides refunds and
requisitions; commercial_manager raises requisitions; enterprise_administrator manages suppliers and reads everything.
"""
from datetime import date
from decimal import Decimal
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Header, HTTPException, Query, Request
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import func, select

from c2o_common.context import accept_correlation_id, current_correlation_id
from c2o_common.security import Principal, require_roles
from erp import finance
from erp.finance_models import Payment, PurchaseOrder, PurchaseOrderLine, RefundRequest, Requisition, Supplier
from erp.service import DomainError

router = APIRouter(prefix="/v2", tags=["v2"])
READ_ROLES = ("finance_analyst", "finance_approver", "commercial_manager", "executive_viewer", "enterprise_administrator")
FINANCE_OPS = ("finance_analyst",)
APPROVERS = ("finance_approver",)
REQUISITION_ROLES = ("commercial_manager", "finance_analyst")
ADMIN_ROLES = ("enterprise_administrator", "finance_analyst")
PageNumber = Annotated[int, Query(ge=1, le=10_000)]
PageSize = Annotated[int, Query(ge=1, le=100)]


class PaymentIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    amount: Decimal = Field(gt=0, max_digits=14, decimal_places=2)
    received_on: date
    method: Literal["bank_transfer", "card", "check", "cash"]
    reference: str | None = Field(default=None, max_length=120)


class RefundIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    invoice_id: str = Field(min_length=3, max_length=40)
    amount: Decimal = Field(gt=0, max_digits=14, decimal_places=2)
    reason: str = Field(min_length=10, max_length=500)


class DecisionIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    approve: bool
    note: str | None = Field(default=None, max_length=300)


class SupplierIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: str = Field(min_length=3, max_length=160)
    email: str = Field(min_length=5, max_length=160, pattern=r"^[^@\s]+@[^@\s]+$")
    payment_terms_days: int = Field(ge=0, le=120)


class RequisitionLineIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    product_sku: str = Field(min_length=2, max_length=64)
    quantity: int = Field(gt=0, le=1_000_000)
    estimated_unit_cost: Decimal = Field(gt=0, max_digits=14, decimal_places=4)


class RequisitionIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    department: str = Field(min_length=2, max_length=80)
    lines: list[RequisitionLineIn] = Field(min_length=1, max_length=50)


class PurchaseOrderIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    supplier_id: str = Field(min_length=3, max_length=40)


class ReceiptLineIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    line_no: int = Field(ge=1, le=999)
    quantity: int = Field(gt=0, le=1_000_000)


class ReceiptIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    received_on: date
    lines: list[ReceiptLineIn] = Field(min_length=1, max_length=50)


class SupplierInvoiceIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    supplier_reference: str = Field(min_length=3, max_length=80)
    amount: Decimal = Field(gt=0, max_digits=14, decimal_places=2)
    issued_on: date


def _actor(principal: Principal) -> str:
    return principal.username or principal.subject


def _correlation() -> str:
    return current_correlation_id() or accept_correlation_id(None)


def _fail(error: DomainError) -> HTTPException:
    return HTTPException(error.status, {"code": error.code, "message": error.message})


async def _write(request: Request, action):
    async with request.app.state.session_factory() as session, session.begin():
        try:
            return await action(session)
        except DomainError as error:
            raise _fail(error) from error


def _refund_out(row: RefundRequest) -> dict:
    return {"id": row.id, "invoice_id": row.invoice_id, "customer_id": row.customer_id, "amount": str(row.amount), "reason": row.reason,
            "status": row.status, "requested_by": row.requested_by, "decided_by": row.decided_by, "decided_at": row.decided_at,
            "decision_note": row.decision_note, "paid_at": row.paid_at}


@router.post("/invoices/{invoice_id}/payments", status_code=201, summary="Record a payment against an invoice (idempotent)")
async def record_payment(invoice_id: str, payload: PaymentIn, request: Request,
                         principal: Annotated[Principal, Depends(require_roles(*FINANCE_OPS))],
                         idempotency_key: Annotated[str, Header(alias="Idempotency-Key", min_length=4, max_length=200)]) -> dict:
    async def action(session):
        row = await finance.record_payment(session, tenant_id=principal.tenant_id, invoice_id=invoice_id, amount=payload.amount,
                                           received_on=payload.received_on, method=payload.method, reference=payload.reference,
                                           idempotency_key=idempotency_key, actor=_actor(principal))
        return {"id": row.id, "invoice_id": row.invoice_id, "amount": str(row.amount), "received_on": row.received_on, "method": row.method}
    return await _write(request, action)


@router.get("/invoices/{invoice_id}/balance", summary="Open balance: amount less payments, refunds paid and credit notes")
async def invoice_balance(invoice_id: str, request: Request, principal: Annotated[Principal, Depends(require_roles(*READ_ROLES))]) -> dict:
    async with request.app.state.session_factory() as session:
        try:
            invoice = await finance._invoice(session, principal.tenant_id, invoice_id)
        except DomainError as error:
            raise _fail(error) from error
        open_balance = await finance.balance(session, principal.tenant_id, invoice)
        return {"invoice_id": invoice.id, "amount": str(invoice.amount), "paid_amount": str(invoice.paid_amount),
                "credited": str(await finance.credited(session, principal.tenant_id, invoice.id)), "open_balance": str(open_balance),
                "status": invoice.status}


@router.get("/payments", summary="Payments recorded")
async def list_payments(request: Request, principal: Annotated[Principal, Depends(require_roles(*READ_ROLES))],
                        page: PageNumber = 1, page_size: PageSize = 25) -> dict:
    async with request.app.state.session_factory() as session:
        total = await session.scalar(select(func.count()).select_from(Payment).where(Payment.tenant_id == principal.tenant_id))
        rows = (await session.execute(select(Payment).where(Payment.tenant_id == principal.tenant_id).order_by(Payment.id)
                                      .offset((page - 1) * page_size).limit(page_size))).scalars().all()
        return {"items": [{"id": r.id, "invoice_id": r.invoice_id, "amount": str(r.amount), "received_on": r.received_on, "method": r.method,
                           "reference": r.reference} for r in rows], "total": int(total or 0), "page": page, "page_size": page_size}


@router.post("/refunds", status_code=201, summary="Request a refund from cash received on an invoice")
async def request_refund(payload: RefundIn, request: Request, principal: Annotated[Principal, Depends(require_roles(*FINANCE_OPS))]) -> dict:
    async def action(session):
        return _refund_out(await finance.request_refund(session, tenant_id=principal.tenant_id, invoice_id=payload.invoice_id,
                                                        amount=payload.amount, reason=payload.reason, actor=_actor(principal)))
    return await _write(request, action)


@router.get("/refunds", summary="Refund requests and their approval state")
async def list_refunds(request: Request, principal: Annotated[Principal, Depends(require_roles(*READ_ROLES))],
                       status: Literal["requested", "approved", "rejected", "paid"] | None = None, page: PageNumber = 1, page_size: PageSize = 25) -> dict:
    async with request.app.state.session_factory() as session:
        conditions = [RefundRequest.tenant_id == principal.tenant_id]
        if status:
            conditions.append(RefundRequest.status == status)
        total = await session.scalar(select(func.count()).select_from(RefundRequest).where(*conditions))
        rows = (await session.execute(select(RefundRequest).where(*conditions).order_by(RefundRequest.id)
                                      .offset((page - 1) * page_size).limit(page_size))).scalars().all()
        return {"items": [_refund_out(r) for r in rows], "total": int(total or 0), "page": page, "page_size": page_size}


@router.get("/refunds/{refund_id}", summary="Refund approval verification: status, requester and approver")
async def read_refund(refund_id: str, request: Request, principal: Annotated[Principal, Depends(require_roles(*READ_ROLES))]) -> dict:
    async with request.app.state.session_factory() as session:
        row = (await session.execute(select(RefundRequest).where(RefundRequest.tenant_id == principal.tenant_id,
                                                                 RefundRequest.id == refund_id))).scalar_one_or_none()
        if row is None:
            raise HTTPException(404, {"code": "refund_not_found", "message": "Refund request not found"})
        return _refund_out(row)


@router.post("/refunds/{refund_id}/decision", summary="Approve or reject a refund (not the requester)")
async def decide_refund(refund_id: str, payload: DecisionIn, request: Request, principal: Annotated[Principal, Depends(require_roles(*APPROVERS))]) -> dict:
    async def action(session):
        return _refund_out(await finance.decide_refund(session, tenant_id=principal.tenant_id, refund_id=refund_id, approve=payload.approve,
                                                       note=payload.note, actor=_actor(principal)))
    return await _write(request, action)


@router.post("/refunds/{refund_id}/paid", summary="Record that an approved refund was paid out")
async def pay_refund(refund_id: str, request: Request, principal: Annotated[Principal, Depends(require_roles(*FINANCE_OPS))]) -> dict:
    async def action(session):
        return _refund_out(await finance.mark_refund_paid(session, tenant_id=principal.tenant_id, refund_id=refund_id))
    return await _write(request, action)


@router.get("/reports/ar-aging", summary="Accounts receivable aging as of a date")
async def ar_aging(request: Request, principal: Annotated[Principal, Depends(require_roles(*READ_ROLES))], as_of: date | None = None) -> dict:
    async with request.app.state.session_factory() as session:
        return await finance.ar_aging(session, tenant_id=principal.tenant_id, as_of=as_of or request.app.state.settings.as_of)


@router.get("/suppliers", summary="Suppliers")
async def list_suppliers(request: Request, principal: Annotated[Principal, Depends(require_roles(*READ_ROLES))]) -> dict:
    async with request.app.state.session_factory() as session:
        rows = (await session.execute(select(Supplier).where(Supplier.tenant_id == principal.tenant_id).order_by(Supplier.id))).scalars().all()
        return {"items": [{"id": s.id, "name": s.name, "email": s.email, "payment_terms_days": s.payment_terms_days, "active": s.active} for s in rows]}


@router.post("/suppliers", status_code=201, summary="Add a supplier")
async def create_supplier(payload: SupplierIn, request: Request, principal: Annotated[Principal, Depends(require_roles(*ADMIN_ROLES))]) -> dict:
    async def action(session):
        s = await finance.create_supplier(session, tenant_id=principal.tenant_id, name=payload.name, email=payload.email,
                                          payment_terms_days=payload.payment_terms_days)
        return {"id": s.id, "name": s.name, "email": s.email, "payment_terms_days": s.payment_terms_days, "active": s.active}
    return await _write(request, action)


@router.post("/requisitions", status_code=201, summary="Raise a purchase requisition (draft)")
async def create_requisition(payload: RequisitionIn, request: Request, principal: Annotated[Principal, Depends(require_roles(*REQUISITION_ROLES))]) -> dict:
    async def action(session):
        lines = [line.model_dump() for line in payload.lines]
        row = await finance.create_requisition(session, tenant_id=principal.tenant_id, department=payload.department, lines=lines, actor=_actor(principal))
        return {"id": row.id, "department": row.department, "status": row.status, "requested_by": row.requested_by}
    return await _write(request, action)


@router.post("/requisitions/{requisition_id}/submit", summary="Submit a draft requisition for approval (requester)")
async def submit_requisition(requisition_id: str, request: Request, principal: Annotated[Principal, Depends(require_roles(*REQUISITION_ROLES))]) -> dict:
    async def action(session):
        row = await finance.submit_requisition(session, tenant_id=principal.tenant_id, requisition_id=requisition_id, actor=_actor(principal))
        return {"id": row.id, "status": row.status}
    return await _write(request, action)


@router.post("/requisitions/{requisition_id}/decision", summary="Approve or reject a submitted requisition")
async def decide_requisition(requisition_id: str, payload: DecisionIn, request: Request, principal: Annotated[Principal, Depends(require_roles(*APPROVERS))]) -> dict:
    async def action(session):
        row = await finance.decide_requisition(session, tenant_id=principal.tenant_id, requisition_id=requisition_id, approve=payload.approve,
                                               note=payload.note, actor=_actor(principal))
        return {"id": row.id, "status": row.status, "decided_by": row.decided_by}
    return await _write(request, action)


@router.get("/requisitions", summary="Requisitions")
async def list_requisitions(request: Request, principal: Annotated[Principal, Depends(require_roles(*READ_ROLES))]) -> dict:
    async with request.app.state.session_factory() as session:
        rows = (await session.execute(select(Requisition).where(Requisition.tenant_id == principal.tenant_id).order_by(Requisition.id))).scalars().all()
        return {"items": [{"id": r.id, "department": r.department, "status": r.status, "requested_by": r.requested_by,
                           "decided_by": r.decided_by, "purchase_order_id": r.purchase_order_id} for r in rows]}


@router.post("/requisitions/{requisition_id}/purchase-order", status_code=201, summary="Convert an approved requisition into a purchase order")
async def requisition_to_po(requisition_id: str, payload: PurchaseOrderIn, request: Request, principal: Annotated[Principal, Depends(require_roles(*FINANCE_OPS))]) -> dict:
    async def action(session):
        order = await finance.create_purchase_order(session, tenant_id=principal.tenant_id, requisition_id=requisition_id,
                                                    supplier_id=payload.supplier_id, actor=_actor(principal))
        return {"id": order.id, "supplier_id": order.supplier_id, "status": order.status, "total": str(order.total)}
    return await _write(request, action)


@router.get("/purchase-orders", summary="Purchase orders")
async def list_purchase_orders(request: Request, principal: Annotated[Principal, Depends(require_roles(*READ_ROLES))]) -> dict:
    async with request.app.state.session_factory() as session:
        rows = (await session.execute(select(PurchaseOrder).where(PurchaseOrder.tenant_id == principal.tenant_id).order_by(PurchaseOrder.id))).scalars().all()
        return {"items": [{"id": o.id, "supplier_id": o.supplier_id, "status": o.status, "total": str(o.total)} for o in rows]}


@router.get("/purchase-orders/{po_id}", summary="One purchase order with its lines and receipts")
async def read_purchase_order(po_id: str, request: Request, principal: Annotated[Principal, Depends(require_roles(*READ_ROLES))]) -> dict:
    async with request.app.state.session_factory() as session:
        order = (await session.execute(select(PurchaseOrder).where(PurchaseOrder.tenant_id == principal.tenant_id, PurchaseOrder.id == po_id))).scalar_one_or_none()
        if order is None:
            raise HTTPException(404, {"code": "purchase_order_not_found", "message": "Purchase order not found"})
        lines = (await session.execute(select(PurchaseOrderLine).where(PurchaseOrderLine.purchase_order_id == po_id)
                                       .order_by(PurchaseOrderLine.line_no))).scalars().all()
        return {"id": order.id, "supplier_id": order.supplier_id, "status": order.status, "total": str(order.total),
                "lines": [{"line_no": l.line_no, "product_sku": l.product_sku, "quantity": l.quantity, "unit_cost": str(l.unit_cost),
                           "received_quantity": l.received_quantity} for l in lines]}


@router.post("/purchase-orders/{po_id}/receipts", status_code=201, summary="Post a goods receipt against purchase order lines")
async def post_receipt(po_id: str, payload: ReceiptIn, request: Request, principal: Annotated[Principal, Depends(require_roles(*FINANCE_OPS))]) -> dict:
    async def action(session):
        receipt = await finance.post_goods_receipt(session, tenant_id=principal.tenant_id, po_id=po_id,
                                                   lines=[line.model_dump() for line in payload.lines], received_on=payload.received_on,
                                                   actor=_actor(principal))
        return {"id": receipt.id, "purchase_order_id": receipt.purchase_order_id, "received_on": receipt.received_on}
    return await _write(request, action)


@router.post("/purchase-orders/{po_id}/supplier-invoices", status_code=201, summary="Record a supplier invoice (not above the value received)")
async def record_supplier_invoice(po_id: str, payload: SupplierInvoiceIn, request: Request, principal: Annotated[Principal, Depends(require_roles(*FINANCE_OPS))]) -> dict:
    async def action(session):
        row = await finance.record_supplier_invoice(session, tenant_id=principal.tenant_id, po_id=po_id, supplier_reference=payload.supplier_reference,
                                                    amount=payload.amount, issued_on=payload.issued_on, actor=_actor(principal))
        return {"id": row.id, "purchase_order_id": row.purchase_order_id, "amount": str(row.amount), "due_date": row.due_date,
                "supplier_reference": row.supplier_reference}
    return await _write(request, action)
