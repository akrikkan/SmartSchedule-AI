
"""Phase 2D tests: Absence-linked replacement workflow."""

import unittest
from types import SimpleNamespace

from phase1.database.repository import InMemoryRepository
from phase2.services.replacement_workflow_service import (
    ReplacementWorkflowService,
)


TENANT_ID = "kankeyanodai_al_aqsha"
TIMETABLE_ID = "tt_alaqsha_2026_main"
VERSION_ID = "ver_alaqsha_2026_base"

TEST_DATE = "2026-11-12"
TEST_DAY = "Thursday"


class FakeOptimizer:
    """Fake optimizer for safe workflow unit testing."""

    def __init__(self):
        self.tenant_id = TENANT_ID

        self.eligibility_service = SimpleNamespace(
            tenant_id=TENANT_ID,
            timetable_id=TIMETABLE_ID,
            base_version_id=VERSION_ID,
        )

        self.calls = []

    def optimize(
        self,
        replacement_date,
        affected_lessons,
        candidate_teacher_ids,
        group_names_by_lesson=None,
    ):
        """Record optimizer inputs without running OR-Tools."""

        self.calls.append(
            {
                "replacement_date": replacement_date,
                "affected_lessons": affected_lessons,
                "candidate_teacher_ids": candidate_teacher_ids,
                "group_names_by_lesson": group_names_by_lesson,
            }
        )

        return SimpleNamespace(
            status=(
                "SUCCESS"
                if affected_lessons
                else "NO_AFFECTED_LESSONS"
            )
        )


class ReplacementWorkflowTests(unittest.TestCase):
    """Tests for Phase 2D ReplacementWorkflowService."""

    def setUp(self):
        self.repository = InMemoryRepository(
            tenant_id=TENANT_ID
        )

        # Register Phase 2 collections.
        self.repository.register_collection("teacher_absences")
        self.repository.register_collection("temporary_replacements")

        self.optimizer = FakeOptimizer()

        # IMPORTANT:
        # Insert original lessons BEFORE creating the immutable version.
        # The repository locks lessons when an immutable version is created.

        self.add_lesson(
            lesson_id="lesson_1",
            teacher_id="teacher_1",
        )

        self.add_lesson(
            lesson_id="lesson_2",
            teacher_id="teacher_2",
        )

        # Create and lock the original timetable after lesson insertion.
        self.add_base_version(immutable=True)

        self.service = ReplacementWorkflowService(
            repository=self.repository,
            optimizer=self.optimizer,
            tenant_id=TENANT_ID,
            timetable_id=TIMETABLE_ID,
            base_version_id=VERSION_ID,
        )

    # ---------------------------------------------------------
    # TEST DATA HELPERS
    # ---------------------------------------------------------

    def add_base_version(self, immutable=True):
        self.repository.insert_one(
            "timetable_versions",
            {
                "tenant_id": TENANT_ID,
                "timetable_id": TIMETABLE_ID,
                "version_id": VERSION_ID,
                "version_no": 1,
                "version_name": "Original Base Timetable",
                "kind": "base",
                "is_immutable": immutable,
            },
        )

    def add_lesson(self, lesson_id, teacher_id):
        self.repository.insert_one(
            "timetable_lessons",
            {
                "tenant_id": TENANT_ID,
                "lesson_id": lesson_id,
                "timetable_id": TIMETABLE_ID,
                "version_id": VERSION_ID,
                "teacher_id": teacher_id,
                "day": TEST_DAY,
                "period_index": 1,
                "period_label": "Period 1",
                "period_time": "08:00-08:40",
                "classes": ["Grade 6"],
                "subjects": ["MATH"],
                "is_group_or_parallel": False,
                "classroom_id": None,
                "source_page": 1,
                "source_quadrant": "A",
                "raw_evidence": "Test lesson",
                "is_temporary_replacement": False,
            },
        )

    def add_absence(
        self,
        absence_id,
        teacher_id,
        lesson_ids,
        status="RECORDED",
    ):
        self.repository.insert_one(
            "teacher_absences",
            {
                "tenant_id": TENANT_ID,
                "absence_id": absence_id,
                "date": TEST_DATE,
                "day_of_week": TEST_DAY,
                "teacher_id": teacher_id,
                "reason": "Test absence",
                "status": status,
                "affected_lesson_ids": lesson_ids,
                "recorded_by": "admin_test",
                "created_at": "2026-11-12T08:00:00",
            },
        )

    def add_approved_replacement(
        self,
        absence_id,
        lesson_id,
    ):
        self.repository.insert_one(
            "temporary_replacements",
            {
                "tenant_id": TENANT_ID,
                "replacement_id": f"replacement_{lesson_id}",
                "date": TEST_DATE,
                "day_of_week": TEST_DAY,
                "absence_id": absence_id,
                "original_lesson_id": lesson_id,
                "original_teacher_id": "teacher_1",
                "replacement_teacher_id": "candidate_1",
                "period_index": 1,
                "classes": ["Grade 6"],
                "subjects": ["MATH"],
                "status": "APPROVED",
            },
        )

    def run_workflow(self):
        return self.service.optimize_date(
            replacement_date=TEST_DATE,
            candidate_teacher_ids=["candidate_1"],
        )

    # ---------------------------------------------------------
    # TEST 1: RECORDED ABSENCE
    # ---------------------------------------------------------

    def test_recorded_absence_identifies_affected_lesson(self):
        self.add_absence(
            "absence_1",
            "teacher_1",
            ["lesson_1"],
        )

        result = self.run_workflow()

        self.assertEqual(result.status, "SUCCESS")
        self.assertEqual(result.absence_ids, ["absence_1"])
        self.assertEqual(result.processed_absence_count, 1)

        self.assertEqual(
            result.affected_lesson_ids,
            ["lesson_1"],
        )

        self.assertEqual(
            result.absence_by_lesson_id,
            {"lesson_1": "absence_1"},
        )

        self.assertEqual(
            len(self.optimizer.calls[0]["affected_lessons"]),
            1,
        )

    # ---------------------------------------------------------
    # TEST 2: WRONG TEACHER OWNERSHIP
    # ---------------------------------------------------------

    def test_lesson_belonging_to_another_teacher_is_rejected(self):
        self.add_absence(
            "absence_1",
            "teacher_1",
            ["lesson_2"],
        )

        with self.assertRaisesRegex(
            ValueError,
            "does not belong",
        ):
            self.run_workflow()

    # ---------------------------------------------------------
    # TEST 3: CANCELLED ABSENCE
    # ---------------------------------------------------------

    def test_cancelled_absence_is_ignored(self):
        self.add_absence(
            "absence_1",
            "teacher_1",
            ["lesson_1"],
            status="CANCELLED",
        )

        result = self.run_workflow()

        self.assertEqual(result.absence_ids, [])
        self.assertEqual(result.processed_absence_count, 0)
        self.assertEqual(result.affected_lesson_ids, [])

        self.assertEqual(
            self.optimizer.calls[0]["affected_lessons"],
            [],
        )

    # ---------------------------------------------------------
    # TEST 4: ALREADY-APPROVED REPLACEMENT
    # ---------------------------------------------------------

    def test_approved_replacement_is_not_recommended_again(self):
        self.add_absence(
            "absence_1",
            "teacher_1",
            ["lesson_1"],
        )

        self.add_approved_replacement(
            "absence_1",
            "lesson_1",
        )

        result = self.run_workflow()

        self.assertEqual(result.absence_ids, ["absence_1"])
        self.assertEqual(result.affected_lesson_ids, [])
        self.assertEqual(result.absence_by_lesson_id, {})

        self.assertEqual(
            self.optimizer.calls[0]["affected_lessons"],
            [],
        )

    # ---------------------------------------------------------
    # TEST 5: MULTIPLE TEACHER ABSENCES
    # ---------------------------------------------------------

    def test_multiple_teacher_absences_are_processed(self):
        self.add_absence(
            "absence_1",
            "teacher_1",
            ["lesson_1"],
        )

        self.add_absence(
            "absence_2",
            "teacher_2",
            ["lesson_2"],
        )

        result = self.run_workflow()

        self.assertEqual(result.processed_absence_count, 2)

        self.assertEqual(
            set(result.affected_lesson_ids),
            {"lesson_1", "lesson_2"},
        )

        self.assertEqual(
            result.absence_by_lesson_id,
            {
                "lesson_1": "absence_1",
                "lesson_2": "absence_2",
            },
        )

    # ---------------------------------------------------------
    # TEST 6: DUPLICATE LESSON IDs IN ONE ABSENCE
    # ---------------------------------------------------------

    def test_duplicate_lesson_ids_in_absence_are_rejected(self):
        self.add_absence(
            "absence_1",
            "teacher_1",
            ["lesson_1", "lesson_1"],
        )

        with self.assertRaisesRegex(
            ValueError,
            "duplicate lesson IDs",
        ):
            self.run_workflow()

    # ---------------------------------------------------------
    # TEST 7: SAME LESSON LINKED TO TWO ABSENCES
    # ---------------------------------------------------------

    def test_same_lesson_linked_to_two_absences_is_rejected(self):
        self.add_absence(
            "absence_1",
            "teacher_1",
            ["lesson_1"],
        )

        self.add_absence(
            "absence_2",
            "teacher_2",
            ["lesson_1"],
        )

        with self.assertRaisesRegex(
            ValueError,
            "multiple",
        ):
            self.run_workflow()

    # ---------------------------------------------------------
    # TEST 8: DUPLICATE ACTIVE ABSENCES FOR ONE TEACHER
    # ---------------------------------------------------------

    def test_multiple_active_absences_for_same_teacher_are_rejected(self):
        self.add_absence(
            "absence_1",
            "teacher_1",
            ["lesson_1"],
        )

        self.add_absence(
            "absence_2",
            "teacher_1",
            ["lesson_2"],
        )

        with self.assertRaisesRegex(
            ValueError,
            "multiple active absence",
        ):
            self.run_workflow()

    # ---------------------------------------------------------
    # TEST 9: ORIGINAL TIMETABLE IS UNCHANGED
    # ---------------------------------------------------------

    def test_original_timetable_remains_unchanged(self):
        self.add_absence(
            "absence_1",
            "teacher_1",
            ["lesson_1"],
        )

        before = self.repository.find(
            "timetable_lessons",
            {
                "tenant_id": TENANT_ID,
                "timetable_id": TIMETABLE_ID,
                "version_id": VERSION_ID,
            },
        )

        self.run_workflow()

        after = self.repository.find(
            "timetable_lessons",
            {
                "tenant_id": TENANT_ID,
                "timetable_id": TIMETABLE_ID,
                "version_id": VERSION_ID,
            },
        )

        self.assertEqual(before, after)

    # ---------------------------------------------------------
    # TEST 10: MISSING BASE VERSION
    # ---------------------------------------------------------

    def test_missing_base_version_is_rejected(self):
        repository = InMemoryRepository(
            tenant_id=TENANT_ID
        )

        repository.register_collection("teacher_absences")
        repository.register_collection("temporary_replacements")

        service = ReplacementWorkflowService(
            repository=repository,
            optimizer=self.optimizer,
            tenant_id=TENANT_ID,
            timetable_id=TIMETABLE_ID,
            base_version_id=VERSION_ID,
        )

        with self.assertRaisesRegex(
            ValueError,
            "not found exactly once",
        ):
            service.optimize_date(
                replacement_date=TEST_DATE,
                candidate_teacher_ids=["candidate_1"],
            )

    # ---------------------------------------------------------
    # TEST 11: NON-IMMUTABLE BASE VERSION
    # ---------------------------------------------------------

    def test_non_immutable_base_version_is_rejected(self):
        repository = InMemoryRepository(
            tenant_id=TENANT_ID
        )

        repository.register_collection("teacher_absences")
        repository.register_collection("temporary_replacements")

        repository.insert_one(
            "timetable_versions",
            {
                "tenant_id": TENANT_ID,
                "timetable_id": TIMETABLE_ID,
                "version_id": VERSION_ID,
                "version_no": 1,
                "version_name": "Test Base",
                "kind": "base",
                "is_immutable": False,
            },
        )

        service = ReplacementWorkflowService(
            repository=repository,
            optimizer=self.optimizer,
            tenant_id=TENANT_ID,
            timetable_id=TIMETABLE_ID,
            base_version_id=VERSION_ID,
        )

        with self.assertRaisesRegex(
            ValueError,
            "must be immutable",
        ):
            service.optimize_date(
                replacement_date=TEST_DATE,
                candidate_teacher_ids=["candidate_1"],
            )

    # ---------------------------------------------------------
    # TEST 12: WEEKEND DATE
    # ---------------------------------------------------------

    def test_weekend_date_is_rejected(self):
        with self.assertRaisesRegex(
            ValueError,
            "Monday-Friday",
        ):
            self.service.optimize_date(
                replacement_date="2026-11-14",
                candidate_teacher_ids=["candidate_1"],
            )


if __name__ == "__main__":
    unittest.main()
