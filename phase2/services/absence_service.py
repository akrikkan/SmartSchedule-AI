
from datetime import date as Date, datetime, timezone
from uuid import uuid4

from phase2.models.absence import TeacherAbsenceDoc


class AbsenceService:
    """
    Records teacher absences and identifies affected lessons
    from the immutable original weekly timetable.

    Important:
    - Uses the in-memory repository.
    - Does not modify the original timetable.
    - Does not modify original timetable lessons.
    - Stores absence records separately.
    """

    def __init__(
        self,
        repository,
        tenant_id: str = "kankeyanodai_al_aqsha",
        timetable_id: str = "tt_alaqsha_2026_main",
        base_version_id: str = "ver_alaqsha_2026_base",
    ):
        self.repo = repository
        self.tenant_id = tenant_id
        self.timetable_id = timetable_id
        self.base_version_id = base_version_id

        self.repo.register_collection("teacher_absences")

    def record_absence(
        self,
        absence_date: str,
        teacher_id: str,
        recorded_by: str,
        reason: str | None = None,
    ) -> dict:
        """
        Record an absence and identify the affected original lessons.

        Returns:
            dict: Absence details, affected lessons and count.

        Raises:
            ValueError: If validation or repository checks fail.
        """

        # --------------------------------------------------
        # 1. Validate and normalize the date.
        # --------------------------------------------------
        try:
            parsed_date = Date.fromisoformat(absence_date)
            normalized_date = parsed_date.isoformat()

            if normalized_date != absence_date:
                raise ValueError

        except (TypeError, ValueError):
            raise ValueError("Invalid date. Use YYYY-MM-DD.")

        # The school timetable operates Monday-Friday.
        if parsed_date.weekday() >= 5:
            raise ValueError(
                "Absences can only be recorded for Monday-Friday."
            )

        day_name = parsed_date.strftime("%A")

        # --------------------------------------------------
        # 2. Validate and normalize input values.
        # --------------------------------------------------
        if not isinstance(teacher_id, str) or not teacher_id.strip():
            raise ValueError("teacher_id is required.")

        if not isinstance(recorded_by, str) or not recorded_by.strip():
            raise ValueError("recorded_by is required.")

        teacher_id = teacher_id.strip()
        recorded_by = recorded_by.strip()

        if reason is not None:
            if not isinstance(reason, str):
                raise ValueError("reason must be a string.")

            reason = reason.strip() or None

        # --------------------------------------------------
        # 3. Verify that the teacher exists and is active.
        # --------------------------------------------------
        teacher = self.repo.find_one(
            "teachers",
            {
                "tenant_id": self.tenant_id,
                "teacher_id": teacher_id,
            },
        )

        if teacher is None:
            raise ValueError(
                f"Teacher '{teacher_id}' was not found in the "
                "teachers collection for this tenant. "
                "Verify that the teacher record exists and that "
                "its tenant_id and teacher_id fields match."
            )

        if teacher.get("active") is not True:
            raise ValueError(
                "Inactive teachers cannot be marked absent."
            )

        if teacher.get("is_placeholder", False) is True:
            raise ValueError(
                "Placeholder teacher records cannot be marked absent."
            )

        # --------------------------------------------------
        # 4. Verify the immutable original timetable version.
        # --------------------------------------------------
        base_version = self.repo.find_one(
            "timetable_versions",
            {
                "tenant_id": self.tenant_id,
                "version_id": self.base_version_id,
                "timetable_id": self.timetable_id,
            },
        )

        if base_version is None:
            raise ValueError(
                "The original base timetable version was not found."
            )

        if base_version.get("kind") != "base":
            raise ValueError(
                "The selected timetable version is not a base version."
            )

        if base_version.get("is_immutable") is not True:
            raise ValueError(
                "The original timetable version is not immutable."
            )

        # --------------------------------------------------
        # 5. Find affected lessons from the original timetable.
        # --------------------------------------------------
        lessons = self.repo.find(
            "timetable_lessons",
            {
                "tenant_id": self.tenant_id,
                "timetable_id": self.timetable_id,
                "version_id": self.base_version_id,
                "teacher_id": teacher_id,
                "day": day_name,
                "is_temporary_replacement": False,
            },
        )

        affected_lesson_ids = [
            lesson["lesson_id"]
            for lesson in lessons
            if lesson.get("lesson_id")
        ]

        # --------------------------------------------------
        # 6. Create a separate absence record.
        # --------------------------------------------------
        absence = TeacherAbsenceDoc(
            tenant_id=self.tenant_id,
            absence_id=f"abs_{uuid4().hex}",
            date=normalized_date,
            day_of_week=day_name,
            teacher_id=teacher_id,
            reason=reason,
            status="RECORDED",
            affected_lesson_ids=affected_lesson_ids,
            recorded_by=recorded_by,
            created_at=datetime.now(timezone.utc).isoformat(),
        )

        # Keep duplicate validation and insertion atomic.
        with self.repo.atomic():
            existing = self.repo.find(
                "teacher_absences",
                {
                    "tenant_id": self.tenant_id,
                    "date": normalized_date,
                    "teacher_id": teacher_id,
                },
            )

            if any(record.get("status") != "CANCELLED" for record in existing):
                raise ValueError(
                    "An absence record already exists for this "
                    "teacher and date."
                )

            # Do not update or delete original timetable lessons.
            self.repo.insert_one(
                "teacher_absences",
                absence,
            )

        # --------------------------------------------------
        # 7. Return the result.
        # --------------------------------------------------
        affected_count = len(affected_lesson_ids)

        return {
            "absence": absence,
            "affected_lessons": lessons,
            "affected_lesson_count": affected_count,
            "message": (
                "Absence recorded. No affected lessons found."
                if affected_count == 0
                else (
                    "Absence recorded and affected lessons "
                    "identified successfully."
                )
            ),
        }
