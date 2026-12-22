
import unittest

from generator import (
    TimetableError,
    generate_from_input,
    validate_workload_assignments,
)
from models import InputTeacher, InputWorkload
from schemas import TimetableRequest


class TestWorkloadAssignments(unittest.TestCase):

    def test_group_name_survives_fastapi_request_schema(self):
        request = TimetableRequest(
            workingDays=1,
            periods=1,
            classes=["10A"],
            subjects=["Arabic Lit"],
            teachers=[
                {
                    "name": "Teacher A",
                    "subjects": ["Arabic Lit"],
                    "mainSubject": "Arabic Lit",
                    "periods": [
                        {
                            "class_name": "10A",
                            "subject": "Arabic Lit",
                            "group_name": "Group A",
                            "noOfPeriods": 1,
                        }
                    ],
                }
            ],
            userId="user",
        )

        self.assertEqual(
            request.teachers[0].periods[0].group_name,
            "Group A",
        )

    def test_ungrouped_duplicate_teachers_are_rejected(self):
        teachers = [
            InputTeacher(
                name="Teacher A",
                subjects_by_class={},
                main_subject="Math",
                workloads=[
                    InputWorkload(
                        class_name="10A",
                        subject="Math",
                        no_of_periods=2,
                    )
                ],
            ),
            InputTeacher(
                name="Teacher B",
                subjects_by_class={},
                main_subject="Math",
                workloads=[
                    InputWorkload(
                        class_name="10A",
                        subject="Math",
                        no_of_periods=2,
                    )
                ],
            ),
        ]

        errors = validate_workload_assignments(
            teachers,
            ["10A"],
        )

        self.assertEqual(errors[0]["type"], "DUPLICATE_SUBJECT")

    def test_same_teacher_ungrouped_rows_are_preserved_by_aggregation(self):
        teacher = InputTeacher(
            name="Teacher A",
            subjects_by_class={},
            main_subject="Math",
            workloads=[
                InputWorkload(
                    class_name="10A",
                    subject="Math",
                    no_of_periods=1,
                ),
                InputWorkload(
                    class_name="10A",
                    subject="Math",
                    no_of_periods=1,
                ),
            ],
        )

        class_tt, _ = generate_from_input(
            [teacher],
            ["10A"],
            1,
            4,
        )

        self.assertEqual(
            sum(slot != "Free" for slot in class_tt.data["10A"][0]),
            2,
        )

    def test_same_group_assigned_to_two_teachers_is_rejected(self):
        teachers = [
            InputTeacher(
                name="Teacher A",
                subjects_by_class={},
                main_subject="Arabic Lit",
                workloads=[
                    InputWorkload(
                        class_name="10A",
                        subject="Arabic Lit",
                        no_of_periods=1,
                        group_name="Group A",
                    )
                ],
            ),
            InputTeacher(
                name="Teacher B",
                subjects_by_class={},
                main_subject="Arabic Lit",
                workloads=[
                    InputWorkload(
                        class_name="10A",
                        subject="Arabic Lit",
                        no_of_periods=1,
                        group_name="Group A",
                    )
                ],
            ),
        ]

        errors = validate_workload_assignments(
            teachers,
            ["10A"],
            {"10A": ["Group A"]},
        )

        self.assertEqual(
            errors[0]["type"],
            "DUPLICATE_GROUP_ASSIGNMENT",
        )

    def test_separate_groups_are_preserved_until_optimizer_phase(self):
        teachers = [
            InputTeacher(
                name="Teacher A",
                subjects_by_class={},
                main_subject="Arabic Lit",
                workloads=[
                    InputWorkload(
                        class_name="10A",
                        subject="Arabic Lit",
                        no_of_periods=1,
                        group_name="Group A",
                    )
                ],
            ),
            InputTeacher(
                name="Teacher B",
                subjects_by_class={},
                main_subject="Arabic Lit",
                workloads=[
                    InputWorkload(
                        class_name="10A",
                        subject="Arabic Lit",
                        no_of_periods=1,
                        group_name="Group B",
                    )
                ],
            ),
        ]

        errors = validate_workload_assignments(
            teachers,
            ["10A"],
            {"10A": ["Group A", "Group B"]},
        )

        self.assertEqual(errors, [])

        class_tt, teacher_tt = generate_from_input(
            teachers,
            ["10A"],
            1,
            1,
            {"10A": ["Group A", "Group B"]},
        )

        # Verify both group assignments in the class timetable.
        actual = class_tt.data["10A"][0]

        expected = (
            "Arabic Lit [Group A](Teacher A) || "
            "Arabic Lit [Group B](Teacher B)"
        )

        self.assertEqual(len(actual), 1)
        self.assertEqual(actual[0], expected)

        # Verify individual teacher timetables.
        self.assertEqual(
            teacher_tt.data["Teacher A"][0],
            ["Arabic Lit [Group A] - 10A"],
        )

        self.assertEqual(
            teacher_tt.data["Teacher B"][0],
            ["Arabic Lit [Group B] - 10A"],
        )


    def test_unknown_group_is_rejected(self):
        teacher = InputTeacher(
            name="Teacher A",
            subjects_by_class={},
            main_subject="Math",
            workloads=[
                InputWorkload(
                    class_name="10A",
                    subject="Math",
                    no_of_periods=1,
                    group_name="Group B",
                )
            ],
        )

        errors = validate_workload_assignments(
            [teacher],
            ["10A"],
            {"10A": ["Group A"]},
        )

        self.assertEqual(
            errors[0]["type"],
            "UNKNOWN_GROUP",
        )

    def test_same_teacher_cannot_teach_two_groups_simultaneously(self):
        teacher = InputTeacher(
            name="Teacher A",
            subjects_by_class={},
            main_subject="Math",
            workloads=[
                InputWorkload(
                    class_name="10A",
                    subject="Math",
                    no_of_periods=1,
                    group_name="Group A",
                ),
                InputWorkload(
                    class_name="10A",
                    subject="Science",
                    no_of_periods=1,
                    group_name="Group B",
                ),
            ],
        )

        with self.assertRaises(TimetableError) as context:
            generate_from_input(
                [teacher],
                ["10A"],
                1,
                1,
                {"10A": ["Group A", "Group B"]},
            )

        self.assertEqual(
            context.exception.error_type,
            "INPUT_VALIDATION_FAILED",
        )

    def test_same_group_cannot_take_two_lessons_simultaneously(self):
        teachers = [
            InputTeacher(
                name="Teacher A",
                subjects_by_class={},
                main_subject="Math",
                workloads=[
                    InputWorkload(
                        class_name="10A",
                        subject="Math",
                        no_of_periods=1,
                        group_name="Group A",
                    )
                ],
            ),
            InputTeacher(
                name="Teacher B",
                subjects_by_class={},
                main_subject="Science",
                workloads=[
                    InputWorkload(
                        class_name="10A",
                        subject="Science",
                        no_of_periods=1,
                        group_name="Group A",
                    )
                ],
            ),
        ]

        with self.assertRaises(TimetableError) as context:
            generate_from_input(
                teachers,
                ["10A"],
                1,
                1,
                {"10A": ["Group A"]},
            )

        self.assertEqual(
            context.exception.error_type,
            "INPUT_VALIDATION_FAILED",
        )

    def test_class_wide_and_group_lesson_cannot_overlap(self):
        teachers = [
            InputTeacher(
                name="Teacher A",
                subjects_by_class={},
                main_subject="Math",
                workloads=[
                    InputWorkload(
                        class_name="10A",
                        subject="Math",
                        no_of_periods=1,
                    )
                ],
            ),
            InputTeacher(
                name="Teacher B",
                subjects_by_class={},
                main_subject="Science",
                workloads=[
                    InputWorkload(
                        class_name="10A",
                        subject="Science",
                        no_of_periods=1,
                        group_name="Group A",
                    )
                ],
            ),
        ]

        class_tt, _ = generate_from_input(
            teachers,
            ["10A"],
            1,
            2,
            {"10A": ["Group A"]},
        )

        self.assertEqual(
            sum(slot != "Free" for slot in class_tt.data["10A"][0]),
            2,
        )

    def test_class_wide_and_group_lesson_are_infeasible_in_one_slot(self):
        teachers = [
            InputTeacher(
                name="Teacher A",
                subjects_by_class={},
                main_subject="Math",
                workloads=[
                    InputWorkload(
                        class_name="10A",
                        subject="Math",
                        no_of_periods=1,
                    )
                ],
            ),
            InputTeacher(
                name="Teacher B",
                subjects_by_class={},
                main_subject="Science",
                workloads=[
                    InputWorkload(
                        class_name="10A",
                        subject="Science",
                        no_of_periods=1,
                        group_name="Group A",
                    )
                ],
            ),
        ]

        with self.assertRaises(TimetableError) as context:
            generate_from_input(
                teachers,
                ["10A"],
                1,
                1,
                {"10A": ["Group A"]},
            )

        self.assertEqual(
            context.exception.error_type,
            "INPUT_VALIDATION_FAILED",
        )

    def test_duplicate_teacher_names_are_rejected(self):
        teachers = [
            InputTeacher(
                name="Teacher A",
                subjects_by_class={},
                main_subject="Math",
                workloads=[
                    InputWorkload(
                        class_name="10A",
                        subject="Math",
                        no_of_periods=1,
                    )
                ],
            ),
            InputTeacher(
                name=" teacher a ",
                subjects_by_class={},
                main_subject="Science",
                workloads=[
                    InputWorkload(
                        class_name="10B",
                        subject="Science",
                        no_of_periods=1,
                    )
                ],
            ),
        ]

        errors = validate_workload_assignments(
            teachers,
            ["10A", "10B"],
        )

        self.assertTrue(
            any(
                error["type"] == "DUPLICATE_TEACHER_NAME"
                for error in errors
            )
        )


if __name__ == "__main__":
    unittest.main()
