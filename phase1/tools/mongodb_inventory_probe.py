"""Read-only inventory probe for the legacy timetable database.

The module-level analysis functions are mock-testable. The CLI only connects
when explicitly invoked and never prints connection strings or document values.
"""
from __future__ import annotations

import argparse
import json
import os
import re
from collections import Counter
from datetime import datetime
from pathlib import Path
from typing import Any, Iterable

from pymongo import MongoClient

EXPECTED_FIELDS = (
    "userId",
    "title",
    "versionName",
    "parentGroupId",
    "class_timetable",
    "teacher_timetable",
    "teacherData",
    "classes",
    "subjects",
    "workingDays",
    "periods",
    "createdAt",
)
ASSIGNMENT_RE = re.compile(r"^(.*?)\s*(?:\[([^\]]+)\])?\(([^()]*)\)$")
TEACHER_ENTRY_RE = re.compile(r"^(.*?)\s+-\s+(.+)$")


def _json_safe(value: Any) -> Any:
    if isinstance(value, (datetime,)):
        return value.isoformat()
    if isinstance(value, dict):
        return {str(key): _json_safe(item) for key, item in value.items()}
    if isinstance(value, list):
        return [_json_safe(item) for item in value]
    return value


def _cell_assignments(value: Any) -> list[tuple[str, str | None, str]]:
    if not isinstance(value, str) or not value.strip() or value == "Free":
        return []
    assignments = []
    for raw in value.split("||"):
        match = ASSIGNMENT_RE.match(raw.strip())
        if match and match.group(1).strip() and match.group(3).strip():
            assignments.append((
                match.group(1).strip(),
                match.group(2).strip() if match.group(2) else None,
                match.group(3).strip(),
            ))
    return assignments


def _teacher_cell(value: Any) -> list[tuple[str, str | None, str]]:
    if not isinstance(value, str) or not value.strip() or value == "Free":
        return []
    assignments = []
    for raw in value.split("||"):
        match = TEACHER_ENTRY_RE.match(raw.strip())
        if match:
            subject = match.group(1).strip()
            class_name = match.group(2).strip()
            group_match = re.search(r"\[([^\]]+)\]", subject)
            group = group_match.group(1).strip() if group_match else None
            subject = re.sub(r"\s*\[[^\]]+\]", "", subject).strip()
            if subject and class_name:
                assignments.append((subject, group, class_name))
    return assignments


def _table_shape(value: Any) -> dict[str, Any]:
    if not isinstance(value, dict):
        return {"type": type(value).__name__, "entities": 0}
    day_counts = []
    invalid_entity_count = 0
    for days in value.values():
        if not isinstance(days, list):
            invalid_entity_count += 1
            continue
        day_counts.append(len(days))
    return {"type": "dict", "entities": len(value), "entity_shapes": {
        "entity_count": len(value),
        "day_counts": day_counts,
        "invalid_entity_count": invalid_entity_count,
    }}


def _structure(document: dict[str, Any]) -> dict[str, Any]:
    fields = {}
    for field in EXPECTED_FIELDS:
        value = document.get(field)
        details: dict[str, Any] = {
            "present": field in document,
            "type": type(value).__name__,
            "empty": field in document and value in ("", None, [], {}),
        }
        if isinstance(value, (list, dict)):
            details["length"] = len(value)
        if field in ("class_timetable", "teacher_timetable"):
            details["shape"] = _table_shape(value)
        fields[field] = details
    return fields


def analyze_documents(documents: Iterable[dict[str, Any]]) -> dict[str, Any]:
    """Analyze one-pass input incrementally.

    A non-dictionary document or a missing/non-dictionary timetable container
    is skipped. A timetable with malformed containers or cells is uncertain.
    A structurally usable timetable is comparable when projections match and
    inconsistent when projections differ.
    """
    field_presence = Counter()
    document_count = 0
    valid_documents = 0
    skipped_documents = 0
    uncertain_documents = 0
    workload_rows = 0
    grouped_workloads = 0
    malformed = 0
    inconsistencies: list[dict[str, Any]] = []
    structures = []
    malformed_class_cells = 0
    malformed_teacher_cells = 0
    invalid_fragments = 0
    grouped_cell_count = 0
    grouped_assignment_count = 0
    comparable = 0
    inconsistent = 0

    for index, document in enumerate(documents):
        document_count += 1
        if not isinstance(document, dict):
            malformed += 1
            skipped_documents += 1
            continue
        field_presence.update(field for field in EXPECTED_FIELDS if field in document)
        if len(structures) < 5:
            structures.append({"index": index, "fields": _structure(document)})

        teacher_data = document.get("teacherData")
        if not isinstance(teacher_data, list):
            malformed += 1
        else:
            for teacher_index, teacher in enumerate(teacher_data):
                if not isinstance(teacher, dict) or not isinstance(teacher.get("periods"), list):
                    malformed += 1
                    continue
                for period in teacher["periods"]:
                    if not isinstance(period, dict):
                        malformed += 1
                        continue
                    workload_rows += 1
                    if isinstance(period.get("group_name"), str) and period["group_name"].strip():
                        grouped_workloads += 1

        class_tt = document.get("class_timetable")
        teacher_tt = document.get("teacher_timetable")
        if not isinstance(class_tt, dict) or not isinstance(teacher_tt, dict):
            malformed += 1
            skipped_documents += 1
            continue

        class_projection = Counter()
        timetable_malformed = False
        for class_name, days in class_tt.items():
            if not isinstance(days, list):
                malformed += 1
                timetable_malformed = True
                continue
            for day, slots in enumerate(days):
                if not isinstance(slots, list):
                    malformed += 1
                    timetable_malformed = True
                    continue
                for period, cell in enumerate(slots):
                    empty_fragments = 0
                    if isinstance(cell, str) and "||" in cell:
                        fragments = [fragment.strip() for fragment in cell.split("||")]
                        empty_fragments = sum(1 for fragment in fragments if not fragment)
                        invalid_fragments += empty_fragments
                    assignments = _cell_assignments(cell)
                    cell_is_malformed = (
                        not isinstance(cell, str)
                        or (
                            cell.strip() not in ("", "Free")
                            and (not assignments or empty_fragments)
                        )
                    )
                    if cell_is_malformed:
                        malformed_class_cells += 1
                        timetable_malformed = True
                    grouped_assignment_count += sum(1 for _, group, _ in assignments if group)
                    if any(group for _, group, _ in assignments):
                        grouped_cell_count += 1
                    for subject, group, teacher in assignments:
                        class_projection[(teacher, subject, group, class_name, day, period)] += 1

        teacher_projection = Counter()
        for teacher_name, days in teacher_tt.items():
            if not isinstance(days, list):
                malformed += 1
                timetable_malformed = True
                continue
            for day, slots in enumerate(days):
                if not isinstance(slots, list):
                    malformed += 1
                    timetable_malformed = True
                    continue
                for period, cell in enumerate(slots):
                    empty_fragments = 0
                    if isinstance(cell, str) and "||" in cell:
                        fragments = [fragment.strip() for fragment in cell.split("||")]
                        empty_fragments = sum(1 for fragment in fragments if not fragment)
                        invalid_fragments += empty_fragments
                    assignments = _teacher_cell(cell)
                    cell_is_malformed = (
                        not isinstance(cell, str)
                        or (
                            cell.strip() not in ("", "Free")
                            and (not assignments or empty_fragments)
                        )
                    )
                    if cell_is_malformed:
                        malformed_teacher_cells += 1
                        timetable_malformed = True
                    for subject, group, class_name in assignments:
                        teacher_projection[(teacher_name, subject, group, class_name, day, period)] += 1

        if timetable_malformed:
            uncertain_documents += 1
        elif class_projection != teacher_projection:
            inconsistent += 1
            valid_documents += 1
        else:
            comparable += 1
            valid_documents += 1
        if class_projection != teacher_projection:
            inconsistencies.append({
                "document_index": index,
                "class_only_count": sum((class_projection - teacher_projection).values()),
                "teacher_only_count": sum((teacher_projection - class_projection).values()),
            })

    return {
        "source_timetable_count": document_count,
        "valid_document_count": valid_documents,
        "skipped_document_count": skipped_documents,
        "uncertain_document_count": uncertain_documents,
        "inconsistent_document_count": inconsistent,
        "document_status_rules": {
            "comparable": "Both timetable containers and all nested cells are supported, and projections match.",
            "inconsistent": "Both timetable containers and all nested cells are supported, but projections differ.",
            "uncertain": "Timetable containers, day/slot arrays, or cells are malformed or unsupported.",
            "skipped": "The document is not an object or a timetable container is missing or not an object.",
        },
        "document_field_presence": {
            field: {"present_in_documents": field_presence[field], "missing_in_documents": document_count - field_presence[field]}
            for field in EXPECTED_FIELDS
        },
        "workload_row_count": workload_rows,
        "explicit_grouped_workload_count": grouped_workloads,
        "class_teacher_timetable_comparison": {
            "comparable_documents": comparable,
            "skipped_documents": skipped_documents,
            "uncertain_documents": uncertain_documents,
            "inconsistent_document_count": inconsistent,
            "inconsistencies": inconsistencies,
        },
        "malformed_or_incomplete_record_count": malformed,
        "malformed_class_timetable_cell_count": malformed_class_cells,
        "malformed_teacher_timetable_cell_count": malformed_teacher_cells,
        "invalid_assignment_fragment_count": invalid_fragments,
        "grouped_timetable_cell_count": grouped_cell_count,
        "grouped_timetable_assignment_count": grouped_assignment_count,
        "representative_document_structures": structures,
    }


def inventory_from_collection(collection: Any) -> dict[str, Any]:
    """Analyze a collection through count and streaming cursor interfaces."""
    document_count = collection.count_documents({})
    projection = {field: 1 for field in EXPECTED_FIELDS}
    inventory = analyze_documents(collection.find({}, projection=projection, batch_size=100))
    inventory["exact_document_count"] = document_count
    return inventory


def _write_reports(report: dict[str, Any], output_dir: Path) -> None:
    output_dir.mkdir(parents=True, exist_ok=True)
    (output_dir / "mongodb-inventory.json").write_text(
        json.dumps(_json_safe(report), indent=2), encoding="utf-8"
    )
    summary = [
        "# MongoDB Inventory Probe",
        "",
        f"- Connection status: {report['connection']['status']}",
        f"- Database: `{report['database']['name']}`",
        f"- Collection: `{report['database']['collection']}`",
        f"- Source timetables: {report['inventory']['source_timetable_count']}",
        f"- Workload rows: {report['inventory']['workload_row_count']}",
        f"- Grouped workload rows: {report['inventory']['explicit_grouped_workload_count']}",
        f"- Grouped timetable cells: {report['inventory']['grouped_timetable_cell_count']}",
        f"- Grouped timetable assignments: {report['inventory']['grouped_timetable_assignment_count']}",
        f"- Malformed/incomplete records: {report['inventory']['malformed_or_incomplete_record_count']}",
        f"- Class/teacher inconsistencies: {report['inventory']['class_teacher_timetable_comparison']['inconsistent_document_count']}",
        f"- Transaction status: {report['topology']['transaction_capability']}",
        "",
        "No production data was modified by this read-only probe.",
    ]
    (output_dir / "mongodb-inventory.md").write_text("\n".join(summary) + "\n", encoding="utf-8")


def run_probe(uri: str, database_name: str, output_dir: Path) -> dict[str, Any]:
    client = MongoClient(uri, serverSelectionTimeoutMS=5000, appname="SmartScheduleInventoryProbe")
    try:
        hello = client.admin.command("hello")
        database = client[database_name]
        collection = database["timetables"]
        inventory = inventory_from_collection(collection)
        collection_names = database.list_collection_names()
        metadata = {
            "exists": "timetables" in collection_names,
            "collection_count": len(collection_names),
            "index_names": sorted(collection.index_information().keys()),
        }
        report = {
            "connection": {"status": "connected"},
            "database": {"name": database_name, "collection": "timetables"},
            "collection_metadata": metadata,
            "inventory": inventory,
            "topology": {
                "transaction_capability": "unverified",
                "topology_type": hello.get("msg", "unknown") if hello else "unknown",
                "set_name_present": bool(hello.get("setName")),
                "logical_session_timeout_minutes": hello.get("logicalSessionTimeoutMinutes"),
            },
            "safety": {"production_data_modified": False, "credentials_printed": False},
        }
        _write_reports(report, output_dir)
        return report
    finally:
        client.close()


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-dir", default="phase1/reports")
    parser.add_argument("--database", default=os.getenv("MONGO_DB_NAME", "timetableDB"))
    args = parser.parse_args()
    uri = os.getenv("MONGO_URI")
    if not uri:
        raise SystemExit("MONGO_URI is not configured; no connection was attempted.")
    run_probe(uri, args.database, Path(args.output_dir))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
