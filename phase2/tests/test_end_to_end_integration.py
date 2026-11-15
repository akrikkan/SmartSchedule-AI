
"""
Phase 2H: End-to-end integration tests.

Tests the complete teacher absence replacement lifecycle:
1. Record teacher absence.
2. Generate recommendation using OR-Tools.
3. Approve stored recommendation.
4. Publish temporary daily timetable.
5. Verify original timetable remains unchanged.

Synthetic data only.
InMemoryRepository only.
No live database writes.
"""

import unittest

from phase1.database.repository import InMemoryRepository

from phase2.models.eligibility import (
    ApprovedTeachingAssignmentDoc,
    TeacherAvailabilityDoc,
)

from phase2.services.absence_service import AbsenceService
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


class EndToEndIntegrationTests(unittest.TestCase):

    def setUp(self):
        self.repo = InMemoryRepository(tenant_id=TENANT)

        # Phase 2A: Absence service
        self.absence_service = AbsenceService(
            repository=self.repo,
            tenant_id=TENANT,
            timetable_id=TIMETABLE,
            base_version_id=VERSION,
        )

        # Phase 2B: Eligibility service
        self.eligibility = EligibilityService(
            repository=self.repo,
            tenant_id=TENANT,
            timetable_id=TIMETABLE,
            base_version_id=VERSION,
        )

        # Phase 2C: Real OR-Tools optimizer
        self.optimizer = ReplacementOptimizer(
            eligibility_service=self.eligibility,
            max_solver_seconds=10,
        )

        # Phase 2D: Workflow service
        self.workflow = ReplacementWorkflowService(
            repository=self.repo,
            optimizer=self.optimizer,
            tenant_id=TENANT,
            timetable_id=TIMETABLE,
            base_version_id=VERSION,
        )

        # Phase 2F: Recommendation storage
        self.recommendation_service = RecommendationService(
            repository=self.repo,
            workflow_service=self.workflow,
        )

        # Phase 2E: Approval service
        self.approval_service = ReplacementApprovalService(
            repository=self.repo,
            workflow_service=self.workflow,
            recommendation_service=self.recommendation_service,
        )

        # Phase 2G: Publishing service
        self.publishing_service = TimetablePublishingService(
            repository=self.repo,
            workflow_service=self.workflow,
            approval_service=self.approval_service,
        )

        self._create_test_data()

    # ---------------------------------------------------------
    # TEST DATA
    # ---------------------------------------------------------

    def _create_test_data(self):

        # Absent teacher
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

        # Eligible replacement teacher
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

        # Original immutable timetable lesson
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

        # Immutable original timetable version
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

        # Verified qualification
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

        # Approved teaching assignment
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

        # Confirmed availability for Monday period 1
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

    # ---------------------------------------------------------
    # TEST 1: COMPLETE SUCCESSFUL LIFECYCLE
    # ---------------------------------------------------------

    def test_complete_absence_to_publication_workflow(self):

        # STEP 1: Record teacher absence
        absence_result = self.absence_service.record_absence(
            absence_date=TEST_DATE,
            teacher_id="T_ABSENT",
            recorded_by="ADMIN_001",
            reason="Medical leave",
        )

        self.assertEqual(
            absence_result["affected_lesson_count"],
            1,
        )

        self.assertEqual(
            absence_result["absence"].status,
            "RECORDED",
        )

        # Original timetable must remain unchanged.
        original = self.repo.find_one(
            "timetable_lessons",
            {
                "tenant_id": TENANT,
                "lesson_id": "LESSON_001",
            },
        )

        self.assertEqual(original["teacher_id"], "T_ABSENT")

        # STEP 2: Generate actual optimizer recommendations
        recommendation_result = (
            self.recommendation_service.generate_recommendations(
                replacement_date=TEST_DATE,
                candidate_teacher_ids=["T_CANDIDATE"],
            )
        )

        self.assertEqual(
            len(recommendation_result["recommendations"]),
            1,
        )

        recommendation = recommendation_result["recommendations"][0]

        self.assertEqual(
            recommendation["lesson_id"],
            "LESSON_001",
        )

        self.assertEqual(
            recommendation["replacement_teacher_id"],
            "T_CANDIDATE",
        )

        self.assertEqual(
            recommendation["status"],
            "PENDING",
        )

        self.assertIn(
            recommendation["solver_status"],
            ("OPTIMAL", "FEASIBLE"),
        )

        recommendation_id = recommendation["recommendation_id"]

        # STEP 3: Administrator approves stored recommendation
        self.approval_service.approve_stored_recommendation(
            recommendation_id=recommendation_id,
            decided_by="ADMIN_001",
            decision_note="Approved after review.",
        )

        stored_recommendation = self.repo.find_one(
            "replacement_recommendations",
            {
                "tenant_id": TENANT,
                "recommendation_id": recommendation_id,
            },
        )

        self.assertEqual(
            stored_recommendation["status"],
            "APPROVED",
        )

        approved_replacements = self.repo.find(
            "temporary_replacements",
            {
                "tenant_id": TENANT,
                "date": TEST_DATE,
                "status": "APPROVED",
            },
        )

        self.assertEqual(len(approved_replacements), 1)

        # FIX: Repository records are dictionaries, not objects.
        self.assertEqual(
            approved_replacements[0]["replacement_teacher_id"],
            "T_CANDIDATE",
        )

        # STEP 4: Publish temporary daily timetable
        publication_result = (
            self.publishing_service.publish_daily_timetable(
                timetable_date=TEST_DATE,
                published_by="ADMIN_001",
                note="Integration test publication.",
            )
        )

        self.assertEqual(
            publication_result["status"],
            "PUBLISHED",
        )

        self.assertEqual(
            publication_result["replacement_count"],
            1,
        )

        self.assertEqual(
            publication_result["lesson_count"],
            1,
        )

        published_lesson = publication_result["lessons"][0]

        self.assertEqual(
            published_lesson["original_lesson_id"],
            "LESSON_001",
        )

        self.assertEqual(
            published_lesson["teacher_id"],
            "T_CANDIDATE",
        )

        self.assertTrue(
            published_lesson["is_temporary_replacement"],
        )

        # STEP 5: Verify original timetable was never modified
        original_after_publication = self.repo.find_one(
            "timetable_lessons",
            {
                "tenant_id": TENANT,
                "lesson_id": "LESSON_001",
            },
        )

        self.assertEqual(
            original_after_publication["teacher_id"],
            "T_ABSENT",
        )

        self.assertFalse(
            original_after_publication["is_temporary_replacement"],
        )

        # Verify separate publication records exist.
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

        self.assertEqual(
            self.repo.count_documents(
                "published_timetable_lessons",
                {
                    "tenant_id": TENANT,
                    "published_timetable_id":
                        publication_result["published_timetable_id"],
                },
            ),
            1,
        )

    # ---------------------------------------------------------
    # TEST 2: NO VALID REPLACEMENT
    # ---------------------------------------------------------

    def test_no_valid_candidate_produces_no_recommendation(self):

        # Record absence normally.
        self.absence_service.record_absence(
            absence_date=TEST_DATE,
            teacher_id="T_ABSENT",
            recorded_by="ADMIN_001",
            reason="Medical leave",
        )

        # No candidate teachers are supplied.
        result = self.recommendation_service.generate_recommendations(
            replacement_date=TEST_DATE,
            candidate_teacher_ids=[],
        )

        self.assertEqual(
            len(result["recommendations"]),
            0,
        )

        self.assertEqual(
            len(result["unassigned_lessons"]),
            1,
        )

        self.assertEqual(
            self.repo.count_documents("temporary_replacements"),
            0,
        )

        self.assertEqual(
            self.repo.count_documents("published_timetables"),
            0,
        )


if __name__ == "__main__":
    unittest.main()
