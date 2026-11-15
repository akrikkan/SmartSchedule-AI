from phase1.database.indexes import COLLECTION_INDEXES


def test_all_phase2_collections_have_index_definitions():
    expected_collections = {
        "approved_teaching_assignments",
        "teacher_availability",
        "temporary_replacements",
        "replacement_recommendations",
        "lesson_group_mappings",
        "teacher_absences",
        "published_timetables",
        "published_timetable_lessons",
    }

    assert expected_collections.issubset(COLLECTION_INDEXES.keys())

    for collection in expected_collections:
        assert COLLECTION_INDEXES[collection], (
            f"Collection {collection} has no index definitions"
        )


def test_absence_collection_uses_service_name():
    assert "teacher_absences" in COLLECTION_INDEXES
    assert "absences" not in COLLECTION_INDEXES
