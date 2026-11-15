"""Phase 1D: Automated Unit Tests for Original Timetable PDF Extraction and Analysis.

Tests:
  1. PDF existence, readability and SHA-256 integrity
  2. Complete 34-teacher roster extraction matching Phase 1B/1C workload records
  3. Total timetable slots integrity: 34 teachers * 45 periods = 1,530 slots
  4. Slot breakdown: 838 occupied periods, 692 free periods
  5. Zero teacher double-booking conflicts (no teacher in 2 places at once)
  6. Day-by-day weekly structure (5 working days, 9 periods + morning interval)
  7. Unresolved placeholder verification (Sinhala Teacher preserved with 16 occupied, 29 free)
  8. Class projection coverage (all 21 school classes present)
  9. Special classes (12Commerce, 13Commerce, 13 Years) verification in active lessons
  10. Group/parallel co-teaching detection (e.g. 12Arts Media/Tamil parallel teaching)
  11. Source provenance preservation (source page and quadrant on every record)
  12. Read-only and non-destructive operation (PDF file untouched)
"""

import hashlib
import json
import unittest
from pathlib import Path

# Paths
PHASE1_DIR = Path(__file__).parents[1]
PDF_PATH = PHASE1_DIR / "source" / "original-weekly-teacher-timetable-2026-05-14.pdf"
REPORTS_DIR = PHASE1_DIR / "reports"
TEACHER_DATA_JSON = REPORTS_DIR / "original-teacher-timetable-data.json"
CLASS_PROJECTION_JSON = REPORTS_DIR / "original-class-timetable-projection.json"
SUMMARY_JSON = REPORTS_DIR / "phase1d-timetable-summary.json"

# Import extractor module
import sys
sys.path.append(str(PHASE1_DIR / "tools"))
from timetable_pdf_extractor import extract_all_timetables, DAYS_ORDER


class TimetablePdfAnalysisTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.pdf_bytes = PDF_PATH.read_bytes()
        cls.pdf_sha256 = hashlib.sha256(cls.pdf_bytes).hexdigest()
        cls.extraction_data = extract_all_timetables()
        cls.meta = cls.extraction_data["metadata"]
        cls.teachers = {t["teacher_name"]: t for t in cls.extraction_data["teachers"]}
        cls.assignments = cls.extraction_data["all_assignments"]
        cls.free_slots = cls.extraction_data["all_free_slots"]
        cls.classes = cls.extraction_data["class_projection"]

    def test_pdf_file_exists_and_sha256_verified(self):
        self.assertTrue(PDF_PATH.exists(), f"PDF not found at {PDF_PATH}")
        self.assertGreater(PDF_PATH.stat().st_size, 300_000)
        self.assertEqual(
            self.pdf_sha256,
            "df65b5c094e5d7532504f27a7e8550e892733f2f73e2b8e46462af099666c25c",
            "PDF SHA-256 fingerprint mismatch! Source file must remain immutable."
        )

    def test_roster_count_exactly_34_teachers(self):
        self.assertEqual(len(self.teachers), 34)
        self.assertEqual(self.meta["total_teachers_extracted"], 34)

    def test_total_slots_integrity(self):
        # 34 teachers * 5 days * 9 periods = 1,530 slots
        expected_slots = 34 * 5 * 9
        total_slots = len(self.assignments) + len(self.free_slots)
        self.assertEqual(total_slots, expected_slots)
        self.assertEqual(self.meta["total_slots"], 1530)
        self.assertEqual(self.meta["total_occupied_periods"], 838)
        self.assertEqual(self.meta["total_free_periods"], 692)

    def test_four_category_cell_classification(self):
        # Distinguish ASSIGNED, EXPLICIT_FREE, BLANK and UNREADABLE cells
        # Blank cells must never be assumed as confirmed explicit "Free" periods
        assigned_count = sum(1 for a in self.assignments if a.get("category") == "ASSIGNED")
        blank_count = sum(1 for f in self.free_slots if f.get("category") == "BLANK")
        explicit_free_count = self.meta.get("total_explicit_free", 0)
        unreadable_count = self.meta.get("total_unreadable", 0)

        self.assertEqual(assigned_count, 838, "ASSIGNED count must be 838")
        self.assertEqual(blank_count, 692, "BLANK count must be 692")
        self.assertEqual(explicit_free_count, 0, "PDF contains no explicit 'Free' labels")
        self.assertEqual(unreadable_count, 0, "PDF contains 0 unreadable cells")
        self.assertEqual(assigned_count + blank_count + explicit_free_count + unreadable_count, 1530)

    def test_assignment_content_validity(self):
        # Ensure tests genuinely validate extracted data rather than just counts
        valid_days = set(DAYS_ORDER)
        for a in self.assignments:
            self.assertIn(a["day"], valid_days)
            self.assertIn(a["period_index"], range(1, 10))
            self.assertTrue(len(a["subjects"]) > 0, f"Assignment missing subjects: {a}")
            self.assertTrue(len(a["classes"]) > 0, f"Assignment missing classes: {a}")
            self.assertTrue(len(a["raw_evidence"].strip()) > 0, "Assignment missing raw evidence")
            self.assertRegex(a["period_time"], r"^\d+:\d+\s*-\s*\d+:\d+$")

    def test_zero_teacher_conflicts(self):
        # A teacher can never be scheduled in two places simultaneously
        conflicts = self.extraction_data["conflicts"]
        self.assertEqual(len(conflicts), 0, f"Detected unexpected teacher conflicts: {conflicts}")

    def test_days_and_periods_uniformity(self):
        for t_name, t_data in self.teachers.items():
            schedule = t_data["weekly_schedule"]
            self.assertEqual(list(schedule.keys()), DAYS_ORDER)
            for day, day_slots in schedule.items():
                self.assertEqual(len(day_slots), 9, f"{t_name} on {day} has != 9 periods")
                for p_idx, slot in enumerate(day_slots, 1):
                    self.assertEqual(slot["period_index"], p_idx)
                    self.assertEqual(slot["period_label"], f"P{p_idx}")
                    self.assertIn(slot["status"], {"OCCUPIED", "FREE"})

    def test_unresolved_placeholder_sinhala_teacher(self):
        # Sinhala Teacher is an unresolved placeholder identity
        self.assertIn("Sinhala Teacher", self.teachers)
        st = self.teachers["Sinhala Teacher"]
        self.assertEqual(st["source_page"], 7)
        self.assertEqual(st["source_quadrant"], "Top-Left")
        self.assertEqual(st["occupied_periods"], 16)
        self.assertEqual(st["free_periods"], 29)
        self.assertEqual(st["total_periods"], 45)

    def test_mrs_v_niroja_verified(self):
        # MRS.V.NIROJA had 0 workload rows in xlsx, but has 4 periods in PDF
        self.assertIn("MRS.V.NIROJA", self.teachers)
        vn = self.teachers["MRS.V.NIROJA"]
        self.assertEqual(vn["source_page"], 8)
        self.assertEqual(vn["source_quadrant"], "Top-Right")
        self.assertEqual(vn["occupied_periods"], 4)
        self.assertEqual(vn["free_periods"], 41)

    def test_class_projection_covers_all_21_classes(self):
        # All 21 classes configured in Excel plus primary Grade 1 (present in PDF timetable)
        configured_classes = {
            "2", "3", "4", "5", "6A", "6B", "7A", "7B", "8A", "8B",
            "9A", "9B", "10A", "10B", "11A", "11B", "12Arts", "12Commerce",
            "13Arts", "13Commerce", "13 Years"
        }
        projected_classes = set(self.classes.keys())
        self.assertTrue(configured_classes.issubset(projected_classes), "Configured classes missing from projection")
        self.assertIn("1", projected_classes, "Grade 1 English (Miss Nilojini) must be projected")
        self.assertEqual(len(projected_classes), 22)

    def test_special_classes_active_in_timetable(self):
        # 12Commerce, 13Commerce, and 13 Years were empty in workload xlsx
        # but are actively taught in the PDF timetable!
        self.assertGreater(self.classes["12Commerce"]["occupied_periods"], 0)
        self.assertGreater(self.classes["13Commerce"]["occupied_periods"], 0)
        self.assertGreater(self.classes["13 Years"]["occupied_periods"], 0)

    def test_parallel_group_lessons_identified(self):
        # Co-teaching / bucket groups like 12Arts Media/Tamil
        co_teaching_found = False
        for a in self.assignments:
            if "12Arts" in a["classes"] and "Media/Tamil" in a["subjects"]:
                co_teaching_found = True
                self.assertTrue(a["is_group_or_parallel"])
                break
        self.assertTrue(co_teaching_found, "12Arts Media/Tamil parallel teaching not detected")

    def test_source_provenance_preserved(self):
        # Every assignment and free slot must have page and quadrant
        for a in self.assignments:
            self.assertIn("source_page", a)
            self.assertIn("source_quadrant", a)
            self.assertIn("raw_evidence", a)
            self.assertIn(a["source_page"], range(1, 10))

        for f in self.free_slots:
            self.assertIn("source_page", f)
            self.assertIn("source_quadrant", f)

    def test_json_artifacts_exist_and_match(self):
        self.assertTrue(TEACHER_DATA_JSON.exists())
        self.assertTrue(CLASS_PROJECTION_JSON.exists())
        self.assertTrue(SUMMARY_JSON.exists())

        # Verify summary JSON content
        summary = json.loads(SUMMARY_JSON.read_text(encoding="utf-8"))
        self.assertEqual(summary["metadata"]["total_teachers_extracted"], 34)
        self.assertEqual(summary["metadata"]["total_slots"], 1530)
        self.assertEqual(summary["metadata"]["total_teacher_conflicts"], 0)


if __name__ == "__main__":
    unittest.main()
