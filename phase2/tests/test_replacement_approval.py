
"""Phase 2E tests: Secure stored recommendation approval and rejection.

All test data is synthetic.
Uses InMemoryRepository only.
No live database writes.
"""

import unittest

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


TENANT = "kankeyanodai_al_aqsha"
TIMETABLE = "tt_alaqsha_2026_main"
VERSION = "ver_alaqsha_2026_base"

TEST_DATE = "2026-11-16"
RECOMMENDATION_ID = "REC_001"


class ReplacementApprovalTests(unittest.TestCase):

    def setUp(self):
        # In-memory repository only. No live database connection.
        self.repo = InMemoryRepository(tenant_id=TENANT)

        # Eligibility service.
        self.eligibility = EligibilityService(
            repository=self.repo,
            tenant_id=TENANT,
            timetable_id=TIMETABLE,
            base_version_id=VERSION,
        )

        # OR-Tools replacement optimizer.
        self.optimizer = ReplacementOptimizer(
            eligibility_service=self.eligibility,
            max_solver_seconds=10,
        )

        # Replacement workflow.
        self.workflow = ReplacementWorkflowService(
            repository=self.repo,
            optimizer=self.optimizer,
            tenant_id=TENANT,
            timetable_id=TIMETABLE,
            base_version_id=VERSION,
        )

        # Recommendation storage service.
        self.recommendation_service = RecommendationService(
            repository=self.repo,
            workflow_service=self.workflow,
        )

        # Secure approval service.
        self.service = ReplacementApprovalService(
            repository=self.repo,
            workflow_service=self.workflow,
            recommendation_service=self.recommendation_service,
        )

        # Prepare synthetic test data.
        self._create_teachers()
        self._create_original_lesson()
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

    def _create_original_lesson(self):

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

        # Verified qualification.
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

        # Approved teaching assignment.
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

        # Confirmed availability.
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

        # Synthetic stored recommendation fixture.
        # A normal class-wide lesson uses "__ALL__".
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
    # HELPER
    # ---------------------------------------------------------

    def approve(self):

        return self.service.approve_stored_recommendation(
            recommendation_id=RECOMMENDATION_ID,
            decided_by="ADMIN_001",
            decision_note="Approved after review.",
        )

    # ---------------------------------------------------------
    # APPROVAL TESTS
    # ---------------------------------------------------------

    def test_valid_stored_recommendation_is_approved(self):

        result = self.approve()

        self.assertEqual(result["status"], "APPROVED")

        self.assertEqual(
            result["replacement_teacher_id"],
            "T_CANDIDATE",
        )

        saved = self.repo.find(
            "temporary_replacements",
            {
                "tenant_id": TENANT,
                "status": "APPROVED",
            },
        )

        self.assertEqual(len(saved), 1)

    def test_approval_updates_recommendation_lifecycle(self):

        self.approve()

        recommendation = self.repo.find_one(
            "replacement_recommendations",
            {
                "tenant_id": TENANT,
                "recommendation_id": RECOMMENDATION_ID,
            },
        )

        self.assertEqual(
            recommendation["status"],
            "APPROVED",
        )

        self.assertEqual(
            recommendation["decided_by"],
            "ADMIN_001",
        )

        self.assertTrue(
            recommendation.get("decided_at")
        )

        self.assertTrue(
            recommendation.get("replacement_id")
        )

    def test_approval_creates_audit_log(self):

        self.approve()

        logs = self.repo.find(
            "audit_logs",
            {
                "tenant_id": TENANT,
                "action": "TEMPORARY_REPLACEMENT_APPROVED",
            },
        )

        self.assertEqual(len(logs), 1)

        self.assertEqual(
            logs[0]["actor_user_id"],
            "ADMIN_001",
        )

    def test_duplicate_approval_is_rejected(self):

        self.approve()

        with self.assertRaises(ValueError):
            self.approve()

        saved = self.repo.find(
            "temporary_replacements",
            {
                "tenant_id": TENANT,
                "status": "APPROVED",
            },
        )

        self.assertEqual(len(saved), 1)

    def test_changed_availability_blocks_approval(self):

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
            self.approve()

        saved = self.repo.find(
            "temporary_replacements",
            {
                "tenant_id": TENANT,
                "status": "APPROVED",
            },
        )

        self.assertEqual(len(saved), 0)

        recommendation = self.repo.find_one(
            "replacement_recommendations",
            {
                "tenant_id": TENANT,
                "recommendation_id": RECOMMENDATION_ID,
            },
        )

        self.assertEqual(
            recommendation["status"],
            "PENDING",
        )

    # ---------------------------------------------------------
    # REJECTION TESTS
    # ---------------------------------------------------------

    def test_rejection_is_recorded(self):

        result = self.service.reject_stored_recommendation(
            recommendation_id=RECOMMENDATION_ID,
            decided_by="ADMIN_001",
            decision_note="Administrator rejected this recommendation.",
        )

        self.assertEqual(
            result["status"],
            "REJECTED",
        )

        logs = self.repo.find(
            "audit_logs",
            {
                "tenant_id": TENANT,
                "action": "TEMPORARY_REPLACEMENT_REJECTED",
            },
        )

        self.assertEqual(len(logs), 1)

        self.assertEqual(
            logs[0]["actor_user_id"],
            "ADMIN_001",
        )

    def test_rejection_requires_reason(self):

        with self.assertRaises(ValueError):

            self.service.reject_stored_recommendation(
                recommendation_id=RECOMMENDATION_ID,
                decided_by="ADMIN_001",
                decision_note="",
            )

        recommendation = self.repo.find_one(
            "replacement_recommendations",
            {
                "tenant_id": TENANT,
                "recommendation_id": RECOMMENDATION_ID,
            },
        )

        self.assertEqual(
            recommendation["status"],
            "PENDING",
        )

    # ---------------------------------------------------------
    # SECURITY TESTS
    # ---------------------------------------------------------

    def test_unknown_recommendation_id_is_rejected(self):

        with self.assertRaises(ValueError):

            self.service.approve_stored_recommendation(
                recommendation_id="UNKNOWN_REC",
                decided_by="ADMIN_001",
            )

    def test_raw_recommendation_api_is_not_available(self):

        # Old methods accepting caller-created recommendation
        # dictionaries must not be available.
        self.assertFalse(
            hasattr(self.service, "approve_recommendation")
        )

        self.assertFalse(
            hasattr(self.service, "reject_recommendation")
        )

        with self.assertRaises(ValueError):

            self.service.approve_stored_recommendation(
                recommendation_id="FABRICATED_REC",
                decided_by="ADMIN_001",
            )

    def test_wrong_lesson_link_is_rejected(self):

        self.repo.update_one(
            "replacement_recommendations",
            {
                "tenant_id": TENANT,
                "recommendation_id": RECOMMENDATION_ID,
            },
            {
                "lesson_id": "UNKNOWN_LESSON",
            },
        )

        with self.assertRaises(ValueError):
            self.approve()

        self.assertEqual(
            self.repo.count_documents(
                "temporary_replacements",
                {"tenant_id": TENANT},
            ),
            0,
        )

    # ---------------------------------------------------------
    # ORIGINAL TIMETABLE PROTECTION
    # ---------------------------------------------------------

    def test_original_timetable_remains_unchanged(self):

        before = self.repo.find(
            "timetable_lessons",
            {
                "tenant_id": TENANT,
                "lesson_id": "LESSON_001",
            },
        )

        self.approve()

        after = self.repo.find(
            "timetable_lessons",
            {
                "tenant_id": TENANT,
                "lesson_id": "LESSON_001",
            },
        )

        self.assertEqual(before, after)

        self.assertEqual(
            after[0]["teacher_id"],
            "T_ABSENT",
        )


if __name__ == "__main__":
    unittest.main()
