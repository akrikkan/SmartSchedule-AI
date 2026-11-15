"""Administrator review for Phase 1B workload import previews.

The review state is intentionally in-memory. It does not mutate the source
preview, write a database, or mark records resolved without an explicit
administrator decision.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from typing import Any, Mapping

from workload_import import (
    NormalizedWorkload,
    WorkloadImportPreview,
)


SEPARATE_ASSIGNMENTS = "confirmed_separate_assignments"
ALTERNATIVE_TEACHERS = "confirmed_alternative_teacher_assignments"
GROUP_BASED_ASSIGNMENTS = "confirmed_group_based_assignments"
FURTHER_INVESTIGATION = "requires_further_investigation"
_CLASSIFICATIONS = {
    SEPARATE_ASSIGNMENTS,
    ALTERNATIVE_TEACHERS,
    GROUP_BASED_ASSIGNMENTS,
    FURTHER_INVESTIGATION,
}


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


@dataclass(frozen=True)
class ResolutionAudit:
    action: str
    resolved_by: str
    resolved_at: str
    original_value: dict[str, Any]
    approved_value: dict[str, Any]


@dataclass(frozen=True)
class TeacherResolution:
    placeholder: str
    verified_teacher: str
    resolved_by: str
    resolved_at: str


@dataclass(frozen=True)
class RepeatedCombinationResolution:
    class_name: str
    subject: str
    classification: str
    resolved_by: str
    resolved_at: str
    selected_teacher: str | None = None
    group_assignments: dict[int, str] | None = None


@dataclass(frozen=True)
class GeneratorReadiness:
    total_source_records: int
    resolved_records: int
    unresolved_records: int
    excluded_alternative_records: int
    approved_workload_requirements: list[dict[str, Any]]
    blocking_conflicts: list[dict[str, Any]]
    generator_ready: bool


@dataclass
class WorkloadReview:
    """Explicit, non-persistent decisions over an import preview."""

    preview: WorkloadImportPreview
    teacher_resolutions: dict[str, TeacherResolution] = field(default_factory=dict)
    repeated_resolutions: dict[
        tuple[str, str], RepeatedCombinationResolution
    ] = field(default_factory=dict)
    audit_records: list[ResolutionAudit] = field(default_factory=list)

    def __post_init__(self) -> None:
        self._source_rows = tuple(self.preview.workload_rows)
        self._source_workloads = tuple(self.preview.normalized_workloads)

    @property
    def source_records(self) -> tuple[NormalizedWorkload, ...]:
        return self._source_workloads

    def unresolved_teacher_records(self) -> list[NormalizedWorkload]:
        placeholders = {
            issue.row
            for issue in self.preview.issues
            if issue.code == "UNRESOLVED_TEACHER" and issue.row is not None
        }
        return [
            row for row in self._source_workloads if row.source_row in placeholders
        ]

    def repeated_combinations(self) -> list[dict[str, Any]]:
        return [dict(item) for item in self.preview.repeated_class_subjects]

    def empty_workload_classes(self) -> list[str]:
        return list(self.preview.empty_workload_classes)

    def resolve_teacher(
        self,
        placeholder: str,
        verified_teacher: str,
        resolved_by: str,
        resolved_at: str | None = None,
    ) -> None:
        """Map a placeholder to an existing verified teacher record."""
        timestamp = resolved_at or _now()
        placeholder_key = placeholder.strip().casefold()
        if not placeholder.strip():
            raise ValueError("Teacher placeholder is required.")
        if placeholder_key not in {
            row.teacher_text.casefold() for row in self.unresolved_teacher_records()
        }:
            raise ValueError(f"Unresolved teacher '{placeholder}' was not found.")
        verified = verified_teacher.strip()
        valid_teachers = {
            row.get("TeacherName", "").strip()
            for row in self.preview.teachers
        }
        if verified not in valid_teachers:
            raise ValueError(
                f"Verified teacher '{verified_teacher}' is not in the Teachers sheet."
            )
        if verified.casefold() in _placeholder_names():
            raise ValueError("An unresolved placeholder cannot be its own mapping.")
        if not resolved_by.strip():
            raise ValueError("resolved_by is required for an audit record.")
        resolution = TeacherResolution(
            placeholder=placeholder.strip(),
            verified_teacher=verified,
            resolved_by=resolved_by.strip(),
            resolved_at=timestamp,
        )
        self.teacher_resolutions[placeholder_key] = resolution
        self.audit_records.append(
            ResolutionAudit(
                action="teacher_resolution",
                resolved_by=resolution.resolved_by,
                resolved_at=timestamp,
                original_value={"teacher": placeholder.strip()},
                approved_value={"teacher": verified},
            )
        )

    def classify_repeated_combination(
        self,
        class_name: str,
        subject: str,
        classification: str,
        resolved_by: str,
        *,
        selected_teacher: str | None = None,
        group_assignments: Mapping[int, str] | None = None,
        resolved_at: str | None = None,
    ) -> None:
        """Record one explicit decision for a repeated class/subject key."""
        key = (class_name.strip(), subject.strip())
        combination = next(
            (
                item
                for item in self.preview.repeated_class_subjects
                if (item["class_name"], item["subject"]) == key
            ),
            None,
        )
        if combination is None:
            raise ValueError(f"Repeated combination {key!r} was not found.")
        if classification not in _CLASSIFICATIONS:
            raise ValueError(f"Unsupported classification: {classification}.")
        if not resolved_by.strip():
            raise ValueError("resolved_by is required for an audit record.")
        if classification == ALTERNATIVE_TEACHERS:
            if not selected_teacher or selected_teacher not in combination["teachers"]:
                raise ValueError(
                    "An approved alternative must select one source teacher."
                )
        if classification == GROUP_BASED_ASSIGNMENTS:
            groups = dict(group_assignments or {})
            source_rows = set(combination["source_rows"])
            if set(groups) != source_rows or any(not value.strip() for value in groups.values()):
                raise ValueError(
                    "Group-based approval requires a non-empty group for every "
                    "source row; group names must be supplied by the administrator."
                )
        elif group_assignments:
            raise ValueError(
                "Group assignments are only allowed for group-based approval."
            )
        timestamp = resolved_at or _now()
        resolution = RepeatedCombinationResolution(
            class_name=key[0],
            subject=key[1],
            classification=classification,
            resolved_by=resolved_by.strip(),
            resolved_at=timestamp,
            selected_teacher=selected_teacher,
            group_assignments=dict(group_assignments) if group_assignments else None,
        )
        self.repeated_resolutions[key] = resolution
        self.audit_records.append(
            ResolutionAudit(
                action="repeated_combination_resolution",
                resolved_by=resolution.resolved_by,
                resolved_at=timestamp,
                original_value={
                    "class_name": key[0],
                    "subject": key[1],
                    "source_rows": combination["source_rows"],
                    "teachers": combination["teachers"],
                    "periods": combination["periods"],
                },
                approved_value=asdict(resolution),
            )
        )

    def _teacher_for(self, row: NormalizedWorkload) -> str:
        resolution = self.teacher_resolutions.get(row.teacher_text.casefold())
        return resolution.verified_teacher if resolution else row.teacher_text

    def _approved_rows(self) -> list[NormalizedWorkload]:
        approved: list[NormalizedWorkload] = []
        for row in self._source_workloads:
            if row.status not in {"valid", "unresolved_teacher"}:
                continue
            if (
                row.teacher_text.casefold() in _placeholder_names()
                and row.teacher_text.casefold() not in self.teacher_resolutions
            ):
                continue
            key = (row.class_name, row.subject_text)
            resolution = self.repeated_resolutions.get(key)
            if resolution is None and key in {
                (item["class_name"], item["subject"])
                for item in self.preview.repeated_class_subjects
            }:
                continue
            if (
                resolution
                and resolution.classification == ALTERNATIVE_TEACHERS
                and row.teacher_text != resolution.selected_teacher
            ):
                continue
            if (
                resolution
                and resolution.classification == SEPARATE_ASSIGNMENTS
                and not resolution.group_assignments
            ):
                continue
            approved.append(row)
        return approved

    def _validate_approved_requirements(
        self, requirements: list[dict[str, Any]]
    ) -> list[dict[str, Any]]:
        """Mirror validate_workload_assignments without importing OR-Tools."""
        errors: list[dict[str, Any]] = []
        seen: dict[tuple[str, str, str | None], list[str]] = {}
        classes = set(self.preview.classes)
        subjects = set(self.preview.subjects)
        teachers = {
            item.get("TeacherName", "").strip()
            for item in self.preview.teachers
        }
        groups_by_class: dict[str, set[str]] = {}
        for item in requirements:
            group = item["group_name"]
            if group:
                groups_by_class.setdefault(item["class_name"], set()).add(group)
            key = (item["class_name"], item["subject"], group)
            seen.setdefault(key, []).append(item["teacher_name"])
            if (
                not item["teacher_name"]
                or item["teacher_name"] not in teachers
                or item["class_name"] not in classes
                or item["subject"] not in subjects
                or not isinstance(item["no_of_periods"], int)
                or item["no_of_periods"] <= 0
            ):
                errors.append(
                    {
                        "code": "INVALID_APPROVED_REQUIREMENT",
                        "source_row": item.get("source_row"),
                    }
                )
        for (class_name, subject, group), teachers in seen.items():
            if group and len(teachers) > 1:
                errors.append(
                    {
                        "code": "DUPLICATE_GROUP_ASSIGNMENT",
                        "class_name": class_name,
                        "subject": subject,
                        "group_name": group,
                        "teachers": teachers,
                    }
                )
            elif not group and len(set(teachers)) > 1:
                errors.append(
                    {
                        "code": "DUPLICATE_SUBJECT",
                        "class_name": class_name,
                        "subject": subject,
                        "teachers": teachers,
                    }
                )
        return errors

    def readiness(self) -> GeneratorReadiness:
        blocking: list[dict[str, Any]] = []
        for issue in self.preview.issues:
            if issue.code in {
                "MISSING_TEACHER_REFERENCE",
                "MISSING_CLASS_REFERENCE",
                "MISSING_SUBJECT_REFERENCE",
                "INVALID_PERIOD_COUNT",
                "MALFORMED_WORKLOAD_ROW",
                "DUPLICATE_WORKLOAD_ROW",
            }:
                blocking.append(asdict(issue))
        for row in self.unresolved_teacher_records():
            if row.teacher_text.casefold() not in self.teacher_resolutions:
                blocking.append(
                    {
                        "code": "UNRESOLVED_TEACHER",
                        "source_row": row.source_row,
                        "teacher": row.teacher_text,
                    }
                )
        repeated_keys = {
            (item["class_name"], item["subject"])
            for item in self.preview.repeated_class_subjects
        }
        for key in repeated_keys:
            decision = self.repeated_resolutions.get(key)
            if decision is None or decision.classification == FURTHER_INVESTIGATION:
                blocking.append(
                    {
                        "code": "UNRESOLVED_REPEATED_COMBINATION",
                        "class_name": key[0],
                        "subject": key[1],
                    }
                )
            elif (
                decision.classification == SEPARATE_ASSIGNMENTS
                and not decision.group_assignments
            ):
                blocking.append(
                    {
                        "code": "SEPARATE_ASSIGNMENTS_REQUIRE_GROUPS",
                        "class_name": key[0],
                        "subject": key[1],
                        "source_rows": next(
                            item["source_rows"]
                            for item in self.preview.repeated_class_subjects
                            if (item["class_name"], item["subject"]) == key
                        ),
                    }
                )
        approved = self._approved_rows()
        resolved = [
            row
            for row in self._source_workloads
            if row.status in {"valid", "unresolved_teacher"}
            and (
                row.teacher_text.casefold() not in _placeholder_names()
                or row.teacher_text.casefold() in self.teacher_resolutions
            )
            and (
                (row.class_name, row.subject_text) not in repeated_keys
                or (row.class_name, row.subject_text) in self.repeated_resolutions
            )
        ]
        approved_requirements = [
            {
                "teacher_name": self._teacher_for(row),
                "class_name": row.class_name,
                "subject": row.subject_text,
                "group_name": (
                    self.repeated_resolutions[(row.class_name, row.subject_text)]
                    .group_assignments.get(row.source_row)
                    if (row.class_name, row.subject_text) in self.repeated_resolutions
                    and self.repeated_resolutions[
                        (row.class_name, row.subject_text)
                    ].group_assignments
                    else row.group_name
                ),
                "no_of_periods": row.no_of_periods,
                "source_worksheet": row.source_worksheet,
                "source_row": row.source_row,
            }
            for row in approved
        ]
        blocking.extend(
            self._validate_approved_requirements(approved_requirements)
        )
        excluded_alternatives = sum(
            len(next(
                item["source_rows"]
                for item in self.preview.repeated_class_subjects
                if (item["class_name"], item["subject"]) == key
            )) - 1
            for key, item in self.repeated_resolutions.items()
            if item.classification == ALTERNATIVE_TEACHERS
        )
        return GeneratorReadiness(
            total_source_records=len(self._source_rows),
            resolved_records=len(resolved),
            unresolved_records=len(self._source_rows) - len(resolved),
            excluded_alternative_records=excluded_alternatives,
            approved_workload_requirements=approved_requirements,
            blocking_conflicts=blocking,
            generator_ready=not blocking,
        )

    def to_dict(self) -> dict[str, Any]:
        readiness = self.readiness()
        return {
            "source_records": [asdict(row) for row in self._source_workloads],
            "unresolved_teacher_records": [
                asdict(row) for row in self.unresolved_teacher_records()
            ],
            "repeated_combinations": self.repeated_combinations(),
            "empty_workload_classes": self.empty_workload_classes(),
            "teacher_resolutions": [
                asdict(item) for item in self.teacher_resolutions.values()
            ],
            "repeated_resolutions": [
                asdict(item) for item in self.repeated_resolutions.values()
            ],
            "audit_records": [asdict(item) for item in self.audit_records],
            "readiness": asdict(readiness),
        }


def _placeholder_names() -> set[str]:
    return {"sinhala teacher"}
