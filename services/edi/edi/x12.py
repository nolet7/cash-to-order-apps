"""X12 syntax: interchange, group and transaction envelopes, parsing with count and control checks, and building.

Only the envelope rules are here. Document meaning (what a 850 or 810 says) lives in documents.py.
The ISA segment is fixed-width, so the element separator is read at position 3, the sub-element separator
at position 104 and the segment terminator at position 105.
"""
from dataclasses import dataclass
from datetime import datetime


class X12Error(Exception):
    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code
        self.message = message


@dataclass(frozen=True)
class Segment:
    name: str
    elements: tuple[str, ...]

    def el(self, position: int) -> str:
        """Element by its 1-based position, matching X12 notation (BEG03 is el(3))."""
        return self.elements[position - 1] if 0 < position <= len(self.elements) else ""


@dataclass(frozen=True)
class Transaction:
    doc_type: str
    control: str
    segments: tuple[Segment, ...]


@dataclass(frozen=True)
class Group:
    functional: str
    control: str
    transactions: tuple[Transaction, ...]


@dataclass(frozen=True)
class Interchange:
    sender: str
    receiver: str
    control: str
    groups: tuple[Group, ...]

    @property
    def transactions(self) -> tuple[Transaction, ...]:
        return tuple(t for g in self.groups for t in g.transactions)


def parse(raw: str) -> Interchange:
    text = raw.strip()
    if len(text) < 106 or not text.startswith("ISA"):
        raise X12Error("envelope", "The interchange must begin with a complete ISA segment")
    separator, terminator = text[3], text[105]
    segments = [Segment(parts[0], tuple(parts[1:])) for parts in (s.strip().split(separator) for s in text.split(terminator)) if parts[0]]
    isa, iea = segments[0], segments[-1]
    if isa.name != "ISA" or iea.name != "IEA":
        raise X12Error("envelope", "The interchange must end with an IEA segment")
    control = isa.el(13)
    if iea.el(2) != control:
        raise X12Error("envelope", f"IEA control number {iea.el(2)} does not match ISA13 {control}")

    groups: list[Group] = []
    group_head: Segment | None = None
    group_transactions: list[Transaction] = []
    index = 1
    body = segments[1:-1]
    while index <= len(body):
        segment = body[index - 1]
        if segment.name == "GS":
            if group_head is not None:
                raise X12Error("envelope", "GS opened before the previous group was closed")
            group_head, group_transactions = segment, []
            index += 1
        elif segment.name == "GE":
            if group_head is None:
                raise X12Error("envelope", "GE without a matching GS")
            if int(segment.el(1)) != len(group_transactions):
                raise X12Error("envelope", "GE01 does not count the transactions in the group")
            if segment.el(2) != group_head.el(6):
                raise X12Error("envelope", "GE02 does not match GS06")
            groups.append(Group(functional=group_head.el(1), control=group_head.el(6), transactions=tuple(group_transactions)))
            group_head = None
            index += 1
        elif segment.name == "ST":
            if group_head is None:
                raise X12Error("envelope", "ST outside a functional group")
            collected = [segment]
            index += 1
            while index <= len(body) and body[index - 1].name != "SE":
                if body[index - 1].name in ("ST", "GS", "GE"):
                    raise X12Error("envelope", f"{body[index - 1].name} before SE closes transaction {segment.el(2)}")
                collected.append(body[index - 1])
                index += 1
            if index > len(body):
                raise X12Error("envelope", f"Transaction {segment.el(2)} has no SE")
            closing = body[index - 1]
            collected.append(closing)
            index += 1
            if closing.el(2) != segment.el(2):
                raise X12Error("envelope", "SE02 does not match ST02")
            if int(closing.el(1)) != len(collected):
                raise X12Error("envelope", f"SE01 counts {closing.el(1)} segments but the transaction has {len(collected)}")
            group_transactions.append(Transaction(doc_type=segment.el(1), control=segment.el(2), segments=tuple(collected)))
        else:
            raise X12Error("envelope", f"Unexpected segment {segment.name} outside a transaction")
    if group_head is not None:
        raise X12Error("envelope", "GS was not closed by GE")
    if int(iea.el(1)) != len(groups):
        raise X12Error("envelope", "IEA01 does not count the functional groups")
    return Interchange(sender=isa.el(6).strip(), receiver=isa.el(8).strip(), control=control, groups=tuple(groups))


def _isa(sender: str, receiver: str, control: str, when: datetime) -> str:
    fields = ["ISA", "00", " " * 10, "00", " " * 10, "ZZ", sender.ljust(15), "ZZ", receiver.ljust(15),
              when.strftime("%y%m%d"), when.strftime("%H%M"), "U", "00401", control.zfill(9), "0", "P", ">"]
    segment = "*".join(fields) + "~"
    assert len(segment) == 106, "ISA must be exactly 106 characters"
    return segment


def build(sender: str, receiver: str, control: str, when: datetime, groups: list[tuple[str, str, list[list[str]]]]) -> str:
    """Wrap transactions in an interchange. Each group is (functional ID, group control, [transaction segments]).
    Each transaction is a list of already formatted segment strings, ST through SE, without terminators."""
    lines = [_isa(sender, receiver, control, when)]
    for functional, group_control, transactions in groups:
        lines.append(f"GS*{functional}*{sender}*{receiver}*{when.strftime('%Y%m%d')}*{when.strftime('%H%M')}*{group_control}*X*004010~")
        for transaction in transactions:
            lines.extend(f"{segment}~" for segment in transaction)
        lines.append(f"GE*{len(transactions)}*{group_control}~")
    lines.append(f"IEA*{len(groups)}*{control.zfill(9)}~")
    return "\n".join(lines) + "\n"
