import importlib.util
import sys
import tempfile
import unittest
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile


MODULE_PATH = Path(__file__).parents[1] / "tools" / "workload_import.py"
SPEC = importlib.util.spec_from_file_location("workload_import", MODULE_PATH)
MODULE = importlib.util.module_from_spec(SPEC)
assert SPEC.loader is not None
sys.modules[SPEC.name] = MODULE
SPEC.loader.exec_module(MODULE)


def make_workbook(path: Path, workloads: list[dict[str, str]]) -> None:
    def sheet(name: str, headers: list[str], rows: list[list[str]]) -> str:
        def cell(column: int, row: int, value: str) -> str:
            letter = chr(ord("A") + column)
            return f'<c r="{letter}{row}" t="inlineStr"><is><t>{value}</t></is></c>'

        data = [headers, *rows]
        xml_rows = "".join(
            f'<row r="{row_number}">'
            + "".join(cell(column, row_number, value) for column, value in enumerate(values))
            + "</row>"
            for row_number, values in enumerate(data, 1)
        )
        return (
            '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
            '<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">'
            f"<sheetData>{xml_rows}</sheetData></worksheet>"
        )

    sheets = {
        "Setup": sheet("Setup", ["Title", "WorkingDays", "PeriodsPerDay"], [["Term", "5", "9"]]),
        "Classes": sheet("Classes", ["ClassName"], [["10A"], ["Empty"]]),
        "Subjects": sheet("Subjects", ["SubjectName"], [["Math"]]),
        "Teachers": sheet("Teachers", ["TeacherName"], [["Teacher A"], ["Sinhala Teacher"]]),
        "Workloads": sheet(
            "Workloads",
            ["TeacherName", "ClassName", "SubjectName", "NoOfPeriods"],
            [[row["teacher"], row["class"], row["subject"], row["periods"]] for row in workloads],
        ),
    }
    workbook = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" '
        'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships">'
        "<sheets>"
        + "".join(
            f'<sheet name="{name}" sheetId="{index}" r:id="rId{index}"/>'
            for index, name in enumerate(sheets, 1)
        )
        + "</sheets></workbook>"
    )
    relationships = (
        '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
        + "".join(
            f'<Relationship Id="rId{index}" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" Target="worksheets/sheet{index}.xml"/>'
            for index in range(1, len(sheets) + 1)
        )
        + "</Relationships>"
    )
    with ZipFile(path, "w", ZIP_DEFLATED) as archive:
        archive.writestr("xl/workbook.xml", workbook)
        archive.writestr("xl/_rels/workbook.xml.rels", relationships)
        for index, content in enumerate(sheets.values(), 1):
            archive.writestr(f"xl/worksheets/sheet{index}.xml", content)


class WorkloadImportTests(unittest.TestCase):
    def run_preview(self, workloads):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "fixture.xlsx"
            make_workbook(path, workloads)
            return MODULE.dry_run_workbook(path)

    def test_valid_rows_preserve_source_and_prepare_generator_rows(self):
        preview = self.run_preview(
            [{"teacher": "Teacher A", "class": "10A", "subject": "Math", "periods": "3"}]
        )
        self.assertTrue(preview.ready_for_generation)
        self.assertEqual(preview.normalized_workloads[0].source_row, 2)
        self.assertEqual(MODULE.generator_workloads(preview)[0]["source_row"], 2)

    def test_missing_references_are_reported(self):
        preview = self.run_preview(
            [{"teacher": "Missing", "class": "Unknown", "subject": "Other", "periods": "1"}]
        )
        self.assertTrue(
            {
                "MISSING_TEACHER_REFERENCE",
                "MISSING_CLASS_REFERENCE",
                "MISSING_SUBJECT_REFERENCE",
            }.issubset({issue.code for issue in preview.issues})
        )

    def test_unresolved_teacher_is_not_generator_ready(self):
        preview = self.run_preview(
            [{"teacher": "Sinhala Teacher", "class": "10A", "subject": "Math", "periods": "1"}]
        )
        self.assertFalse(preview.ready_for_generation)
        self.assertEqual(preview.unresolved_teacher_count, 1)
        self.assertEqual(MODULE.generator_workloads(preview), [])

    def test_invalid_period_count_is_reported(self):
        preview = self.run_preview(
            [{"teacher": "Teacher A", "class": "10A", "subject": "Math", "periods": "0"}]
        )
        self.assertIn("INVALID_PERIOD_COUNT", {issue.code for issue in preview.issues})

    def test_repeated_and_exact_duplicate_rows_are_distinguished(self):
        rows = [
            {"teacher": "Teacher A", "class": "10A", "subject": "Math", "periods": "1"},
            {"teacher": "Teacher B", "class": "10A", "subject": "Math", "periods": "1"},
            {"teacher": "Teacher B", "class": "10A", "subject": "Math", "periods": "1"},
        ]
        preview = self.run_preview(rows)
        self.assertEqual(len(preview.repeated_class_subjects), 1)
        self.assertEqual(len(preview.duplicate_rows), 1)
        self.assertEqual(len(preview.workload_rows), 3)
        self.assertIn(
            "REPEATED_CLASS_SUBJECT",
            {issue.code for issue in preview.issues},
        )
        self.assertFalse(preview.ready_for_generation)

    def test_empty_workload_class_is_reported(self):
        preview = self.run_preview(
            [{"teacher": "Teacher A", "class": "10A", "subject": "Math", "periods": "1"}]
        )
        self.assertEqual(preview.empty_workload_classes, ["Empty"])
        self.assertIn("EMPTY_WORKLOAD_CLASS", {issue.code for issue in preview.issues})

    def test_dry_run_is_repeatable_and_has_no_side_effects(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "fixture.xlsx"
            make_workbook(
                path,
                [{"teacher": "Teacher A", "class": "10A", "subject": "Math", "periods": "2"}],
            )
            first = MODULE.dry_run_workbook(path).to_dict()
            second = MODULE.dry_run_workbook(path).to_dict()
        self.assertEqual(first, second)


if __name__ == "__main__":
    unittest.main()
