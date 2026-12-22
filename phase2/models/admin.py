
"""Phase 2J: Administrator-managed verification models."""

from dataclasses import dataclass, field
from datetime import datetime, timezone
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


@dataclass
class LessonGroupMappingDoc:
    """Verified group mapping for an original timetable lesson."""

    tenant_id: str
    mapping_id: str
    timetable_id: str
    base_version_id: str
    lesson_id: str
    group_name: str

    status: Literal["ACTIVE", "REVOKED"] = "ACTIVE"
    verified_by: str | None = None
    verified_at: str | None = None
    source_note: str | None = None
    created_at: str = field(default_factory=_utc_now)

    def validate(self) -> None:
        required = {
            "tenant_id": self.tenant_id,
            "mapping_id": self.mapping_id,
            "timetable_id": self.timetable_id,
            "base_version_id": self.base_version_id,
            "lesson_id": self.lesson_id,
            "group_name": self.group_name,
        }

        for field_name, value in required.items():
            _require_text(value, field_name)

        if self.status not in ("ACTIVE", "REVOKED"):
            raise ValueError("Invalid group mapping status.")

        _validate_optional_text(self.verified_by, "verified_by")
        _validate_optional_text(self.verified_at, "verified_at")
        _validate_optional_text(self.source_note, "source_note")
        _require_text(self.created_at, "created_at")

        if self.status == "ACTIVE":
            _require_text(self.verified_by, "verified_by")
            _require_text(self.verified_at, "verified_at")
