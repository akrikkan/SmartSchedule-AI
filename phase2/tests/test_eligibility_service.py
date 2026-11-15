
"""Phase 2B tests: Teacher Replacement Eligibility Service.

All records are synthetic and stored in InMemoryRepository.
No live database is accessed.
"""

import unittest

from phase1.database.repository import InMemoryRepository
from phase2.models.eligibility import (
    ApprovedTeachingAssignmentDoc,
    TeacherAvailabilityDoc,
)
from phase2.services.eligibility_service import EligibilityService


TENANT = "kankeyanodai_al_aqsha"
TIMETABLE = "tt_alaqsha_2026_main"
VERSION = "ver_alaqsha_2026_base"

TEST_DATE = "2026-11-16"  # Monday


class EligibilityServiceTests(unittest.TestCase):

    def setUp(self):
        self.repo = InMemoryRepository(tenant_id=TENANT)

        self.service = EligibilityService(
            repository=self.repo,
            tenant_id=TENANT,
            timetable_id=TIMETABLE,
            base_version_id=VERSION,
        )

        # Synthetic candidate teacher.
        self.repo.insert_one(
            "teachers",
            {
                "tenant_id": TENANT,
                "teacher_id": "T_CANDIDATE",
                "name": "Test Candidate",
                "normalized_name": "test candidate",
                "active": True,
                "is_placeholder": False,
                "max_periods_per_day": 7,
                "max_periods_per_week": 35,
                "max_cover_per_day": 2,
                "max_cover_per_week": 5,
            },
        )

        # Synthetic absent teacher.
        self.repo.insert_one(
            "teachers",
            {
                "tenant_id": TENANT,
                "teacher_id": "T_ABSENT",
                "name": "Test Absent Teacher",
                "normalized_name": "test absent teacher",
                "active": True,
                "is_placeholder": False,
            },
        )

        # Original immutable timetable lesson.
        self.target_lesson = {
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
            self.target_lesson,
        )

        # Reviewed qualification.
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

        # Explicitly approved teaching permission.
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

        # Explicitly confirmed availability.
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

    def evaluate(self):
        return self.service.evaluate_candidate(
            teacher_id="T_CANDIDATE",
            target_lesson=self.target_lesson,
            replacement_date=TEST_DATE,
        )

    def test_fully_eligible_teacher_is_accepted(self):
        result = self.evaluate()

        self.assertTrue(result.eligible)
        self.assertTrue(result.has_verified_qualification)
        self.assertTrue(result.has_approved_teaching_assignment)
        self.assertTrue(result.is_confirmed_available)

    def test_unreviewed_qualification_is_rejected(self):
        self.repo.update_one(
            "teacher_qualifications",
            {
                "tenant_id": TENANT,
                "teacher_id": "T_CANDIDATE",
                "subject_code": "ENG",
            },
            {"reviewed": False},
        )

        result = self.evaluate()

        self.assertFalse(result.eligible)
        self.assertFalse(result.has_verified_qualification)

    def test_missing_approved_assignment_is_rejected(self):
        self.repo.update_one(
            "approved_teaching_assignments",
            {
                "tenant_id": TENANT,
                "approval_id": "APPROVAL_001",
            },
            {"status": "REVOKED"},
        )

        result = self.evaluate()

        self.assertFalse(result.eligible)
        self.assertFalse(result.has_approved_teaching_assignment)

    def test_missing_availability_is_rejected(self):
        self.repo._collections["teacher_availability"].clear()

        result = self.evaluate()

        self.assertFalse(result.eligible)
        self.assertFalse(result.is_confirmed_available)

    def test_teacher_period_conflict_is_rejected(self):
        self.repo.insert_one(
            "timetable_lessons",
            {
                "tenant_id": TENANT,
                "lesson_id": "LESSON_002",
                "timetable_id": TIMETABLE,
                "version_id": VERSION,
                "teacher_id": "T_CANDIDATE",
                "day": "Monday",
                "period_index": 1,
                "period_label": "P1",
                "period_time": "07:40 - 08:25",
                "classes": ["10B"],
                "subjects": ["MAT"],
                "is_temporary_replacement": False,
            },
        )

        result = self.evaluate()

        self.assertFalse(result.eligible)
        self.assertIn(
            "Teacher already has a lesson in this period.",
            result.reasons,
        )

    def test_target_class_conflict_is_rejected(self):
        self.repo.insert_one(
            "timetable_lessons",
            {
                "tenant_id": TENANT,
                "lesson_id": "LESSON_003",
                "timetable_id": TIMETABLE,
                "version_id": VERSION,
                "teacher_id": "T_OTHER",
                "day": "Monday",
                "period_index": 1,
                "period_label": "P1",
                "period_time": "07:40 - 08:25",
                "classes": ["10A"],
                "subjects": ["MAT"],
                "is_temporary_replacement": False,
            },
        )

        result = self.evaluate()

        self.assertFalse(result.eligible)
        self.assertIn(
            "Target class has another base timetable lesson "
            "in this period.",
            result.reasons,
        )

    def test_daily_workload_limit_is_enforced(self):
        self.repo.update_one(
            "teachers",
            {
                "tenant_id": TENANT,
                "teacher_id": "T_CANDIDATE",
            },
            {"max_periods_per_day": 1},
        )

        self.repo.insert_one(
            "timetable_lessons",
            {
                "tenant_id": TENANT,
                "lesson_id": "LESSON_004",
                "timetable_id": TIMETABLE,
                "version_id": VERSION,
                "teacher_id": "T_CANDIDATE",
                "day": "Monday",
                "period_index": 2,
                "period_label": "P2",
                "period_time": "08:25 - 09:10",
                "classes": ["10B"],
                "subjects": ["MAT"],
                "is_temporary_replacement": False,
            },
        )

        result = self.evaluate()

        self.assertFalse(result.eligible)
        self.assertIn(
            "Daily teaching-period limit would be exceeded.",
            result.reasons,
        )

    def test_absent_candidate_is_rejected(self):
        self.repo.insert_one(
            "teacher_absences",
            {
                "tenant_id": TENANT,
                "absence_id": "ABSENCE_001",
                "teacher_id": "T_CANDIDATE",
                "date": TEST_DATE,
                "status": "RECORDED",
            },
        )

        result = self.evaluate()

        self.assertFalse(result.eligible)
        self.assertIn(
            "Teacher is recorded absent on this date.",
            result.reasons,
        )

    def test_placeholder_teacher_is_rejected(self):
        self.repo.update_one(
            "teachers",
            {
                "tenant_id": TENANT,
                "teacher_id": "T_CANDIDATE",
            },
            {"is_placeholder": True},
        )

        result = self.evaluate()

        self.assertFalse(result.eligible)
        self.assertIn(
            "Placeholder teacher cannot be assigned.",
            result.reasons,
        )

    def test_weekend_replacement_date_is_rejected(self):
        with self.assertRaises(ValueError):
            self.service.evaluate_candidate(
                teacher_id="T_CANDIDATE",
                target_lesson=self.target_lesson,
                replacement_date="2026-11-14",
            )

    def test_original_timetable_lesson_is_unchanged(self):
        before = self.repo.find_one(
            "timetable_lessons",
            {
                "tenant_id": TENANT,
                "lesson_id": "LESSON_001",
            },
        )

        self.evaluate()

        after = self.repo.find_one(
            "timetable_lessons",
            {
                "tenant_id": TENANT,
                "lesson_id": "LESSON_001",
            },
        )

        self.assertEqual(before, after)


if __name__ == "__main__":
    unittest.main(verbosity=2)
