import importlib.util
import unittest
from pathlib import Path


MODULE_PATH = Path(__file__).parents[1] / "tools" / "mongodb_inventory_probe.py"
SPEC = importlib.util.spec_from_file_location("mongodb_inventory_probe", MODULE_PATH)
MODULE = importlib.util.module_from_spec(SPEC)
assert SPEC.loader is not None
SPEC.loader.exec_module(MODULE)


class InventoryProbeTests(unittest.TestCase):
    def test_counts_workloads_groups_and_simultaneous_assignments(self):
        report = MODULE.analyze_documents([{
            "userId": "owner",
            "title": "Term 1",
            "class_timetable": {
                "10A": [[
                    "Arabic Lit [Group A](Teacher A) || Arabic Lit [Group B](Teacher B)"
                ]]
            },
            "teacher_timetable": {
                "Teacher A": [["Arabic Lit [Group A] - 10A"]],
                "Teacher B": [["Arabic Lit [Group B] - 10A"]],
            },
            "teacherData": [{
                "name": "Teacher A",
                "periods": [{
                    "class_name": "10A",
                    "subject": "Arabic Lit",
                    "group_name": "Group A",
                    "noOfPeriods": 1,
                }],
            }],
            "classes": ["10A"],
            "subjects": ["Arabic Lit"],
            "workingDays": 1,
            "periods": 1,
        }])
        self.assertEqual(report["source_timetable_count"], 1)
        self.assertEqual(report["workload_row_count"], 1)
        self.assertEqual(report["explicit_grouped_workload_count"], 1)
        self.assertEqual(report["grouped_timetable_cell_count"], 1)
        self.assertEqual(report["grouped_timetable_assignment_count"], 2)
        self.assertEqual(report["class_teacher_timetable_comparison"]["inconsistent_document_count"], 0)

    def test_missing_and_malformed_fields_are_reported(self):
        report = MODULE.analyze_documents([{
            "userId": "owner",
            "teacherData": [{"periods": [{"class_name": "10A"}]}, {"periods": "invalid"}],
            "class_timetable": {"10A": "invalid"},
            "teacher_timetable": {},
        }])
        self.assertGreater(report["malformed_or_incomplete_record_count"], 0)
        self.assertEqual(report["document_field_presence"]["title"]["missing_in_documents"], 1)
        self.assertEqual(report["class_teacher_timetable_comparison"]["comparable_documents"], 0)
        self.assertEqual(report["class_teacher_timetable_comparison"]["uncertain_documents"], 1)

    def test_malformed_cells_and_empty_fragments_are_reported(self):
        report = MODULE.analyze_documents([{
            "class_timetable": {"10A": [["invalid || || Math(Teacher A)"]]},
            "teacher_timetable": {"Teacher A": [["invalid || || Math - 10A"]]},
        }])
        self.assertEqual(report["malformed_class_timetable_cell_count"], 1)
        self.assertEqual(report["malformed_teacher_timetable_cell_count"], 1)
        self.assertEqual(report["invalid_assignment_fragment_count"], 2)

    def test_legacy_ungrouped_cells_are_not_counted_as_grouped(self):
        report = MODULE.analyze_documents([{
            "class_timetable": {"10A": [["Math(Teacher A)"]]},
            "teacher_timetable": {"Teacher A": [["Math - 10A"]]},
            "teacherData": [{"periods": [{"group_name": None}]}],
        }])
        self.assertEqual(report["explicit_grouped_workload_count"], 0)
        self.assertEqual(report["grouped_timetable_cell_count"], 0)

    def test_streaming_iterable_is_consumed_without_list_requirement(self):
        class OnePassIterator:
            def __iter__(self):
                return self

            def __next__(self):
                if hasattr(self, "done"):
                    raise StopIteration
                self.done = True
                return {"class_timetable": {}, "teacher_timetable": {}, "teacherData": []}

            def __length_hint__(self):
                raise AssertionError("the complete iterable must not be materialized")

        report = MODULE.analyze_documents(OnePassIterator())
        self.assertEqual(report["source_timetable_count"], 1)

    def test_mixed_valid_malformed_and_inconsistent_statuses_are_separate(self):
        report = MODULE.analyze_documents([
            {
                "class_timetable": {"10A": [["Math(T1)"]]},
                "teacher_timetable": {"T1": [["Math - 10A"]]},
            },
            {
                "class_timetable": {"10A": [["broken cell"]]},
                "teacher_timetable": {"T1": [["Math - 10A"]]},
            },
            {
                "class_timetable": {"10A": [["Math(T1)"]]},
                "teacher_timetable": {"T1": [["Science - 10A"]]},
            },
            {"class_timetable": [], "teacher_timetable": {}},
        ])
        self.assertEqual(report["valid_document_count"], 2)
        self.assertEqual(report["uncertain_document_count"], 1)
        self.assertEqual(report["skipped_document_count"], 1)
        self.assertEqual(report["inconsistent_document_count"], 1)
        comparison = report["class_teacher_timetable_comparison"]
        self.assertEqual(comparison["comparable_documents"], 1)
        self.assertEqual(comparison["uncertain_documents"], 1)
        self.assertEqual(comparison["skipped_documents"], 1)
        self.assertEqual(comparison["inconsistent_document_count"], 1)

    def test_collection_count_and_bounded_projection_are_used(self):
        class FakeCollection:
            def count_documents(self, query):
                self.query = query
                return 2

            def find(self, query, projection, batch_size):
                self.arguments = (query, projection, batch_size)
                yield {"class_timetable": {}, "teacher_timetable": {}, "teacherData": []}
                yield {"class_timetable": {}, "teacher_timetable": {}, "teacherData": []}

        collection = FakeCollection()
        report = MODULE.inventory_from_collection(collection)
        self.assertEqual(report["exact_document_count"], 2)
        self.assertEqual(collection.arguments[2], 100)
        self.assertEqual(collection.arguments[1]["teacherData"], 1)

    def test_grouped_cell_and_assignment_counts_are_separate(self):
        report = MODULE.analyze_documents([{
            "class_timetable": {"10A": [["Math [A](T1) || Math [B](T2)"]]},
            "teacher_timetable": {
                "T1": [["Math [A] - 10A"]],
                "T2": [["Math [B] - 10A"]],
            },
        }])
        self.assertEqual(report["grouped_timetable_cell_count"], 1)
        self.assertEqual(report["grouped_timetable_assignment_count"], 2)

    def test_reports_do_not_store_entity_names_in_structure(self):
        report = MODULE.analyze_documents([{
            "class_timetable": {"Sensitive Class": [["Math(Private Teacher)"]]},
            "teacher_timetable": {"Private Teacher": [["Math - Sensitive Class"]]},
        }])
        structure = report["representative_document_structures"][0]
        self.assertNotIn("Sensitive Class", str(structure))
        self.assertNotIn("Private Teacher", str(structure))


if __name__ == "__main__":
    unittest.main()
