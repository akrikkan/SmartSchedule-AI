"""Phase 2L.4: Tenant isolation tests for Phase 2 admin read endpoints.

These tests use only InMemoryRepository. They do not connect to MongoDB
or enable database writes.
"""

import sys
from pathlib import Path

import pytest

PROJECT_ROOT = Path(__file__).resolve().parents[2]
BACKEND_ROOT = PROJECT_ROOT / "legacy" / "backend-fastapi"

if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))

from phase1.database.repository import InMemoryRepository
import routers.phase2 as phase2_router


TENANT = "kankeyanodai_al_aqsha"
OTHER_TENANT = "another_school"


@pytest.fixture
def tenant_context(monkeypatch):
    repository = InMemoryRepository(tenant_id=TENANT)

    repository.insert_many(
        "teacher_qualifications",
        [
            {
                "tenant_id": TENANT,
                "teacher_id": "teacher_current",
                "subject_code": "ICT",
                "status": "APPROVED",
            },
            {
                "tenant_id": OTHER_TENANT,
                "teacher_id": "teacher_other",
                "subject_code": "MATH",
                "status": "APPROVED",
            },
        ],
    )

    repository.insert_many(
        "teacher_subject_assignments",
        [
            {
                "tenant_id": TENANT,
                "teacher_id": "teacher_current",
                "subject_code": "ICT",
                "class_id": "10A",
            },
            {
                "tenant_id": OTHER_TENANT,
                "teacher_id": "teacher_other",
                "subject_code": "MATH",
                "class_id": "11B",
            },
        ],
    )

    repository.insert_many(
        "audit_logs",
        [
            {
                "tenant_id": TENANT,
                "entity": "teacher_qualification",
                "log_id": "audit_current_old",
                "actor_user_id": "admin_current",
                "action": "QUALIFICATION_REVIEWED",
                "entity_id": "teacher_current:ICT",
                "before_state": {"status": "PENDING"},
                "after_state": {"status": "APPROVED"},
                "created_at": "2026-11-14T09:00:00",
                "private_extra_field": "must_not_be_returned",
            },
            {
                "tenant_id": TENANT,
                "entity": "teacher_qualification",
                "log_id": "audit_current_new",
                "actor_user_id": "admin_current",
                "action": "QUALIFICATION_REVIEWED",
                "entity_id": "teacher_current:ICT",
                "before_state": {"status": "APPROVED"},
                "after_state": {"status": "REJECTED"},
                "created_at": "2026-11-15T09:00:00",
            },
            {
                "tenant_id": OTHER_TENANT,
                "entity": "teacher_qualification",
                "log_id": "audit_other_tenant",
                "actor_user_id": "admin_other",
                "action": "QUALIFICATION_REVIEWED",
                "entity_id": "teacher_other:MATH",
                "before_state": {"status": "PENDING"},
                "after_state": {"status": "APPROVED"},
                "created_at": "2026-11-15T10:00:00",
            },
            {
                "tenant_id": TENANT,
                "entity": "student",
                "log_id": "audit_unrelated_entity",
                "actor_user_id": "admin_current",
                "action": "STUDENT_UPDATED",
                "entity_id": "student_001",
                "created_at": "2026-11-15T11:00:00",
            },
        ],
    )

    context = {
        "repository": repository,
        "tenant_id": TENANT,
    }
    monkeypatch.setattr(phase2_router, "_get_context", lambda: context)
    return repository


def test_qualification_list_returns_only_current_tenant(tenant_context):
    response = phase2_router.list_teacher_qualifications()

    assert response["count"] == 1
    assert len(response["qualifications"]) == 1
    assert response["qualifications"][0]["tenant_id"] == TENANT
    assert response["qualifications"][0]["teacher_id"] == "teacher_current"


def test_historical_assignments_return_only_current_tenant_and_are_read_only(
    tenant_context,
):
    response = phase2_router.list_historical_teaching_assignments()

    assert response["count"] == 1
    assert len(response["assignments"]) == 1
    assert response["assignments"][0]["tenant_id"] == TENANT
    assert response["assignments"][0]["teacher_id"] == "teacher_current"
    assert response["read_only"] is True
    assert "Historical records only" in response["warning"]
    assert "admin-approved teaching authorization" in response["warning"]


def test_qualification_audit_is_tenant_and_entity_filtered_and_newest_first(
    tenant_context,
):
    response = phase2_router.list_qualification_audit_history()

    assert response["count"] == 2
    assert [
        item["log_id"] for item in response["audit_history"]
    ] == ["audit_current_new", "audit_current_old"]

    assert all(item.get("tenant_id") is None for item in response["audit_history"])
    assert all(
        item["entity_id"] == "teacher_current:ICT"
        for item in response["audit_history"]
    )
    assert response["read_only"] is True
    assert "private_extra_field" not in response["audit_history"][1]


def test_all_three_admin_read_endpoints_do_not_write(tenant_context, monkeypatch):
    def reject_write(*args, **kwargs):
        pytest.fail("A read-only admin endpoint attempted a repository write.")

    monkeypatch.setattr(tenant_context, "insert_one", reject_write)
    monkeypatch.setattr(tenant_context, "insert_many", reject_write)

    phase2_router.list_teacher_qualifications()
    phase2_router.list_historical_teaching_assignments()
    phase2_router.list_qualification_audit_history()
