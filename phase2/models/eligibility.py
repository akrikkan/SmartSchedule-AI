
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


def _validate_school_date(value: str) -> Date:
    try:
        parsed = Date.fromisoformat(value)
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
            if not value or not value.strip():
                raise ValueError(f"{field_name} must be non-empty.")

        if self.status == "APPROVED":
            if not self.approved_by or not self.approved_by.strip():
                raise ValueError(
                    "An approved assignment must identify the approving administrator."
                )
            if not self.approved_at:
                raise ValueError(
                    "An approved assignment must have an approval timestamp."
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
            if not value or not value.strip():
                raise ValueError(f"{field_name} must be non-empty.")

        _validate_school_date(self.date)

        if not 1 <= self.period_index <= 9:
            raise ValueError("period_index must be between 1 and 9.")

        if self.status in (
            "CONFIRMED_AVAILABLE",
            "CONFIRMED_UNAVAILABLE",
        ):
            if not self.confirmed_by or not self.confirmed_by.strip():
                raise ValueError(
                    "Confirmed availability must identify the administrator."
                )
            if not self.confirmed_at:
                raise ValueError(
                    "Confirmed availability must have a confirmation timestamp."
                )
