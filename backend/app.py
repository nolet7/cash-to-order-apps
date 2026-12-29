"""Original multi-service order-to-cash application lab.

One FastAPI application is instantiated per APP_KIND. This provides seven
independent domain APIs and a unified portal while sharing common conventions.
No proprietary vendor code or production authentication is included.
"""
import asyncio
import os
import uuid
from contextlib import asynccontextmanager
from typing import Literal

import httpx
from fastapi import Depends, FastAPI, HTTPException, Query, Request, Response
from fastapi.responses import HTMLResponse
from pydantic import BaseModel, Field

from auth import COOKIE_NAME, SESSION_TTL, Sessions, authenticate
from storage import Store

KINDS = {"erp", "wms", "tms", "crm", "knowledge", "analytics", "edi", "portal"}
SERVICE_URLS = {
    "erp": "http://erp:8000",
    "wms": "http://wms:8000",
    "tms": "http://tms:8000",
    "crm": "http://crm:8000",
    "knowledge": "http://knowledge:8000",
    "analytics": "http://analytics:8000",
    "edi": "http://edi:8000",
}


class OrderInput(BaseModel):
    id: str = Field(pattern=r"^ORD-[A-Za-z0-9-]{1,40}$")
    customer_id: str = Field(min_length=3, max_length=80)
    product: str = Field(min_length=2, max_length=120)
    quantity: int = Field(gt=0, le=1000000)
    unit: str = "bags"
    unit_price: float = Field(ge=0, le=1000000)
    currency: Literal["USD"] = "USD"
    requested_delivery: str = ""
    status: Literal["confirmed"] = "confirmed"


class OrderStatus(BaseModel):
    status: Literal["confirmed", "processing", "cancelled", "fulfilled"]


class PickInput(BaseModel):
    quantity: int = Field(gt=0, le=1000000)


class ShipmentUpdate(BaseModel):
    status: Literal["pending", "scheduled", "in_transit", "delayed", "delivered"]
    exception: str | None = Field(default=None, max_length=300)
    eta: str | None = Field(default=None, max_length=100)


class CaseInput(BaseModel):
    customer_id: str = Field(min_length=3, max_length=80)
    order_id: str = Field(min_length=3, max_length=80)
    subject: str = Field(min_length=4, max_length=300)
    priority: Literal["low", "medium", "high"] = "medium"


class CaseStatus(BaseModel):
    status: Literal["open", "in_progress", "resolved"]


class PolicyQuery(BaseModel):
    query: str = Field(min_length=2, max_length=1000)
    role: Literal["customer_service", "commercial_manager", "operations"]


class PortalPolicyQuery(BaseModel):
    query: str = Field(min_length=2, max_length=1000)


class LoginInput(BaseModel):
    email: str = Field(min_length=3, max_length=120)
    password: str = Field(min_length=1, max_length=200)


class RiskInput(BaseModel):
    order_id: str = Field(min_length=3, max_length=80)
    carrier_exception: bool = False
    dispatched: bool = False
    days_overdue: int = Field(default=0, ge=0, le=365)


class EDIInput(BaseModel):
    document_type: Literal["850", "855", "856", "810"]
    partner: str = Field(min_length=2, max_length=120)
    order_id: str = Field(min_length=3, max_length=80)
    payload: dict = Field(default_factory=dict)


def require(record: dict | None, resource: str) -> dict:
    if record is None:
        raise HTTPException(404, detail=resource + " not found")
    return record


def create_app(kind: str, db_path: str | None = None) -> FastAPI:
    if kind not in KINDS:
        raise ValueError("Unknown APP_KIND: " + kind)
    store = None
    if kind not in {"portal", "analytics"}:
        store = Store(db_path or os.path.join(os.getenv("DATA_DIR", "/data"), kind + ".sqlite3"), kind)

    app = FastAPI(
        title="Cash-to-Order " + kind.upper() + " Simulator",
        description="Fictional development data. Not a licensed vendor product.",
        version="0.1.0",
    )
    app.state.store = store

    @app.get("/healthz")
    def healthz():
        return {"status": "ok", "app": kind, "mode": "synthetic"}

    if kind != "portal":
        @app.get("/", response_class=HTMLResponse)
        def index():
            return "<html><head><title>" + kind.upper() + " simulator</title></head><body style='font:16px system-ui;background:#0b1220;color:#eee;padding:45px'><h1>" + kind.upper() + " simulator</h1><p>Original synthetic enterprise application. No real vendor integration.</p><p><a style='color:#67e8f9' href='/docs'>Open API console</a> | <a style='color:#67e8f9' href='/healthz'>Health</a></p></body></html>"

        @app.get("/v1/events")
        def events():
            if store is None:
                return []
            return store.events()

    if kind == "erp":
        @app.get("/v1/orders")
        def list_orders():
            return store.all("orders")

        @app.get("/v1/orders/{order_id}")
        def order(order_id: str):
            return require(store.get("orders", order_id), "Order")

        @app.post("/v1/orders", status_code=201)
        def create_order(payload: OrderInput):
            if store.get("orders", payload.id):
                raise HTTPException(409, "Order already exists")
            return store.put("orders", payload.model_dump(), "order_created")

        @app.patch("/v1/orders/{order_id}/status")
        def update_order(order_id: str, payload: OrderStatus):
            order_record = require(store.get("orders", order_id), "Order")
            if order_record["status"] == "cancelled":
                raise HTTPException(409, "Cancelled orders cannot transition")
            order_record["status"] = payload.status
            return store.put("orders", order_record, "status_changed")

        @app.get("/v1/invoices")
        def invoices():
            return store.all("invoices")

        @app.get("/v1/invoices/order/{order_id}")
        def order_invoices(order_id: str):
            return [x for x in store.all("invoices") if x["order_id"] == order_id]

    elif kind == "wms":
        @app.get("/v1/warehouse/orders")
        def all_warehouse():
            return store.all("warehouse_orders")

        @app.get("/v1/warehouse/orders/{order_id}")
        def warehouse_order(order_id: str):
            return require(store.get("warehouse_orders", order_id), "Warehouse order")

        @app.post("/v1/warehouse/orders/{order_id}/pick")
        def pick(order_id: str, payload: PickInput):
            rec = require(store.get("warehouse_orders", order_id), "Warehouse order")
            if rec["dispatched"]:
                raise HTTPException(409, "Cannot pick a dispatched order")
            if rec["picked"] + payload.quantity > rec["allocated"]:
                raise HTTPException(409, "Picked quantity would exceed allocation")
            rec["picked"] += payload.quantity
            return store.put("warehouse_orders", rec, "picked")

        @app.post("/v1/warehouse/orders/{order_id}/dispatch")
        def dispatch(order_id: str):
            rec = require(store.get("warehouse_orders", order_id), "Warehouse order")
            if rec["dispatched"]:
                raise HTTPException(409, "Already dispatched")
            if rec["picked"] != rec["allocated"]:
                raise HTTPException(409, "Cannot dispatch until all allocated units are picked")
            rec["packed"] = rec["picked"]
            rec["dispatched"] = True
            return store.put("warehouse_orders", rec, "dispatched")

        @app.get("/v1/inventory")
        def inventory():
            return store.all("inventory")

    elif kind == "tms":
        @app.get("/v1/shipments")
        def shipments():
            return store.all("shipments")

        @app.get("/v1/shipments/order/{order_id}")
        def shipment_for_order(order_id: str):
            matches = [x for x in store.all("shipments") if x["order_id"] == order_id]
            return require(matches[0] if matches else None, "Shipment")

        @app.patch("/v1/shipments/order/{order_id}")
        def update_shipment(order_id: str, payload: ShipmentUpdate):
            matches = [x for x in store.all("shipments") if x["order_id"] == order_id]
            rec = require(matches[0] if matches else None, "Shipment")
            if rec["status"] == "delivered" and payload.status != "delivered":
                raise HTTPException(409, "Delivered shipment cannot revert")
            rec.update(payload.model_dump())
            return store.put("shipments", rec, "shipment_updated")

    elif kind == "crm":
        @app.get("/v1/customers")
        def customers():
            return store.all("customers")

        @app.get("/v1/customers/{customer_id}")
        def customer(customer_id: str):
            return require(store.get("customers", customer_id), "Customer")

        @app.get("/v1/cases")
        def cases(customer_id: str | None = None):
            items = store.all("cases")
            return [x for x in items if x["customer_id"] == customer_id] if customer_id else items

        @app.post("/v1/cases", status_code=201)
        def create_case(payload: CaseInput):
            if not store.get("customers", payload.customer_id):
                raise HTTPException(404, "Customer not found")
            rec = {"id": "CASE-" + uuid.uuid4().hex[:10].upper(), **payload.model_dump(), "status": "open"}
            return store.put("cases", rec, "case_created")

        @app.patch("/v1/cases/{case_id}")
        def update_case(case_id: str, payload: CaseStatus):
            rec = require(store.get("cases", case_id), "Case")
            rec["status"] = payload.status
            return store.put("cases", rec, "case_updated")

    elif kind == "knowledge":
        @app.get("/v1/documents")
        def documents(role: Literal["customer_service", "commercial_manager", "operations"]):
            return [{"id": d["id"], "title": d["title"], "version": d["version"]}
                    for d in store.all("documents") if role in d["roles"]]

        @app.post("/v1/search")
        def search(payload: PolicyQuery):
            terms = set(payload.query.lower().split())
            hits = []
            for doc in store.all("documents"):
                if payload.role not in doc["roles"]:
                    continue
                indexed_text = (doc["title"] + " " + doc["content"]).lower()
                score = sum(1 for t in terms if t in indexed_text)
                if score:
                    hits.append({"document_id": doc["id"], "title": doc["title"],
                                 "version": doc["version"], "excerpt": doc["content"],
                                 "score": score, "citation": doc["id"] + "@" + doc["version"]})
            return {"retrieval_type": "lexical_demo_not_vector_search",
                    "results": sorted(hits, key=lambda x: -x["score"])[:5]}

    elif kind == "analytics":
        @app.post("/v1/predictions/delivery-delay")
        def predict(payload: RiskInput):
            # Rule scoring demonstrates an inference API contract, not a trained ML model.
            probability = min(0.95, 0.05 + (0.30 if payload.carrier_exception else 0)
                              + (0.12 if not payload.dispatched else 0)
                              + 0.08 * min(payload.days_overdue, 6))
            return {"order_id": payload.order_id, "delay_probability": round(probability, 3),
                    "risk_level": "high" if probability >= 0.6 else "medium" if probability >= 0.3 else "low",
                    "model_version": "rules-demo-v1", "model_type": "deterministic_not_trained"}

    elif kind == "edi":
        @app.get("/v1/transactions")
        def transactions():
            return store.all("transactions")

        @app.get("/v1/transactions/{transaction_id}")
        def transaction(transaction_id: str):
            return require(store.get("transactions", transaction_id), "EDI transaction")

        @app.post("/v1/transactions", status_code=201)
        def new_transaction(payload: EDIInput):
            rec = {"id": "EDI-" + payload.document_type + "-" + uuid.uuid4().hex[:10].upper(),
                   **payload.model_dump(), "status": "received"}
            return store.put("transactions", rec, "edi_received")

    elif kind == "portal":
        sessions = Sessions()
        cookie_secure = os.getenv("COOKIE_SECURE", "false").lower() == "true"
        fulfilment_roles = {"operations", "commercial_manager"}

        def upstream(name: str) -> str:
            return os.getenv(name.upper() + "_URL", SERVICE_URLS[name]).rstrip("/")

        async def get_json(client: httpx.AsyncClient, service: str, path: str):
            try:
                response = await client.get(upstream(service) + path)
                response.raise_for_status()
                return {"ok": True, "data": response.json()}
            except (httpx.HTTPError, ValueError) as exc:
                return {"ok": False, "error": type(exc).__name__, "service": service}

        def current_user(request: Request) -> dict:
            user = sessions.get(request.cookies.get(COOKIE_NAME))
            if user is None:
                raise HTTPException(401, "Sign in required")
            return user

        def require_role(user: dict, allowed: set[str]) -> None:
            if user["role"] not in allowed:
                raise HTTPException(403, "Your role cannot perform this action")

        @app.post("/api/auth/login")
        def login(payload: LoginInput, response: Response):
            user = authenticate(payload.email, payload.password)
            if user is None:
                raise HTTPException(401, "Invalid email or password")
            response.set_cookie(COOKIE_NAME, sessions.create(user), max_age=SESSION_TTL,
                                httponly=True, samesite="strict", secure=cookie_secure)
            return user

        @app.post("/api/auth/logout")
        def logout(request: Request, response: Response):
            sessions.delete(request.cookies.get(COOKIE_NAME))
            response.delete_cookie(COOKIE_NAME, httponly=True, samesite="strict", secure=cookie_secure)
            return {"ok": True}

        @app.get("/api/auth/me")
        def me(user: dict = Depends(current_user)):
            return user

        @app.get("/api/orders")
        async def orders(user: dict = Depends(current_user)):
            async with httpx.AsyncClient(timeout=4.0) as client:
                return await get_json(client, "erp", "/v1/orders")

        @app.get("/api/overview/{order_id}")
        async def overview(order_id: str, user: dict = Depends(current_user)):
            if not order_id.startswith("ORD-") or len(order_id) > 50:
                raise HTTPException(422, "Invalid order ID")
            async with httpx.AsyncClient(timeout=4.0) as client:
                results = await asyncio.gather(
                    get_json(client, "erp", "/v1/orders/" + order_id),
                    get_json(client, "wms", "/v1/warehouse/orders/" + order_id),
                    get_json(client, "tms", "/v1/shipments/order/" + order_id),
                )
                erp, wms, tms = results
                customer_id = erp["data"]["customer_id"] if erp["ok"] else None
                tasks = [
                    get_json(client, "crm", "/v1/customers/" + customer_id) if customer_id else
                    asyncio.sleep(0, result={"ok": False, "error": "missing_order"}),
                    get_json(client, "crm", "/v1/cases"),
                    get_json(client, "edi", "/v1/transactions"),
                ]
                crm, cases, edi = await asyncio.gather(*tasks)
                prediction = None
                if tms["ok"] and wms["ok"]:
                    try:
                        resp = await client.post(
                            upstream("analytics") + "/v1/predictions/delivery-delay",
                            json={"order_id": order_id,
                                  "carrier_exception": bool(tms["data"].get("exception")),
                                  "dispatched": bool(wms["data"].get("dispatched")),
                                  "days_overdue": 1 if tms["data"].get("status") == "delayed" else 0},
                        )
                        resp.raise_for_status()
                        prediction = {"ok": True, "data": resp.json()}
                    except (httpx.HTTPError, ValueError) as exc:
                        prediction = {"ok": False, "error": type(exc).__name__}
                return {"order_id": order_id, "erp": erp, "wms": wms, "tms": tms,
                        "crm": crm, "cases": cases, "edi": edi, "analytics": prediction}

        @app.post("/api/knowledge/search")
        async def portal_knowledge(payload: PortalPolicyQuery, user: dict = Depends(current_user)):
            # The role comes from the signed-in session, never from the request body.
            async with httpx.AsyncClient(timeout=4.0) as client:
                try:
                    response = await client.post(upstream("knowledge") + "/v1/search",
                                                 json={"query": payload.query, "role": user["role"]})
                except httpx.HTTPError:
                    raise HTTPException(503, "Knowledge service temporarily unavailable")
                if response.status_code >= 400:
                    raise HTTPException(response.status_code, "Knowledge service error")
                return response.json()

        @app.post("/api/cases")
        async def portal_case(payload: CaseInput, user: dict = Depends(current_user)):
            async with httpx.AsyncClient(timeout=4.0) as client:
                try:
                    resp = await client.post(upstream("crm") + "/v1/cases", json=payload.model_dump())
                except httpx.HTTPError:
                    raise HTTPException(503, "CRM temporarily unavailable")
                if resp.status_code >= 400:
                    raise HTTPException(resp.status_code, resp.text[:400])
                return resp.json()

        @app.patch("/api/shipments/{order_id}")
        async def portal_shipment(order_id: str, payload: ShipmentUpdate, user: dict = Depends(current_user)):
            require_role(user, fulfilment_roles)
            async with httpx.AsyncClient(timeout=4.0) as client:
                try:
                    resp = await client.patch(upstream("tms") + "/v1/shipments/order/" + order_id,
                                              json=payload.model_dump())
                except httpx.HTTPError:
                    raise HTTPException(503, "TMS temporarily unavailable")
                if resp.status_code >= 400:
                    raise HTTPException(resp.status_code, resp.text[:400])
                return resp.json()

        @app.post("/api/warehouse/{order_id}/dispatch")
        async def portal_dispatch(order_id: str, user: dict = Depends(current_user)):
            require_role(user, fulfilment_roles)
            async with httpx.AsyncClient(timeout=4.0) as client:
                try:
                    resp = await client.post(upstream("wms") + "/v1/warehouse/orders/" + order_id + "/dispatch")
                except httpx.HTTPError:
                    raise HTTPException(503, "WMS temporarily unavailable")
                if resp.status_code >= 400:
                    raise HTTPException(resp.status_code, resp.text[:400])
                return resp.json()

    return app


app = create_app(os.getenv("APP_KIND", "portal"))
