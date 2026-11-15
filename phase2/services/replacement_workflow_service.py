
"""
Phase 2D: Absence-linked replacement workflow.

Connects:
    1. Recorded teacher absences
    2. Immutable original timetable lessons
    3. Candidate eligibility validation
    4. OR-Tools replacement optimization

This service only produces recommendations.

It does not:
    - Approve replacements
    - Persist replacement recommendations
    - Modify the original timetable
    - Write to a live database

Designed for InMemoryRepository dry-run execution.
"""

from dataclasses import dataclass
from datetime import date as Date
from typing import Optional

from phase2.services.replacement_optimizer import (
    OptimizationResult,
    ReplacementOptimizer,
)


ACTIVE_ABSENCE_STATUSES = {
    "RECORDED",
    "SOLVED",
    "PARTIALLY_SOLVED",
}


@dataclass
class ReplacementWorkflowResult:
    """Result returned by the absence-linked workflow."""

    date: str
    status: str
    absence_ids: list[str]
    processed_absence_count: int
    affected_lesson_ids: list[str]
    optimization_result: OptimizationResult

    # Maps each pending original lesson to its absence record.
    absence_by_lesson_id: dict[str, str]


class ReplacementWorkflowService:
    """
    Validate recorded absences and optimize affected lessons.

    Workflow:
        1. Validate the requested date.
        2. Verify the immutable original timetable version.
        3. Retrieve active teacher absences.
        4. Validate absence records.
        5. Retrieve authoritative original timetable lessons.
        6. Exclude already-approved replacements.
        7. Run the OR-Tools optimizer.
        8. Return recommendations without saving them.
    """

    def __init__(
        self,
        repository,
        optimizer: ReplacementOptimizer,
        tenant_id: str = "kankeyanodai_al_aqsha",
        timetable_id: str = "tt_alaqsha_2026_main",
        base_version_id: str = "ver_alaqsha_2026_base",
    ):
        self.repository = repository
        self.optimizer = optimizer

        self.tenant_id = tenant_id
        self.timetable_id = timetable_id
        self.base_version_id = base_version_id

        # Validate optimizer configuration.
        if optimizer.tenant_id != tenant_id:
            raise ValueError(
                "Workflow and optimizer tenant IDs must match."
            )

        eligibility_service = optimizer.eligibility_service

        if eligibility_service.tenant_id != tenant_id:
            raise ValueError(
                "Workflow and eligibility service tenant IDs must match."
            )

        if eligibility_service.timetable_id != timetable_id:
            raise ValueError(
                "Workflow and optimizer timetable IDs must match."
            )

        if eligibility_service.base_version_id != base_version_id:
            raise ValueError(
                "Workflow and optimizer base version IDs must match."
            )

    # ---------------------------------------------------------
    # 1. DATE VALIDATION
    # ---------------------------------------------------------

    def _validate_date(self, value: str) -> Date:
        """Validate an ISO date and reject weekends."""

        if not isinstance(value, str):
            raise ValueError(
                "Date must be a YYYY-MM-DD string."
            )

        try:
            parsed = Date.fromisoformat(value)

        except ValueError as exc:
            raise ValueError(
                "Invalid date. Use YYYY-MM-DD."
            ) from exc

        if parsed.isoformat() != value:
            raise ValueError(
                "Date must use YYYY-MM-DD format."
            )

        if parsed.weekday() >= 5:
            raise ValueError(
                "Replacement date must be Monday-Friday."
            )

        return parsed

    # ---------------------------------------------------------
    # 2. BASE TIMETABLE VERSION VALIDATION
    # ---------------------------------------------------------

    def _validate_base_version(self) -> None:
        """
        Verify that the configured original timetable exists
        and is marked as an immutable base version.
        """

        versions = self.repository.find(
            "timetable_versions",
            {
                "tenant_id": self.tenant_id,
                "timetable_id": self.timetable_id,
                "version_id": self.base_version_id,
            },
        )

        if len(versions) != 1:
            raise ValueError(
                "Configured base timetable version "
                "was not found exactly once."
            )

        version = versions[0]

        if version.get("kind") != "base":
            raise ValueError(
                "Configured timetable version is not a base version."
            )

        if version.get("is_immutable") is not True:
            raise ValueError(
                "Original base timetable version must be immutable."
            )

    # ---------------------------------------------------------
    # 3. ACTIVE ABSENCE RETRIEVAL AND VALIDATION
    # ---------------------------------------------------------

    def _get_active_absences(
        self,
        replacement_date: str,
        expected_day: str,
    ) -> list[dict]:
        """
        Retrieve and validate active absences for the requested date.

        Cancelled absences are ignored.

        Multiple active absences for different teachers are allowed.
        Multiple active absences for the same teacher are rejected.
        """

        records = self.repository.find(
            "teacher_absences",
            {
                "tenant_id": self.tenant_id,
                "date": replacement_date,
            },
        )

        active_records = []

        active_teacher_ids = set()
        active_absence_ids = set()

        for absence in records:

            status = absence.get("status")

            # Cancelled absences must not generate recommendations.
            if status == "CANCELLED":
                continue

            if status not in ACTIVE_ABSENCE_STATUSES:
                raise ValueError(
                    f"Absence {absence.get('absence_id')} "
                    f"has an unsupported status: {status}."
                )

            absence_id = absence.get("absence_id")
            teacher_id = absence.get("teacher_id")

            # Validate absence ID.
            if (
                not isinstance(absence_id, str)
                or not absence_id.strip()
            ):
                raise ValueError(
                    "An absence record has an invalid absence_id."
                )

            # Validate teacher ID.
            if (
                not isinstance(teacher_id, str)
                or not teacher_id.strip()
            ):
                raise ValueError(
                    f"Absence {absence_id} has an invalid teacher_id."
                )

            # Reject duplicate absence records.
            if absence_id in active_absence_ids:
                raise ValueError(
                    f"Duplicate active absence ID: {absence_id}."
                )

            active_absence_ids.add(absence_id)

            # Validate absence weekday.
            if absence.get("day_of_week") != expected_day:
                raise ValueError(
                    f"Absence {absence_id} has an incorrect weekday."
                )

            # Reject multiple active absences for one teacher.
            if teacher_id in active_teacher_ids:
                raise ValueError(
                    f"Teacher {teacher_id} has multiple active "
                    "absence records for the same date."
                )

            active_teacher_ids.add(teacher_id)

            # Validate affected lesson IDs.
            lesson_ids = absence.get("affected_lesson_ids")

            if not isinstance(lesson_ids, list):
                raise ValueError(
                    f"Absence {absence_id} has invalid "
                    "affected_lesson_ids."
                )

            for lesson_id in lesson_ids:

                if (
                    not isinstance(lesson_id, str)
                    or not lesson_id.strip()
                ):
                    raise ValueError(
                        f"Absence {absence_id} contains "
                        "an invalid lesson ID."
                    )

            # Reject duplicate lesson IDs inside one absence.
            if len(lesson_ids) != len(set(lesson_ids)):
                raise ValueError(
                    f"Absence {absence_id} contains "
                    "duplicate lesson IDs."
                )

            active_records.append(absence)

        return active_records

    # ---------------------------------------------------------
    # 4. ALREADY-APPROVED REPLACEMENT CHECK
    # ---------------------------------------------------------

    def _approved_lesson_keys(
        self,
        replacement_date: str,
    ) -> set[tuple[str, str]]:
        """
        Return absence/lesson pairs that already have
        approved temporary replacements.
        """

        records = self.repository.find(
            "temporary_replacements",
            {
                "tenant_id": self.tenant_id,
                "date": replacement_date,
                "status": "APPROVED",
            },
        )

        approved_keys = set()

        for item in records:

            absence_id = item.get("absence_id")
            lesson_id = item.get("original_lesson_id")

            if (
                isinstance(absence_id, str)
                and absence_id.strip()
                and isinstance(lesson_id, str)
                and lesson_id.strip()
            ):
                approved_keys.add(
                    (absence_id, lesson_id)
                )

        return approved_keys

    # ---------------------------------------------------------
    # 5. AUTHORITATIVE ORIGINAL LESSON RETRIEVAL
    # ---------------------------------------------------------

    def _get_authoritative_lesson(
        self,
        lesson_id: str,
        original_teacher_id: str,
        expected_day: str,
    ) -> dict:
        """
        Retrieve a lesson from the configured immutable
        original timetable.

        Never trusts a lesson supplied directly by the client.
        """

        if (
            not isinstance(lesson_id, str)
            or not lesson_id.strip()
        ):
            raise ValueError(
                "Invalid affected lesson ID."
            )

        lessons = self.repository.find(
            "timetable_lessons",
            {
                "tenant_id": self.tenant_id,
                "timetable_id": self.timetable_id,
                "version_id": self.base_version_id,
                "lesson_id": lesson_id,
                "is_temporary_replacement": False,
            },
        )

        if len(lessons) != 1:
            raise ValueError(
                f"Original lesson {lesson_id} was not found "
                "exactly once in the configured base timetable."
            )

        lesson = lessons[0]

        # Verify original teacher ownership.
        if lesson.get("teacher_id") != original_teacher_id:
            raise ValueError(
                f"Lesson {lesson_id} does not belong to the "
                "teacher recorded in its absence."
            )

        # Verify timetable weekday.
        if lesson.get("day") != expected_day:
            raise ValueError(
                f"Lesson {lesson_id} has an incorrect "
                "timetable weekday."
            )

        # Verify class and subject information.
        if not lesson.get("classes"):
            raise ValueError(
                f"Lesson {lesson_id} has no class information."
            )

        if not lesson.get("subjects"):
            raise ValueError(
                f"Lesson {lesson_id} has no subject information."
            )

        # Verify period index.
        period_index = lesson.get("period_index")

        if (
            not isinstance(period_index, int)
            or isinstance(period_index, bool)
            or not 1 <= period_index <= 9
        ):
            raise ValueError(
                f"Lesson {lesson_id} has an invalid period index."
            )

        return lesson

    # ---------------------------------------------------------
    # 6. COMPLETE ABSENCE-LINKED OPTIMIZATION WORKFLOW
    # ---------------------------------------------------------

    def optimize_date(
        self,
        replacement_date: str,
        candidate_teacher_ids: list[str],
        group_names_by_lesson: Optional[dict[str, str]] = None,
    ) -> ReplacementWorkflowResult:
        """
        Execute the absence-linked replacement recommendation workflow.

        This method:
            - Validates the requested date.
            - Verifies the immutable base timetable.
            - Retrieves active teacher absences.
            - Identifies original affected lessons.
            - Excludes already-approved replacements.
            - Runs the OR-Tools optimizer.
            - Returns recommendations and absence mappings.

        It does not approve or persist replacements.
        """

        # Step 1: Validate date.
        parsed_date = self._validate_date(
            replacement_date
        )

        expected_day = parsed_date.strftime("%A")

        # Step 2: Verify original timetable.
        self._validate_base_version()

        # Step 3: Retrieve active absences.
        absences = self._get_active_absences(
            replacement_date=replacement_date,
            expected_day=expected_day,
        )

        # Step 4: Retrieve already-approved replacements.
        approved_keys = self._approved_lesson_keys(
            replacement_date
        )

        # Step 5: Prepare optimizer inputs.
        affected_lessons = []
        affected_lesson_ids = []

        processed_absence_ids = []

        absence_by_lesson_id = {}

        # Step 6: Process every active absence.
        for absence in absences:

            absence_id = absence["absence_id"]
            original_teacher_id = absence["teacher_id"]

            processed_absence_ids.append(absence_id)

            for lesson_id in absence["affected_lesson_ids"]:

                # Detect duplicate lesson ownership before
                # skipping already-approved replacements.
                if lesson_id in absence_by_lesson_id:
                    raise ValueError(
                        f"Lesson {lesson_id} is linked to multiple "
                        "teacher absence records."
                    )

                # Record the relationship.
                absence_by_lesson_id[lesson_id] = absence_id

                # Retrieve the authoritative original lesson.
                lesson = self._get_authoritative_lesson(
                    lesson_id=lesson_id,
                    original_teacher_id=original_teacher_id,
                    expected_day=expected_day,
                )

                # Do not recommend an already-approved lesson again.
                if (absence_id, lesson_id) in approved_keys:
                    continue

                affected_lessons.append(lesson)
                affected_lesson_ids.append(lesson_id)

        # Step 7: Keep only mappings for lessons still requiring
        # a replacement recommendation.
        pending_absence_map = {
            lesson_id: absence_by_lesson_id[lesson_id]
            for lesson_id in affected_lesson_ids
        }

        # Step 8: Run OR-Tools optimizer.
        optimization_result = self.optimizer.optimize(
            replacement_date=replacement_date,
            affected_lessons=affected_lessons,
            candidate_teacher_ids=candidate_teacher_ids,
            group_names_by_lesson=group_names_by_lesson,
        )

        # Step 9: Return dry-run result.
        return ReplacementWorkflowResult(
            date=replacement_date,
            status=optimization_result.status,
            absence_ids=processed_absence_ids,
            processed_absence_count=len(processed_absence_ids),
            affected_lesson_ids=affected_lesson_ids,
            optimization_result=optimization_result,
            absence_by_lesson_id=pending_absence_map,
        )
