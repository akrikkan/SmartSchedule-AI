import importlib.util
from dataclasses import replace
import sys
import unittest
from pathlib import Path


IMPORT_PATH = Path(__file__).parents[1] / "tools" / "workload_import.py"
IMPORT_SPEC = importlib.util.spec_from_file_location("workload_import", IMPORT_PATH)
IMPORT_MODULE = importlib.util.module_from_spec(IMPORT_SPEC)
assert IMPORT_SPEC.loader is not None
sys.modules[IMPORT_SPEC.name] = IMPORT_MODULE
IMPORT_SPEC.loader.exec_module(IMPORT_MODULE)

REVIEW_PATH = Path(__file__).parents[1] / "tools" / "workload_review.py"
REVIEW_SPEC = importlib.util.spec_from_file_location("workload_review", REVIEW_PATH)
REVIEW_MODULE = importlib.util.module_from_spec(REVIEW_SPEC)
assert REVIEW_SPEC.loader is not None
sys.modules[REVIEW_SPEC.name] = REVIEW_MODULE
REVIEW_SPEC.loader.exec_module(REVIEW_MODULE)


class WorkloadReviewTests(unittest.TestCase):
    def setUp(self):
        source_path = Path(__file__).parents[1] / "source" / "2026-class-timetable.xlsx"
        if not source_path.exists():
            source_path = (
                Path(__file__).parents[1]
                / "source"
                / "original-weekly-teacher-timetable-2026-05-14.pdf.xlsx"
            )
        self.preview = IMPORT_MODULE.dry_run_workbook(source_path)
        self.review = REVIEW_MODULE.WorkloadReview(self.preview)

    def test_initial_review_exposes_source_unresolved_and_empty_records(self):
        self.assertEqual(len(self.review.source_records), 193)
        self.assertEqual(len(self.review.unresolved_teacher_records()), 8)
        self.assertEqual(len(self.review.repeated_combinations()), 32)
        self.assertEqual(self.review.empty_workload_classes(), [
            "12Commerce", "13 Years", "13Commerce"
        ])
        self.assertFalse(self.review.readiness().generator_ready)

    def test_teacher_resolution_requires_existing_verified_record_and_audits(self):
        with self.assertRaises(ValueError):
            self.review.resolve_teacher(
                "Sinhala Teacher", "Invented Teacher", "admin"
            )
        self.review.resolve_teacher(
            "Sinhala Teacher", "MRS.SSM.NALEEM", "admin", "2026-11-12T00:00:00Z"
        )
        self.assertEqual(
            self.review.teacher_resolutions["sinhala teacher"].verified_teacher,
            "MRS.SSM.NALEEM",
        )
        audit = self.review.audit_records[-1]
        self.assertEqual(audit.original_value["teacher"], "Sinhala Teacher")
        self.assertEqual(audit.approved_value["teacher"], "MRS.SSM.NALEEM")

    def test_separate_assignment_resolution_approves_all_rows(self):
        self.review.classify_repeated_combination(
            "10A", "ICT/HPE",
            REVIEW_MODULE.SEPARATE_ASSIGNMENTS,
            "admin",
            resolved_at="2026-11-12T00:00:00Z",
        )
        self.assertEqual(
            self.review.repeated_resolutions[("10A", "ICT/HPE")].classification,
            REVIEW_MODULE.SEPARATE_ASSIGNMENTS,
        )
        self.assertEqual(len(self.review.audit_records), 1)
        readiness = self.review.readiness()
        self.assertFalse(readiness.generator_ready)
        self.assertTrue(any(
            item["code"] == "SEPARATE_ASSIGNMENTS_REQUIRE_GROUPS"
            for item in readiness.blocking_conflicts
        ))

    def test_alternative_resolution_selects_one_source_teacher(self):
        self.review.classify_repeated_combination(
            "10A", "ICT/HPE",
            REVIEW_MODULE.ALTERNATIVE_TEACHERS,
            "admin",
            selected_teacher="MR.ANM.RIFAN",
        )
        approved = self.review.readiness().approved_workload_requirements
        rows = [row for row in approved if row["class_name"] == "10A" and row["subject"] == "ICT/HPE"]
        self.assertEqual([row["teacher_name"] for row in rows], ["MR.ANM.RIFAN"])
        self.assertEqual(self.review.readiness().excluded_alternative_records, 1)
        readiness = self.review.readiness()
        self.assertGreater(readiness.resolved_records, 0)
        self.assertEqual(
            readiness.unresolved_records,
            readiness.total_source_records - readiness.resolved_records,
        )

    def test_group_resolution_requires_explicit_group_information(self):
        with self.assertRaises(ValueError):
            self.review.classify_repeated_combination(
                "10A", "ICT/HPE",
                REVIEW_MODULE.GROUP_BASED_ASSIGNMENTS,
                "admin",
            )
        combination = next(
            item for item in self.review.repeated_combinations()
            if item["class_name"] == "10A" and item["subject"] == "ICT/HPE"
        )
        groups = {row: f"Group {index}" for index, row in enumerate(combination["source_rows"], 1)}
        self.review.classify_repeated_combination(
            "10A", "ICT/HPE",
            REVIEW_MODULE.GROUP_BASED_ASSIGNMENTS,
            "admin",
            group_assignments=groups,
        )
        readiness = self.review.readiness()
        self.assertFalse(readiness.generator_ready)
        self.assertFalse(any(
            item["code"] == "SEPARATE_ASSIGNMENTS_REQUIRE_GROUPS"
            for item in readiness.blocking_conflicts
        ))
        self.assertFalse(any(
            item["code"] == "DUPLICATE_GROUP_ASSIGNMENT"
            for item in readiness.blocking_conflicts
        ))
        self.assertEqual(
            self.review.repeated_resolutions[("10A", "ICT/HPE")].group_assignments,
            groups,
        )

    def test_exact_duplicate_source_issue_remains_blocking(self):
        duplicate_issue = IMPORT_MODULE.ValidationIssue(
            code="DUPLICATE_WORKLOAD_ROW",
            message="duplicate fixture",
            worksheet="Workloads",
            row=2,
        )
        preview = replace(
            self.preview,
            issues=[*self.preview.issues, duplicate_issue],
            duplicate_rows=[{
                "teacher": "Teacher",
                "class_name": "10A",
                "subject": "Math",
                "no_of_periods": 1,
                "source_rows": [2, 3],
            }],
        )
        review = REVIEW_MODULE.WorkloadReview(preview)
        self.assertFalse(review.readiness().generator_ready)
        self.assertTrue(any(
            item["code"] == "DUPLICATE_WORKLOAD_ROW"
            for item in review.readiness().blocking_conflicts
        ))

    def test_further_investigation_remains_blocking(self):
        self.review.classify_repeated_combination(
            "10A", "ICT/HPE",
            REVIEW_MODULE.FURTHER_INVESTIGATION,
            "admin",
        )
        self.assertFalse(self.review.readiness().generator_ready)
        self.assertTrue(any(
            item["code"] == "UNRESOLVED_REPEATED_COMBINATION"
            for item in self.review.readiness().blocking_conflicts
        ))

    def test_readiness_only_changes_after_all_explicit_decisions(self):
        for item in self.review.repeated_combinations():
            self.review.classify_repeated_combination(
                item["class_name"], item["subject"],
                REVIEW_MODULE.ALTERNATIVE_TEACHERS, "admin",
                selected_teacher=item["teachers"][0],
            )
        self.assertFalse(self.review.readiness().generator_ready)
        self.review.resolve_teacher(
            "Sinhala Teacher", "MRS.SSM.NALEEM", "admin"
        )
        readiness = self.review.readiness()
        self.assertTrue(readiness.generator_ready)
        self.assertEqual(readiness.total_source_records, 193)
        self.assertEqual(readiness.unresolved_records, 0)
        self.assertGreater(readiness.excluded_alternative_records, 0)
        self.assertEqual(
            len(readiness.approved_workload_requirements)
            + readiness.excluded_alternative_records,
            193,
        )

    def test_source_rows_are_unchanged_and_decisions_are_separate(self):
        original = self.review.source_records[0]
        self.review.classify_repeated_combination(
            "10A", "ICT/HPE",
            REVIEW_MODULE.SEPARATE_ASSIGNMENTS, "admin"
        )
        self.assertEqual(self.review.source_records[0], original)
        self.assertNotIn("classification", self.review.source_records[0].source_values)


if __name__ == "__main__":
    unittest.main()
