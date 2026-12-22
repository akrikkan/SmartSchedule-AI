
"""Phase 2A Data Models: Teacher Absence and Temporary Replacements.

Defines schemas and entities for:
  - Teacher absences (date-specific, tied to permanent timetable lessons)
  - Temporary replacement recommendations (isolated from base schedule)
  - Candidate eligibility evaluations
  - Pydantic models for FastAPI endpoints
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date as Date, datetime, timezone
from typing import Any, Literal, Optional
from pydantic import BaseModel, Field, field_validator


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def validate_school_date(value: str) -> Date:
    """Validate a real school date in YYYY-MM-DD format (Monday-Friday)."""

    if (
        not isinstance(value, str)
        or len(value) != 10
        or value[4] != "-"
        or value[7] != "-"
    ):
        raise ValueError("Invalid date. Use YYYY-MM-DD.")

    try:
        parsed = Date.fromisoformat(value)

        if parsed.isoformat() != value:
            raise ValueError

    except (TypeError, ValueError):
        raise ValueError("Invalid date. Use YYYY-MM-DD.")

    if parsed.weekday() >= 5:
        raise ValueError("School days must be Monday-Friday.")

    return parsed


# ---------------------------------------------------------------------------
# 1. TeacherAbsenceDoc (Dataclass for Repository Storage)
# ---------------------------------------------------------------------------

@dataclass
class TeacherAbsenceDoc:
    tenant_id: str
    absence_id: str
    date: str
    day_of_week: str
    teacher_id: str
    reason: str | None = None
    status: Literal[
        "RECORDED",
        "SOLVED",
        "PARTIALLY_SOLVED",
        "CANCELLED",
    ] = "RECORDED"
    affected_lesson_ids: list[str] = field(default_factory=list)
    recorded_by: str = "admin"
    created_at: str = field(default_factory=utc_now_iso)

    def validate(self) -> None:
        parsed_date = validate_school_date(self.date)

        expected_day = parsed_date.strftime("%A")
        if self.day_of_week != expected_day:
            raise ValueError(
                f"Weekday mismatch. Expected {expected_day}, "
                f"received {self.day_of_week}."
            )

        if not self.tenant_id or not self.tenant_id.strip():
            raise ValueError("tenant_id must be non-empty.")

        if not self.absence_id or not self.absence_id.strip():
            raise ValueError("absence_id must be non-empty.")

        if not self.teacher_id or not self.teacher_id.strip():
            raise ValueError("teacher_id must be non-empty.")

        if not self.recorded_by or not self.recorded_by.strip():
            raise ValueError("recorded_by must be non-empty.")


# ---------------------------------------------------------------------------
# 2. TemporaryReplacementDoc (Dataclass for Repository Storage)
# ---------------------------------------------------------------------------

@dataclass
class TemporaryReplacementDoc:
    tenant_id: str
    replacement_id: str
    date: str
    day_of_week: str
    absence_id: str
    original_timetable_id: str
    original_version_id: str
    original_lesson_id: str
    original_teacher_id: str
    replacement_teacher_id: str | None
    period_index: int
    period_label: str
    period_time: str
    classes: list[str]
    subjects: list[str]
    group_name: str = "__ALL__"
    status: Literal[
        "PENDING",
        "PROPOSED",
        "NEEDS_REVIEW",
        "APPROVED",
        "REJECTED",
        "NO_VALID_REPLACEMENT",
    ] = "PROPOSED"
    validation_reasons: list[str] = field(default_factory=list)
    score: float = 0.0
    alternative_candidates: list[dict[str, Any]] = field(default_factory=list)
    decided_by: str | None = None
    decided_at: str | None = None
    decision_note: str | None = None
    created_at: str = field(default_factory=utc_now_iso)

    def validate(self) -> None:
        parsed_date = validate_school_date(self.date)

        expected_day = parsed_date.strftime("%A")
        if self.day_of_week != expected_day:
            raise ValueError(
                f"Weekday mismatch. Expected {expected_day}, "
                f"received {self.day_of_week}."
            )

        if not self.tenant_id or not self.tenant_id.strip():
            raise ValueError("tenant_id must be non-empty.")

        if not 1 <= self.period_index <= 9:
            raise ValueError(
                f"period_index must be 1..9, got {self.period_index}."
            )

        if not self.original_lesson_id:
            raise ValueError("original_lesson_id must be non-empty.")

        if not self.original_teacher_id:
            raise ValueError("original_teacher_id must be non-empty.")

        if not self.classes:
            raise ValueError("At least one class is required.")

        if not self.subjects:
            raise ValueError("At least one subject is required.")

        if self.status == "APPROVED" and not self.replacement_teacher_id:
            raise ValueError(
                "An approved replacement must have a replacement teacher."
            )


# ---------------------------------------------------------------------------
# 3. CandidateEvaluation (In-Memory Eligibility Assessment)
# ---------------------------------------------------------------------------

@dataclass
class CandidateEvaluation:
    teacher_id: str
    eligible: bool
    reasons: list[str] = field(default_factory=list)
    has_verified_qualification: bool = False
    has_approved_teaching_assignment: bool = False
    is_formal_degree: bool = False
    is_confirmed_available: bool = False
    current_day_periods: int = 0
    current_covers_today: int = 0
    score: float = 0.0


# ---------------------------------------------------------------------------
# 4. Pydantic API Models (Pydantic v1 compatible)
# ---------------------------------------------------------------------------

class AbsenceCreateRequest(BaseModel):
    date: str
    teacher_id: str
    reason: Optional[str] = None

    @field_validator("date")
    @classmethod
    def validate_date(cls, value: str) -> str:
        validate_school_date(value)
        return value

    @field_validator("teacher_id")
    @classmethod
    def validate_teacher_id(cls, value: str) -> str:
        if not value or not value.strip():
            raise ValueError("teacher_id is required.")
        return value.strip()


class AbsenceResponse(BaseModel):
    absence_id: str
    date: str
    day_of_week: str
    teacher_id: str
    status: str
    affected_lesson_ids: list[str]
    created_at: str


class AffectedLessonResponse(BaseModel):
    lesson_id: str
    day: str
    period_index: int
    period_label: str
    period_time: str
    classes: list[str]
    subjects: list[str]
    is_group_or_parallel: bool


class RecommendationRequest(BaseModel):
    """No client-provided availability overrides.

    Candidate availability and qualifications must be checked
    using trusted server-side records.
    """
    pass


class ReplacementDecisionRequest(BaseModel):
    decision_note: Optional[str] = None
    decided_by: Optional[str] = None


class ReplacementResponse(BaseModel):
    replacement_id: str
    date: str
    day_of_week: str
    original_lesson_id: str
    original_teacher_id: str
    replacement_teacher_id: Optional[str]
    period_index: int
    period_label: str
    period_time: str
    classes: list[str]
    subjects: list[str]
    group_name: str
    status: str
    validation_reasons: list[str]
    score: float
    decided_by: Optional[str]
    decided_at: Optional[str]
