
"""Phase 2G: Temporary Daily Timetable Publishing Service.

Responsibilities:
    1. Publish a date-specific timetable.
    2. Include the original lessons for the selected date.
    3. Substitute only administrator-approved replacements.
    4. Require every affected lesson to have an approved replacement.
    5. Revalidate replacement eligibility before publishing.
    6. Prevent duplicate publication for the same date.
    7. Save timetable, lessons and audit log atomically.
    8. Never modify the immutable original timetable.

Designed for InMemoryRepository dry-run testing.
"""

from dataclasses import asdict
from datetime import datetime, timezone
from uuid import uuid4

from phase1.database.schemas import AuditLogDoc

from phase2.models.published_timetable import (
    PublishedTimetableDoc,
    PublishedTimetableLessonDoc,
)


class TimetablePublishingService:
    """Publishes temporary date-specific timetables."""

    def __init__(
        self,
        repository,
        workflow_service,
        approval_service,
    ):
        self.repository = repository
        self.workflow = workflow_service
        self.approval = approval_service

        self.eligibility = approval_service.eligibility

        self.tenant_id = workflow_service.tenant_id
        self.timetable_id = workflow_service.timetable_id
        self.base_version_id = workflow_service.base_version_id

        # Ensure all services use the same repository and configuration.
        if approval_service.repository is not repository:
            raise ValueError(
                "ApprovalService must use the same repository."
            )

        if approval_service.workflow is not workflow_service:
            raise ValueError(
                "ApprovalService must use the same workflow service."
            )

        if approval_service.tenant_id != self.tenant_id:
            raise ValueError("ApprovalService tenant mismatch.")

        if approval_service.timetable_id != self.timetable_id:
            raise ValueError("ApprovalService timetable mismatch.")

        if approval_service.base_version_id != self.base_version_id:
            raise ValueError("ApprovalService base version mismatch.")

        if self.eligibility.repository is not repository:
            raise ValueError(
                "EligibilityService must use the same repository."
            )

        if self.eligibility.tenant_id != self.tenant_id:
            raise ValueError("EligibilityService tenant mismatch.")

        if self.eligibility.timetable_id != self.timetable_id:
            raise ValueError("EligibilityService timetable mismatch.")

        if self.eligibility.base_version_id != self.base_version_id:
            raise ValueError("EligibilityService base version mismatch.")

        self.repository.register_collection("published_timetables")
        self.repository.register_collection("published_timetable_lessons")
        self.repository.register_collection("audit_logs")

    # ---------------------------------------------------------
    # General helpers
    # ---------------------------------------------------------

    @staticmethod
    def _now():
        return datetime.now(timezone.utc)

    @staticmethod
    def _validate_actor(published_by):
        if (
            not isinstance(published_by, str)
            or not published_by.strip()
        ):
            raise ValueError(
                "A valid administrator ID is required."
            )

        return published_by.strip()

    def _validate_date(self, timetable_date):
        parsed_date = self.workflow._validate_date(timetable_date)
        return parsed_date, parsed_date.strftime("%A")

    # ---------------------------------------------------------
    # Original timetable retrieval
    # ---------------------------------------------------------

    def _get_base_lessons(self, expected_day):
        """Retrieve original lessons for the selected weekday."""

        lessons = self.repository.find(
            "timetable_lessons",
            {
                "tenant_id": self.tenant_id,
                "timetable_id": self.timetable_id,
                "version_id": self.base_version_id,
                "day": expected_day,
                "is_temporary_replacement": False,
            },
        )

        if not lessons:
            raise ValueError(
                "No original timetable lessons were found for this day."
            )

        lesson_ids = [
            lesson.get("lesson_id")
            for lesson in lessons
        ]

        if any(not lesson_id for lesson_id in lesson_ids):
            raise ValueError(
                "An original lesson has no lesson ID."
            )

        if len(lesson_ids) != len(set(lesson_ids)):
            raise ValueError(
                "Duplicate original lesson IDs were found."
            )

        return lessons

    # ---------------------------------------------------------
    # Approved replacement retrieval
    # ---------------------------------------------------------

    def _get_approved_replacements(self, timetable_date):
        """Retrieve approved replacement decisions for one date."""

        return self.repository.find(
            "temporary_replacements",
            {
                "tenant_id": self.tenant_id,
                "date": timetable_date,
                "status": "APPROVED",
            },
        )

    # ---------------------------------------------------------
    # Replacement validation
    # ---------------------------------------------------------

    def _validate_replacement(
        self,
        replacement,
        active_absences,
        base_lessons_by_id,
        timetable_date,
        expected_day,
    ):
        """Validate an approved replacement against authoritative data."""

        required_fields = (
            "replacement_id",
            "absence_id",
            "original_lesson_id",
            "original_teacher_id",
            "replacement_teacher_id",
            "original_timetable_id",
            "original_version_id",
            "period_index",
            "period_label",
            "period_time",
            "classes",
            "subjects",
            "group_name",
        )

        for field_name in required_fields:
            if replacement.get(field_name) is None:
                raise ValueError(
                    f"Approved replacement is missing {field_name}."
                )

        if replacement.get("date") != timetable_date:
            raise ValueError("Replacement date mismatch.")

        if replacement.get("day_of_week") != expected_day:
            raise ValueError("Replacement weekday mismatch.")

        if replacement.get("original_timetable_id") != self.timetable_id:
            raise ValueError("Replacement timetable mismatch.")

        if replacement.get("original_version_id") != self.base_version_id:
            raise ValueError("Replacement base version mismatch.")

        if replacement.get("status") != "APPROVED":
            raise ValueError(
                "Only approved replacements can be published."
            )

        absence_id = replacement["absence_id"]
        lesson_id = replacement["original_lesson_id"]

        matching_absences = [
            absence
            for absence in active_absences
            if absence.get("absence_id") == absence_id
        ]

        if len(matching_absences) != 1:
            raise ValueError(
                "Replacement does not belong to exactly one active absence."
            )

        absence = matching_absences[0]

        if lesson_id not in absence.get("affected_lesson_ids", []):
            raise ValueError(
                "Replacement lesson is not linked to the active absence."
            )

        if absence.get("teacher_id") != replacement["original_teacher_id"]:
            raise ValueError(
                "Original teacher does not match the absence."
            )

        lesson = base_lessons_by_id.get(lesson_id)

        if lesson is None:
            raise ValueError(
                "Replacement references a lesson outside the original timetable."
            )

        if lesson.get("teacher_id") != replacement["original_teacher_id"]:
            raise ValueError("Original lesson teacher mismatch.")

        if lesson.get("period_index") != replacement["period_index"]:
            raise ValueError("Replacement period mismatch.")

        if lesson.get("classes") != replacement["classes"]:
            raise ValueError("Replacement classes mismatch.")

        if lesson.get("subjects") != replacement["subjects"]:
            raise ValueError("Replacement subjects mismatch.")

        if lesson.get("day") != expected_day:
            raise ValueError("Original lesson weekday mismatch.")

        if replacement.get("period_label") != lesson.get("period_label"):
            raise ValueError("Replacement period label mismatch.")

        if replacement.get("period_time") != lesson.get("period_time"):
            raise ValueError("Replacement period time mismatch.")

        if (
            not isinstance(replacement["replacement_teacher_id"], str)
            or not replacement["replacement_teacher_id"].strip()
        ):
            raise ValueError("Replacement teacher ID is invalid.")

        if (
            not isinstance(replacement["group_name"], str)
            or not replacement["group_name"].strip()
        ):
            raise ValueError("Replacement group name is invalid.")

        # Revalidate eligibility at publishing time.
        # Availability or workload may have changed since approval.
        #
        # IMPORTANT:
        # Exclude this replacement from its own conflict/workload checks.
        # Other approved replacements are still included.
        evaluation = self.eligibility.evaluate_candidate(
            teacher_id=replacement["replacement_teacher_id"],
            target_lesson=lesson,
            replacement_date=timetable_date,
            group_name=(
                None
                if replacement["group_name"] == "__ALL__"
                else replacement["group_name"]
            ),
            exclude_replacement_id=replacement["replacement_id"],
        )

        if not evaluation.eligible:
            reasons = "; ".join(evaluation.reasons)

            raise ValueError(
                "Publishing blocked because a replacement teacher "
                f"is no longer eligible: {reasons}"
            )

        return lesson

    # ---------------------------------------------------------
    # Validate all affected lessons
    # ---------------------------------------------------------

    def _validate_all_affected_lessons(
        self,
        active_absences,
        approved_replacements,
    ):
        """Require exactly one approved replacement per affected lesson."""

        required_pairs = set()

        for absence in active_absences:
            absence_id = absence.get("absence_id")
            affected_ids = absence.get("affected_lesson_ids", [])

            if not absence_id:
                raise ValueError(
                    "An active absence has no absence ID."
                )

            if not isinstance(affected_ids, list):
                raise ValueError(
                    "Absence lesson IDs are invalid."
                )

            for lesson_id in affected_ids:
                if not lesson_id:
                    raise ValueError(
                        "An affected lesson has an invalid lesson ID."
                    )

                pair = (absence_id, lesson_id)

                if pair in required_pairs:
                    raise ValueError(
                        "An affected lesson is linked more than once."
                    )

                required_pairs.add(pair)

        approved_pairs = set()

        for replacement in approved_replacements:
            pair = (
                replacement.get("absence_id"),
                replacement.get("original_lesson_id"),
            )

            if pair in approved_pairs:
                raise ValueError(
                    "Multiple approved replacements exist for one lesson."
                )

            approved_pairs.add(pair)

        missing_pairs = required_pairs - approved_pairs

        if missing_pairs:
            raise ValueError(
                "Publishing blocked: one or more affected lessons "
                "do not have approved replacements."
            )

        unexpected_pairs = approved_pairs - required_pairs

        if unexpected_pairs:
            raise ValueError(
                "An approved replacement is not linked to an active absence."
            )

        if not required_pairs:
            raise ValueError(
                "No affected lessons were found for this publishing date."
            )

    # ---------------------------------------------------------
    # Publish daily timetable
    # ---------------------------------------------------------

    def publish_daily_timetable(
        self,
        timetable_date,
        published_by,
        note=None,
    ):
        """Publish the temporary timetable for one school date."""

        actor_id = self._validate_actor(published_by)

        parsed_date, expected_day = self._validate_date(timetable_date)

        # Use the canonical ISO date.
        timetable_date = parsed_date.isoformat()

        if note is not None and not isinstance(note, str):
            raise ValueError("Publishing note must be text.")

        note = note.strip() if note else None

        with self.repository.atomic():

            # Validate the immutable original timetable version.
            self.workflow._validate_base_version()

            # Prevent publishing the same date more than once.
            existing = self.repository.find(
                "published_timetables",
                {
                    "tenant_id": self.tenant_id,
                    "date": timetable_date,
                    "status": "PUBLISHED",
                },
            )

            if existing:
                raise ValueError(
                    "A published timetable already exists for this date."
                )

            # Retrieve active absences.
            active_absences = self.workflow._get_active_absences(
                replacement_date=timetable_date,
                expected_day=expected_day,
            )

            if not active_absences:
                raise ValueError(
                    "No active teacher absences exist for this date."
                )

            # Retrieve the original timetable lessons.
            base_lessons = self._get_base_lessons(expected_day)

            base_lessons_by_id = {
                lesson["lesson_id"]: lesson
                for lesson in base_lessons
            }

            # Retrieve approved replacement decisions.
            approved_replacements = self._get_approved_replacements(
                timetable_date
            )

            # Every affected lesson must have exactly one approved replacement.
            self._validate_all_affected_lessons(
                active_absences,
                approved_replacements,
            )

            # Validate every approved replacement.
            replacements_by_lesson = {}

            for replacement in approved_replacements:
                lesson = self._validate_replacement(
                    replacement=replacement,
                    active_absences=active_absences,
                    base_lessons_by_id=base_lessons_by_id,
                    timetable_date=timetable_date,
                    expected_day=expected_day,
                )

                lesson_id = lesson["lesson_id"]

                if lesson_id in replacements_by_lesson:
                    raise ValueError(
                        "Duplicate replacement for an original lesson."
                    )

                replacements_by_lesson[lesson_id] = replacement

            now = self._now()

            published_timetable_id = f"pubtt_{uuid4().hex}"

            published_lessons = []

            # Build a separate daily snapshot.
            # The original timetable records are never updated.
            for original_lesson in base_lessons:

                lesson_id = original_lesson["lesson_id"]

                replacement = replacements_by_lesson.get(lesson_id)

                if replacement:
                    teacher_id = replacement["replacement_teacher_id"]
                    is_replacement = True
                    replacement_id = replacement["replacement_id"]
                    original_teacher_id = replacement["original_teacher_id"]
                    group_name = replacement["group_name"]

                else:
                    teacher_id = original_lesson["teacher_id"]
                    is_replacement = False
                    replacement_id = None
                    original_teacher_id = None
                    group_name = original_lesson.get(
                        "group_name",
                        "__ALL__",
                    )

                published_lesson = PublishedTimetableLessonDoc(
                    tenant_id=self.tenant_id,
                    published_timetable_id=published_timetable_id,
                    published_lesson_id=f"publesson_{uuid4().hex}",
                    original_timetable_id=self.timetable_id,
                    original_version_id=self.base_version_id,
                    original_lesson_id=lesson_id,
                    date=timetable_date,
                    day_of_week=expected_day,
                    teacher_id=teacher_id,
                    period_index=original_lesson["period_index"],
                    period_label=original_lesson["period_label"],
                    period_time=original_lesson["period_time"],
                    classes=list(original_lesson["classes"]),
                    subjects=list(original_lesson["subjects"]),
                    is_temporary_replacement=is_replacement,
                    replacement_id=replacement_id,
                    original_teacher_id=original_teacher_id,
                    group_name=group_name,
                    classroom_id=original_lesson.get("classroom_id"),
                    created_at=now,
                )

                published_lesson.validate()
                published_lessons.append(published_lesson)

            replacement_ids = [
                replacement["replacement_id"]
                for replacement in approved_replacements
            ]

            published_lesson_ids = [
                lesson.published_lesson_id
                for lesson in published_lessons
            ]

            published_timetable = PublishedTimetableDoc(
                tenant_id=self.tenant_id,
                published_timetable_id=published_timetable_id,
                timetable_id=self.timetable_id,
                original_version_id=self.base_version_id,
                date=timetable_date,
                day_of_week=expected_day.upper(),
                status="PUBLISHED",
                lesson_ids=published_lesson_ids,
                replacement_ids=replacement_ids,
                published_by=actor_id,
                published_at=now,
                created_at=now,
                note=note,
            )

            published_timetable.validate()

            # Prepare audit log.
            audit_log = AuditLogDoc(
                tenant_id=self.tenant_id,
                log_id=f"log_{uuid4().hex}",
                actor_user_id=actor_id,
                action="TEMPORARY_TIMETABLE_PUBLISHED",
                entity="published_timetable",
                entity_id=published_timetable_id,
                before_state={
                    "status": "NOT_PUBLISHED",
                    "date": timetable_date,
                },
                after_state={
                    "status": "PUBLISHED",
                    "date": timetable_date,
                    "published_timetable_id": published_timetable_id,
                    "lesson_count": len(published_lessons),
                    "replacement_ids": replacement_ids,
                },
                created_at=now.isoformat(),
            )

            audit_log.validate()

            # Save all publication data in one transaction.
            self.repository.insert_one(
                "published_timetables",
                published_timetable,
            )

            self.repository.insert_many(
                "published_timetable_lessons",
                published_lessons,
            )

            self.repository.insert_one(
                "audit_logs",
                audit_log,
            )

            return {
                "status": "PUBLISHED",
                "published_timetable_id": published_timetable_id,
                "date": timetable_date,
                "day_of_week": expected_day,
                "original_version_id": self.base_version_id,
                "published_by": actor_id,
                "lesson_count": len(published_lessons),
                "replacement_count": len(replacement_ids),
                "replacement_ids": replacement_ids,
                "lessons": [
                    asdict(lesson)
                    for lesson in published_lessons
                ],
            }
