
"""Phase 2G: Published Temporary Timetable Models.

Defines:
    1. PublishedTimetableDoc:
       Metadata for a date-specific published timetable.

    2. PublishedTimetableLessonDoc:
       A snapshot of one lesson in the published daily timetable.

The published timetable is separate from the immutable original timetable.
These models do not perform database operations.
"""

from dataclasses import dataclass, field
from datetime import datetime
from typing import Optional

from phase2.models.absence import validate_school_date


@dataclass
class PublishedTimetableDoc:
    """Metadata for a published timetable for one school date."""

    tenant_id: str
    published_timetable_id: str
    timetable_id: str
    original_version_id: str

    date: str
    day_of_week: str

    status: str = "PUBLISHED"

    lesson_ids: list[str] = field(default_factory=list)
    replacement_ids: list[str] = field(default_factory=list)

    published_by: str = ""
    published_at: Optional[datetime] = None

    created_at: datetime = field(default_factory=datetime.utcnow)
    note: Optional[str] = None

    def validate(self) -> None:
        """Validate published timetable metadata."""

        if not self.tenant_id.strip():
            raise ValueError("Tenant ID is required.")

        if not self.published_timetable_id.strip():
            raise ValueError("Published timetable ID is required.")

        if not self.timetable_id.strip():
            raise ValueError("Original timetable ID is required.")

        if not self.original_version_id.strip():
            raise ValueError("Original timetable version ID is required.")

        if not self.published_by.strip():
            raise ValueError("Published by is required.")

        if self.published_at is None:
            raise ValueError("Published timestamp is required.")

        parsed_date = validate_school_date(self.date)

        expected_day = parsed_date.strftime("%A").upper()

        if self.day_of_week.strip().upper() != expected_day:
            raise ValueError(
                "Published timetable day does not match its date."
            )

        if self.status != "PUBLISHED":
            raise ValueError("Published timetable status must be PUBLISHED.")

        if not isinstance(self.lesson_ids, list):
            raise ValueError("Lesson IDs must be a list.")

        if not isinstance(self.replacement_ids, list):
            raise ValueError("Replacement IDs must be a list.")

        if any(not item.strip() for item in self.lesson_ids):
            raise ValueError("Lesson IDs cannot contain empty values.")

        if any(not item.strip() for item in self.replacement_ids):
            raise ValueError("Replacement IDs cannot contain empty values.")

        if len(self.lesson_ids) != len(set(self.lesson_ids)):
            raise ValueError("Duplicate lesson IDs are not allowed.")

        if len(self.replacement_ids) != len(set(self.replacement_ids)):
            raise ValueError("Duplicate replacement IDs are not allowed.")


@dataclass
class PublishedTimetableLessonDoc:
    """One lesson in a published date-specific timetable.

    This is a snapshot. It does not modify the original TimetableLessonDoc.
    """

    tenant_id: str

    published_timetable_id: str
    published_lesson_id: str

    original_timetable_id: str
    original_version_id: str
    original_lesson_id: str

    date: str
    day_of_week: str

    teacher_id: str
    period_index: int
    period_label: str
    period_time: str

    classes: list[str]
    subjects: list[str]

    is_temporary_replacement: bool = False

    replacement_id: Optional[str] = None
    original_teacher_id: Optional[str] = None
    group_name: str = "__ALL__"
    classroom_id: Optional[str] = None

    created_at: datetime = field(default_factory=datetime.utcnow)

    def validate(self) -> None:
        """Validate one published timetable lesson."""

        required_fields = {
            "tenant_id": self.tenant_id,
            "published_timetable_id": self.published_timetable_id,
            "published_lesson_id": self.published_lesson_id,
            "original_timetable_id": self.original_timetable_id,
            "original_version_id": self.original_version_id,
            "original_lesson_id": self.original_lesson_id,
            "teacher_id": self.teacher_id,
            "period_label": self.period_label,
            "period_time": self.period_time,
            "group_name": self.group_name,
        }

        for field_name, value in required_fields.items():
            if not isinstance(value, str) or not value.strip():
                raise ValueError(f"{field_name} is required.")

        parsed_date = validate_school_date(self.date)

        expected_day = parsed_date.strftime("%A").upper()

        if self.day_of_week.strip().upper() != expected_day:
            raise ValueError(
                "Published lesson day does not match its date."
            )

        if (
            not isinstance(self.period_index, int)
            or isinstance(self.period_index, bool)
            or not 1 <= self.period_index <= 9
        ):
            raise ValueError("Period index must be between 1 and 9.")

        if not isinstance(self.classes, list) or not self.classes:
            raise ValueError("At least one class is required.")

        if not isinstance(self.subjects, list) or not self.subjects:
            raise ValueError("At least one subject is required.")

        if any(
            not isinstance(item, str) or not item.strip()
            for item in self.classes
        ):
            raise ValueError("Class values must be non-empty strings.")

        if any(
            not isinstance(item, str) or not item.strip()
            for item in self.subjects
        ):
            raise ValueError("Subject values must be non-empty strings.")

        if len(self.classes) != len(set(self.classes)):
            raise ValueError("Duplicate classes are not allowed.")

        if len(self.subjects) != len(set(self.subjects)):
            raise ValueError("Duplicate subjects are not allowed.")

        if self.is_temporary_replacement:
            if not self.replacement_id or not self.replacement_id.strip():
                raise ValueError(
                    "Replacement ID is required for a replacement lesson."
                )

            if not self.original_teacher_id or not self.original_teacher_id.strip():
                raise ValueError(
                    "Original teacher ID is required for a replacement lesson."
                )

        else:
            if self.replacement_id is not None:
                raise ValueError(
                    "A normal lesson cannot have a replacement ID."
                )

            if self.original_teacher_id is not None:
                raise ValueError(
                    "A normal lesson cannot have an original teacher override."
                )
