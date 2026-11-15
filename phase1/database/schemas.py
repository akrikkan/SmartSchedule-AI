"""Phase 1E: Database Schemas for smartschedule MongoDB Database.

Defines strongly-typed, validated schemas for the 16 core collections:
  1. users
  2. teachers
  3. subjects
  4. classes
  5. class_groups
  6. classrooms
  7. teacher_subject_assignments
  8. teacher_qualifications
  9. workload_rows
  10. workload_requirements
  11. timetables
  12. timetable_versions
  13. timetable_lessons
  14. import_runs
  15. import_conflicts
  16. audit_logs

Architecture principles:
  - Multi-tenant readiness: tenantId and ownerId on all root entities.
  - Source provenance: sourceFileSha256, sourceRow, sourcePage, sourceQuadrant.
  - Immutability: base timetable versions and lessons are read-only once published.
  - Separation of concerns: replacement assignments and temporary absence covers
    are decoupled from the permanent base timetable.
  - Zero invention: unverified attributes (rooms, groups, qualifications) remain None/unreviewed.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, Literal


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


# ---------------------------------------------------------------------------
# 1. users
# ---------------------------------------------------------------------------

@dataclass
class UserDoc:
    tenant_id: str
    clerk_user_id: str
    email: str
    role: Literal["super_admin", "school_admin", "academic_admin", "teacher"]
    full_name: str
    teacher_id: str | None = None
    active: bool = True
    created_at: str = field(default_factory=utc_now_iso)
    updated_at: str = field(default_factory=utc_now_iso)

    def validate(self) -> None:
        if not self.tenant_id or not self.tenant_id.strip():
            raise ValueError("tenant_id must be non-empty")
        if not self.clerk_user_id or not self.clerk_user_id.strip():
            raise ValueError("clerk_user_id must be non-empty")
        if "@" not in self.email:
            raise ValueError(f"Invalid email: {self.email}")


# ---------------------------------------------------------------------------
# 2. teachers
# ---------------------------------------------------------------------------

@dataclass
class TeacherDoc:
    tenant_id: str
    teacher_id: str  # Unique slug or UUID within tenant
    name: str  # Exact displayed name from source (e.g. 'MISS.MM.JUHAINA')
    normalized_name: str  # Lowercase trimmed name for lookup
    active: bool = True
    employee_code: str | None = None  # None if not present in source; never invented
    department_id: str | None = None
    main_subject_code: str | None = None
    max_periods_per_day: int = 7
    max_periods_per_week: int = 35
    max_cover_per_day: int = 2
    max_cover_per_week: int = 5
    is_placeholder: bool = False  # True for unresolved identities like 'Sinhala Teacher'
    created_at: str = field(default_factory=utc_now_iso)
    updated_at: str = field(default_factory=utc_now_iso)

    def validate(self) -> None:
        if not self.name or not self.name.strip():
            raise ValueError("teacher name must be non-empty")
        if self.max_periods_per_day < 1 or self.max_periods_per_week < 1:
            raise ValueError("workload limits must be positive integers")


# ---------------------------------------------------------------------------
# 3. subjects
# ---------------------------------------------------------------------------

@dataclass
class SubjectDoc:
    tenant_id: str
    code: str  # e.g. 'TAM', 'ENG', 'MAT', 'SCI'
    name: str
    department_id: str | None = None
    is_lab: bool = False
    is_parallel_bucket: bool = False
    active: bool = True
    created_at: str = field(default_factory=utc_now_iso)
    updated_at: str = field(default_factory=utc_now_iso)

    def validate(self) -> None:
        if not self.code or not self.code.strip():
            raise ValueError("subject code must be non-empty")


# ---------------------------------------------------------------------------
# 4. classes
# ---------------------------------------------------------------------------

@dataclass
class ClassDoc:
    tenant_id: str
    class_id: str  # e.g. '10A', '12Arts', '2'
    name: str
    grade_level: int | None = None
    section: str | None = None
    home_room_id: str | None = None  # None if room not yet mapped
    active: bool = True
    created_at: str = field(default_factory=utc_now_iso)
    updated_at: str = field(default_factory=utc_now_iso)

    def validate(self) -> None:
        if not self.name or not self.name.strip():
            raise ValueError("class name must be non-empty")


# ---------------------------------------------------------------------------
# 5. class_groups
# ---------------------------------------------------------------------------

@dataclass
class ClassGroupDoc:
    tenant_id: str
    group_id: str  # Unique group ID
    class_id: str
    group_name: str  # e.g. 'Commerce Stream', 'Art Elective'
    created_at: str = field(default_factory=utc_now_iso)

    def validate(self) -> None:
        if not self.class_id or not self.group_name:
            raise ValueError("class_id and group_name must be non-empty")


# ---------------------------------------------------------------------------
# 6. classrooms
# ---------------------------------------------------------------------------

@dataclass
class ClassroomDoc:
    tenant_id: str
    room_id: str
    name: str
    room_type: Literal["standard", "science_lab", "computer_lab", "hall"] = "standard"
    capacity: int | None = None
    is_available: bool = True
    created_at: str = field(default_factory=utc_now_iso)

    def validate(self) -> None:
        if not self.name:
            raise ValueError("room name must be non-empty")


# ---------------------------------------------------------------------------
# 7. teacher_subject_assignments
# ---------------------------------------------------------------------------

@dataclass
class TeacherSubjectAssignmentDoc:
    tenant_id: str
    teacher_id: str
    subject_code: str
    class_id: str
    weekly_periods: int
    is_primary: bool = True
    group_name: str | None = None
    source: Literal["imported_workload", "imported_pdf_timetable", "manual"] = "imported_pdf_timetable"
    created_at: str = field(default_factory=utc_now_iso)

    def validate(self) -> None:
        if self.weekly_periods < 1:
            raise ValueError("weekly_periods must be >= 1")


# ---------------------------------------------------------------------------
# 8. teacher_qualifications
# ---------------------------------------------------------------------------

@dataclass
class TeacherQualificationDoc:
    tenant_id: str
    teacher_id: str
    subject_code: str
    level: int = 3  # Default 3 (1-5)
    is_primary: bool = False
    is_formal: bool = False  # False: historical assignment does NOT prove formal degree
    source: Literal["manual", "imported"] = "imported"
    reviewed: bool = False  # Must be explicitly confirmed by administrator
    reviewed_by: str | None = None
    reviewed_at: str | None = None
    created_at: str = field(default_factory=utc_now_iso)

    def validate(self) -> None:
        if not 1 <= self.level <= 5:
            raise ValueError("qualification level must be between 1 and 5")


# ---------------------------------------------------------------------------
# 9. workload_rows
# ---------------------------------------------------------------------------

@dataclass
class WorkloadRowDoc:
    tenant_id: str
    import_run_id: str
    source_file_sha256: str
    source_row: int
    teacher_name: str
    class_name: str
    subject_name: str
    no_of_periods: int
    raw_columns: dict[str, str] = field(default_factory=dict)
    created_at: str = field(default_factory=utc_now_iso)

    def validate(self) -> None:
        if self.no_of_periods < 1:
            raise ValueError("no_of_periods must be >= 1")


# ---------------------------------------------------------------------------
# 10. workload_requirements
# ---------------------------------------------------------------------------

@dataclass
class WorkloadRequirementDoc:
    tenant_id: str
    import_run_id: str
    teacher_id: str
    class_id: str
    subject_code: str
    required_periods: int
    group_name: str = "__ALL__"
    source_rows: list[int] = field(default_factory=list)
    created_at: str = field(default_factory=utc_now_iso)

    def validate(self) -> None:
        if self.required_periods < 1:
            raise ValueError("required_periods must be >= 1")


# ---------------------------------------------------------------------------
# 11. timetables
# ---------------------------------------------------------------------------

@dataclass
class TimetableDoc:
    tenant_id: str
    timetable_id: str
    owner_id: str  # Clerk user ID or school admin ID
    title: str
    academic_year: str = "2026"
    active_version_id: str | None = None
    created_at: str = field(default_factory=utc_now_iso)
    updated_at: str = field(default_factory=utc_now_iso)

    def validate(self) -> None:
        if not self.title or not self.title.strip():
            raise ValueError("timetable title must be non-empty")


# ---------------------------------------------------------------------------
# 12. timetable_versions
# ---------------------------------------------------------------------------

@dataclass
class TimetableVersionDoc:
    tenant_id: str
    version_id: str
    timetable_id: str
    version_no: int
    version_name: str
    kind: Literal["base", "restore", "draft", "proposed"] = "base"
    is_immutable: bool = True  # Base versions cannot be modified after publishing
    source_hash: str | None = None
    created_by: str = "system"
    note: str = ""
    created_at: str = field(default_factory=utc_now_iso)

    def validate(self) -> None:
        if self.version_no < 1:
            raise ValueError("version_no must be >= 1")


# ---------------------------------------------------------------------------
# 13. timetable_lessons
# ---------------------------------------------------------------------------

@dataclass
class TimetableLessonDoc:
    tenant_id: str
    lesson_id: str
    timetable_id: str
    version_id: str
    teacher_id: str
    day: str  # Monday..Friday
    period_index: int  # 1..9
    period_label: str  # P1..P9
    period_time: str  # e.g. '7:40 - 8:25'
    classes: list[str]
    subjects: list[str]
    is_group_or_parallel: bool = False
    classroom_id: str | None = None  # None until room is mapped
    source_page: int | None = None
    source_quadrant: str | None = None
    raw_evidence: str = ""
    is_temporary_replacement: bool = False  # False for base schedule
    replacement_date: str | None = None  # Only set for date-specific temporary covers
    created_at: str = field(default_factory=utc_now_iso)

    def validate(self) -> None:
        if not 1 <= self.period_index <= 9:
            raise ValueError("period_index must be between 1 and 9")
        if not self.classes:
            raise ValueError("lesson must have at least one assigned class")
        if not self.subjects:
            raise ValueError("lesson must have at least one assigned subject")


# ---------------------------------------------------------------------------
# 14. import_runs
# ---------------------------------------------------------------------------

@dataclass
class ImportRunDoc:
    tenant_id: str
    import_run_id: str
    source_type: Literal["excel_workload", "pdf_timetable", "legacy_db"]
    source_file_name: str
    source_file_sha256: str
    parser_version: str
    status: Literal["dry_run", "approved", "committed", "failed", "rolled_back"]
    total_records_processed: int
    assigned_count: int
    blank_count: int
    unresolved_count: int
    conflict_count: int
    report_path: str
    executed_by: str
    created_at: str = field(default_factory=utc_now_iso)

    def validate(self) -> None:
        if len(self.source_file_sha256) != 64:
            raise ValueError("source_file_sha256 must be a 64-character SHA-256 hex string")


# ---------------------------------------------------------------------------
# 15. import_conflicts
# ---------------------------------------------------------------------------

@dataclass
class ImportConflictDoc:
    tenant_id: str
    conflict_id: str
    import_run_id: str
    conflict_code: str
    entity_type: str
    entity_identifier: str
    description: str
    raw_evidence: str
    severity: Literal["blocking", "warning", "info"] = "warning"
    resolved: bool = False
    resolution_note: str | None = None
    resolved_by: str | None = None
    resolved_at: str | None = None
    created_at: str = field(default_factory=utc_now_iso)


# ---------------------------------------------------------------------------
# 16. audit_logs
# ---------------------------------------------------------------------------

@dataclass
class AuditLogDoc:
    tenant_id: str
    log_id: str
    actor_user_id: str
    action: str
    entity: str
    entity_id: str
    before_state: dict[str, Any] | None = None
    after_state: dict[str, Any] | None = None
    ip_address: str | None = None
    created_at: str = field(default_factory=utc_now_iso)

    def validate(self) -> None:
        if not self.action or not self.entity:
            raise ValueError("action and entity must be non-empty")

