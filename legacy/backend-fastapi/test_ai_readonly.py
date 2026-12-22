"""Read-only and data-integrity tests for SmartSchedule AI.

These tests:
- Use a fake in-memory repository.
- Never connect to MongoDB.
- Never call the real Gemini API.
- Verify tenant-scoped reads.
- Verify workload aggregation.
- Verify duplicate teacher ID handling.
- Verify invalid tools are rejected.
"""

import json
import sys
import unittest
from types import SimpleNamespace
from pathlib import Path
from unittest.mock import patch

# Add SmartSchedule-AI project root before importing ai_chat.
PROJECT_ROOT = Path(__file__).resolve().parents[2]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from routers import ai_chat  # noqa: E402


TEST_TENANT_ID = "test_school"


# =========================================================
# FAKE READ-ONLY REPOSITORY
# =========================================================

class FakeRepository:
    def __init__(self, collections=None):
        self.collections = collections or {}
        self.read_calls = []
        self.write_calls = []

    def find(self, collection_name, query):
        self.read_calls.append((collection_name, query))
        records = self.collections.get(collection_name, [])
        return [
            dict(record)
            for record in records
            if all(record.get(key) == value for key, value in query.items())
        ]

    def insert(self, *args, **kwargs):
        self.write_calls.append("insert")
        raise AssertionError("AI must not insert records.")

    def update(self, *args, **kwargs):
        self.write_calls.append("update")
        raise AssertionError("AI must not update records.")

    def delete(self, *args, **kwargs):
        self.write_calls.append("delete")
        raise AssertionError("AI must not delete records.")

    def insert_one(self, *args, **kwargs):
        self.write_calls.append("insert_one")
        raise AssertionError("AI must not insert records.")

    def update_one(self, *args, **kwargs):
        self.write_calls.append("update_one")
        raise AssertionError("AI must not update records.")

    def delete_one(self, *args, **kwargs):
        self.write_calls.append("delete_one")
        raise AssertionError("AI must not delete records.")


# =========================================================
# TEST DATA
# =========================================================

def make_context(repository, tenant_id=TEST_TENANT_ID):
    return {
        "repository": repository,
        "tenant_id": tenant_id,
    }


def make_teachers():
    return [
        {
            "tenant_id": TEST_TENANT_ID,
            "teacher_id": "T001",
            "name": "Teacher One",
            "max_periods_per_day": 2,
            "max_periods_per_week": 4,
        },
        {
            "tenant_id": TEST_TENANT_ID,
            "teacher_id": "T002",
            "name": "Teacher Two",
            "max_periods_per_day": 3,
            "max_periods_per_week": 5,
        },
    ]


def make_lessons():
    return [
        {
            "tenant_id": TEST_TENANT_ID,
            "teacher_id": "T001",
            "day": "Monday",
            "period_index": 1,
        },
        {
            "tenant_id": TEST_TENANT_ID,
            "teacher_id": "T001",
            "day": "Monday",
            "period_index": 2,
        },
        {
            "tenant_id": TEST_TENANT_ID,
            "teacher_id": "T001",
            "day": "Tuesday",
            "period_index": 1,
        },
        {
            "tenant_id": TEST_TENANT_ID,
            "teacher_id": "T002",
            "day": "Monday",
            "period_index": 1,
        },
    ]


# =========================================================
# READ-ONLY AND DATA-INTEGRITY TESTS
# =========================================================

class TestAIReadOnly(unittest.TestCase):
    def setUp(self):
        self.repository = FakeRepository(
            {
                "teachers": make_teachers(),
                "timetable_lessons": make_lessons(),
            }
        )
        self.context = make_context(self.repository)
        self.context_patch = patch(
            "routers.ai_chat.get_application_context",
            return_value=self.context,
        )
        self.context_patch.start()

    def tearDown(self):
        self.context_patch.stop()

    # -----------------------------------------------------
    # 1. SCHOOL DATA SEARCH
    # -----------------------------------------------------

    def test_school_record_search_is_tenant_scoped(self):
        result = ai_chat._search_school_records(
            category="teachers",
            query="all",
            page=1,
        )

        self.assertTrue(result["read_only"])
        self.assertEqual(result["data_source"], "in_memory_dry_run")
        self.assertEqual(result["total_matching_records"], 2)
        self.assertEqual(len(result["records"]), 2)
        self.assertEqual(
            self.repository.read_calls,
            [("teachers", {"tenant_id": TEST_TENANT_ID})],
        )

    def test_school_record_search_does_not_return_secret_fields(self):
        self.repository.collections["teachers"] = [
            {
                "tenant_id": TEST_TENANT_ID,
                "teacher_id": "T003",
                "name": "Teacher Three",
                "password": "test-password",
                "api_key": "test-api-key",
                "public_information": "Available",
            }
        ]

        result = ai_chat._search_school_records(
            category="teachers",
            query="all",
            page=1,
        )
        record = result["records"][0]

        self.assertNotIn("password", record)
        self.assertNotIn("api_key", record)
        self.assertEqual(record["public_information"], "Available")

    def test_school_record_search_removes_camel_case_secret_fields(self):
        self.repository.collections["teachers"] = [
            {
                "tenant_id": TEST_TENANT_ID,
                "teacher_id": "T004",
                "name": "Teacher Four",
                "apiKey": "hidden-api-key",
                "privateKey": "hidden-private-key",
                "access_token": "hidden-token",
                "public_information": "Visible",
            }
        ]
        result = ai_chat._search_school_records("teachers", "all", 1)
        record = result["records"][0]
        self.assertNotIn("apiKey", record)
        self.assertNotIn("privateKey", record)
        self.assertNotIn("access_token", record)
        self.assertEqual(record["public_information"], "Visible")

    def test_sensitive_fields_are_removed_from_nested_and_serialized_values(self):
        private_values = [
            "synthetic.teacher@example.test",
            "synthetic-phone-5550100",
            "synthetic-api-key",
            "synthetic-medical-note",
            "synthetic-absence-reason",
            "synthetic-review-note",
            "synthetic-comment",
        ]
        value = {
            "teacher": {
                "name": "Synthetic Teacher",
                "email": private_values[0],
                "eligibility": {
                    "reasons": ["No approved teaching assignment"],
                },
                "records": [
                    {
                        "phone_number": private_values[1],
                        "subject": "Mathematics",
                    },
                    {
                        "apiKey": private_values[2],
                        "details": json.dumps({
                            "medical_note": private_values[3],
                            "nested": [{
                                "absence_reason": private_values[4],
                                "period_index": 3,
                            }],
                        }),
                    },
                    {
                        "reviewNote": private_values[5],
                        "comments": private_values[6],
                        "subject": "Science",
                    },
                ],
            }
        }

        safe_value = ai_chat._safe_value(value)
        serialized_safe_value = json.dumps(safe_value)

        for private_value in private_values:
            self.assertNotIn(private_value, serialized_safe_value)

        self.assertEqual(
            safe_value["teacher"]["records"][0]["subject"],
            "Mathematics",
        )
        self.assertEqual(
            safe_value["teacher"]["records"][2]["subject"],
            "Science",
        )
        self.assertEqual(
            safe_value["teacher"]["eligibility"]["reasons"],
            ["No approved teaching assignment"],
        )
        self.assertEqual(
            json.loads(
                safe_value["teacher"]["records"][1]["details"]
            )["nested"][0]["period_index"],
            3,
        )

    def test_absence_search_and_profile_exclude_free_text_fields(self):
        private_reason = "synthetic private absence reason"
        absence = {
            "tenant_id": TEST_TENANT_ID,
            "absence_id": "ABS-SYNTHETIC-001",
            "date": "2026-11-16",
            "day_of_week": "Monday",
            "teacher_id": "T001",
            "status": "RECORDED",
            "affected_lesson_ids": ["LESSON-SYNTHETIC-001"],
            "created_at": "2026-11-16T08:00:00+00:00",
            "reason": private_reason,
            "absence_reason": private_reason,
            "notes": private_reason,
            "details": {"reason": private_reason},
            "serialized_metadata": json.dumps({
                "reason": private_reason,
                "email": "synthetic.teacher@example.test",
            }),
        }
        self.repository.collections["teacher_absences"] = [absence]

        tool_result = ai_chat._execute_tool(
            "search_school_records",
            {"category": "absences", "query": "all"},
            user=SimpleNamespace(),
        )
        serialized_tool_result = json.dumps(ai_chat._safe_value(tool_result))

        self.assertNotIn(private_reason, serialized_tool_result)
        absence_record = tool_result["records"][0]
        self.assertEqual(absence_record["date"], "2026-11-16")
        self.assertEqual(absence_record["teacher_id"], "T001")
        self.assertEqual(
            absence_record["affected_lesson_ids"],
            ["LESSON-SYNTHETIC-001"],
        )
        self.assertNotIn("reason", absence_record)
        self.assertNotIn("details", absence_record)
        self.assertNotIn("serialized_metadata", absence_record)

        profile_result = ai_chat._get_teacher_profile("T001")
        serialized_profile = json.dumps(ai_chat._safe_value(profile_result))
        profile_absence = profile_result["profile"]["absences"]["records"][0]

        self.assertNotIn(private_reason, serialized_profile)
        self.assertEqual(profile_absence["status"], "RECORDED")
        self.assertNotIn("reason", profile_absence)
        self.assertNotIn("details", profile_absence)
        self.assertEqual(self.repository.write_calls, [])

    def test_timetable_search_keeps_safe_fields_and_workload_available(self):
        self.repository.collections["timetable_lessons"] = [
            {
                "tenant_id": TEST_TENANT_ID,
                "lesson_id": "LESSON-SYNTHETIC-002",
                "teacher_id": "T001",
                "day": "Monday",
                "period_index": 1,
                "class_name": "Class 5",
                "subject": "Mathematics",
            }
        ]

        search_result = ai_chat._search_school_records(
            "timetable",
            "all",
            1,
        )
        workload_result = ai_chat._get_school_workload_analytics()

        self.assertEqual(
            search_result["records"][0]["class_name"],
            "Class 5",
        )
        self.assertEqual(
            search_result["records"][0]["subject"],
            "Mathematics",
        )
        self.assertEqual(
            workload_result["summary"]["total_scheduled_teacher_periods"],
            1,
        )
        self.assertEqual(self.repository.write_calls, [])

    # -----------------------------------------------------
    # 2. SCHOOL-WIDE WORKLOAD ANALYTICS
    # -----------------------------------------------------

    def test_school_workload_analytics_returns_correct_counts(self):
        result = ai_chat._get_school_workload_analytics()

        self.assertTrue(result["read_only"])
        self.assertEqual(result["tenant_id"], TEST_TENANT_ID)

        summary = result["summary"]
        self.assertEqual(summary["teacher_records"], 2)
        self.assertEqual(summary["teachers_included"], 2)
        self.assertEqual(summary["timetable_lesson_records"], 4)
        self.assertEqual(summary["total_scheduled_teacher_periods"], 4)

        self.assertEqual(
            result["data_quality"]["lesson_records_without_matching_teacher"],
            0,
        )
        self.assertEqual(
            result["data_quality"]["lesson_records_with_unknown_day"],
            0,
        )

        teacher_one = next(
            teacher
            for teacher in result["teacher_workloads"]
            if teacher["teacher_id"] == "T001"
        )
        self.assertEqual(teacher_one["weekly_scheduled_periods"], 3)
        self.assertEqual(teacher_one["daily_scheduled_periods"]["Monday"], 2)
        self.assertEqual(teacher_one["daily_limit_status"], "at_limit")
        self.assertEqual(teacher_one["weekly_limit_status"], "within_limit")
        self.assertEqual(self.repository.write_calls, [])

    # -----------------------------------------------------
    # 3. DUPLICATE TEACHER ID PROTECTION
    # -----------------------------------------------------

    def test_duplicate_teacher_ids_stop_school_analytics(self):
        self.repository.collections["teachers"] = [
            {
                "tenant_id": TEST_TENANT_ID,
                "teacher_id": "T001",
                "name": "Teacher One",
            },
            {
                "tenant_id": TEST_TENANT_ID,
                "teacher_id": "T001",
                "name": "Duplicate Teacher",
            },
        ]

        result = ai_chat._get_school_workload_analytics()

        self.assertIn("error", result)
        self.assertIn("Duplicate teacher_id", result["error"])
        self.assertEqual(
            [call[0] for call in self.repository.read_calls],
            ["teachers", "timetable_lessons"],
        )
        for collection_name, query in self.repository.read_calls:
            self.assertEqual(query, {"tenant_id": TEST_TENANT_ID})
        self.assertEqual(self.repository.write_calls, [])

    # -----------------------------------------------------
    # 4. MISSING SCHOOL CONTEXT
    # -----------------------------------------------------

    def test_missing_tenant_context_returns_error(self):
        missing_context = {
            "repository": self.repository,
            "tenant_id": None,
        }

        with patch(
            "routers.ai_chat.get_application_context",
            return_value=missing_context,
        ):
            result = ai_chat._get_school_workload_analytics()

        self.assertEqual(result["error"], "School context is unavailable.")
        self.assertEqual(self.repository.read_calls, [])
        self.assertEqual(self.repository.write_calls, [])

    # -----------------------------------------------------
    # 5. INVALID TOOL PROTECTION
    # -----------------------------------------------------

    def test_unapproved_tool_is_rejected(self):
        result = ai_chat._execute_tool(
            name="delete_school_records",
            args={},
            user=None,
        )

        self.assertEqual(result, {"error": "This tool is not permitted."})
        self.assertEqual(self.repository.read_calls, [])
        self.assertEqual(self.repository.write_calls, [])

    def test_workload_tool_rejects_unexpected_arguments(self):
        result = ai_chat._execute_tool(
            name="get_school_workload_analytics",
            args={"tenant_id": "another_school"},
            user=None,
        )

        self.assertEqual(
            result,
            {"error": "This tool does not accept arguments."},
        )
        self.assertEqual(self.repository.read_calls, [])
        self.assertEqual(self.repository.write_calls, [])

    # -----------------------------------------------------
    # 6. GENERAL READ-ONLY ASSERTION
    # -----------------------------------------------------

    def test_ai_read_only_helpers_never_call_repository_writes(self):
        ai_chat._search_school_records(
            category="teachers",
            query="all",
            page=1,
        )
        ai_chat._get_school_workload_analytics()

        self.assertGreater(len(self.repository.read_calls), 0)
        self.assertEqual(self.repository.write_calls, [])

    def test_duplicate_teacher_day_period_records_are_reported(self):
        self.repository.collections["timetable_lessons"] = [
            {
                "tenant_id": TEST_TENANT_ID,
                "teacher_id": "T001",
                "day": "Monday",
                "period_index": 1,
            },
            {
                "tenant_id": TEST_TENANT_ID,
                "teacher_id": "T001",
                "day": "Monday",
                "period_index": 1,
            },
        ]

        result = ai_chat._get_school_workload_analytics()

        self.assertIn("data_quality", result)

        self.assertEqual(
            result["data_quality"][
                "lesson_records_with_duplicate_teacher_day_period"
            ],
            1,
        )

    def test_invalid_period_indexes_are_reported(self):
        self.repository.collections["timetable_lessons"] = [
            {
                "tenant_id": TEST_TENANT_ID,
                "teacher_id": "T001",
                "day": "Monday",
                "period_index": 1,
            },
            {
                "tenant_id": TEST_TENANT_ID,
                "teacher_id": "T001",
                "day": "Monday",
                "period_index": 0,
            },
            {
                "tenant_id": TEST_TENANT_ID,
                "teacher_id": "T001",
                "day": "Monday",
                "period_index": -1,
            },
            {
                "tenant_id": TEST_TENANT_ID,
                "teacher_id": "T001",
                "day": "Monday",
                "period_index": True,
            },
            {
                "tenant_id": TEST_TENANT_ID,
                "teacher_id": "T001",
                "day": "Monday",
                "period_index": "2",
            },
        ]

        result = ai_chat._get_school_workload_analytics()

        self.assertEqual(
            result["data_quality"]["lesson_records_with_invalid_period_index"],
            4,
        )

    def test_teacher_workload_rejects_invalid_period_indexes(self):
        self.repository.collections["teachers"] = [
            {
                "tenant_id": TEST_TENANT_ID,
                "teacher_id": "T001",
                "name": "Teacher One",
                "max_periods_per_day": 7,
                "max_periods_per_week": 35,
            }
        ]

        self.repository.collections["timetable_lessons"] = [
            {
                "tenant_id": TEST_TENANT_ID,
                "teacher_id": "T001",
                "day": "Monday",
                "period_index": 1,
            },
            {
                "tenant_id": TEST_TENANT_ID,
                "teacher_id": "T001",
                "day": "Monday",
                "period_index": 0,
            },
            {
                "tenant_id": TEST_TENANT_ID,
                "teacher_id": "T001",
                "day": "Monday",
                "period_index": -1,
            },
            {
                "tenant_id": TEST_TENANT_ID,
                "teacher_id": "T001",
                "day": "Monday",
                "period_index": True,
            },
        ]

        result = ai_chat._get_teacher_workload("T001")

        monday = result["daily_workload"][0]

        self.assertEqual(monday["scheduled_periods"], 1)
        self.assertEqual(monday["period_indexes"], [1])
        self.assertEqual(result["school_period_indexes_observed"], [1])

        self.assertEqual(
            result["invalid_period_records_count"],
            3,
        )
        

    # -----------------------------------------------------
    # 7. SEARCH PAGINATION AND INPUT VALIDATION
    # -----------------------------------------------------

    def test_school_record_search_paginates_results(self):
        self.repository.collections["teachers"] = [
            {
                "tenant_id": TEST_TENANT_ID,
                "teacher_id": f"T{i:03d}",
                "name": f"Teacher {i}",
            }
            for i in range(31)
        ]

        result = ai_chat._search_school_records("teachers", "all", 2)

        self.assertEqual(result["total_matching_records"], 31)
        self.assertEqual(result["total_pages"], 3)
        self.assertEqual(result["page"], 2)
        self.assertEqual(result["total_matches_returned"], 15)
        self.assertTrue(result["has_previous"])
        self.assertTrue(result["has_more"])

    def test_school_record_search_rejects_boolean_page(self):
        result = ai_chat._search_school_records("teachers", "all", True)
        self.assertIn("error", result)
        self.assertEqual(self.repository.read_calls, [])

    def test_school_record_search_does_not_include_other_tenants(self):
        self.repository.collections["teachers"].append(
            {
                "tenant_id": "another_school",
                "teacher_id": "SECRET-T999",
                "name": "Other Tenant Teacher",
            }
        )
        result = ai_chat._search_school_records("teachers", "all", 1)
        self.assertEqual(result["total_matching_records"], 2)
        self.assertNotIn(
            "SECRET-T999",
            [record.get("teacher_id") for record in result["records"]],
        )

    # -----------------------------------------------------
    # 8. TEACHER PROFILE
    # -----------------------------------------------------

    def test_teacher_profile_joins_only_same_tenant_records(self):
        self.repository.collections["teacher_qualifications"] = [
            {
                "tenant_id": TEST_TENANT_ID,
                "teacher_id": "T001",
                "qualification": "Mathematics",
                "reviewed": True,
                "is_formal": True,
            },
            {
                "tenant_id": TEST_TENANT_ID,
                "teacher_id": "T001",
                "qualification": "Physics",
                "reviewed": True,
                "is_formal": False,
            },
            {
                "tenant_id": TEST_TENANT_ID,
                "teacher_id": "T001",
                "qualification": "Chemistry",
                "reviewed": False,
                "is_formal": False,
            },
            {
                "tenant_id": TEST_TENANT_ID,
                "teacher_id": "T001",
                "qualification": "Biology",
                "reviewed": True,
            },
            {
                "tenant_id": "another_school",
                "teacher_id": "T001",
                "qualification": "Foreign record",
                "reviewed": True,
                "is_formal": True,
            },
        ]

        self.repository.collections["approved_teaching_assignments"] = [
            {
                "tenant_id": TEST_TENANT_ID,
                "teacher_id": "T001",
                "status": "APPROVED",
            },
            {
                "tenant_id": TEST_TENANT_ID,
                "teacher_id": "T001",
                "status": "PENDING",
            },
        ]

        result = ai_chat._get_teacher_profile("T001")

        self.assertTrue(result["found"])

        summary = result["qualification_summary"]

        self.assertEqual(summary["total"], 4)
        self.assertEqual(summary["reviewed"], 3)
        self.assertEqual(summary["formally_verified"], 1)
        self.assertEqual(summary["reviewed_not_formal"], 1)
        self.assertEqual(summary["reviewed_formal_status_unknown"], 1)
        self.assertEqual(summary["pending_or_unknown_review"], 1)

        self.assertEqual(
            result["profile"]["qualifications"]["total_records"], 4
        )

        self.assertEqual(result["assignment_summary"]["approved"], 1)
        self.assertEqual(result["assignment_summary"]["not_approved"], 1)

        self.assertEqual(self.repository.write_calls, [])
    def test_teacher_profile_returns_ambiguous_for_duplicate_name(self):
        self.repository.collections["teachers"] = [
            {
                "tenant_id": TEST_TENANT_ID,
                "teacher_id": "T010",
                "name": "Alex Perera",
            },
            {
                "tenant_id": TEST_TENANT_ID,
                "teacher_id": "T011",
                "name": "Alex Perera",
            },
        ]
        result = ai_chat._get_teacher_profile("Alex Perera")
        self.assertTrue(result["ambiguous"])
        self.assertEqual(result["total_matches"], 2)
        self.assertEqual(self.repository.read_calls, [("teachers", {"tenant_id": TEST_TENANT_ID})])

    # -----------------------------------------------------
    # 9. INDIVIDUAL TEACHER WORKLOAD DATA QUALITY
    # -----------------------------------------------------

    def test_teacher_workload_reports_exact_duplicates_not_distinct_groups(self):
        base = {
            "tenant_id": TEST_TENANT_ID,
            "teacher_id": "T001",
            "day": "Monday",
            "period_index": 1,
            "class_name": "10A",
            "subject": "Mathematics",
            "group_name": "Group A",
        }
        duplicate = {**base, "_id": "second-copy", "created_at": "later"}
        distinct_group = {**base, "class_name": "10B", "group_name": "Group B"}
        self.repository.collections["timetable_lessons"] = [
            {**base, "_id": "first-copy", "created_at": "earlier"},
            duplicate,
            distinct_group,
        ]

        result = ai_chat._get_teacher_workload("T001")

        self.assertEqual(result["daily_workload"][0]["scheduled_periods"], 1)
        self.assertEqual(result["weekly_summary"]["scheduled_periods"], 1)
        self.assertEqual(result["duplicate_lesson_records_count"], 1)

    def test_teacher_workload_counts_unknown_days_and_invalid_periods(self):
        self.repository.collections["timetable_lessons"] = [
            {
                "tenant_id": TEST_TENANT_ID,
                "teacher_id": "T001",
                "day": "Funday",
                "period_index": 0,
            },
            {
                "tenant_id": TEST_TENANT_ID,
                "teacher_id": "T001",
                "day": "Monday",
                "period_index": 2,
            },
        ]
        result = ai_chat._get_teacher_workload("T001")
        self.assertEqual(result["unknown_day_records_count"], 1)
        self.assertEqual(result["invalid_period_records_count"], 1)
        self.assertEqual(result["weekly_summary"]["scheduled_periods"], 1)

    def test_teacher_workload_rejects_punctuation_only_query(self):
        result = ai_chat._get_teacher_workload("---")
        self.assertIn("error", result)
        self.assertEqual(self.repository.read_calls, [])

    def test_teacher_identity_requires_complete_name_or_id(self):
        self.assertTrue(ai_chat._identity_phrase_is_present("Ann Marie", "Show workload for Ann Marie"))
        self.assertFalse(ai_chat._identity_phrase_is_present("Ann", "Show annual leave summary"))
        self.assertTrue(ai_chat._identity_phrase_is_present("T-001", "Workload for T-001"))

    def test_teacher_workload_tool_rejects_unmentioned_resolved_identity(self):
        result = ai_chat._execute_tool(
            name="get_teacher_workload",
            args={"teacher_query": "T001"},
            user=None,
            requested_message="Show the workload for T00",
        )
        self.assertTrue(result["identity_mismatch"])
        self.assertEqual(self.repository.write_calls, [])

    # -----------------------------------------------------
    # 10. SCHOOL-WIDE LIMITS AND DATA QUALITY
    # -----------------------------------------------------

    def test_school_analytics_keeps_daily_limit_when_weekly_limit_missing(self):
        self.repository.collections["teachers"] = [
            {
                "tenant_id": TEST_TENANT_ID,
                "teacher_id": "T001",
                "name": "Teacher One",
                "max_periods_per_day": 1,
            }
        ]
        self.repository.collections["timetable_lessons"] = [
            {
                "tenant_id": TEST_TENANT_ID,
                "teacher_id": "T001",
                "day": "Monday",
                "period_index": 1,
            },
            {
                "tenant_id": TEST_TENANT_ID,
                "teacher_id": "T001",
                "day": "Monday",
                "period_index": 2,
            },
        ]
        result = ai_chat._get_school_workload_analytics()
        row = result["teacher_workloads"][0]
        self.assertEqual(row["daily_limit_status"], "exceeds_limit")
        self.assertEqual(row["weekly_limit_status"], "limit_not_valid")
        self.assertEqual(result["summary"]["teachers_exceeding_daily_limit"], 1)

    def test_school_analytics_counts_invalid_period_even_when_day_is_unknown(self):
        self.repository.collections["timetable_lessons"] = [
            {
                "tenant_id": TEST_TENANT_ID,
                "teacher_id": "T001",
                "day": "Funday",
                "period_index": 0,
            }
        ]
        result = ai_chat._get_school_workload_analytics()
        self.assertEqual(result["data_quality"]["lesson_records_with_unknown_day"], 1)
        self.assertEqual(result["data_quality"]["lesson_records_with_invalid_period_index"], 1)

    def test_school_analytics_does_not_call_distinct_group_rows_duplicates(self):
        self.repository.collections["timetable_lessons"] = [
            {
                "tenant_id": TEST_TENANT_ID,
                "teacher_id": "T001",
                "day": "Monday",
                "period_index": 1,
                "class_name": "10A",
                "group_name": "Group A",
            },
            {
                "tenant_id": TEST_TENANT_ID,
                "teacher_id": "T001",
                "day": "Monday",
                "period_index": 1,
                "class_name": "10B",
                "group_name": "Group B",
            },
        ]
        result = ai_chat._get_school_workload_analytics()
        self.assertEqual(
            result["data_quality"]["lesson_records_with_duplicate_teacher_day_period"],
            0,
        )
        self.assertEqual(result["summary"]["total_scheduled_teacher_periods"], 1)

    # -----------------------------------------------------
    # 11. TOOL ARGUMENT AND DATE PROVENANCE PROTECTION
    # -----------------------------------------------------
    def test_profile_tool_rejects_unexpected_arguments(self):
        result = ai_chat._execute_tool(
            "get_teacher_profile",
            {"teacher_query": "T001", "tenant_id": "another_school"},
            None,
        )
        self.assertIn("error", result)
        self.assertEqual(self.repository.read_calls, [])

    def test_date_extraction_rejects_invalid_calendar_dates(self):
        self.assertEqual(
            ai_chat._extract_iso_dates("Date 2026-02-30"),
            set(),
        )
        self.assertEqual(
            ai_chat._extract_iso_dates("Date 2026-02-28"),
            {"2026-02-28"},
        )

    def test_date_provenance_requires_date_in_current_message(self):
        self.assertEqual(
            ai_chat._user_authorized_eligibility_dates("Use the same date"),
            set(),
        )

    def test_date_provenance_does_not_reuse_client_supplied_history(self):
        history = [
            ai_chat.ChatMessage(
                role="user",
                content="Review 2026-11-16",
            ),
            ai_chat.ChatMessage(
                role="assistant",
                content="Please confirm.",
            ),
        ]

        # The helper must not accept client-supplied history.
        self.assertEqual(
            ai_chat._user_authorized_eligibility_dates(
                "Check the eligibility"
            ),
            set(),
        )

    def test_date_provenance_accepts_explicit_current_message_date(self):
        self.assertEqual(
            ai_chat._user_authorized_eligibility_dates(
                "Review eligibility on 2026-11-16"
            ),
            {"2026-11-16"},
        )

    def test_eligibility_tool_does_not_run_without_user_authorized_date(self):
        with patch("routers.ai_chat._get_eligibility_review") as review:
            result = ai_chat._execute_tool(
                "get_eligibility_review",
                {"target_date": "2026-11-16"},
                None,
                requested_message="Check the eligibility",
                authorized_dates=set(),
            )

        self.assertTrue(result["date_not_user_supplied"])
        review.assert_not_called()

    def test_eligibility_tool_runs_for_explicit_user_date(self):
        expected = {
            "date": "2026-11-16",
            "read_only": True,
        }

        with patch(
            "routers.ai_chat._get_eligibility_review",
            return_value=expected,
        ) as review:
            result = ai_chat._execute_tool(
                "get_eligibility_review",
                {"target_date": "2026-11-16"},
                object(),
                requested_message="Review eligibility on 2026-11-16",
                authorized_dates={"2026-11-16"},
            )

        self.assertEqual(result, expected)
        review.assert_called_once()

    def test_eligibility_tool_rejects_unexpected_arguments(self):
        result = ai_chat._execute_tool(
            "get_eligibility_review",
            {
                "target_date": "2026-11-16",
                "tenant_id": "other",
            },
            None,
            authorized_dates={"2026-11-16"},
        )

        self.assertIn("error", result)
        self.assertEqual(self.repository.read_calls, [])


    # -----------------------------------------------------
    # 12. CHAT ENDPOINT FAIL-CLOSED REGRESSION TESTS
    # -----------------------------------------------------

    def test_chat_stops_when_teacher_identity_mismatch_occurs(self):
        fake_call = SimpleNamespace(
            name="get_teacher_workload",
            args={"teacher_query": "T001"},
        )
        fake_response = SimpleNamespace(
            candidates=[
                SimpleNamespace(content=object())
            ],
            function_calls=[fake_call],
            text=None,
        )

        with (
            patch("routers.ai_chat._get_client"),
            patch(
                "routers.ai_chat._generate_content_with_retry",
                return_value=fake_response,
            ) as generate,
            patch(
                "routers.ai_chat._execute_tool",
                return_value={"identity_mismatch": True},
            ),
        ):
            response = ai_chat.chat_with_school_assistant(
                ai_chat.ChatRequest(
                    message="Show workload for Teacher One"
                ),
                user=None,
            )

        self.assertIn("couldn't verify", response.reply.lower())
        self.assertTrue(response.read_only)
        generate.assert_called_once()

    def test_chat_stops_when_backend_tool_returns_error(self):
        fake_call = SimpleNamespace(
            name="get_school_workload_analytics",
            args={},
        )
        fake_response = SimpleNamespace(
            candidates=[
                SimpleNamespace(content=object())
            ],
            function_calls=[fake_call],
            text=None,
        )

        with (
            patch("routers.ai_chat._get_client"),
            patch(
                "routers.ai_chat._generate_content_with_retry",
                return_value=fake_response,
            ) as generate,
            patch(
                "routers.ai_chat._execute_tool",
                return_value={"error": "School context is unavailable."},
            ),
        ):
            response = ai_chat.chat_with_school_assistant(
                ai_chat.ChatRequest(
                    message="Show school workload analytics"
                ),
                user=None,
            )

        self.assertIn("couldn't complete", response.reply.lower())
        self.assertTrue(response.read_only)
        generate.assert_called_once()


if __name__ == "__main__":
    unittest.main(verbosity=2)
