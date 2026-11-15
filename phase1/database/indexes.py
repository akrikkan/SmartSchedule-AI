
"""Phase 1E + Phase 2J: MongoDB Index Specifications.

Defines collection-by-collection index specifications, compound keys,
uniqueness constraints, sparse flags, and TTL policies.

Phase 2J additions:
- approved_teaching_assignments
- teacher_availability
- temporary_replacements
- replacement_recommendations
- lesson_group_mappings

These specifications do not create or modify any live MongoDB indexes.
They are also used by the InMemoryRepository for uniqueness validation.
"""

from typing import Any


COLLECTION_INDEXES: dict[str, list[dict[str, Any]]] = {

    # ---------------------------------------------------------
    # PHASE 1E — CORE COLLECTIONS
    # ---------------------------------------------------------

    "users": [
        {
            "name": "uniq_tenant_clerk_id",
            "keys": [("tenant_id", 1), ("clerk_user_id", 1)],
            "unique": True,
        },
        {
            "name": "uniq_tenant_email",
            "keys": [("tenant_id", 1), ("email", 1)],
            "unique": True,
        },
        {
            "name": "idx_tenant_role",
            "keys": [("tenant_id", 1), ("role", 1)],
        },
    ],

    "teachers": [
        {
            "name": "uniq_tenant_teacher_id",
            "keys": [("tenant_id", 1), ("teacher_id", 1)],
            "unique": True,
        },
        {
            "name": "uniq_tenant_norm_name",
            "keys": [("tenant_id", 1), ("normalized_name", 1)],
            "unique": True,
        },
        {
            "name": "uniq_tenant_emp_code",
            "keys": [("tenant_id", 1), ("employee_code", 1)],
            "unique": True,
            "sparse": True,
        },
        {
            "name": "idx_tenant_active",
            "keys": [("tenant_id", 1), ("active", 1)],
        },
    ],

    "subjects": [
        {
            "name": "uniq_tenant_code",
            "keys": [("tenant_id", 1), ("code", 1)],
            "unique": True,
        },
        {
            "name": "idx_tenant_dept",
            "keys": [("tenant_id", 1), ("department_id", 1)],
        },
    ],

    "classes": [
        {
            "name": "uniq_tenant_class_id",
            "keys": [("tenant_id", 1), ("class_id", 1)],
            "unique": True,
        },
        {
            "name": "idx_tenant_grade",
            "keys": [("tenant_id", 1), ("grade_level", 1)],
        },
    ],

    "class_groups": [
        {
            "name": "uniq_tenant_group_id",
            "keys": [("tenant_id", 1), ("group_id", 1)],
            "unique": True,
        },
        {
            "name": "idx_tenant_class",
            "keys": [("tenant_id", 1), ("class_id", 1)],
        },
    ],

    "classrooms": [
        {
            "name": "uniq_tenant_room_id",
            "keys": [("tenant_id", 1), ("room_id", 1)],
            "unique": True,
        },
        {
            "name": "idx_tenant_type",
            "keys": [("tenant_id", 1), ("room_type", 1)],
        },
    ],

    "teacher_subject_assignments": [
        {
            "name": "idx_tenant_teacher",
            "keys": [("tenant_id", 1), ("teacher_id", 1)],
        },
        {
            "name": "idx_tenant_class_subject",
            "keys": [
                ("tenant_id", 1),
                ("class_id", 1),
                ("subject_code", 1),
            ],
        },
    ],

    "teacher_qualifications": [
        {
            "name": "uniq_tenant_teacher_subject",
            "keys": [
                ("tenant_id", 1),
                ("teacher_id", 1),
                ("subject_code", 1),
            ],
            "unique": True,
        },
        {
            "name": "idx_tenant_review_status",
            "keys": [("tenant_id", 1), ("reviewed", 1)],
        },
    ],

    "workload_rows": [
        {
            "name": "idx_tenant_import_run",
            "keys": [("tenant_id", 1), ("import_run_id", 1)],
        },
        {
            "name": "idx_tenant_source_hash_row",
            "keys": [
                ("tenant_id", 1),
                ("source_file_sha256", 1),
                ("source_row", 1),
            ],
        },
    ],

    "workload_requirements": [
        {
            "name": "idx_tenant_import_run",
            "keys": [("tenant_id", 1), ("import_run_id", 1)],
        },
        {
            "name": "idx_tenant_teacher_class",
            "keys": [
                ("tenant_id", 1),
                ("teacher_id", 1),
                ("class_id", 1),
            ],
        },
    ],

    "timetables": [
        {
            "name": "uniq_tenant_timetable_id",
            "keys": [("tenant_id", 1), ("timetable_id", 1)],
            "unique": True,
        },
        {
            "name": "idx_tenant_owner",
            "keys": [("tenant_id", 1), ("owner_id", 1)],
        },
    ],

    "timetable_versions": [
        {
            "name": "uniq_tenant_version_id",
            "keys": [("tenant_id", 1), ("version_id", 1)],
            "unique": True,
        },
        {
            "name": "uniq_timetable_version_no",
            "keys": [
                ("tenant_id", 1),
                ("timetable_id", 1),
                ("version_no", 1),
            ],
            "unique": True,
        },
        {
            "name": "idx_tenant_kind",
            "keys": [("tenant_id", 1), ("kind", 1)],
        },
    ],

    "timetable_lessons": [
        {
            "name": "uniq_tenant_lesson_id",
            "keys": [("tenant_id", 1), ("lesson_id", 1)],
            "unique": True,
        },
        {
            "name": "idx_tenant_version",
            "keys": [("tenant_id", 1), ("version_id", 1)],
        },
        {
            "name": "idx_teacher_slot",
            "keys": [
                ("tenant_id", 1),
                ("version_id", 1),
                ("teacher_id", 1),
                ("day", 1),
                ("period_index", 1),
            ],
        },
        {
            "name": "idx_class_slot",
            "keys": [
                ("tenant_id", 1),
                ("version_id", 1),
                ("classes", 1),
                ("day", 1),
                ("period_index", 1),
            ],
        },
    ],

    "import_runs": [
        {
            "name": "uniq_tenant_import_run",
            "keys": [("tenant_id", 1), ("import_run_id", 1)],
            "unique": True,
        },
        {
            "name": "idx_source_sha256",
            "keys": [
                ("tenant_id", 1),
                ("source_file_sha256", 1),
                ("parser_version", 1),
            ],
        },
    ],

    "import_conflicts": [
        {
            "name": "uniq_tenant_conflict_id",
            "keys": [("tenant_id", 1), ("conflict_id", 1)],
            "unique": True,
        },
        {
            "name": "idx_import_run_status",
            "keys": [
                ("tenant_id", 1),
                ("import_run_id", 1),
                ("resolved", 1),
            ],
        },
    ],

    "audit_logs": [
        {
            "name": "uniq_tenant_log_id",
            "keys": [("tenant_id", 1), ("log_id", 1)],
            "unique": True,
        },
        {
            "name": "idx_entity_id",
            "keys": [
                ("tenant_id", 1),
                ("entity", 1),
                ("entity_id", 1),
            ],
        },
        {
            "name": "idx_created_at",
            "keys": [("tenant_id", 1), ("created_at", -1)],
        },
    ],

    # ---------------------------------------------------------
    # PHASE 2 — EXISTING REPLACEMENT WORKFLOW COLLECTIONS
    # ---------------------------------------------------------

    "teacher_absences": [
        {
            "name": "uniq_tenant_absence_id",
            "keys": [("tenant_id", 1), ("absence_id", 1)],
            "unique": True,
        },
        {
            "name": "idx_absence_date_status",
            "keys": [
                ("tenant_id", 1),
                ("date", 1),
                ("status", 1),
            ],
        },
        {
            "name": "idx_absence_teacher_date",
            "keys": [
                ("tenant_id", 1),
                ("teacher_id", 1),
                ("date", 1),
            ],
        },
    ],

    "approved_teaching_assignments": [
        {
            "name": "uniq_tenant_approval_id",
            "keys": [("tenant_id", 1), ("approval_id", 1)],
            "unique": True,
        },
        {
            "name": "idx_assignment_teacher_subject_class",
            "keys": [
                ("tenant_id", 1),
                ("teacher_id", 1),
                ("subject_code", 1),
                ("class_id", 1),
                ("status", 1),
            ],
        },
        {
            "name": "idx_assignment_status",
            "keys": [
                ("tenant_id", 1),
                ("status", 1),
            ],
        },
    ],

    "teacher_availability": [
        {
            "name": "uniq_teacher_date_period",
            "keys": [
                ("tenant_id", 1),
                ("teacher_id", 1),
                ("date", 1),
                ("period_index", 1),
            ],
            "unique": True,
        },
        {
            "name": "idx_availability_date_status",
            "keys": [
                ("tenant_id", 1),
                ("date", 1),
                ("status", 1),
            ],
        },
    ],

    "temporary_replacements": [
        {
            "name": "uniq_tenant_replacement_id",
            "keys": [
                ("tenant_id", 1),
                ("replacement_id", 1),
            ],
            "unique": True,
        },
        {
            "name": "idx_replacement_date_status",
            "keys": [
                ("tenant_id", 1),
                ("date", 1),
                ("status", 1),
            ],
        },
        {
            "name": "idx_replacement_teacher_date",
            "keys": [
                ("tenant_id", 1),
                ("replacement_teacher_id", 1),
                ("date", 1),
            ],
        },
    ],

    "replacement_recommendations": [
        {
            "name": "uniq_tenant_recommendation_id",
            "keys": [
                ("tenant_id", 1),
                ("recommendation_id", 1),
            ],
            "unique": True,
        },
        {
            "name": "idx_recommendation_date_status",
            "keys": [
                ("tenant_id", 1),
                ("date", 1),
                ("status", 1),
            ],
        },
    ],

    # ---------------------------------------------------------
    # PHASE 2J — VERIFIED CLASS GROUP MAPPINGS
    # ---------------------------------------------------------

    "lesson_group_mappings": [
        {
            "name": "uniq_tenant_lesson_mapping",
            "keys": [
                ("tenant_id", 1),
                ("lesson_id", 1),
            ],
            "unique": True,
        },
        {
            "name": "idx_group_mapping_status",
            "keys": [
                ("tenant_id", 1),
                ("status", 1),
            ],
        },
        {
            "name": "idx_group_mapping_timetable_version",
            "keys": [
                ("tenant_id", 1),
                ("timetable_id", 1),
                ("base_version_id", 1),
            ],
        },
    ],

    # ---------------------------------------------------------
    # PHASE 2G ? PUBLISHED DAILY TIMETABLES
    # ---------------------------------------------------------

    "published_timetables": [
        {
            "name": "uniq_tenant_published_timetable_id",
            "keys": [
                ("tenant_id", 1),
                ("published_timetable_id", 1),
            ],
            "unique": True,
        },
        {
            "name": "idx_published_timetable_date_status",
            "keys": [
                ("tenant_id", 1),
                ("date", 1),
                ("status", 1),
            ],
        },
    ],

    "published_timetable_lessons": [
        {
            "name": "uniq_tenant_published_lesson_id",
            "keys": [
                ("tenant_id", 1),
                ("published_lesson_id", 1),
            ],
            "unique": True,
        },
        {
            "name": "idx_published_lessons_timetable",
            "keys": [
                ("tenant_id", 1),
                ("published_timetable_id", 1),
            ],
        },
    ],
}
