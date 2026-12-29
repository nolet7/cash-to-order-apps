"""X12 syntax and the educational document subset: envelope checks, count checks, document rules, and builders.
These tests need no HTTP server. They run against the same code the service uses."""
from datetime import date, datetime, timezone
from decimal import Decimal

import pytest

from edi import documents, x12


def _purchase_order(control: str = "000777001", qty: int = 10) -> str:
    lines = [{"line_no": 1, "sku": "SUGAR-IND-50", "quantity": qty, "uom": "EA", "unit_price": "30.00"}]
    segments = documents.build_850("PO-TEST-1", date(2026, 12, 20), date(2026, 12, 29), "GULF COAST FOODS", "GCFOODS", lines, control)
    return x12.build("GCFOODS", "LSKGLOBAL", control, datetime(2026, 12, 20, 9, 0, tzinfo=timezone.utc), [("PO", control, [segments])])


def test_built_purchase_order_parses_and_reads_back():
    interchange = x12.parse(_purchase_order())
    assert interchange.sender == "GCFOODS" and interchange.receiver == "LSKGLOBAL"
    transaction = interchange.transactions[0]
    assert transaction.doc_type == "850"
    parsed = documents.parse_850(transaction)
    assert parsed["po_number"] == "PO-TEST-1"
    assert parsed["requested_delivery"] == "2026-12-29"
    assert parsed["lines"] == [{"line_no": 1, "sku": "SUGAR-IND-50", "quantity": 10, "uom": "EA", "unit_price": "30.00"}]


def test_isa_is_the_fixed_width_segment():
    raw = _purchase_order()
    assert raw.startswith("ISA*")
    assert len(raw.split("\n")[0]) == 106


def test_interchange_control_mismatch_is_refused():
    raw = _purchase_order().replace("IEA*1*000777001~", "IEA*1*000777999~")
    with pytest.raises(x12.X12Error) as refused:
        x12.parse(raw)
    assert refused.value.code == "envelope"


def test_segment_count_must_match_se01():
    raw = _purchase_order()
    se_line = next(line for line in raw.split("\n") if line.startswith("SE*"))
    raw = raw.replace(se_line, se_line.replace("SE*", "SE*9", 1))
    with pytest.raises(x12.X12Error) as refused:
        x12.parse(raw)
    assert "SE01" in refused.value.message


def test_group_count_must_match_ge01():
    raw = _purchase_order().replace("GE*1*000777001~", "GE*2*000777001~")
    with pytest.raises(x12.X12Error):
        x12.parse(raw)


def test_unterminated_interchange_is_refused():
    with pytest.raises(x12.X12Error):
        x12.parse("ISA*00*short")


def test_purchase_order_without_lines_is_refused():
    segments = documents.build_850("PO-EMPTY", date(2026, 12, 20), None, "X", "GCFOODS", [], "000777002")
    transaction = x12.parse(x12.build("GCFOODS", "LSKGLOBAL", "000777002", datetime(2026, 12, 20, tzinfo=timezone.utc),
                                      [("PO", "000777002", [segments])])).transactions[0]
    with pytest.raises(documents.DocumentError) as refused:
        documents.parse_850(transaction)
    assert refused.value.code == "no_lines"


def test_quantity_must_be_a_positive_whole_number():
    with pytest.raises(documents.DocumentError) as refused:
        documents.parse_850(x12.parse(_purchase_order(qty=0)).transactions[0])
    assert refused.value.code == "quantity"


def test_only_original_purchase_orders_are_accepted():
    raw = _purchase_order().replace("BEG*00*SA*", "BEG*05*SA*")
    with pytest.raises(documents.DocumentError) as refused:
        documents.parse_850(x12.parse(raw).transactions[0])
    assert refused.value.code == "purpose"


def test_997_builder_round_trips_accept_and_reject():
    when = datetime(2026, 12, 21, tzinfo=timezone.utc)
    for accepted in (True, False):
        segments = documents.build_997("850", "000777001", accepted, "000900001", "PO", "000777001")
        raw = x12.build("LSKGLOBAL", "GCFOODS", "000900001", when, [("FA", "000900001", [segments])])
        ack = documents.parse_997(x12.parse(raw).transactions[0])
        assert ack == {"acknowledged_doc_type": "850", "acknowledged_control": "000777001", "accepted": accepted}


def test_invoice_total_is_written_in_cents():
    lines = [{"line_no": 1, "sku": "SUGAR-IND-50", "quantity": 500, "uom": "EA", "unit_price": "30.00"}]
    segments = documents.build_810("INV-30045", "PO-55331", date(2026, 12, 27), Decimal("15000.00"), lines, "000900002")
    assert "TDS*1500000" in segments


def test_document_types_outside_the_subset_are_not_accepted_inbound():
    assert "810" not in documents.SUPPORTED_INBOUND and "850" in documents.SUPPORTED_INBOUND
