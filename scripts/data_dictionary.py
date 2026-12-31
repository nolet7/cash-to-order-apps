"""Write docs/handover/DATA_DICTIONARY.md from the live application databases.

Reads information_schema through each running database container, so the dictionary reflects the schema that is
actually deployed, including migrations. Run after `docker compose up -d`. Standard library only.
"""
import subprocess
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "docs" / "handover" / "DATA_DICTIONARY.md"

# application, container, database user, database name
DATABASES = [
    ("ERP", "cash-to-order-apps-erp-db-1", "erp_app", "erp"),
    ("WMS", "cash-to-order-apps-wms-db-1", "wms_app", "wms"),
    ("TMS", "cash-to-order-apps-tms-db-1", "tms_app", "tms"),
    ("CRM", "cash-to-order-apps-crm-db-1", "crm_app", "crm"),
    ("Knowledge", "cash-to-order-apps-knowledge-db-1", "knowledge_app", "knowledge"),
    ("Analytics", "cash-to-order-apps-analytics-db-1", "analytics_app", "analytics"),
    ("EDI", "cash-to-order-apps-edi-db-1", "edi_app", "edi"),
]

QUERY = (
    "SELECT table_name, column_name, data_type, is_nullable "
    "FROM information_schema.columns WHERE table_schema = 'public' "
    "ORDER BY table_name, ordinal_position"
)


def columns(container: str, user: str, database: str) -> list[tuple[str, str, str, str]]:
    result = subprocess.run(
        ["docker", "exec", container, "psql", "-U", user, "-d", database, "-At", "-F", "|", "-c", QUERY],
        capture_output=True, text=True, check=True,
    )
    rows = []
    for line in result.stdout.splitlines():
        table, column, data_type, nullable = line.split("|")
        rows.append((table, column, data_type, nullable))
    return rows


def main() -> None:
    lines = [
        "# Data dictionary",
        "",
        f"Generated {date.today().isoformat()} from the running databases by `scripts/data_dictionary.py`.",
        "Each application owns its own database. Columns are listed as deployed, including migrations.",
        "Business identifiers are described in `SHARED_IDENTIFIERS.md`.",
        "",
    ]
    for app, container, user, database in DATABASES:
        rows = columns(container, user, database)
        tables = sorted({r[0] for r in rows})
        lines += [f"## {app} (database `{database}`)", "", f"{len(tables)} tables.", ""]
        for table in tables:
            lines += [f"### `{table}`", "", "| Column | Type | Nullable |", "|---|---|---|"]
            lines += [f"| `{c}` | {t} | {n} |" for tb, c, t, n in rows if tb == table]
            lines.append("")
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text("\n".join(lines), encoding="utf-8", newline="\n")
    print(f"wrote {OUT}")


if __name__ == "__main__":
    main()
