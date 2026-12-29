"""Warehouse operations against real PostgreSQL. Every test checks the lot invariant after its change."""
import asyncio
from datetime import date

import pytest
from sqlalchemy import select

from wms.models import Balance
from wms.operations import (
    create_transfer, invariant_holds, open_cycle_count, putaway, receive, receive_transfer, record_return, report_damage,
    submit_cycle_count,
)
from wms.ops_models import Bin, LotBalance
from wms.service import DomainError, adjust
from tests.conftest import TEST_SKU, TEST_TENANT, auth

SOURCE = "WH-FL-01"
TARGET = "WH-TX-02"


async def _bin_id(session, warehouse_id: str, zone: str) -> str:
    return (await session.execute(select(Bin.id).where(Bin.warehouse_id == warehouse_id, Bin.zone == zone).order_by(Bin.id).limit(1))).scalar_one()


async def _on_hand(session, warehouse_id: str) -> int:
    return (await session.execute(select(Balance.on_hand).where(Balance.warehouse_id == warehouse_id, Balance.sku == TEST_SKU))).scalar_one()


async def test_seed_gives_every_warehouse_a_full_bin_plan(session_factory):
    async with session_factory() as session:
        zones = set((await session.execute(select(Bin.zone).where(Bin.warehouse_id == SOURCE))).scalars().all())
        total = len((await session.execute(select(Bin.id).where(Bin.warehouse_id == SOURCE))).scalars().all())
    assert total == 100
    assert zones == {"RECEIVING", "STORAGE", "PICK", "DAMAGE"}


async def test_existing_stock_is_reconciled_into_a_legacy_lot(session_factory):
    async with session_factory() as session:
        assert await invariant_holds(session, TEST_TENANT, SOURCE, TEST_SKU)
        lot = (await session.execute(select(LotBalance).where(LotBalance.warehouse_id == SOURCE, LotBalance.sku == TEST_SKU))).scalar_one()
        assert lot.lot_number == "LEGACY"
        assert lot.on_hand == 1000


async def test_receipt_then_putaway_keeps_the_invariant(session_factory):
    async with session_factory() as session, session.begin():
        receipt = await receive(session, tenant_id=TEST_TENANT, warehouse_id=SOURCE, supplier_reference="ASN-1001",
                                lines=[{"sku": TEST_SKU, "lot_number": "LOT-A1", "quantity": 40, "expiry": None}],
                                actor="wendy", correlation_id="rcv-test-1")
        assert receipt.status == "open"
    async with session_factory() as session, session.begin():
        line = await putaway(session, tenant_id=TEST_TENANT, receipt_id=receipt.id, line_no=1,
                             bin_id=await _bin_id(session, SOURCE, "STORAGE"), quantity=40, actor="wendy")
        assert line.putaway_quantity == 40
    async with session_factory() as session:
        assert await _on_hand(session, SOURCE) == 1040
        assert await invariant_holds(session, TEST_TENANT, SOURCE, TEST_SKU)


async def test_putaway_cannot_exceed_received_quantity(session_factory):
    async with session_factory() as session, session.begin():
        receipt = await receive(session, tenant_id=TEST_TENANT, warehouse_id=SOURCE, supplier_reference="ASN-1002",
                                lines=[{"sku": TEST_SKU, "lot_number": "LOT-B1", "quantity": 5, "expiry": None}],
                                actor="wendy", correlation_id="rcv-test-2")
    async with session_factory() as session, session.begin():
        with pytest.raises(DomainError) as refused:
            await putaway(session, tenant_id=TEST_TENANT, receipt_id=receipt.id, line_no=1,
                          bin_id=await _bin_id(session, SOURCE, "STORAGE"), quantity=6, actor="wendy")
    assert refused.value.code == "over_putaway"


async def test_duplicate_supplier_reference_is_refused(session_factory):
    lines = [{"sku": TEST_SKU, "lot_number": "LOT-C1", "quantity": 3, "expiry": None}]
    async with session_factory() as session, session.begin():
        await receive(session, tenant_id=TEST_TENANT, warehouse_id=SOURCE, supplier_reference="ASN-DUP", lines=lines,
                      actor="wendy", correlation_id="rcv-test-3")
    async with session_factory() as session, session.begin():
        with pytest.raises(DomainError) as refused:
            await receive(session, tenant_id=TEST_TENANT, warehouse_id=SOURCE, supplier_reference="ASN-DUP", lines=lines,
                          actor="wendy", correlation_id="rcv-test-4")
    assert refused.value.code == "duplicate_receipt"


async def test_transfer_leaves_source_then_arrives_once(session_factory):
    async with session_factory() as session, session.begin():
        transfer = await create_transfer(session, tenant_id=TEST_TENANT, from_warehouse_id=SOURCE, to_warehouse_id=TARGET,
                                         sku=TEST_SKU, lot_number="LEGACY", quantity=100, actor="wendy", correlation_id="trf-test-1")
    async with session_factory() as session:
        assert await _on_hand(session, SOURCE) == 900
        assert await _on_hand(session, TARGET) == 1000
    async with session_factory() as session, session.begin():
        received = await receive_transfer(session, tenant_id=TEST_TENANT, transfer_id=transfer.id,
                                          bin_id=await _bin_id(session, TARGET, "RECEIVING"), actor="tina", correlation_id="trf-test-2")
        assert received.status == "received"
    async with session_factory() as session:
        assert await _on_hand(session, TARGET) == 1100
        assert await invariant_holds(session, TEST_TENANT, TARGET, TEST_SKU)
    async with session_factory() as session, session.begin():
        with pytest.raises(DomainError) as refused:
            await receive_transfer(session, tenant_id=TEST_TENANT, transfer_id=transfer.id,
                                   bin_id=await _bin_id(session, TARGET, "RECEIVING"), actor="tina", correlation_id="trf-test-3")
    assert refused.value.code == "invalid_transition"


async def test_transfer_cannot_take_more_than_unallocated(session_factory):
    async with session_factory() as session, session.begin():
        with pytest.raises(DomainError) as refused:
            await create_transfer(session, tenant_id=TEST_TENANT, from_warehouse_id=SOURCE, to_warehouse_id=TARGET,
                                  sku=TEST_SKU, lot_number="LEGACY", quantity=5000, actor="wendy", correlation_id="trf-test-4")
    assert refused.value.code == "insufficient_available"


async def test_cycle_count_variance_is_posted_as_movement(session_factory):
    async with session_factory() as session, session.begin():
        count = await open_cycle_count(session, tenant_id=TEST_TENANT, warehouse_id=SOURCE,
                                       bin_id=await _bin_id(session, SOURCE, "STORAGE"), sku=TEST_SKU, lot_number="LEGACY", actor="wendy")
        assert count.expected == 1000
    async with session_factory() as session, session.begin():
        result = await submit_cycle_count(session, tenant_id=TEST_TENANT, count_id=count.id, counted=997, actor="wendy", correlation_id="cc-test-1")
        assert result.variance == -3
    async with session_factory() as session:
        assert await _on_hand(session, SOURCE) == 997
        assert await invariant_holds(session, TEST_TENANT, SOURCE, TEST_SKU)
    async with session_factory() as session, session.begin():
        with pytest.raises(DomainError) as refused:
            await submit_cycle_count(session, tenant_id=TEST_TENANT, count_id=count.id, counted=997, actor="wendy", correlation_id="cc-test-2")
    assert refused.value.code == "invalid_transition"


async def test_damage_moves_stock_out_of_sellable_lots(session_factory):
    async with session_factory() as session, session.begin():
        report = await report_damage(session, tenant_id=TEST_TENANT, warehouse_id=TARGET, sku=TEST_SKU, lot_number="LEGACY",
                                     quantity=25, reason="Crushed pallet corner on arrival", actor="wendy", correlation_id="dmg-test-1")
        assert report.quantity == 25
    async with session_factory() as session:
        assert await _on_hand(session, TARGET) == 975
        assert await invariant_holds(session, TEST_TENANT, TARGET, TEST_SKU)
        damaged = (await session.execute(select(LotBalance.on_hand).join(Bin, Bin.id == LotBalance.bin_id).where(
            LotBalance.warehouse_id == TARGET, LotBalance.sku == TEST_SKU, Bin.zone == "DAMAGE"))).scalar_one()
        assert damaged == 25


async def test_restock_return_adds_sellable_stock_and_damage_return_does_not(session_factory):
    async with session_factory() as session, session.begin():
        await record_return(session, tenant_id=TEST_TENANT, warehouse_id=SOURCE, fulfilment_order_id=None, sku=TEST_SKU,
                            lot_number="LEGACY", quantity=10, disposition="restock", actor="wendy", correlation_id="ret-test-1")
        await record_return(session, tenant_id=TEST_TENANT, warehouse_id=SOURCE, fulfilment_order_id=None, sku=TEST_SKU,
                            lot_number="LEGACY", quantity=4, disposition="damage", actor="wendy", correlation_id="ret-test-2")
    async with session_factory() as session:
        assert await _on_hand(session, SOURCE) == 1010
        assert await invariant_holds(session, TEST_TENANT, SOURCE, TEST_SKU)


async def test_negative_adjustment_consumes_earliest_expiry_first(session_factory):
    async with session_factory() as session, session.begin():
        await receive(session, tenant_id=TEST_TENANT, warehouse_id=TARGET, supplier_reference="ASN-FEFO",
                      lines=[{"sku": TEST_SKU, "lot_number": "LOT-LATE", "quantity": 5, "expiry": date(2027, 12, 1)}],
                      actor="wendy", correlation_id="rcv-test-fefo")
    async with session_factory() as session, session.begin():
        await adjust(session, tenant_id=TEST_TENANT, warehouse_id=TARGET, sku=TEST_SKU, delta=-3, reason="Count shrink",
                     actor="wendy", correlation_id="adj-test-fefo")
    async with session_factory() as session:
        remaining = dict((await session.execute(select(LotBalance.lot_number, LotBalance.on_hand).where(
            LotBalance.warehouse_id == TARGET, LotBalance.sku == TEST_SKU))).all())
        assert remaining["LOT-LATE"] == 2
        assert remaining["LEGACY"] == 1000
        assert await invariant_holds(session, TEST_TENANT, TARGET, TEST_SKU)


async def test_operator_cannot_post_damage_only_read_roles_see_lots(client, token_for):
    body = {"warehouse_id": SOURCE, "sku": TEST_SKU, "lot_number": "LEGACY", "quantity": 1, "reason": "Test damage from a viewer"}
    viewer = auth(token_for(roles=("executive_viewer",), subject="viewer"))
    refused = await client.post("/v2/damage-reports", json=body, headers=viewer)
    assert refused.status_code == 403
    listed = await client.get("/v2/lots", params={"warehouse_id": SOURCE, "sku": TEST_SKU}, headers=viewer)
    assert listed.status_code == 200
    assert listed.json()["items"][0]["lot_number"] == "LEGACY"


async def test_receipt_over_api_returns_the_new_receipt(client, token_for):
    body = {"warehouse_id": TARGET, "supplier_reference": "ASN-API-1", "lines": [{"sku": TEST_SKU, "lot_number": "LOT-API", "quantity": 8}]}
    created = await client.post("/v2/receipts", json=body, headers=auth(token_for(roles=("warehouse_operator",), subject="op")))
    assert created.status_code == 201
    assert created.json()["status"] == "open"
    again = await client.post("/v2/receipts", json=body, headers=auth(token_for(roles=("warehouse_operator",), subject="op")))
    assert again.status_code == 409
    assert again.json()["detail"]["code"] == "duplicate_receipt"


async def test_unknown_sku_and_warehouse_are_refused_with_stable_codes(session_factory):
    async with session_factory() as session, session.begin():
        with pytest.raises(DomainError) as unknown_sku:
            await report_damage(session, tenant_id=TEST_TENANT, warehouse_id=SOURCE, sku="NO-SUCH-SKU", lot_number="LEGACY",
                                quantity=1, reason="Test for an unknown SKU", actor="wendy", correlation_id="val-test-1")
    assert (unknown_sku.value.status, unknown_sku.value.code) == (422, "unknown_sku")
    async with session_factory() as session, session.begin():
        with pytest.raises(DomainError) as unknown_warehouse:
            await create_transfer(session, tenant_id=TEST_TENANT, from_warehouse_id=SOURCE, to_warehouse_id="WH-NOPE-99",
                                  sku=TEST_SKU, lot_number="LEGACY", quantity=1, actor="wendy", correlation_id="val-test-2")
    assert (unknown_warehouse.value.status, unknown_warehouse.value.code) == (404, "warehouse_not_found")


async def test_unknown_warehouse_over_api_has_the_standard_error_body(client, token_for):
    body = {"warehouse_id": "WH-NOPE-99", "sku": TEST_SKU, "lot_number": "LEGACY", "quantity": 1, "reason": "Unknown warehouse test"}
    response = await client.post("/v2/damage-reports", json=body, headers=auth(token_for(roles=("warehouse_operator",), subject="op")))
    assert response.status_code == 404
    detail = response.json()["detail"]
    assert detail["code"] == "warehouse_not_found"
    assert "message" in detail and "details" in detail


async def test_concurrent_double_submit_receives_stock_exactly_once(session_factory):
    lines = [{"sku": TEST_SKU, "lot_number": "LOT-RACE", "quantity": 7, "expiry": None}]

    async def submit(correlation: str):
        try:
            async with session_factory() as session, session.begin():
                await receive(session, tenant_id=TEST_TENANT, warehouse_id=TARGET, supplier_reference="ASN-RACE",
                              lines=lines, actor="wendy", correlation_id=correlation)
            return "ok"
        except DomainError as error:
            return error.code

    outcomes = sorted(await asyncio.gather(submit("race-test-1"), submit("race-test-2")))
    assert outcomes == ["duplicate_receipt", "ok"]
    async with session_factory() as session:
        assert await _on_hand(session, TARGET) == 1007
        assert await invariant_holds(session, TEST_TENANT, TARGET, TEST_SKU)
