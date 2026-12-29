"""Meaning of the X12 transactions this service handles. Syntax lives in x12.py.

Inbound: 850 purchase orders (read and validated here) and 997 functional acknowledgements (reconcile our outbound
transactions). Outbound: 855 order acknowledgements, 810 invoices, 856 ship notices and 846 inventory advice, each
a documented subset of the standard (the segments listed in each builder), plus 997 acknowledgements for inbound
transactions.
"""
from datetime import date, datetime
from decimal import Decimal, InvalidOperation

from edi.x12 import Transaction


class DocumentError(Exception):
    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code
        self.message = message


SUPPORTED_INBOUND = frozenset({"850", "997"})
SUPPORTED_OUTBOUND = frozenset({"855", "810", "856", "846"})


def _segments(transaction: Transaction, name: str) -> list:
    return [segment for segment in transaction.segments if segment.name == name]


def _date(value: str, code: str) -> date:
    try:
        return datetime.strptime(value, "%Y%m%d").date()
    except ValueError as error:
        raise DocumentError(code, f"Invalid date {value!r}, expected CCYYMMDD") from error


def _decimal(value: str, code: str, where: str) -> Decimal:
    try:
        number = Decimal(value)
    except InvalidOperation as error:
        raise DocumentError(code, f"{where} is not a number") from error
    if number <= 0:
        raise DocumentError(code, f"{where} must be positive")
    return number


def parse_850(transaction: Transaction) -> dict:
    """Purchase order: BEG (header), DTM*002 (requested delivery), N1*BY (buyer), PO1 (lines, vendor SKU in PO107 with qualifier VP)."""
    beg = _segments(transaction, "BEG")
    if len(beg) != 1:
        raise DocumentError("missing_segment", "A 850 needs exactly one BEG segment")
    header = beg[0]
    if header.el(1) != "00":
        raise DocumentError("purpose", "Only original purchase orders (BEG01 = 00) are accepted")
    po_number = header.el(3)
    if not po_number or len(po_number) > 22:
        raise DocumentError("po_number", "BEG03 must hold the purchase order number (up to 22 characters)")
    po_date = _date(header.el(5), "po_date")
    requested = None
    for dtm in _segments(transaction, "DTM"):
        if dtm.el(1) == "002":
            requested = _date(dtm.el(2), "requested_delivery")
    buyer = next((segment.el(4) for segment in _segments(transaction, "N1") if segment.el(1) == "BY" and segment.el(4)), None)
    lines = []
    for po1 in _segments(transaction, "PO1"):
        line_ref = po1.el(1)
        quantity = _decimal(po1.el(2), "quantity", f"PO102 on line {line_ref}")
        if quantity != quantity.to_integral_value():
            raise DocumentError("quantity", f"PO102 must be a whole number on line {line_ref}")
        price = _decimal(po1.el(4), "unit_price", f"PO104 on line {line_ref}") if po1.el(4) else None
        if po1.el(6) != "VP" or not po1.el(7):
            raise DocumentError("product", f"PO106 must be VP and PO107 the vendor SKU on line {line_ref}")
        lines.append({"line_no": len(lines) + 1, "sku": po1.el(7), "quantity": int(quantity),
                      "uom": po1.el(3) or "EA", "unit_price": str(price) if price is not None else None})
    if not lines:
        raise DocumentError("no_lines", "A 850 needs at least one PO1 line")
    return {"po_number": po_number, "po_date": po_date.isoformat(),
            "requested_delivery": requested.isoformat() if requested else None, "buyer_id": buyer, "lines": lines}


def parse_997(transaction: Transaction) -> dict:
    """Functional acknowledgement: AK2 names the acknowledged transaction, AK5 gives accept (A) or reject (R)."""
    ak2 = _segments(transaction, "AK2")
    ak5 = _segments(transaction, "AK5")
    if len(ak2) != 1 or len(ak5) != 1:
        raise DocumentError("missing_segment", "A 997 needs one AK2 and one AK5 segment")
    if ak5[0].el(1) not in ("A", "R"):
        raise DocumentError("ack_code", "AK501 must be A (accepted) or R (rejected)")
    return {"acknowledged_doc_type": ak2[0].el(1), "acknowledged_control": ak2[0].el(2), "accepted": ak5[0].el(1) == "A"}


def _frame(doc_type: str, control: str, body: list[str]) -> list[str]:
    """ST, the body, then SE. SE01 counts every segment in the transaction, ST and SE included."""
    return [f"ST*{doc_type}*{control}", *body, f"SE*{len(body) + 2}*{control}"]


def build_997(acknowledged_doc_type: str, acknowledged_control: str, accepted: bool, control: str,
              group_functional: str, group_control: str) -> list[str]:
    body = [f"AK1*{group_functional}*{group_control}", f"AK2*{acknowledged_doc_type}*{acknowledged_control}",
            f"AK5*{'A' if accepted else 'R'}", f"AK9*{'A' if accepted else 'R'}*1*1*{1 if accepted else 0}"]
    return _frame("997", control, body)


def build_855(po_number: str, buyer_id: str, when: datetime, lines: list[dict], control: str) -> list[str]:
    """Order acknowledgement subset: BAK (header), N1*BY (buyer), then a PO1 and ACK per line."""
    body = [f"BAK*00*AC*{po_number}*{when.strftime('%Y%m%d')}", f"N1*BY*{buyer_id or 'UNKNOWN'}"]
    for line in lines:
        body.append(f"PO1*{line['line_no']}*{line['quantity']}*{line['uom']}*{line.get('unit_price') or ''}**VP*{line['sku']}")
        body.append(f"ACK*IA*{line['quantity']}*{line['uom']}")
    return _frame("855", control, body)


def build_810(invoice_id: str, po_number: str, issued: date, total: Decimal, lines: list[dict], control: str) -> list[str]:
    """Invoice subset: BIG (header), IT1 per line, TDS (total in cents, implied two decimals)."""
    body = [f"BIG*{issued.strftime('%Y%m%d')}*{invoice_id}*{issued.strftime('%Y%m%d')}*{po_number}"]
    for line in lines:
        body.append(f"IT1*{line['line_no']}*{line['quantity']}*{line['uom']}*{line.get('unit_price') or ''}**VP*{line['sku']}")
    body.append(f"TDS*{int(total * 100)}")
    return _frame("810", control, body)


def build_856(shipment_id: str, tracking: str | None, shipped: datetime, control: str) -> list[str]:
    """Ship notice subset: BSN (shipment ID and date), REF*CN (carrier tracking reference)."""
    body = [f"BSN*00*{shipment_id}*{shipped.strftime('%Y%m%d')}*{shipped.strftime('%H%M')}"]
    if tracking:
        body.append(f"REF*CN*{tracking}")
    return _frame("856", control, body)


def build_846(rows: list[dict], when: datetime, control: str) -> list[str]:
    """Inventory advice subset: BIA (header), then LIN with on-hand (QTY*33) and available (QTY*5) per SKU."""
    body = [f"BIA*00*LI*{when.strftime('%Y%m%d')}*{when.strftime('%H%M')}"]
    for index, row in enumerate(rows, start=1):
        body.append(f"LIN*{index}*SK*{row['sku']}")
        body.append(f"QTY*33*{row['on_hand']}*EA")
        body.append(f"QTY*5*{row['available']}*EA")
    return _frame("846", control, body)


def build_850(po_number: str, po_date: date, requested: date | None, buyer_name: str, buyer_id: str, lines: list[dict],
              control: str) -> list[str]:
    """Purchase order: BEG (header), DTM*002 (requested delivery), N1*BY (buyer), PO1 per line with the vendor SKU as VP."""
    body = [f"BEG*00*SA*{po_number}**{po_date.strftime('%Y%m%d')}"]
    if requested:
        body.append(f"DTM*002*{requested.strftime('%Y%m%d')}")
    body.append(f"N1*BY*{buyer_name}*92*{buyer_id}")
    for line in lines:
        body.append(f"PO1*{line['line_no']}*{line['quantity']}*{line['uom']}*{line.get('unit_price') or ''}**VP*{line['sku']}")
    return _frame("850", control, body)
