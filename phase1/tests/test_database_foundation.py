"""Phase 1E Automated Unit Tests: Database Foundation.

Tests cover:
  1. Strongly-typed schema validation for all 16 collections.
  2. Index definitions and uniqueness constraints.
  3. InMemoryRepository CRUD, filtering, and multi-tenant isolation.
  4. Base timetable immutability guards.
  5. Live database write protection guards.
  6. End-to-end dry-run importer execution against real extracted PDF data and Excel workload.
  7. Backward compatibility export with legacy FastAPI / OR-Tools generator models.
"""

from __future__ import annotations

import json
from pathlib import Path
import unittest

from phase1.database.indexes import COLLECTION_INDEXES
from phase1.database.importer import DryRunImporter
from phase1.database.repository import (
    ImmutableVersionError,
    InMemoryRepository,
    LiveDatabaseGuard,
    LiveDatabaseWriteProhibitedError,
    UniqueConstraintViolationError,
)
from phase1.database.schemas import (
    AuditLogDoc,
    ClassDoc,
    ClassGroupDoc,
    ClassroomDoc,
    ImportConflictDoc,
    ImportRunDoc,
    SubjectDoc,
    TeacherDoc,
    TeacherQualificationDoc,
    TeacherSubjectAssignmentDoc,
    TimetableDoc,
    TimetableLessonDoc,
    TimetableVersionDoc,
    UserDoc,
    WorkloadRequirementDoc,
    WorkloadRowDoc,
)


ROOT_DIR = Path(__file__).resolve().parent.parent.parent
PDF_JSON_PATH = ROOT_DIR / "phase1" / "reports" / "original-teacher-timetable-data.json"
EXCEL_PATH = ROOT_DIR / "phase1" / "source" / "original-weekly-teacher-timetable-2026-05-14.pdf.xlsx"


class TestDatabaseFoundation(unittest.TestCase):

    def setUp(self) -> None:
        self.repo = InMemoryRepository(tenant_id="test_tenant")

    def test_all_16_collections_indexed(self) -> None:
        expected_collections = {
            "users",
            "teachers",
            "subjects",
            "classes",
            "class_groups",
            "classrooms",
            "teacher_subject_assignments",
            "teacher_qualifications",
            "workload_rows",
            "workload_requirements",
            "timetables",
            "timetable_versions",
            "timetable_lessons",
            "import_runs",
            "import_conflicts",
            "audit_logs",
        }
        self.assertTrue(expected_collections.issubset(COLLECTION_INDEXES.keys()))
        for coll, idxs in COLLECTION_INDEXES.items():
            self.assertGreaterEqual(len(idxs), 1, f"Collection {coll} has no indexes")

    def test_schema_validations(self) -> None:
        # 1. UserDoc validation
        valid_user = UserDoc(
            tenant_id="t1", clerk_user_id="user_123", email="user@test.lk", role="school_admin", full_name="Admin"
        )
        valid_user.validate()
        with self.assertRaises(ValueError):
            UserDoc(tenant_id="t1", clerk_user_id="u1", email="bad_email", role="school_admin", full_name="A").validate()

        # 2. TeacherDoc validation
        valid_teacher = TeacherDoc(tenant_id="t1", teacher_id="T1", name="MR.TEST", normalized_name="mr.test")
        valid_teacher.validate()
        with self.assertRaises(ValueError):
            TeacherDoc(tenant_id="t1", teacher_id="T1", name="", normalized_name="").validate()
        with self.assertRaises(ValueError):
            TeacherDoc(tenant_id="t1", teacher_id="T1", name="A", normalized_name="a", max_periods_per_day=0).validate()

        # 3. SubjectDoc validation
        valid_subj = SubjectDoc(tenant_id="t1", code="MAT", name="Mathematics")
        valid_subj.validate()
        with self.assertRaises(ValueError):
            SubjectDoc(tenant_id="t1", code="", name="").validate()

        # 4. ClassDoc validation
        valid_cls = ClassDoc(tenant_id="t1", class_id="10A", name="10A")
        valid_cls.validate()
        with self.assertRaises(ValueError):
            ClassDoc(tenant_id="t1", class_id="10A", name="").validate()

        # 5. ClassGroupDoc validation
        valid_grp = ClassGroupDoc(tenant_id="t1", group_id="g1", class_id="12Arts", group_name="Art Stream")
        valid_grp.validate()
        with self.assertRaises(ValueError):
            ClassGroupDoc(tenant_id="t1", group_id="g1", class_id="12Arts", group_name="").validate()

        # 6. ClassroomDoc validation
        valid_room = ClassroomDoc(tenant_id="t1", room_id="r1", name="Hall 1")
        valid_room.validate()
        with self.assertRaises(ValueError):
            ClassroomDoc(tenant_id="t1", room_id="r1", name="").validate()

        # 7. TeacherSubjectAssignmentDoc validation
        valid_tsa = TeacherSubjectAssignmentDoc(
            tenant_id="t1", teacher_id="T1", subject_code="MAT", class_id="10A", weekly_periods=5
        )
        valid_tsa.validate()
        with self.assertRaises(ValueError):
            TeacherSubjectAssignmentDoc(
                tenant_id="t1", teacher_id="T1", subject_code="MAT", class_id="10A", weekly_periods=0
            ).validate()

        # 8. TeacherQualificationDoc validation
        valid_tq = TeacherQualificationDoc(tenant_id="t1", teacher_id="T1", subject_code="MAT", level=3)
        valid_tq.validate()
        with self.assertRaises(ValueError):
            TeacherQualificationDoc(tenant_id="t1", teacher_id="T1", subject_code="MAT", level=6).validate()

        # 9. WorkloadRowDoc validation
        valid_wr = WorkloadRowDoc(
            tenant_id="t1",
            import_run_id="r1",
            source_file_sha256="a" * 64,
            source_row=2,
            teacher_name="T1",
            class_name="10A",
            subject_name="MAT",
            no_of_periods=5,
        )
        valid_wr.validate()
        with self.assertRaises(ValueError):
            WorkloadRowDoc(
                tenant_id="t1",
                import_run_id="r1",
                source_file_sha256="a" * 64,
                source_row=2,
                teacher_name="T1",
                class_name="10A",
                subject_name="MAT",
                no_of_periods=0,
            ).validate()

        # 10. WorkloadRequirementDoc validation
        valid_wreq = WorkloadRequirementDoc(
            tenant_id="t1", import_run_id="r1", teacher_id="T1", class_id="10A", subject_code="MAT", required_periods=4
        )
        valid_wreq.validate()
        with self.assertRaises(ValueError):
            WorkloadRequirementDoc(
                tenant_id="t1", import_run_id="r1", teacher_id="T1", class_id="10A", subject_code="MAT", required_periods=0
            ).validate()

        # 11. TimetableDoc validation
        valid_tt = TimetableDoc(tenant_id="t1", timetable_id="tt1", owner_id="u1", title="2026 Timetable")
        valid_tt.validate()
        with self.assertRaises(ValueError):
            TimetableDoc(tenant_id="t1", timetable_id="tt1", owner_id="u1", title="").validate()

        # 12. TimetableVersionDoc validation
        valid_ver = TimetableVersionDoc(
            tenant_id="t1", version_id="v1", timetable_id="tt1", version_no=1, version_name="Base"
        )
        valid_ver.validate()
        with self.assertRaises(ValueError):
            TimetableVersionDoc(
                tenant_id="t1", version_id="v1", timetable_id="tt1", version_no=0, version_name="Base"
            ).validate()

        # 13. TimetableLessonDoc validation
        valid_les = TimetableLessonDoc(
            tenant_id="t1",
            lesson_id="l1",
            timetable_id="tt1",
            version_id="v1",
            teacher_id="T1",
            day="Monday",
            period_index=1,
            period_label="P1",
            period_time="7:40 - 8:25",
            classes=["10A"],
            subjects=["MAT"],
        )
        valid_les.validate()
        with self.assertRaises(ValueError):
            TimetableLessonDoc(
                tenant_id="t1",
                lesson_id="l1",
                timetable_id="tt1",
                version_id="v1",
                teacher_id="T1",
                day="Monday",
                period_index=10,  # invalid period index
                period_label="P10",
                period_time="",
                classes=["10A"],
                subjects=["MAT"],
            ).validate()

        # 14. ImportRunDoc validation
        valid_ir = ImportRunDoc(
            tenant_id="t1",
            import_run_id="ir1",
            source_type="pdf_timetable",
            source_file_name="tt.pdf",
            source_file_sha256="d" * 64,
            parser_version="v1",
            status="dry_run",
            total_records_processed=100,
            assigned_count=50,
            blank_count=50,
            unresolved_count=0,
            conflict_count=0,
            report_path="",
            executed_by="admin",
        )
        valid_ir.validate()
        with self.assertRaises(ValueError):
            ImportRunDoc(
                tenant_id="t1",
                import_run_id="ir1",
                source_type="pdf_timetable",
                source_file_name="tt.pdf",
                source_file_sha256="invalid_hash",
                parser_version="v1",
                status="dry_run",
                total_records_processed=100,
                assigned_count=50,
                blank_count=50,
                unresolved_count=0,
                conflict_count=0,
                report_path="",
                executed_by="admin",
            ).validate()

        # 15. AuditLogDoc validation
        valid_al = AuditLogDoc(
            tenant_id="t1", log_id="al1", actor_user_id="u1", action="IMPORT", entity="timetables", entity_id="tt1"
        )
        valid_al.validate()
        with self.assertRaises(ValueError):
            AuditLogDoc(tenant_id="t1", log_id="al1", actor_user_id="u1", action="", entity="", entity_id="").validate()

    def test_repository_uniqueness_and_multitenancy(self) -> None:
        user1 = UserDoc(tenant_id="t1", clerk_user_id="u1", email="admin@school.lk", role="school_admin", full_name="A")
        self.repo.insert_one("users", user1)

        # Duplicate email in same tenant should fail
        user_dup = UserDoc(
            tenant_id="t1", clerk_user_id="u2", email="admin@school.lk", role="academic_admin", full_name="B"
        )
        with self.assertRaises(UniqueConstraintViolationError):
            self.repo.insert_one("users", user_dup)

        # Same email in different tenant should succeed (multi-tenant isolation)
        user_other_tenant = UserDoc(
            tenant_id="t2", clerk_user_id="u3", email="admin@school.lk", role="school_admin", full_name="C"
        )
        self.repo.insert_one("users", user_other_tenant)
        self.assertEqual(self.repo.count_documents("users"), 2)

    def test_base_timetable_immutability(self) -> None:
        ver = TimetableVersionDoc(
            tenant_id="t1",
            version_id="ver_base_1",
            timetable_id="tt1",
            version_no=1,
            version_name="Base 1",
            kind="base",
            is_immutable=True,
        )
        self.repo.insert_one("timetable_versions", ver)

        les = TimetableLessonDoc(
            tenant_id="t1",
            lesson_id="les1",
            timetable_id="tt1",
            version_id="ver_base_1",
            teacher_id="T1",
            day="Monday",
            period_index=1,
            period_label="P1",
            period_time="7:40 - 8:25",
            classes=["10A"],
            subjects=["MAT"],
        )
        # Inserting into locked base version should raise ImmutableVersionError
        with self.assertRaises(ImmutableVersionError):
            self.repo.insert_one("timetable_lessons", les)

    def test_live_database_guards(self) -> None:
        with self.assertRaises(LiveDatabaseWriteProhibitedError):
            LiveDatabaseGuard.assert_write_permitted("timetableDB")

        with self.assertRaises(LiveDatabaseWriteProhibitedError):
            LiveDatabaseGuard.assert_write_permitted("smartschedule")

    def test_timetable_import_preserves_raw_evidence(self) -> None:
        importer = DryRunImporter(repository=self.repo, tenant_id="test_tenant")
        importer.run_dry_run_import(pdf_json_path=PDF_JSON_PATH)

        lessons = self.repo.find(
            "timetable_lessons",
            {
                "teacher_id": "MISS.N.NILOJINI",
                "day": "Monday",
                "period_index": 6,
            },
        )

        self.assertEqual(len(lessons), 1)
        self.assertEqual(lessons[0]["raw_evidence"], "4 ENG")

    def test_dry_run_import_pipeline_execution(self) -> None:
        self.assertTrue(PDF_JSON_PATH.exists(), f"Missing {PDF_JSON_PATH}")
        self.assertTrue(EXCEL_PATH.exists(), f"Missing {EXCEL_PATH}")

        importer = DryRunImporter(repository=self.repo, tenant_id="kankeyanodai_al_aqsha")
        result = importer.run_dry_run_import(pdf_json_path=PDF_JSON_PATH, excel_path=EXCEL_PATH)

        self.assertEqual(result.status, "dry_run")
        self.assertEqual(result.pdf_sha256, "df65b5c094e5d7532504f27a7e8550e892733f2f73e2b8e46462af099666c25c")
        self.assertEqual(result.excel_sha256, "49283ef5b6392400f26f31701284410ecd076bbab3cf4045797806bf417c8bfd")

        # Check counts
        self.assertEqual(result.counts["teachers"], 34)
        self.assertEqual(result.counts["classes"], 22)
        self.assertEqual(result.counts["timetable_lessons"], 838)
        self.assertEqual(result.counts["workload_rows"], 193)
        self.assertEqual(result.counts["timetables"], 1)
        self.assertEqual(result.counts["timetable_versions"], 1)

        # Check qualification stubs: none should be assumed formal or reviewed
        quals = self.repo.find("teacher_qualifications")
        self.assertGreater(len(quals), 0)
        for q in quals:
            self.assertFalse(q["is_formal"], "Historical assignment must not assume formal qualification")
            self.assertFalse(q["reviewed"], "Qualifications must require administrator review")

        # Check legacy generator backward compatibility export
        gen_data = importer.export_to_generator_input(
            timetable_id=result.timetable_id,
            version_id=result.base_version_id,
        )
        self.assertIn("teachers", gen_data)
        self.assertIn("classes", gen_data)
        self.assertIn("timetable_matrix", gen_data)
        self.assertEqual(len(gen_data["teachers"]), 34)
        self.assertEqual(len(gen_data["classes"]), 22)

        # Check matrix dimensions: 5 days x 9 periods for teachers
        first_t = gen_data["teachers"][0]["name"]
        t_grid = gen_data["timetable_matrix"][first_t]
        self.assertEqual(len(t_grid), 5)
        for d in t_grid:
            self.assertEqual(len(d), 9)


if __name__ == "__main__":
    unittest.main()

