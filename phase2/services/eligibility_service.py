
"""Phase 2B: Teacher Replacement Eligibility Service.

Evaluates whether a teacher can cover an absent teacher's lesson.

Safety rules:
- Only active, non-placeholder teachers are considered.
- Qualifications must be administrator-reviewed.
- Teaching permissions must be explicitly approved.
- Availability must be explicitly confirmed for the date and period.
- Existing timetable and approved replacement conflicts are checked.
- The immutable base timetable is never modified.
- Phase 2 tests must use InMemoryRepository.
- Approval/publishing revalidation can exclude its own replacement.
"""

from datetime import date as Date
from typing import Any

from phase2.models.absence import CandidateEvaluation


def _non_empty_string(value: Any) -> bool:
    return isinstance(value, str) and bool(value.strip())


def _record_classes_overlap(record: dict, target_classes: set[str]) -> bool:
    """Return True for overlap; malformed class data fails closed."""
    record_classes = record.get("classes")
    if (
        not isinstance(record_classes, list)
        or not record_classes
        or not all(_non_empty_string(value) for value in record_classes)
    ):
        return True

    return bool({value.strip() for value in record_classes} & target_classes)


class EligibilityService:
    def __init__(
        self,
        repository: Any,
        tenant_id: str = "kankeyanodai_al_aqsha",
        timetable_id: str = "tt_alaqsha_2026_main",
        base_version_id: str = "ver_alaqsha_2026_base",
    ) -> None:
        self.repository = repository
        self.tenant_id = tenant_id
        self.timetable_id = timetable_id
        self.base_version_id = base_version_id

        self.repository.register_collection(
            "approved_teaching_assignments"
        )
        self.repository.register_collection(
            "teacher_availability"
        )
        self.repository.register_collection(
            "temporary_replacements"
        )

    # ---------------------------------------------------------
    # Repository helpers
    # ---------------------------------------------------------

    def _find(
        self,
        collection: str,
        filters: dict | None = None,
    ) -> list[dict]:
        query = {"tenant_id": self.tenant_id}

        if filters:
            query.update(filters)

        return self.repository.find(collection, query)

    def _base_lessons(self) -> list[dict]:
        """Return original lessons only.

        Missing is_temporary_replacement is treated as an original
        lesson for compatibility with older imported documents.
        Explicit temporary replacements are always excluded.
        """
        lessons = self._find(
            "timetable_lessons",
            {
                "timetable_id": self.timetable_id,
                "version_id": self.base_version_id,
            },
        )

        return [
            lesson
            for lesson in lessons
            if lesson.get("is_temporary_replacement") is not True
        ]

    def _approved_replacements(self) -> list[dict]:
        return [
            item
            for item in self._find("temporary_replacements")
            if item.get("status") == "APPROVED"
        ]

    @staticmethod
    def _same_iso_week(
        existing_date: str | None,
        target_date: Date,
    ) -> bool:
        if not isinstance(existing_date, str):
            return False

        try:
            parsed = Date.fromisoformat(existing_date)
        except ValueError:
            return False

        return (
            parsed.isocalendar()[:2]
            == target_date.isocalendar()[:2]
        )

    @staticmethod
    def _distinct_period_count(lessons: list[dict]) -> int:
        """Count distinct valid timetable periods."""
        return len({
            item.get("period_index")
            for item in lessons
            if isinstance(item.get("period_index"), int)
            and not isinstance(item.get("period_index"), bool)
            and 1 <= item.get("period_index") <= 9
        })

    @staticmethod
    def _invalid_evaluation(
        teacher_id: str,
        reason: str,
    ) -> CandidateEvaluation:
        """Return a safe ineligible result for incomplete lesson data."""
        return CandidateEvaluation(
            teacher_id=teacher_id,
            eligible=False,
            reasons=[reason],
            has_verified_qualification=False,
            has_approved_teaching_assignment=False,
            is_formal_degree=False,
            is_confirmed_available=False,
            current_day_periods=0,
            current_covers_today=0,
            score=0.0,
        )

    # ---------------------------------------------------------
    # Main candidate evaluation
    # ---------------------------------------------------------

    def evaluate_candidate(
        self,
        teacher_id: str,
        target_lesson: dict,
        replacement_date: str,
        group_name: str | None = None,
        exclude_replacement_id: str | None = None,
    ) -> CandidateEvaluation:
        """Evaluate one teacher for one absent teacher's lesson.

        A candidate is eligible only when all implemented checks pass.

        group_name must come from verified group data. It is never
        inferred from a class name or an unrelated timetable field.

        exclude_replacement_id is used when revalidating an already
        approved replacement during publishing.
        """

        # -----------------------------------------------------
        # 1. Validate inputs
        # -----------------------------------------------------

        if not isinstance(teacher_id, str) or not teacher_id.strip():
            raise ValueError("teacher_id is required.")

        teacher_id = teacher_id.strip()

        if not isinstance(target_lesson, dict):
            raise ValueError("target_lesson must be a dictionary.")

        if not isinstance(replacement_date, str):
            raise ValueError(
                "replacement_date must use YYYY-MM-DD format."
            )

        if (
            exclude_replacement_id is not None
            and (
                not isinstance(exclude_replacement_id, str)
                or not exclude_replacement_id.strip()
            )
        ):
            raise ValueError("exclude_replacement_id is invalid.")

        if exclude_replacement_id is not None:
            exclude_replacement_id = exclude_replacement_id.strip()

        if group_name is not None:
            if not isinstance(group_name, str) or not group_name.strip():
                raise ValueError("group_name must be a non-empty string.")

            group_name = group_name.strip()

        try:
            parsed_date = Date.fromisoformat(replacement_date)
        except ValueError:
            raise ValueError(
                "replacement_date must use YYYY-MM-DD format."
            )

        if parsed_date.isoformat() != replacement_date:
            raise ValueError(
                "replacement_date must use YYYY-MM-DD format."
            )

        if parsed_date.weekday() >= 5:
            raise ValueError(
                "Replacement date must be Monday-Friday."
            )

        day_name = parsed_date.strftime("%A")

        # -----------------------------------------------------
        # 2. Load authoritative original lesson
        # -----------------------------------------------------

        lesson_id = target_lesson.get("lesson_id")

        if not isinstance(lesson_id, str) or not lesson_id.strip():
            raise ValueError(
                "Target lesson must contain a valid lesson_id."
            )

        lesson_id = lesson_id.strip()

        base_lessons = self._base_lessons()

        authoritative_lessons = [
            item
            for item in base_lessons
            if item.get("lesson_id") == lesson_id
        ]

        if len(authoritative_lessons) != 1:
            raise ValueError(
                "Target lesson was not found exactly once "
                "in the configured immutable base timetable."
            )

        lesson = authoritative_lessons[0]

        if lesson.get("day") != day_name:
            raise ValueError(
                "Replacement date weekday does not match "
                "the original timetable lesson."
            )

        if lesson.get("is_temporary_replacement") is True:
            raise ValueError(
                "A temporary replacement cannot be used "
                "as an original base lesson."
            )

        period_index = lesson.get("period_index")

        if (
            not isinstance(period_index, int)
            or isinstance(period_index, bool)
            or not 1 <= period_index <= 9
        ):
            raise ValueError(
                "Target lesson has an invalid period_index."
            )

        classes = lesson.get("classes")
        subjects = lesson.get("subjects")

        if (
            not isinstance(classes, list)
            or not classes
            or not all(
                isinstance(value, str) and value.strip()
                for value in classes
            )
        ):
            raise ValueError(
                "Target lesson must contain valid class values."
            )

        if (
            not isinstance(subjects, list)
            or not subjects
            or not all(
                isinstance(value, str) and value.strip()
                for value in subjects
            )
        ):
            raise ValueError(
                "Target lesson must contain valid subject values."
            )

        classes = list(dict.fromkeys(
            value.strip() for value in classes
        ))
        subjects = list(dict.fromkeys(
            value.strip() for value in subjects
        ))

        is_group_lesson = (
            lesson.get("is_group_or_parallel") is True
        )

        # Do not guess a missing group.
        if is_group_lesson and not group_name:
            return self._invalid_evaluation(
                teacher_id,
                "A verified group name is required for "
                "this group or parallel lesson.",
            )

        # -----------------------------------------------------
        # 3. Evaluation helpers
        # -----------------------------------------------------

        reasons: list[str] = []
        eligible = True

        def reject(reason: str) -> None:
            nonlocal eligible
            eligible = False

            if reason not in reasons:
                reasons.append(reason)

        # -----------------------------------------------------
        # 4. Teacher identity and status
        # -----------------------------------------------------

        teacher = self.repository.find_one(
            "teachers",
            {
                "tenant_id": self.tenant_id,
                "teacher_id": teacher_id,
            },
        )

        if not teacher:
            reject("Teacher does not exist.")
        else:
            if teacher.get("active") is not True:
                reject("Teacher is inactive.")

            if teacher.get("is_placeholder") is True:
                reject("Placeholder teacher cannot be assigned.")

        # -----------------------------------------------------
        # 5. Administrator-reviewed qualifications
        # -----------------------------------------------------

        qualifications = [
            item
            for item in self._find(
                "teacher_qualifications",
                {"teacher_id": teacher_id},
            )
            if (
                item.get("subject_code") in subjects
                and item.get("reviewed") is True
                and _non_empty_string(item.get("reviewed_by"))
                and _non_empty_string(item.get("reviewed_at"))
            )
        ]

        verified_subjects = {
            item.get("subject_code")
            for item in qualifications
        }

        missing_qualifications = [
            subject
            for subject in subjects
            if subject not in verified_subjects
        ]

        has_verified_qualification = (
            len(missing_qualifications) == 0
        )

        if not has_verified_qualification:
            reject(
                "Missing administrator-reviewed qualification "
                "for subject(s): "
                + ", ".join(missing_qualifications)
            )

        is_formal_degree = any(
            item.get("is_formal") is True
            for item in qualifications
        )

        # -----------------------------------------------------
        # 6. Explicitly approved teaching assignments
        # -----------------------------------------------------

        assignments = self._find(
            "approved_teaching_assignments",
            {"teacher_id": teacher_id},
        )

        valid_assignments = [
            item
            for item in assignments
            if (
                item.get("status") == "APPROVED"
                and _non_empty_string(item.get("approved_by"))
                and _non_empty_string(item.get("approved_at"))
            )
        ]

        missing_assignments: list[str] = []

        for class_id in classes:
            for subject_code in subjects:
                matching_assignment = any(
                    item.get("class_id") == class_id
                    and item.get("subject_code") == subject_code
                    and (
                        item.get("group_name") == group_name
                        if is_group_lesson
                        else item.get("group_name") in (None, "__ALL__")
                    )
                    for item in valid_assignments
                )

                if not matching_assignment:
                    missing_assignments.append(
                        f"{class_id}/{subject_code}"
                    )

        has_approved_assignment = not missing_assignments

        if not has_approved_assignment:
            reject(
                "Missing approved teaching assignment for: "
                + ", ".join(missing_assignments)
            )

        # -----------------------------------------------------
        # 7. Explicit date and period availability
        # -----------------------------------------------------

        availability_records = self._find(
            "teacher_availability",
            {
                "teacher_id": teacher_id,
                "date": replacement_date,
                "period_index": period_index,
            },
        )

        confirmed_records = [
            item
            for item in availability_records
            if (
                _non_empty_string(item.get("confirmed_by"))
                and _non_empty_string(item.get("confirmed_at"))
                and item.get("status") in (
                    "CONFIRMED_AVAILABLE",
                    "CONFIRMED_UNAVAILABLE",
                )
            )
        ]

        confirmed_unavailable = [
            item
            for item in confirmed_records
            if item.get("status") == "CONFIRMED_UNAVAILABLE"
        ]

        # Exactly one record must exist. An additional pending, malformed,
        # or duplicate record makes availability ambiguous.
        is_confirmed_available = (
            len(availability_records) == 1
            and len(confirmed_records) == 1
            and confirmed_records[0].get("status") == "CONFIRMED_AVAILABLE"
        )

        if confirmed_unavailable:
            reject(
                "Teacher is confirmed unavailable for this period."
            )
        elif not is_confirmed_available:
            reject(
                "Availability is not explicitly and "
                "unambiguously confirmed."
            )

        # ---------------------------------------------------------
        # 8. Existing base timetable conflicts
        # ---------------------------------------------------------

        teacher_day_lessons = [
            item
            for item in base_lessons
            if (
                item.get("teacher_id") == teacher_id
                and item.get("day") == day_name
            )
        ]

        current_day_periods = self._distinct_period_count(
            teacher_day_lessons
        )

        teacher_period_conflict = any(
            item.get("period_index") == period_index
            for item in teacher_day_lessons
        )

        if teacher_period_conflict:
            reject(
                "Teacher already has a lesson in this period."
            )

        # -----------------------------------------------------
        # 9. Existing approved temporary replacements
        # -----------------------------------------------------

        approved_replacements = [
            item
            for item in self._approved_replacements()
            if (
                exclude_replacement_id is None
                or item.get("replacement_id") != exclude_replacement_id
            )
        ]

        same_date_replacements = [
            item
            for item in approved_replacements
            if item.get("date") == replacement_date
        ]

        teacher_replacement_conflict = any(
            item.get("replacement_teacher_id") == teacher_id
            and item.get("period_index") == period_index
            for item in same_date_replacements
        )

        if teacher_replacement_conflict:
            reject(
                "Teacher already has an approved replacement "
                "in this period."
            )

        # -----------------------------------------------------
        # 10. Class and group conflicts
        # -----------------------------------------------------

        # Conservative policy: because the imported base timetable
        # does not provide reliable group names, overlapping classes
        # are treated as conflicts.

        target_classes = set(classes)

        class_conflict = any(
            item.get("lesson_id") != lesson_id
            and item.get("day") == day_name
            and item.get("period_index") == period_index
            and _record_classes_overlap(item, target_classes)
            for item in base_lessons
        )

        if class_conflict:
            reject(
                "Target class has another base timetable lesson "
                "in this period."
            )

        target_group = group_name if is_group_lesson else None

        def replacement_groups_overlap(item: dict) -> bool:
            existing_group = item.get("group_name")

            # Unknown group metadata cannot safely prove separation.
            if not _non_empty_string(existing_group):
                return True

            existing_group = existing_group.strip()

            if existing_group == "__ALL__" or target_group is None:
                return True

            return existing_group == target_group

        replacement_class_conflict = any(
            item.get("period_index") == period_index
            and _record_classes_overlap(item, target_classes)
            and replacement_groups_overlap(item)
            for item in same_date_replacements
        )

        if replacement_class_conflict:
            reject(
                "Target class or group has an approved replacement "
                "in this period."
            )

        # -----------------------------------------------------
        # 11. Daily and weekly workload limits
        # -----------------------------------------------------

        current_covers_today = sum(
            1
            for item in same_date_replacements
            if item.get("replacement_teacher_id") == teacher_id
        )

        current_week_covers = sum(
            1
            for item in approved_replacements
            if (
                item.get("replacement_teacher_id") == teacher_id
                and self._same_iso_week(
                    item.get("date"),
                    parsed_date,
                )
            )
        )

        if teacher:
            max_daily = teacher.get("max_periods_per_day", 7)
            max_weekly = teacher.get("max_periods_per_week", 35)
            max_cover_day = teacher.get("max_cover_per_day", 2)
            max_cover_week = teacher.get("max_cover_per_week", 5)

            limits = {
                "max_periods_per_day": max_daily,
                "max_periods_per_week": max_weekly,
                "max_cover_per_day": max_cover_day,
                "max_cover_per_week": max_cover_week,
            }

            for limit_name, limit_value in limits.items():
                if (
                    not isinstance(limit_value, int)
                    or isinstance(limit_value, bool)
                    or limit_value < 0
                ):
                    raise ValueError(
                        f"Invalid teacher workload setting: {limit_name}"
                    )

            weekly_base_lessons = [
                item
                for item in base_lessons
                if item.get("teacher_id") == teacher_id
            ]

            weekly_base_periods = len({
                (item.get("day"), item.get("period_index"))
                for item in weekly_base_lessons
                if item.get("day") in (
                    "Monday", "Tuesday", "Wednesday", "Thursday", "Friday"
                )
                and isinstance(item.get("period_index"), int)
                and not isinstance(item.get("period_index"), bool)
                and 1 <= item.get("period_index") <= 9
            })

            if (
                current_day_periods
                + current_covers_today
                + 1
                > max_daily
            ):
                reject(
                    "Daily teaching-period limit would be exceeded."
                )

            if (
                weekly_base_periods
                + current_week_covers
                + 1
                > max_weekly
            ):
                reject(
                    "Weekly teaching-period limit would be exceeded."
                )

            if current_covers_today + 1 > max_cover_day:
                reject(
                    "Daily replacement-cover limit would be exceeded."
                )

            if current_week_covers + 1 > max_cover_week:
                reject(
                    "Weekly replacement-cover limit would be exceeded."
                )

        # -----------------------------------------------------
        # 12. Candidate teacher absence
        # -----------------------------------------------------

        absences = self._find(
            "teacher_absences",
            {
                "teacher_id": teacher_id,
                "date": replacement_date,
            },
        )

        has_active_absence = any(
            item.get("status") != "CANCELLED"
            for item in absences
        )

        if has_active_absence:
            reject(
                "Teacher is recorded absent on this date."
            )

        # -----------------------------------------------------
        # 13. Return candidate evaluation
        # -----------------------------------------------------

        return CandidateEvaluation(
            teacher_id=teacher_id,
            eligible=eligible,
            reasons=reasons,
            has_verified_qualification=has_verified_qualification,
            has_approved_teaching_assignment=has_approved_assignment,
            is_formal_degree=is_formal_degree,
            is_confirmed_available=is_confirmed_available,
            current_day_periods=current_day_periods,
            current_covers_today=current_covers_today,
            score=0.0,
        )
