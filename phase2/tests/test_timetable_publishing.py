
"""Phase 2G tests: Temporary Daily Timetable Publishing.

All test data is synthetic.
Uses InMemoryRepository only.
No live database writes.
"""

import unittest
from unittest.mock import patch

from phase1.database.repository import InMemoryRepository

from phase2.models.eligibility import (
    ApprovedTeachingAssignmentDoc,
    TeacherAvailabilityDoc,
)

from phase2.services.eligibility_service import EligibilityService
from phase2.services.replacement_optimizer import ReplacementOptimizer
from phase2.services.replacement_workflow_service import (
    ReplacementWorkflowService,
)
from phase2.services.recommendation_service import RecommendationService
from phase2.services.replacement_approval_service import (
    ReplacementApprovalService,
)
from phase2.services.timetable_publishing_service import (
    TimetablePublishingService,
)


TENANT = "kankeyanodai_al_aqsha"
TIMETABLE = "tt_alaqsha_2026_main"
VERSION = "ver_alaqsha_2026_base"

TEST_DATE = "2026-11-16"
RECOMMENDATION_ID = "REC_001"


class TimetablePublishingTests(unittest.TestCase):

    def setUp(self):
        # In-memory repository only.
        self.repo = InMemoryRepository(tenant_id=TENANT)

        self.eligibility = EligibilityService(
            repository=self.repo,
            tenant_id=TENANT,
            timetable_id=TIMETABLE,
            base_version_id=VERSION,
        )

        self.optimizer = ReplacementOptimizer(
            eligibility_service=self.eligibility,
            max_solver_seconds=10,
        )

        self.workflow = ReplacementWorkflowService(
            repository=self.repo,
            optimizer=self.optimizer,
            tenant_id=TENANT,
            timetable_id=TIMETABLE,
            base_version_id=VERSION,
        )

        self.recommendation_service = RecommendationService(
            repository=self.repo,
            workflow_service=self.workflow,
        )

        self.approval_service = ReplacementApprovalService(
            repository=self.repo,
            workflow_service=self.workflow,
            recommendation_service=self.recommendation_service,
        )

        self.publishing_service = TimetablePublishingService(
            repository=self.repo,
            workflow_service=self.workflow,
            approval_service=self.approval_service,
        )

        self._create_teachers()
        self._create_original_lessons()
        self._create_base_version()
        self._create_absence()
        self._create_candidate_permissions()
        self._create_stored_recommendation()

    # ---------------------------------------------------------
    # TEST DATA
    # ---------------------------------------------------------

    def _create_teachers(self):

        self.repo.insert_one(
            "teachers",
            {
                "tenant_id": TENANT,
                "teacher_id": "T_ABSENT",
                "name": "Absent Teacher",
                "normalized_name": "absent teacher",
                "active": True,
                "is_placeholder": False,
            },
        )

        self.repo.insert_one(
            "teachers",
            {
                "tenant_id": TENANT,
                "teacher_id": "T_CANDIDATE",
                "name": "Candidate Teacher",
                "normalized_name": "candidate teacher",
                "active": True,
                "is_placeholder": False,
                "max_periods_per_day": 7,
                "max_periods_per_week": 35,
                "max_cover_per_day": 2,
                "max_cover_per_week": 5,
            },
        )

    def _create_original_lessons(self):

        # Lesson affected by teacher absence.
        self.original_lesson = {
            "tenant_id": TENANT,
            "lesson_id": "LESSON_001",
            "timetable_id": TIMETABLE,
            "version_id": VERSION,
            "teacher_id": "T_ABSENT",
            "day": "Monday",
            "period_index": 1,
            "period_label": "P1",
            "period_time": "07:40 - 08:25",
            "classes": ["10A"],
            "subjects": ["ENG"],
            "is_group_or_parallel": False,
            "is_temporary_replacement": False,
        }

        self.repo.insert_one(
            "timetable_lessons",
            self.original_lesson,
        )

        # Unaffected lesson.
        self.unaffected_lesson = {
            "tenant_id": TENANT,
            "lesson_id": "LESSON_002",
            "timetable_id": TIMETABLE,
            "version_id": VERSION,
            "teacher_id": "T_OTHER",
            "day": "Monday",
            "period_index": 2,
            "period_label": "P2",
            "period_time": "08:25 - 09:10",
            "classes": ["10B"],
            "subjects": ["MATH"],
            "is_group_or_parallel": False,
            "is_temporary_replacement": False,
        }

        self.repo.insert_one(
            "timetable_lessons",
            self.unaffected_lesson,
        )

    def _create_base_version(self):

        self.repo.insert_one(
            "timetable_versions",
            {
                "tenant_id": TENANT,
                "version_id": VERSION,
                "timetable_id": TIMETABLE,
                "version_no": 1,
                "version_name": "Original Base Timetable",
                "kind": "base",
                "is_immutable": True,
            },
        )

    def _create_absence(self):

        self.repo.insert_one(
            "teacher_absences",
            {
                "tenant_id": TENANT,
                "absence_id": "ABSENCE_001",
                "date": TEST_DATE,
                "day_of_week": "Monday",
                "teacher_id": "T_ABSENT",
                "reason": "Test absence",
                "status": "RECORDED",
                "affected_lesson_ids": ["LESSON_001"],
                "recorded_by": "ADMIN_001",
            },
        )

    def _create_candidate_permissions(self):

        self.repo.insert_one(
            "teacher_qualifications",
            {
                "tenant_id": TENANT,
                "teacher_id": "T_CANDIDATE",
                "subject_code": "ENG",
                "level": 3,
                "is_primary": True,
                "is_formal": True,
                "source": "manual",
                "reviewed": True,
                "reviewed_by": "ADMIN_001",
                "reviewed_at": "2026-11-12T10:00:00+00:00",
            },
        )

        self.repo.insert_one(
            "approved_teaching_assignments",
            ApprovedTeachingAssignmentDoc(
                tenant_id=TENANT,
                approval_id="APPROVAL_001",
                teacher_id="T_CANDIDATE",
                subject_code="ENG",
                class_id="10A",
                status="APPROVED",
                approved_by="ADMIN_001",
                approved_at="2026-11-12T10:00:00+00:00",
            ),
        )

        self.repo.insert_one(
            "teacher_availability",
            TeacherAvailabilityDoc(
                tenant_id=TENANT,
                availability_id="AVAIL_001",
                teacher_id="T_CANDIDATE",
                date=TEST_DATE,
                period_index=1,
                status="CONFIRMED_AVAILABLE",
                confirmed_by="ADMIN_001",
                confirmed_at="2026-11-12T10:00:00+00:00",
            ),
        )

    def _create_stored_recommendation(self):

        self.repo.insert_one(
            "replacement_recommendations",
            {
                "tenant_id": TENANT,
                "recommendation_id": RECOMMENDATION_ID,
                "date": TEST_DATE,
                "absence_id": "ABSENCE_001",
                "original_timetable_id": TIMETABLE,
                "original_version_id": VERSION,
                "lesson_id": "LESSON_001",
                "replacement_teacher_id": "T_CANDIDATE",
                "day_of_week": "Monday",
                "period_index": 1,
                "classes": ["10A"],
                "subjects": ["ENG"],
                "group_name": "__ALL__",
                "score": 10.0,
                "validation_reasons": [],
                "solver_status": "OPTIMAL",
                "status": "PENDING",
                "created_at": "2026-11-12T10:00:00+00:00",
            },
        )

    # ---------------------------------------------------------
    # HELPERS
    # ---------------------------------------------------------

    def _approve_recommendation(self):

        return self.approval_service.approve_stored_recommendation(
            recommendation_id=RECOMMENDATION_ID,
            decided_by="ADMIN_001",
            decision_note="Approved for publishing test.",
        )

    def _publish(self):

        self._approve_recommendation()

        return self.publishing_service.publish_daily_timetable(
            timetable_date=TEST_DATE,
            published_by="ADMIN_001",
            note="Phase 2G test publication.",
        )

    # ---------------------------------------------------------
    # SUCCESSFUL PUBLICATION
    # ---------------------------------------------------------

    def test_daily_timetable_is_published_successfully(self):

        result = self._publish()

        self.assertEqual(result["status"], "PUBLISHED")
        self.assertEqual(result["date"], TEST_DATE)
        self.assertEqual(result["day_of_week"], "Monday")
        self.assertEqual(result["published_by"], "ADMIN_001")

        self.assertEqual(result["lesson_count"], 2)
        self.assertEqual(result["replacement_count"], 1)

        saved = self.repo.find(
            "published_timetables",
            {
                "tenant_id": TENANT,
                "date": TEST_DATE,
                "status": "PUBLISHED",
            },
        )

        self.assertEqual(len(saved), 1)

    def test_approved_replacement_teacher_is_published(self):

        result = self._publish()

        lessons = result["lessons"]

        replacement_lessons = [
            lesson
            for lesson in lessons
            if lesson["original_lesson_id"] == "LESSON_001"
        ]

        self.assertEqual(len(replacement_lessons), 1)

        replacement = replacement_lessons[0]

        self.assertEqual(
            replacement["teacher_id"],
            "T_CANDIDATE",
        )

        self.assertTrue(
            replacement["is_temporary_replacement"]
        )

        self.assertEqual(
            replacement["original_teacher_id"],
            "T_ABSENT",
        )

    def test_unaffected_lesson_remains_unchanged_in_published_snapshot(self):

        result = self._publish()

        unaffected = [
            lesson
            for lesson in result["lessons"]
            if lesson["original_lesson_id"] == "LESSON_002"
        ]

        self.assertEqual(len(unaffected), 1)

        self.assertEqual(
            unaffected[0]["teacher_id"],
            "T_OTHER",
        )

        self.assertFalse(
            unaffected[0]["is_temporary_replacement"]
        )

        self.assertEqual(
            unaffected[0]["classes"],
            ["10B"],
        )

    # ---------------------------------------------------------
    # PUBLICATION VALIDATION
    # ---------------------------------------------------------

    def test_publication_without_approved_replacement_is_rejected(self):

        with self.assertRaises(ValueError):

            self.publishing_service.publish_daily_timetable(
                timetable_date=TEST_DATE,
                published_by="ADMIN_001",
            )

        self.assertEqual(
            self.repo.count_documents(
                "published_timetables",
                {"tenant_id": TENANT},
            ),
            0,
        )

    def test_duplicate_daily_publication_is_rejected(self):

        self._publish()

        with self.assertRaises(ValueError):

            self.publishing_service.publish_daily_timetable(
                timetable_date=TEST_DATE,
                published_by="ADMIN_001",
            )

        self.assertEqual(
            self.repo.count_documents(
                "published_timetables",
                {
                    "tenant_id": TENANT,
                    "date": TEST_DATE,
                    "status": "PUBLISHED",
                },
            ),
            1,
        )

    def test_changed_availability_blocks_publication(self):

        self._approve_recommendation()

        self.repo.update_one(
            "teacher_availability",
            {
                "tenant_id": TENANT,
                "availability_id": "AVAIL_001",
            },
            {
                "status": "CONFIRMED_UNAVAILABLE",
            },
        )

        with self.assertRaises(ValueError):

            self.publishing_service.publish_daily_timetable(
                timetable_date=TEST_DATE,
                published_by="ADMIN_001",
            )

        self.assertEqual(
            self.repo.count_documents(
                "published_timetables",
                {"tenant_id": TENANT},
            ),
            0,
        )

    # ---------------------------------------------------------
    # AUDIT LOG
    # ---------------------------------------------------------

    def test_successful_publication_creates_audit_log(self):

        self._publish()

        logs = self.repo.find(
            "audit_logs",
            {
                "tenant_id": TENANT,
                "action": "TEMPORARY_TIMETABLE_PUBLISHED",
            },
        )

        self.assertEqual(len(logs), 1)

        self.assertEqual(
            logs[0]["actor_user_id"],
            "ADMIN_001",
        )

        self.assertEqual(
            logs[0]["entity"],
            "published_timetable",
        )

    # ---------------------------------------------------------
    # TRANSACTION ROLLBACK
    # ---------------------------------------------------------

    def test_failed_publication_rolls_back_all_publication_records(self):

        self._approve_recommendation()

        with patch.object(
            self.repo,
            "insert_many",
            side_effect=RuntimeError("Simulated database failure."),
        ):

            with self.assertRaises(RuntimeError):

                self.publishing_service.publish_daily_timetable(
                    timetable_date=TEST_DATE,
                    published_by="ADMIN_001",
                )

        self.assertEqual(
            self.repo.count_documents(
                "published_timetables",
                {"tenant_id": TENANT},
            ),
            0,
        )

        self.assertEqual(
            self.repo.count_documents(
                "published_timetable_lessons",
                {"tenant_id": TENANT},
            ),
            0,
        )

        publish_logs = self.repo.find(
            "audit_logs",
            {
                "tenant_id": TENANT,
                "action": "TEMPORARY_TIMETABLE_PUBLISHED",
            },
        )

        self.assertEqual(len(publish_logs), 0)

    # ---------------------------------------------------------
    # ORIGINAL TIMETABLE PROTECTION
    # ---------------------------------------------------------

    def test_original_timetable_remains_unchanged_after_publication(self):

        before = self.repo.find(
            "timetable_lessons",
            {
                "tenant_id": TENANT,
            },
        )

        self._publish()

        after = self.repo.find(
            "timetable_lessons",
            {
                "tenant_id": TENANT,
            },
        )

        self.assertEqual(before, after)

        original_absent_lesson = self.repo.find_one(
            "timetable_lessons",
            {
                "tenant_id": TENANT,
                "lesson_id": "LESSON_001",
            },
        )

        self.assertEqual(
            original_absent_lesson["teacher_id"],
            "T_ABSENT",
        )


if __name__ == "__main__":
    unittest.main()
