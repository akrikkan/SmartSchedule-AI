
"""Phase 2A tests for teacher absence management.

All test data is synthetic.
Tests use InMemoryRepository only.
No live database writes are performed.
"""

import unittest
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from threading import Barrier

from phase1.database.repository import InMemoryRepository
from phase2.services.absence_service import AbsenceService


TENANT = "kankeyanodai_al_aqsha"
TIMETABLE = "tt_alaqsha_2026_main"
VERSION = "ver_alaqsha_2026_base"
TEST_DATE = "2026-11-16"  # Monday


class AbsenceServiceTests(unittest.TestCase):

    def setUp(self):
        self.repo = InMemoryRepository(tenant_id=TENANT)

        self.service = AbsenceService(
            repository=self.repo,
            tenant_id=TENANT,
            timetable_id=TIMETABLE,
            base_version_id=VERSION,
        )

        self._add_teacher("T_ABSENT_1")

        self.lesson_one = self._create_lesson(
            lesson_id="LESSON_001",
            teacher_id="T_ABSENT_1",
            class_id="10A",
        )

        # Insert base lessons before registering the immutable version.
        self.repo.insert_one("timetable_lessons", self.lesson_one)

        self._add_base_version()

    # ---------------------------------------------------------
    # Test helpers
    # ---------------------------------------------------------

    def _add_teacher(
        self,
        teacher_id,
        active=True,
        is_placeholder=False,
    ):
        self.repo.insert_one(
            "teachers",
            {
                "tenant_id": TENANT,
                "teacher_id": teacher_id,
                "name": teacher_id,
                "normalized_name": teacher_id.lower(),
                "active": active,
                "is_placeholder": is_placeholder,
            },
        )

    def _create_lesson(
        self,
        lesson_id,
        teacher_id,
        class_id,
    ):
        return {
            "tenant_id": TENANT,
            "lesson_id": lesson_id,
            "timetable_id": TIMETABLE,
            "version_id": VERSION,
            "teacher_id": teacher_id,
            "day": "Monday",
            "period_index": 1,
            "period_label": "P1",
            "period_time": "07:40 - 08:25",
            "classes": [class_id],
            "subjects": ["ENG"],
            "is_group_or_parallel": False,
            "is_temporary_replacement": False,
        }

    def _add_base_version(self):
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
                "source_hash": "synthetic-test-hash",
                "created_by": "TEST_ADMIN",
                "note": "Synthetic test version",
            },
        )

    # ---------------------------------------------------------
    # Test 1: Record absence and identify affected lesson
    # ---------------------------------------------------------

    def test_record_absence_identifies_affected_lesson(self):
        result = self.service.record_absence(
            absence_date=TEST_DATE,
            teacher_id="T_ABSENT_1",
            recorded_by="ADMIN_001",
            reason="Medical leave",
        )

        self.assertEqual(result["affected_lesson_count"], 1)

        self.assertEqual(
            result["absence"].affected_lesson_ids,
            ["LESSON_001"],
        )

        self.assertEqual(
            result["absence"].status,
            "RECORDED",
        )

        self.assertEqual(
            result["affected_lessons"][0]["lesson_id"],
            "LESSON_001",
        )

        self.assertEqual(
            self.repo.count_documents("teacher_absences"),
            1,
        )


    def test_temporary_replacement_lesson_is_excluded(self):
        # Rebuild synthetic data so both lessons exist before
        # the original timetable version becomes immutable.
        self.repo.clear()

        self._add_teacher("T_ABSENT_1")

        original_lesson = self._create_lesson(
            lesson_id="LESSON_ORIGINAL",
            teacher_id="T_ABSENT_1",
            class_id="10A",
        )

        temporary_lesson = self._create_lesson(
            lesson_id="LESSON_TEMPORARY",
            teacher_id="T_ABSENT_1",
            class_id="10B",
        )

        temporary_lesson["is_temporary_replacement"] = True

        self.repo.insert_one("timetable_lessons", original_lesson)
        self.repo.insert_one("timetable_lessons", temporary_lesson)

        self._add_base_version()

        result = self.service.record_absence(
            absence_date=TEST_DATE,
            teacher_id="T_ABSENT_1",
            recorded_by="ADMIN_001",
        )

        self.assertEqual(
            result["absence"].affected_lesson_ids,
            ["LESSON_ORIGINAL"],
        )

        self.assertNotIn(
            "LESSON_TEMPORARY",
            result["absence"].affected_lesson_ids,
        )

        self.assertEqual(result["affected_lesson_count"], 1)

    # ---------------------------------------------------------
    # Test 2: Duplicate active absence is rejected
    # ---------------------------------------------------------

    def test_duplicate_absence_is_rejected(self):
        self.service.record_absence(
            absence_date=TEST_DATE,
            teacher_id="T_ABSENT_1",
            recorded_by="ADMIN_001",
        )

        with self.assertRaises(ValueError):
            self.service.record_absence(
                absence_date=TEST_DATE,
                teacher_id="T_ABSENT_1",
                recorded_by="ADMIN_001",
            )

        self.assertEqual(
            self.repo.count_documents("teacher_absences"),
            1,
        )



    def test_new_absence_is_allowed_after_previous_cancellation(self):
        # Create the first absence.
        self.service.record_absence(
            absence_date=TEST_DATE,
            teacher_id="T_ABSENT_1",
            recorded_by="ADMIN_001",
        )

        # Simulate cancellation in the test repository.
        self.repo.update_one(
            "teacher_absences",
            {
                "tenant_id": TENANT,
                "date": TEST_DATE,
                "teacher_id": "T_ABSENT_1",
            },
            {"status": "CANCELLED"},
        )

        # A new absence should now be allowed.
        result = self.service.record_absence(
            absence_date=TEST_DATE,
            teacher_id="T_ABSENT_1",
            recorded_by="ADMIN_001",
        )

        self.assertEqual(result["absence"].status, "RECORDED")

        records = self.repo.find(
            "teacher_absences",
            {
                "tenant_id": TENANT,
                "date": TEST_DATE,
                "teacher_id": "T_ABSENT_1",
            },
        )

        self.assertEqual(len(records), 2)
        self.assertEqual(
            sorted(record["status"] for record in records),
            ["CANCELLED", "RECORDED"],
        )

    def test_absence_insert_failure_rolls_back_transaction(self):
        original_insert_one = self.repo.insert_one

        def failing_insert_one(collection, document):
            result = original_insert_one(collection, document)

            if collection == "teacher_absences":
                raise RuntimeError("Simulated database insertion failure")

            return result

        self.repo.insert_one = failing_insert_one

        try:
            with self.assertRaisesRegex(
                RuntimeError,
                "Simulated database insertion failure",
            ):
                self.service.record_absence(
                    absence_date=TEST_DATE,
                    teacher_id="T_ABSENT_1",
                    recorded_by="ADMIN_001",
                )
        finally:
            self.repo.insert_one = original_insert_one

        # The transaction must remove the partially inserted record.
        self.assertEqual(
            self.repo.count_documents("teacher_absences"),
            0,
        )

        # The original timetable must remain untouched.
        self.assertEqual(
            self.repo.count_documents("timetable_lessons"),
            1,
        )

    def test_concurrent_duplicate_absences_are_rejected(self):
        original_atomic = self.repo.atomic
        original_find = self.repo.find
        barrier = Barrier(2)
        absence_find_calls = []

        @contextmanager
        def synchronized_atomic():
            # Rendezvous before the lock so both requests reach the duplicate check.
            barrier.wait(timeout=5)
            with original_atomic():
                yield

        def tracked_find(collection, filters=None):
            result = original_find(collection, filters)
            if collection == "teacher_absences":
                absence_find_calls.append(collection)
            return result

        self.repo.atomic = synchronized_atomic
        self.repo.find = tracked_find

        def record_absence():
            try:
                self.service.record_absence(
                    absence_date=TEST_DATE,
                    teacher_id="T_ABSENT_1",
                    recorded_by="ADMIN_001",
                )
                return "recorded"
            except ValueError:
                return "duplicate"

        try:
            with ThreadPoolExecutor(max_workers=2) as executor:
                results = list(executor.map(lambda _: record_absence(), range(2)))
        finally:
            self.repo.atomic = original_atomic
            self.repo.find = original_find

        self.assertEqual(len(absence_find_calls), 2)
        self.assertCountEqual(results, ["recorded", "duplicate"])
        self.assertEqual(self.repo.count_documents("teacher_absences"), 1)

    # ---------------------------------------------------------
    # Test 3: Weekend absence is rejected
    # ---------------------------------------------------------

    def test_weekend_absence_is_rejected(self):
        with self.assertRaises(ValueError):
            self.service.record_absence(
                absence_date="2026-11-14",
                teacher_id="T_ABSENT_1",
                recorded_by="ADMIN_001",
            )

        self.assertEqual(
            self.repo.count_documents("teacher_absences"),
            0,
        )

    # ---------------------------------------------------------
    # Test 4: Unknown teacher is rejected
    # ---------------------------------------------------------

    def test_unknown_teacher_is_rejected(self):
        with self.assertRaises(ValueError):
            self.service.record_absence(
                absence_date=TEST_DATE,
                teacher_id="UNKNOWN_TEACHER",
                recorded_by="ADMIN_001",
            )

        self.assertEqual(
            self.repo.count_documents("teacher_absences"),
            0,
        )


    def test_teacher_from_another_tenant_is_rejected(self):
        self.repo.insert_one(
            "teachers",
            {
                "tenant_id": "another_school",
                "teacher_id": "T_OTHER_TENANT",
                "name": "Other Tenant Teacher",
                "normalized_name": "other tenant teacher",
                "active": True,
                "is_placeholder": False,
            },
        )

        with self.assertRaisesRegex(
            ValueError,
            "was not found",
        ):
            self.service.record_absence(
                absence_date=TEST_DATE,
                teacher_id="T_OTHER_TENANT",
                recorded_by="ADMIN_001",
            )

        self.assertEqual(
            self.repo.count_documents("teacher_absences"),
            0,
        )

    # ---------------------------------------------------------
    # Test 5: Inactive teacher is rejected
    # ---------------------------------------------------------

    def test_inactive_teacher_is_rejected(self):
        self._add_teacher(
            "T_INACTIVE",
            active=False,
        )

        with self.assertRaises(ValueError):
            self.service.record_absence(
                absence_date=TEST_DATE,
                teacher_id="T_INACTIVE",
                recorded_by="ADMIN_001",
            )

    # ---------------------------------------------------------
    # Test 6: Placeholder teacher is rejected
    # ---------------------------------------------------------

    def test_placeholder_teacher_is_rejected(self):
        self._add_teacher(
            "T_PLACEHOLDER",
            is_placeholder=True,
        )

        with self.assertRaises(ValueError):
            self.service.record_absence(
                absence_date=TEST_DATE,
                teacher_id="T_PLACEHOLDER",
                recorded_by="ADMIN_001",
            )

    # ---------------------------------------------------------
    # Test 7: Original timetable remains unchanged
    # ---------------------------------------------------------

    def test_original_timetable_remains_unchanged(self):
        before = self.repo.find_one(
            "timetable_lessons",
            {
                "tenant_id": TENANT,
                "lesson_id": "LESSON_001",
            },
        )

        self.service.record_absence(
            absence_date=TEST_DATE,
            teacher_id="T_ABSENT_1",
            recorded_by="ADMIN_001",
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
    # Test 8: Teacher with no lessons can still be marked absent
    # ---------------------------------------------------------

    def test_absence_without_affected_lessons(self):
        self._add_teacher("T_ABSENT_2")

        result = self.service.record_absence(
            absence_date=TEST_DATE,
            teacher_id="T_ABSENT_2",
            recorded_by="ADMIN_001",
        )

        self.assertEqual(
            result["affected_lesson_count"],
            0,
        )

        self.assertEqual(
            result["absence"].affected_lesson_ids,
            [],
        )

        self.assertIn(
            "No affected lessons found",
            result["message"],
        )

    def test_non_standard_date_formats_are_rejected(self):
        invalid_dates = [
            "20261116",
            "2026-W47-1",
            "16-11-2026",
        ]

        for invalid_date in invalid_dates:
            with self.subTest(date=invalid_date):
                with self.assertRaisesRegex(
                    ValueError,
                    "Invalid date. Use YYYY-MM-DD."
                ):
                    self.service.record_absence(
                        absence_date=invalid_date,
                        teacher_id="T_ABSENT_1",
                        recorded_by="ADMIN_001",
                    )

        self.assertEqual(
            self.repo.count_documents("teacher_absences"),
            0,
        )

    def test_non_string_teacher_id_is_rejected(self):
        with self.assertRaisesRegex(ValueError, "teacher_id is required"):
            self.service.record_absence(
                absence_date=TEST_DATE,
                teacher_id=123,
                recorded_by="ADMIN_001",
            )

    def test_non_string_recorded_by_is_rejected(self):
        with self.assertRaisesRegex(ValueError, "recorded_by is required"):
            self.service.record_absence(
                absence_date=TEST_DATE,
                teacher_id="T_ABSENT_1",
                recorded_by=123,
            )

    def test_non_string_reason_is_rejected(self):
        with self.assertRaisesRegex(ValueError, "reason must be a string"):
            self.service.record_absence(
                absence_date=TEST_DATE,
                teacher_id="T_ABSENT_1",
                recorded_by="ADMIN_001",
                reason=123,
            )


    def test_missing_base_version_is_rejected(self):
        self.repo.clear()
        self._add_teacher("T_ABSENT_1")

        with self.assertRaisesRegex(
            ValueError,
            "original base timetable version was not found"
        ):
            self.service.record_absence(
                absence_date=TEST_DATE,
                teacher_id="T_ABSENT_1",
                recorded_by="ADMIN_001",
            )

    def test_non_base_version_is_rejected(self):
        self.repo.update_one(
            "timetable_versions",
            {
                "tenant_id": TENANT,
                "version_id": VERSION,
            },
            {"kind": "published"},
        )

        with self.assertRaisesRegex(ValueError, "not a base version"):
            self.service.record_absence(
                absence_date=TEST_DATE,
                teacher_id="T_ABSENT_1",
                recorded_by="ADMIN_001",
            )

    def test_mutable_base_version_is_rejected(self):
        self.repo.update_one(
            "timetable_versions",
            {
                "tenant_id": TENANT,
                "version_id": VERSION,
            },
            {"is_immutable": False},
        )

        with self.assertRaisesRegex(ValueError, "not immutable"):
            self.service.record_absence(
                absence_date=TEST_DATE,
                teacher_id="T_ABSENT_1",
                recorded_by="ADMIN_001",
            )


if __name__ == "__main__":
    unittest.main(verbosity=2)
