"""/v2 quotations, price agreements, fulfilment, backorders, invoice creation and approval, and financial history."""
from datetime import date
from decimal import Decimal
from typing import Annotated, Any

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from pydantic import BaseModel, ConfigDict, Field

from c2o_common.context import accept_correlation_id, current_correlation_id
from c2o_common.security import Principal, require_roles
from erp import commerce
from erp.commerce_models import PriceAgreement, Quotation
from erp.schemas import LineIn
from erp.service import DomainError, money

router = APIRouter(prefix="/v2", tags=["v2"])
READ_ROLES = ("sales_representative", "commercial_manager", "finance_analyst", "finance_approver", "executive_viewer", "enterprise_administrator")
SALES_ROLES = ("sales_representative", "commercial_manager")
PRICING_ROLES = ("commercial_manager",)
INVOICE_CREATE_ROLES = ("finance_analyst",)
INVOICE_APPROVE_ROLES = ("finance_approver",)


class PriceAgreementIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    customer_id: str = Field(min_length=3, max_length=64)
    product_sku: str = Field(min_length=2, max_length=64)
    unit_price: Decimal = Field(gt=0, max_digits=12, decimal_places=4)
    valid_from: date
    valid_until: date | None = None


class QuotationIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    customer_id: str = Field(min_length=3, max_length=64)
    customer_po_ref: str | None = Field(default=None, max_length=64)
    requested_delivery: date | None = None
    valid_until: date
    lines: list[LineIn] = Field(min_length=1, max_length=50)


class FulfilmentLineIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    line_no: int = Field(ge=1, le=999)
    shipped_quantity: int = Field(ge=0, le=1_000_000)


class FulfilmentIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    lines: list[FulfilmentLineIn] = Field(min_length=1, max_length=50)


class InvoiceIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    order_id: str = Field(min_length=3, max_length=40)
    amount: Decimal | None = Field(default=None, gt=0, max_digits=14, decimal_places=2)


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


async def _read(request: Request, action):
    async with request.app.state.session_factory() as session:
        try:
            return await action(session)
        except DomainError as error:
            raise _fail(error) from error


def _price_agreement_out(row: PriceAgreement) -> dict[str, Any]:
    return {"id": row.id, "customer_id": row.customer_id, "product_sku": row.product_sku, "unit_price": str(row.unit_price),
            "valid_from": row.valid_from, "valid_until": row.valid_until, "created_by": row.created_by}


def _quotation_out(quote: Quotation) -> dict[str, Any]:
    return {
        "id": quote.id, "customer_id": quote.customer_id, "customer_po_ref": quote.customer_po_ref, "status": quote.status,
        "valid_until": quote.valid_until, "requested_delivery": quote.requested_delivery, "currency": "USD",
        "subtotal": money(quote.subtotal_amount), "total": money(quote.total_amount), "created_by": quote.created_by,
        "converted_order_id": quote.converted_order_id,
        "lines": [{"line_no": l.line_no, "product_sku": l.product_sku, "uom": l.uom, "quantity": l.quantity,
                   "list_unit_price": str(l.list_unit_price), "unit_price": str(l.unit_price),
                   "discount_percent": str(l.discount_percent), "line_total": money(l.line_total)} for l in quote.lines],
    }


def _invoice_out(invoice) -> dict[str, Any]:
    return {"id": invoice.id, "order_id": invoice.order_id, "customer_id": invoice.customer_id, "status": invoice.status,
            "amount": money(invoice.amount), "paid_amount": money(invoice.paid_amount), "issued_on": invoice.issued_on,
            "due_date": invoice.due_date, "created_by": invoice.created_by, "approved_by": invoice.approved_by}


@router.post("/price-agreements", status_code=201, summary="Set a customer-specific unit price for a SKU over a date range")
async def create_price_agreement(payload: PriceAgreementIn, request: Request, principal: Annotated[Principal, Depends(require_roles(*PRICING_ROLES))]) -> dict:
    async def action(session):
        row = await commerce.create_price_agreement(session, tenant_id=principal.tenant_id, customer_id=payload.customer_id,
                                                    product_sku=payload.product_sku, unit_price=payload.unit_price,
                                                    valid_from=payload.valid_from, valid_until=payload.valid_until,
                                                    actor=principal.username or principal.subject)
        return _price_agreement_out(row)
    return await _write(request, action)


@router.get("/price-agreements", summary="Customer price agreements")
async def list_price_agreements(request: Request, principal: Annotated[Principal, Depends(require_roles(*READ_ROLES))],
                                customer_id: str | None = Query(default=None, max_length=64)) -> dict:
    async def action(session):
        rows = await commerce.list_price_agreements(session, tenant_id=principal.tenant_id, customer_id=customer_id)
        return {"items": [_price_agreement_out(r) for r in rows]}
    return await _read(request, action)


@router.post("/quotations", status_code=201, summary="Create a priced quotation for a customer (draft)")
async def create_quotation(payload: QuotationIn, request: Request, principal: Annotated[Principal, Depends(require_roles(*SALES_ROLES))]) -> dict:
    async def action(session):
        quote = await commerce.create_quotation(session, tenant_id=principal.tenant_id, customer_id=payload.customer_id, lines=payload.lines,
                                                valid_until=payload.valid_until, customer_po_ref=payload.customer_po_ref,
                                                requested_delivery=payload.requested_delivery,
                                                actor=principal.username or principal.subject, correlation_id=_correlation())
        return _quotation_out(quote)
    return await _write(request, action)


@router.get("/quotations", summary="Quotations, newest first")
async def list_quotations(request: Request, principal: Annotated[Principal, Depends(require_roles(*READ_ROLES))],
                          customer_id: str | None = Query(default=None, max_length=64),
                          status: str | None = Query(default=None, max_length=20)) -> dict:
    async def action(session):
        rows = await commerce.list_quotations(session, tenant_id=principal.tenant_id, customer_id=customer_id, status=status)
        return {"items": [_quotation_out(q) for q in rows]}
    return await _read(request, action)


@router.get("/quotations/{quotation_id}", summary="One quotation with its priced lines")
async def get_quotation(quotation_id: str, request: Request, principal: Annotated[Principal, Depends(require_roles(*READ_ROLES))]) -> dict:
    async def action(session):
        return _quotation_out(await commerce.get_quotation(session, tenant_id=principal.tenant_id, quotation_id=quotation_id))
    return await _read(request, action)


@router.post("/quotations/{quotation_id}/send", summary="Mark a draft quotation as sent to the customer")
async def send_quotation(quotation_id: str, request: Request, principal: Annotated[Principal, Depends(require_roles(*SALES_ROLES))]) -> dict:
    async def action(session):
        quote = await commerce.send_quotation(session, tenant_id=principal.tenant_id, quotation_id=quotation_id, correlation_id=_correlation())
        return _quotation_out(quote)
    return await _write(request, action)


@router.post("/quotations/{quotation_id}/accept", summary="Record the customer's acceptance of a sent quotation")
async def accept_quotation(quotation_id: str, request: Request, principal: Annotated[Principal, Depends(require_roles(*SALES_ROLES))]) -> dict:
    async def action(session):
        quote = await commerce.accept_quotation(session, tenant_id=principal.tenant_id, quotation_id=quotation_id, correlation_id=_correlation())
        return _quotation_out(quote)
    return await _write(request, action)


@router.post("/quotations/{quotation_id}/reject", summary="Record that the customer declined a quotation")
async def reject_quotation(quotation_id: str, request: Request, principal: Annotated[Principal, Depends(require_roles(*SALES_ROLES))]) -> dict:
    async def action(session):
        quote = await commerce.reject_quotation(session, tenant_id=principal.tenant_id, quotation_id=quotation_id, correlation_id=_correlation())
        return _quotation_out(quote)
    return await _write(request, action)


@router.post("/quotations/{quotation_id}/convert", status_code=201, summary="Convert an accepted quotation into a draft sales order")
async def convert_quotation(quotation_id: str, request: Request, principal: Annotated[Principal, Depends(require_roles(*SALES_ROLES))]) -> dict:
    async def action(session):
        order = await commerce.convert_quotation(session, tenant_id=principal.tenant_id, quotation_id=quotation_id,
                                                 actor=principal.username or principal.subject, correlation_id=_correlation())
        return {"quotation_id": quotation_id, "order_id": order.id, "order_status": order.status, "total": money(order.total_amount)}
    return await _write(request, action)


@router.post("/sales-orders/{order_id}/fulfilment", summary="Record cumulative shipped quantities per order line")
async def record_fulfilment(order_id: str, payload: FulfilmentIn, request: Request, principal: Annotated[Principal, Depends(require_roles(*SALES_ROLES))]) -> dict:
    numbers = [l.line_no for l in payload.lines]
    if len(set(numbers)) != len(numbers):
        raise HTTPException(422, {"code": "duplicate_line", "message": "Each order line may appear once per update"})

    async def action(session):
        order = await commerce.record_fulfilment(session, tenant_id=principal.tenant_id, order_id=order_id,
                                                 shipped={l.line_no: l.shipped_quantity for l in payload.lines},
                                                 actor=principal.username or principal.subject, correlation_id=_correlation())
        return {"id": order.id, "status": order.status,
                "lines": [{"line_no": l.line_no, "quantity": l.quantity, "shipped_quantity": l.shipped_quantity,
                           "backordered_quantity": l.quantity - l.shipped_quantity} for l in order.lines]}
    return await _write(request, action)


@router.get("/backorders", summary="Order lines not yet fully shipped, with the backordered quantity and value")
async def list_backorders(request: Request, principal: Annotated[Principal, Depends(require_roles(*READ_ROLES))]) -> dict:
    async def action(session):
        return {"items": await commerce.backorders(session, tenant_id=principal.tenant_id)}
    return await _read(request, action)


@router.post("/invoices", status_code=201, summary="Create an invoice for shipped value (pending approval)")
async def create_invoice(payload: InvoiceIn, request: Request, principal: Annotated[Principal, Depends(require_roles(*INVOICE_CREATE_ROLES))]) -> dict:
    async def action(session):
        invoice = await commerce.create_invoice(session, tenant_id=principal.tenant_id, order_id=payload.order_id, amount=payload.amount,
                                                actor=principal.username or principal.subject, correlation_id=_correlation())
        return _invoice_out(invoice)
    return await _write(request, action)


@router.post("/invoices/{invoice_id}/approve", summary="Approve a pending invoice (not by its creator)")
async def approve_invoice(invoice_id: str, request: Request, principal: Annotated[Principal, Depends(require_roles(*INVOICE_APPROVE_ROLES))]) -> dict:
    async def action(session):
        invoice = await commerce.approve_invoice(session, tenant_id=principal.tenant_id, invoice_id=invoice_id,
                                                 approver=principal.username or principal.subject, correlation_id=_correlation())
        return _invoice_out(invoice)
    return await _write(request, action)


@router.get("/customers/{customer_id}/financial-history", summary="Customer financial history: invoices, cash, credits, refunds, open balance")
async def financial_history(customer_id: str, request: Request, principal: Annotated[Principal, Depends(require_roles(*READ_ROLES))]) -> dict:
    async def action(session):
        return await commerce.customer_financial_history(session, tenant_id=principal.tenant_id, customer_id=customer_id)
    return await _read(request, action)
