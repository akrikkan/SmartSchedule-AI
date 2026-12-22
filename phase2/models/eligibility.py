
"""Phase 2B: Trusted Teacher Eligibility Models.

These records are separate from imported timetable assignments.
Only administrator-approved teaching permissions and explicitly
confirmed date/period availability can be used for recommendations.
"""

from dataclasses import dataclass, field
from datetime import date as Date, datetime, timezone
from typing import Literal


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _require_text(value: object, field_name: str) -> None:
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{field_name} must be a non-empty string.")


def _validate_optional_text(
    value: object,
    field_name: str,
) -> None:
    if value is not None and not isinstance(value, str):
        raise ValueError(f"{field_name} must be a string or None.")


def _validate_school_date(value: str) -> Date:
    if (
        not isinstance(value, str)
        or len(value) != 10
        or value[4] != "-"
        or value[7] != "-"
    ):
        raise ValueError("Date must use YYYY-MM-DD format.")

    try:
        parsed = Date.fromisoformat(value)
        if parsed.isoformat() != value:
            raise ValueError
    except (TypeError, ValueError):
        raise ValueError("Date must use YYYY-MM-DD format.")

    if parsed.weekday() >= 5:
        raise ValueError("School dates must be Monday-Friday.")

    return parsed


@dataclass
class ApprovedTeachingAssignmentDoc:
    """Administrator-approved permission to teach a subject to a class/group."""

    tenant_id: str
    approval_id: str
    teacher_id: str
    subject_code: str
    class_id: str
    group_name: str | None = None

    status: Literal["PENDING", "APPROVED", "REVOKED"] = "PENDING"
    approved_by: str | None = None
    approved_at: str | None = None
    source_note: str | None = None
    created_at: str = field(default_factory=_utc_now)

    def validate(self) -> None:
        required = {
            "tenant_id": self.tenant_id,
            "approval_id": self.approval_id,
            "teacher_id": self.teacher_id,
            "subject_code": self.subject_code,
            "class_id": self.class_id,
        }

        for field_name, value in required.items():
            _require_text(value, field_name)

        if self.group_name is not None:
            _require_text(self.group_name, "group_name")

        _validate_optional_text(self.approved_by, "approved_by")
        _validate_optional_text(self.approved_at, "approved_at")
        _validate_optional_text(self.source_note, "source_note")
        _require_text(self.created_at, "created_at")

        if self.status not in ("PENDING", "APPROVED", "REVOKED"):
            raise ValueError("Invalid teaching assignment status.")

        if self.status == "APPROVED":
            _require_text(
                self.approved_by,
                "approved_by",
            )
            _require_text(
                self.approved_at,
                "approved_at",
            )


@dataclass
class TeacherAvailabilityDoc:
    """Explicit administrator-confirmed availability for one date and period."""

    tenant_id: str
    availability_id: str
    teacher_id: str
    date: str
    period_index: int

    status: Literal[
        "PENDING",
        "CONFIRMED_AVAILABLE",
        "CONFIRMED_UNAVAILABLE",
    ] = "PENDING"

    confirmed_by: str | None = None
    confirmed_at: str | None = None
    source_note: str | None = None
    created_at: str = field(default_factory=_utc_now)

    def validate(self) -> None:
        required = {
            "tenant_id": self.tenant_id,
            "availability_id": self.availability_id,
            "teacher_id": self.teacher_id,
        }

        for field_name, value in required.items():
            _require_text(value, field_name)

        _validate_school_date(self.date)

        if (
            isinstance(self.period_index, bool)
            or not isinstance(self.period_index, int)
            or not 1 <= self.period_index <= 9
        ):
            raise ValueError("period_index must be an integer between 1 and 9.")

        if self.status not in (
            "PENDING",
            "CONFIRMED_AVAILABLE",
            "CONFIRMED_UNAVAILABLE",
        ):
            raise ValueError("Invalid teacher availability status.")

        _validate_optional_text(self.confirmed_by, "confirmed_by")
        _validate_optional_text(self.confirmed_at, "confirmed_at")
        _validate_optional_text(self.source_note, "source_note")
        _require_text(self.created_at, "created_at")

        if self.status in (
            "CONFIRMED_AVAILABLE",
            "CONFIRMED_UNAVAILABLE",
        ):
            _require_text(self.confirmed_by, "confirmed_by")
            _require_text(self.confirmed_at, "confirmed_at")
