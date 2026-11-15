"""Read-only Phase 1B workload import and dry-run reporting.

This module reads the project's five-sheet XLSX workload format without a
database dependency. It preserves source rows and prepares normalized records
for a later, approved ``smartschedule`` import.
"""

from __future__ import annotations

from collections import Counter, defaultdict
from dataclasses import asdict, dataclass
from hashlib import sha256
from pathlib import Path
from typing import Any, Iterable
from zipfile import ZipFile
from xml.etree import ElementTree


_MAIN_NS = "http://schemas.openxmlformats.org/spreadsheetml/2006/main"
_REL_NS = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
_NS = {"m": _MAIN_NS, "r": _REL_NS}
_UNRESOLVED_TEACHERS = {"sinhala teacher"}
_REQUIRED_SHEETS = ("Setup", "Classes", "Subjects", "Teachers", "Workloads")


@dataclass(frozen=True)
class SourceRow:
    worksheet: str
    row: int
    values: dict[str, str]


@dataclass(frozen=True)
class NormalizedWorkload:
    source_worksheet: str
    source_row: int
    teacher_text: str
    class_name: str
    subject_text: str
    group_name: str | None
    no_of_periods: int | None
    source_values: dict[str, str]
    status: str


@dataclass(frozen=True)
class ValidationIssue:
    code: str
    message: str
    worksheet: str | None = None
    row: int | None = None
    details: dict[str, Any] | None = None


@dataclass
class WorkloadImportPreview:
    source_file_name: str
    source_sha256: str
    parser_version: str
    setup: dict[str, str]
    classes: list[str]
    subjects: list[str]
    teachers: list[dict[str, str]]
    workload_rows: list[SourceRow]
    normalized_workloads: list[NormalizedWorkload]
    issues: list[ValidationIssue]
    duplicate_rows: list[dict[str, Any]]
    repeated_class_subjects: list[dict[str, Any]]
    empty_workload_classes: list[str]

    @property
    def unresolved_teacher_count(self) -> int:
        return sum(
            issue.code == "UNRESOLVED_TEACHER" for issue in self.issues
        )

    @property
    def ready_for_generation(self) -> bool:
        blocking = {
            "MISSING_TEACHER_REFERENCE",
            "MISSING_CLASS_REFERENCE",
            "MISSING_SUBJECT_REFERENCE",
            "INVALID_PERIOD_COUNT",
            "UNRESOLVED_TEACHER",
            "MALFORMED_WORKLOAD_ROW",
            "REPEATED_CLASS_SUBJECT",
        }
        return not any(issue.code in blocking for issue in self.issues)

    def to_dict(self) -> dict[str, Any]:
        return {
            "source_file_name": self.source_file_name,
            "source_sha256": self.source_sha256,
            "parser_version": self.parser_version,
            "setup": self.setup,
            "classes": self.classes,
            "subjects": self.subjects,
            "teachers": self.teachers,
            "workload_rows": [asdict(row) for row in self.workload_rows],
            "normalized_workloads": [
                asdict(row) for row in self.normalized_workloads
            ],
            "issues": [asdict(issue) for issue in self.issues],
            "duplicate_rows": self.duplicate_rows,
            "repeated_class_subjects": self.repeated_class_subjects,
            "empty_workload_classes": self.empty_workload_classes,
            "statistics": {
                "workload_rows": len(self.workload_rows),
                "requested_periods": sum(
                    row.no_of_periods or 0
                    for row in self.normalized_workloads
                ),
                "unresolved_teachers": self.unresolved_teacher_count,
                "duplicate_records": len(self.duplicate_rows),
                "repeated_class_subjects": len(
                    self.repeated_class_subjects
                ),
                "empty_workload_classes": len(self.empty_workload_classes),
                "ready_for_generation": self.ready_for_generation,
            },
        }


def _column_number(reference: str) -> int:
    letters = "".join(character for character in reference if character.isalpha())
    number = 0
    for character in letters:
        number = number * 26 + ord(character.upper()) - ord("A") + 1
    return number


def _cell_value(cell: ElementTree.Element, shared_strings: list[str]) -> str:
    value = cell.find(f"{{{_MAIN_NS}}}v")
    inline = cell.find(f"{{{_MAIN_NS}}}is")
    cell_type = cell.attrib.get("t")
    if cell_type == "inlineStr" and inline is not None:
        return "".join(
            text.text or ""
            for text in inline.iter(f"{{{_MAIN_NS}}}t")
        )
    if value is None:
        return ""
    raw = value.text or ""
    if cell_type == "s":
        return shared_strings[int(raw)]
    return raw


def _read_xlsx(path: Path) -> dict[str, list[SourceRow]]:
    with ZipFile(path) as workbook:
        shared_strings: list[str] = []
        if "xl/sharedStrings.xml" in workbook.namelist():
            root = ElementTree.fromstring(workbook.read("xl/sharedStrings.xml"))
            shared_strings = [
                "".join(
                    text.text or ""
                    for text in string_item.iter(f"{{{_MAIN_NS}}}t")
                )
                for string_item in root.findall(f"{{{_MAIN_NS}}}si")
            ]

        workbook_root = ElementTree.fromstring(
            workbook.read("xl/workbook.xml")
        )
        relationships = ElementTree.fromstring(
            workbook.read("xl/_rels/workbook.xml.rels")
        )
        targets = {
            relationship.attrib["Id"]: relationship.attrib["Target"]
            for relationship in relationships
        }
        sheets: dict[str, list[SourceRow]] = {}
        sheets_element = workbook_root.find(f"{{{_MAIN_NS}}}sheets")
        for sheet in sheets_element if sheets_element is not None else []:
            name = sheet.attrib["name"]
            relationship_id = sheet.attrib[f"{{{_REL_NS}}}id"]
            target = targets[relationship_id].lstrip("/")
            if not target.startswith("xl/"):
                target = f"xl/{target}"
            root = ElementTree.fromstring(workbook.read(target))
            rows: list[SourceRow] = []
            sheet_data = root.find(f"{{{_MAIN_NS}}}sheetData")
            if sheet_data is None:
                sheets[name] = rows
                continue
            for row in sheet_data.findall(f"{{{_MAIN_NS}}}row"):
                values: dict[str, str] = {}
                for cell in row.findall(f"{{{_MAIN_NS}}}c"):
                    reference = cell.attrib.get("r", "")
                    values[
                        reference.rstrip("0123456789")
                    ] = _cell_value(cell, shared_strings)
                rows.append(
                    SourceRow(
                        worksheet=name,
                        row=int(row.attrib["r"]),
                        values=values,
                    )
                )
            sheets[name] = rows
        return sheets


def _table(rows: list[SourceRow]) -> tuple[list[str], list[SourceRow]]:
    if not rows:
        return [], []
    headers = list(rows[0].values.values())
    records = []
    for row in rows[1:]:
        records.append(
            SourceRow(
                worksheet=row.worksheet,
                row=row.row,
                values={
                    header: row.values.get(column, "")
                    for column, header in zip(rows[0].values, headers)
                },
            )
        )
    return headers, records


def _text(value: str) -> str:
    return value.strip()


def _positive_integer(value: str) -> int | None:
    text = _text(value)
    if not text or not text.isdigit() or int(text) <= 0:
        return None
    return int(text)


def dry_run_workbook(path: str | Path) -> WorkloadImportPreview:
    """Parse and validate a workbook without writing files or databases."""
    source = Path(path)
    sheets = _read_xlsx(source)
    issues: list[ValidationIssue] = []
    missing_sheets = [
        name for name in _REQUIRED_SHEETS if name not in sheets
    ]
    for name in missing_sheets:
        issues.append(
            ValidationIssue(
                code="MISSING_SHEET",
                message=f"Required worksheet '{name}' is missing.",
            )
        )

    setup_headers, setup_rows = _table(sheets.get("Setup", []))
    setup = setup_rows[0].values if setup_rows else {}
    class_headers, class_rows = _table(sheets.get("Classes", []))
    subject_headers, subject_rows = _table(sheets.get("Subjects", []))
    teacher_headers, teacher_rows = _table(sheets.get("Teachers", []))
    workload_headers, workload_rows = _table(sheets.get("Workloads", []))
    del setup_headers, class_headers, subject_headers, teacher_headers

    classes = [_text(row.values.get("ClassName", "")) for row in class_rows]
    subjects = [_text(row.values.get("SubjectName", "")) for row in subject_rows]
    teachers = [
        {key: _text(value) for key, value in row.values.items()}
        for row in teacher_rows
    ]
    teacher_names = {row.get("TeacherName", "") for row in teachers}
    class_names = set(classes)
    subject_names = set(subjects)
    normalized: list[NormalizedWorkload] = []
    key_rows: dict[tuple[str, str], list[NormalizedWorkload]] = defaultdict(list)
    exact_rows: dict[tuple[str, str, str, int | None], list[int]] = defaultdict(
        list
    )

    expected_workload_headers = {
        "TeacherName",
        "ClassName",
        "SubjectName",
        "NoOfPeriods",
    }
    if not expected_workload_headers.issubset(workload_headers):
        issues.append(
            ValidationIssue(
                code="MALFORMED_WORKLOAD_ROW",
                message="Workloads worksheet does not contain all required columns.",
                worksheet="Workloads",
            )
        )

    for row in workload_rows:
        values = row.values
        teacher = _text(values.get("TeacherName", ""))
        class_name = _text(values.get("ClassName", ""))
        subject = _text(values.get("SubjectName", ""))
        period_text = _text(values.get("NoOfPeriods", ""))
        periods = _positive_integer(period_text)
        status = "valid"
        if not teacher or not class_name or not subject:
            status = "malformed"
            issues.append(
                ValidationIssue(
                    code="MALFORMED_WORKLOAD_ROW",
                    message="Teacher, class, subject, and period fields are required.",
                    worksheet="Workloads",
                    row=row.row,
                )
            )
        if teacher and teacher not in teacher_names:
            status = "invalid_reference"
            issues.append(
                ValidationIssue(
                    code="MISSING_TEACHER_REFERENCE",
                    message=f"Teacher '{teacher}' is not listed in Teachers.",
                    worksheet="Workloads",
                    row=row.row,
                )
            )
        if class_name and class_name not in class_names:
            status = "invalid_reference"
            issues.append(
                ValidationIssue(
                    code="MISSING_CLASS_REFERENCE",
                    message=f"Class '{class_name}' is not listed in Classes.",
                    worksheet="Workloads",
                    row=row.row,
                )
            )
        if subject and subject not in subject_names:
            status = "invalid_reference"
            issues.append(
                ValidationIssue(
                    code="MISSING_SUBJECT_REFERENCE",
                    message=f"Subject '{subject}' is not listed in Subjects.",
                    worksheet="Workloads",
                    row=row.row,
                )
            )
        if periods is None:
            status = "invalid_period"
            issues.append(
                ValidationIssue(
                    code="INVALID_PERIOD_COUNT",
                    message=f"NoOfPeriods '{period_text}' must be a positive integer.",
                    worksheet="Workloads",
                    row=row.row,
                )
            )
        if teacher.casefold() in _UNRESOLVED_TEACHERS:
            status = "unresolved_teacher"
            issues.append(
                ValidationIssue(
                    code="UNRESOLVED_TEACHER",
                    message=f"Teacher '{teacher}' requires administrator resolution.",
                    worksheet="Workloads",
                    row=row.row,
                )
            )
        record = NormalizedWorkload(
            source_worksheet="Workloads",
            source_row=row.row,
            teacher_text=teacher,
            class_name=class_name,
            subject_text=subject,
            group_name=None,
            no_of_periods=periods,
            source_values=dict(values),
            status=status,
        )
        normalized.append(record)
        key_rows[(class_name, subject)].append(record)
        exact_rows[(teacher, class_name, subject, periods)].append(row.row)

    duplicate_rows = [
        {
            "teacher": key[0],
            "class_name": key[1],
            "subject": key[2],
            "no_of_periods": key[3],
            "source_rows": rows,
        }
        for key, rows in exact_rows.items()
        if len(rows) > 1
    ]
    repeated = [
        {
            "class_name": key[0],
            "subject": key[1],
            "source_rows": [row.source_row for row in rows],
            "teachers": [row.teacher_text for row in rows],
            "periods": [row.no_of_periods for row in rows],
        }
        for key, rows in key_rows.items()
        if key[0] and key[1] and len(rows) > 1
    ]
    for duplicate in duplicate_rows:
        issues.append(
            ValidationIssue(
                code="DUPLICATE_WORKLOAD_ROW",
                message="Exact workload record is repeated; preserve both source rows.",
                worksheet="Workloads",
                details=duplicate,
            )
        )
    for repeated_record in repeated:
        if len(set(repeated_record["teachers"])) > 1:
            issues.append(
                ValidationIssue(
                    code="REPEATED_CLASS_SUBJECT",
                    message=(
                        f"Class '{repeated_record['class_name']}' subject "
                        f"'{repeated_record['subject']}' is assigned to multiple "
                        "teachers without a group identity."
                    ),
                    worksheet="Workloads",
                    details=repeated_record,
                )
            )
    empty_classes = sorted(
        class_names - {row.class_name for row in normalized if row.class_name}
    )
    for class_name in empty_classes:
        issues.append(
            ValidationIssue(
                code="EMPTY_WORKLOAD_CLASS",
                message=f"Class '{class_name}' has no workload records.",
                worksheet="Classes",
                details={"class_name": class_name},
            )
        )
    return WorkloadImportPreview(
        source_file_name=source.name,
        source_sha256=sha256(source.read_bytes()).hexdigest(),
        parser_version="phase1b-workload-v1",
        setup=dict(setup),
        classes=classes,
        subjects=subjects,
        teachers=teachers,
        workload_rows=workload_rows,
        normalized_workloads=normalized,
        issues=issues,
        duplicate_rows=duplicate_rows,
        repeated_class_subjects=repeated,
        empty_workload_classes=empty_classes,
    )


def generator_workloads(
    preview: WorkloadImportPreview,
) -> list[dict[str, Any]]:
    """Return only verified, generator-shaped rows.

    The result is deliberately empty for unresolved or invalid rows; callers
    must resolve preview issues before constructing ``InputTeacher`` objects.
    """
    return [
        {
            "teacher_name": row.teacher_text,
            "class_name": row.class_name,
            "subject": row.subject_text,
            "no_of_periods": row.no_of_periods,
            "group_name": row.group_name,
            "source_worksheet": row.source_worksheet,
            "source_row": row.source_row,
        }
        for row in preview.normalized_workloads
        if row.status == "valid"
    ]
