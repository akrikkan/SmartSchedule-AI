
"""Phase 2C tests for the OR-Tools replacement optimizer.

All test data is synthetic.
Tests use InMemoryRepository only.
No live database writes are performed.
"""

import unittest

from phase1.database.repository import InMemoryRepository

from phase2.models.eligibility import (
    ApprovedTeachingAssignmentDoc,
    TeacherAvailabilityDoc,
)

from phase2.services.eligibility_service import EligibilityService
from phase2.services.replacement_optimizer import ReplacementOptimizer


TENANT = "kankeyanodai_al_aqsha"
TIMETABLE = "tt_alaqsha_2026_main"
VERSION = "ver_alaqsha_2026_base"
TEST_DATE = "2026-11-16"


class ReplacementOptimizerTests(unittest.TestCase):

    def setUp(self):
        self.repo = InMemoryRepository(tenant_id=TENANT)

        self.eligibility_service = EligibilityService(
            repository=self.repo,
            tenant_id=TENANT,
            timetable_id=TIMETABLE,
            base_version_id=VERSION,
        )

        self.optimizer = ReplacementOptimizer(
            eligibility_service=self.eligibility_service,
            max_solver_seconds=10,
        )

        self._add_absent_teacher("T_ABSENT_1")
        self._add_absent_teacher("T_ABSENT_2")

        self.lesson_one = self._create_lesson(
            lesson_id="LESSON_001",
            teacher_id="T_ABSENT_1",
            class_id="10A",
        )

        self.repo.insert_one(
            "timetable_lessons",
            self.lesson_one,
        )

        self._add_candidate(
            teacher_id="T_CANDIDATE_1",
            classes=["10A"],
        )

    # ---------------------------------------------------------
    # Helper methods
    # ---------------------------------------------------------

    def _add_absent_teacher(self, teacher_id):
        self.repo.insert_one(
            "teachers",
            {
                "tenant_id": TENANT,
                "teacher_id": teacher_id,
                "name": teacher_id,
                "normalized_name": teacher_id.lower(),
                "active": True,
                "is_placeholder": False,
            },
        )

    def _create_lesson(
        self,
        lesson_id,
        teacher_id,
        class_id,
        period_index=1,
    ):
        return {
            "tenant_id": TENANT,
            "lesson_id": lesson_id,
            "timetable_id": TIMETABLE,
            "version_id": VERSION,
            "teacher_id": teacher_id,
            "day": "Monday",
            "period_index": period_index,
            "period_label": f"P{period_index}",
            "period_time": "07:40 - 08:25",
            "classes": [class_id],
            "subjects": ["ENG"],
            "is_group_or_parallel": False,
            "is_temporary_replacement": False,
        }

    def _add_candidate(self, teacher_id, classes):
        """Add a synthetic eligible candidate and approvals."""

        self.repo.insert_one(
            "teachers",
            {
                "tenant_id": TENANT,
                "teacher_id": teacher_id,
                "name": teacher_id,
                "normalized_name": teacher_id.lower(),
                "active": True,
                "is_placeholder": False,
                "max_periods_per_day": 7,
                "max_periods_per_week": 35,
                "max_cover_per_day": 2,
                "max_cover_per_week": 5,
            },
        )

        self.repo.insert_one(
            "teacher_qualifications",
            {
                "tenant_id": TENANT,
                "teacher_id": teacher_id,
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

        for index, class_id in enumerate(classes):
            self._approve_candidate_for_class(
                teacher_id=teacher_id,
                class_id=class_id,
                approval_id=f"APP_{teacher_id}_{index}",
            )

        self._confirm_availability(
            teacher_id=teacher_id,
            period_index=1,
            availability_id=f"AVAIL_{teacher_id}_P1",
        )

    def _approve_candidate_for_class(
        self,
        teacher_id,
        class_id,
        approval_id,
    ):
        self.repo.insert_one(
            "approved_teaching_assignments",
            ApprovedTeachingAssignmentDoc(
                tenant_id=TENANT,
                approval_id=approval_id,
                teacher_id=teacher_id,
                subject_code="ENG",
                class_id=class_id,
                group_name=None,
                status="APPROVED",
                approved_by="ADMIN_001",
                approved_at="2026-11-12T10:00:00+00:00",
            ),
        )

    def _confirm_availability(
        self,
        teacher_id,
        period_index,
        availability_id,
    ):
        self.repo.insert_one(
            "teacher_availability",
            TeacherAvailabilityDoc(
                tenant_id=TENANT,
                availability_id=availability_id,
                teacher_id=teacher_id,
                date=TEST_DATE,
                period_index=period_index,
                status="CONFIRMED_AVAILABLE",
                confirmed_by="ADMIN_001",
                confirmed_at="2026-11-12T10:00:00+00:00",
            ),
        )

    def _add_existing_approved_cover(
        self,
        replacement_id,
        cover_date,
        teacher_id="T_CANDIDATE_1",
    ):
        """Add a synthetic approved replacement from the same ISO week."""

        self.repo.insert_one(
            "temporary_replacements",
            {
                "tenant_id": TENANT,
                "replacement_id": replacement_id,
                "date": cover_date,
                "replacement_teacher_id": teacher_id,
                "status": "APPROVED",
            },
        )

    # ---------------------------------------------------------
    # Test 1: One eligible lesson gets a replacement
    # ---------------------------------------------------------

    def test_one_eligible_lesson_gets_replacement(self):
        result = self.optimizer.optimize(
            replacement_date=TEST_DATE,
            affected_lessons=[self.lesson_one],
            candidate_teacher_ids=["T_CANDIDATE_1"],
        )

        self.assertEqual(result.status, "SUCCESS")
        self.assertEqual(len(result.recommendations), 1)

        self.assertEqual(
            result.recommendations[0].replacement_teacher_id,
            "T_CANDIDATE_1",
        )

        self.assertEqual(len(result.unassigned_lessons), 0)

    # ---------------------------------------------------------
    # Test 2: Same teacher cannot cover simultaneous lessons
    # ---------------------------------------------------------

    def test_same_teacher_cannot_cover_two_simultaneous_lessons(self):
        lesson_two = self._create_lesson(
            lesson_id="LESSON_002",
            teacher_id="T_ABSENT_2",
            class_id="10B",
        )

        self.repo.insert_one(
            "timetable_lessons",
            lesson_two,
        )

        result = self.optimizer.optimize(
            replacement_date=TEST_DATE,
            affected_lessons=[
                self.lesson_one,
                lesson_two,
            ],
            candidate_teacher_ids=["T_CANDIDATE_1"],
        )

        self.assertEqual(result.status, "PARTIAL_SUCCESS")
        self.assertEqual(len(result.recommendations), 1)
        self.assertEqual(len(result.unassigned_lessons), 1)

    # ---------------------------------------------------------
    # Test 3: No eligible teacher
    # ---------------------------------------------------------

    def test_no_eligible_teacher_returns_no_valid_replacement(self):
        result = self.optimizer.optimize(
            replacement_date=TEST_DATE,
            affected_lessons=[self.lesson_one],
            candidate_teacher_ids=[],
        )

        self.assertEqual(
            result.status,
            "NO_VALID_REPLACEMENT",
        )

        self.assertEqual(len(result.recommendations), 0)
        self.assertEqual(len(result.unassigned_lessons), 1)

    # ---------------------------------------------------------
    # Test 4: Two candidates cover two simultaneous lessons
    # ---------------------------------------------------------

    def test_two_candidates_can_cover_two_simultaneous_lessons(self):
        lesson_two = self._create_lesson(
            lesson_id="LESSON_002",
            teacher_id="T_ABSENT_2",
            class_id="10B",
        )

        self.repo.insert_one(
            "timetable_lessons",
            lesson_two,
        )

        self._add_candidate(
            teacher_id="T_CANDIDATE_2",
            classes=["10A", "10B"],
        )

        self._approve_candidate_for_class(
            teacher_id="T_CANDIDATE_1",
            class_id="10B",
            approval_id="APP_CANDIDATE_1_10B",
        )

        result = self.optimizer.optimize(
            replacement_date=TEST_DATE,
            affected_lessons=[
                self.lesson_one,
                lesson_two,
            ],
            candidate_teacher_ids=[
                "T_CANDIDATE_1",
                "T_CANDIDATE_2",
            ],
        )

        self.assertEqual(result.status, "SUCCESS")
        self.assertEqual(len(result.recommendations), 2)

        selected_teachers = {
            item.replacement_teacher_id
            for item in result.recommendations
        }

        self.assertEqual(len(selected_teachers), 2)

    # ---------------------------------------------------------
    # Test 5: Original timetable remains unchanged
    # ---------------------------------------------------------

    def test_original_timetable_remains_unchanged(self):
        before = self.repo.find_one(
            "timetable_lessons",
            {
                "tenant_id": TENANT,
                "lesson_id": "LESSON_001",
            },
        )

        self.optimizer.optimize(
            replacement_date=TEST_DATE,
            affected_lessons=[self.lesson_one],
            candidate_teacher_ids=["T_CANDIDATE_1"],
        )

        after = self.repo.find_one(
            "timetable_lessons",
            {
                "tenant_id": TENANT,
                "lesson_id": "LESSON_001",
            },
        )

        self.assertEqual(before, after)

    # ---------------------------------------------------------
    # Test 6: Daily replacement cover limit
    # ---------------------------------------------------------

    def test_daily_cover_limit_applies_across_different_periods(self):
        self.repo.update_one(
            "teachers",
            {
                "tenant_id": TENANT,
                "teacher_id": "T_CANDIDATE_1",
            },
            {"max_cover_per_day": 1},
        )

        self._approve_candidate_for_class(
            teacher_id="T_CANDIDATE_1",
            class_id="10B",
            approval_id="APP_CANDIDATE_1_10B",
        )

        self._confirm_availability(
            teacher_id="T_CANDIDATE_1",
            period_index=2,
            availability_id="AVAIL_CANDIDATE_1_P2",
        )

        lesson_two = self._create_lesson(
            lesson_id="LESSON_002",
            teacher_id="T_ABSENT_2",
            class_id="10B",
            period_index=2,
        )

        self.repo.insert_one(
            "timetable_lessons",
            lesson_two,
        )

        result = self.optimizer.optimize(
            replacement_date=TEST_DATE,
            affected_lessons=[
                self.lesson_one,
                lesson_two,
            ],
            candidate_teacher_ids=["T_CANDIDATE_1"],
        )

        self.assertEqual(result.status, "PARTIAL_SUCCESS")
        self.assertEqual(len(result.recommendations), 1)
        self.assertEqual(len(result.unassigned_lessons), 1)

    # ---------------------------------------------------------
    # Test 7: Weekly replacement cover limit
    # ---------------------------------------------------------

    def test_weekly_cover_limit_applies_across_proposed_lessons(self):
        # The candidate can receive at most five replacement lessons
        # per ISO week.
        self.repo.update_one(
            "teachers",
            {
                "tenant_id": TENANT,
                "teacher_id": "T_CANDIDATE_1",
            },
            {"max_cover_per_week": 5},
        )

        # Approve the candidate for the second class.
        self._approve_candidate_for_class(
            teacher_id="T_CANDIDATE_1",
            class_id="10B",
            approval_id="APP_CANDIDATE_1_10B",
        )

        # Confirm availability in period 2.
        self._confirm_availability(
            teacher_id="T_CANDIDATE_1",
            period_index=2,
            availability_id="AVAIL_CANDIDATE_1_P2",
        )

        # Four existing approved covers are already recorded
        # during the same ISO week as Monday, 16 November 2026.
        existing_cover_dates = [
            "2026-11-17",
            "2026-11-18",
            "2026-11-19",
            "2026-11-20",
        ]

        for index, cover_date in enumerate(existing_cover_dates):
            self._add_existing_approved_cover(
                replacement_id=f"EXISTING_COVER_{index + 1}",
                cover_date=cover_date,
            )

        # Create another affected lesson in period 2.
        lesson_two = self._create_lesson(
            lesson_id="LESSON_002",
            teacher_id="T_ABSENT_2",
            class_id="10B",
            period_index=2,
        )

        self.repo.insert_one(
            "timetable_lessons",
            lesson_two,
        )

        result = self.optimizer.optimize(
            replacement_date=TEST_DATE,
            affected_lessons=[
                self.lesson_one,
                lesson_two,
            ],
            candidate_teacher_ids=["T_CANDIDATE_1"],
        )

        # Four existing covers + one proposed cover = five.
        # The sixth replacement must not be assigned.
        self.assertEqual(result.status, "PARTIAL_SUCCESS")
        self.assertEqual(len(result.recommendations), 1)
        self.assertEqual(len(result.unassigned_lessons), 1)


if __name__ == "__main__":
    unittest.main(verbosity=2)
