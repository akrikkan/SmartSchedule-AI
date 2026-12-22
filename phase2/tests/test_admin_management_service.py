
"""Phase 2J.3: Admin Management Service tests.

All tests use InMemoryRepository.
No live MongoDB operations are performed.
"""

import pytest

from phase1.database.repository import InMemoryRepository
from phase1.database.schemas import TeacherQualificationDoc
from phase2.models.eligibility import ApprovedTeachingAssignmentDoc
from phase2.services.admin_management_service import (
    AdminManagementError,
    AdminManagementService,
)


TENANT = "test_school"
ADMIN = "admin_test_001"
TEACHER = "teacher_test_001"
SUBJECT = "ICT"
CLASS_ID = "10A"
SCHOOL_DATE = "2026-11-16"


# =========================================================
# Fixtures
# =========================================================

@pytest.fixture
def repository():
    return InMemoryRepository(tenant_id=TENANT)


@pytest.fixture
def service(repository):
    return AdminManagementService(
        repository=repository,
        tenant_id=TENANT,
    )


# =========================================================
# Test helpers
# =========================================================

def add_qualification(
    repository,
    tenant_id=TENANT,
    teacher_id=TEACHER,
    subject_code=SUBJECT,
):
    qualification = TeacherQualificationDoc(
        tenant_id=tenant_id,
        teacher_id=teacher_id,
        subject_code=subject_code,
    )

    return repository.insert_one(
        "teacher_qualifications",
        qualification,
    )


def add_immutable_base_lesson(repository):
    """Insert an original lesson before locking its base version."""

    # Insert the original lesson first.
    # The repository prevents adding lessons after the version is locked.
    repository.insert_one(
        "timetable_lessons",
        {
            "tenant_id": TENANT,
            "lesson_id": "lesson_test_001",
            "timetable_id": "tt_test",
            "version_id": "ver_test_base",
            "teacher_id": TEACHER,
            "day": "Monday",
            "period_index": 1,
            "period_label": "P1",
            "period_time": "08:00-08:40",
            "classes": [CLASS_ID],
            "subjects": [SUBJECT],
            "is_group_or_parallel": True,
        },
    )

    # Lock the base version after its lesson exists.
    repository.insert_one(
        "timetable_versions",
        {
            "tenant_id": TENANT,
            "timetable_id": "tt_test",
            "version_id": "ver_test_base",
            "version_no": 1,
            "version_name": "Original Base Timetable",
            "kind": "base",
            "is_immutable": True,
        },
    )


# =========================================================
# 1. Qualification review
# =========================================================

def test_formal_qualification_review(service, repository):
    add_qualification(repository)

    result = service.review_teacher_qualification(
        teacher_id=TEACHER,
        subject_code=SUBJECT,
        reviewed_by=ADMIN,
        is_formal=True,
        review_note="Verified against school records.",
    )

    assert result["reviewed"] is True
    assert result["is_formal"] is True
    assert result["reviewed_by"] == ADMIN
    assert result["reviewed_at"]

    audit = repository.find_one(
        "audit_logs",
        {
            "tenant_id": TENANT,
            "entity_id": f"{TEACHER}:{SUBJECT}",
        },
    )

    assert audit is not None
    assert audit["action"] == "QUALIFICATION_APPROVED"
    assert audit["actor_user_id"] == ADMIN

    # Verify audit record identity and metadata.
    assert audit["tenant_id"] == TENANT
    assert audit["entity"] == "teacher_qualification"
    assert audit["entity_id"] == f"{TEACHER}:{SUBJECT}"
    assert audit["log_id"]
    assert audit["created_at"]

    # The before-state must preserve the original unreviewed qualification.
    before_state = audit["before_state"]
    assert before_state["tenant_id"] == TENANT
    assert before_state["teacher_id"] == TEACHER
    assert before_state["subject_code"] == SUBJECT
    assert before_state["reviewed"] is False
    assert before_state["reviewed_by"] is None
    assert before_state["reviewed_at"] is None
    assert before_state["is_formal"] is False

    # The after-state must capture the decision and administrator's note.
    after_state = audit["after_state"]
    assert after_state["tenant_id"] == TENANT
    assert after_state["teacher_id"] == TEACHER
    assert after_state["subject_code"] == SUBJECT
    assert after_state["reviewed"] is True
    assert after_state["reviewed_by"] == ADMIN
    assert after_state["reviewed_at"] == result["reviewed_at"]
    assert after_state["is_formal"] is True
    assert after_state["review_note"] == "Verified against school records."


def test_non_formal_qualification_review(service, repository):
    add_qualification(repository)

    result = service.review_teacher_qualification(
        teacher_id=TEACHER,
        subject_code=SUBJECT,
        reviewed_by=ADMIN,
        is_formal=False,
        review_note="Reviewed but formal qualification not established.",
    )

    assert result["reviewed"] is True
    assert result["is_formal"] is False

    audit = repository.find_one(
        "audit_logs",
        {
            "tenant_id": TENANT,
            "entity_id": f"{TEACHER}:{SUBJECT}",
        },
    )

    assert audit is not None
    assert audit["action"] == (
        "QUALIFICATION_REVIEWED_NOT_FORMAL"
    )
    assert audit["tenant_id"] == TENANT
    assert audit["entity"] == "teacher_qualification"
    assert audit["entity_id"] == f"{TEACHER}:{SUBJECT}"
    assert audit["actor_user_id"] == ADMIN
    assert audit["created_at"]

    before_state = audit["before_state"]
    assert before_state["reviewed"] is False
    assert before_state["reviewed_by"] is None
    assert before_state["reviewed_at"] is None

    after_state = audit["after_state"]
    assert after_state["reviewed"] is True
    assert after_state["reviewed_by"] == ADMIN
    assert after_state["reviewed_at"] == result["reviewed_at"]
    assert after_state["is_formal"] is False
    assert after_state["review_note"] == (
        "Reviewed but formal qualification not established."
    )


def test_qualification_review_rejects_missing_record(service):
    with pytest.raises(AdminManagementError):
        service.review_teacher_qualification(
            teacher_id=TEACHER,
            subject_code=SUBJECT,
            reviewed_by=ADMIN,
            is_formal=True,
            review_note="Verification note.",
        )


def test_qualification_review_rejects_empty_admin(
    service,
    repository,
):
    add_qualification(repository)

    with pytest.raises(AdminManagementError):
        service.review_teacher_qualification(
            teacher_id=TEACHER,
            subject_code=SUBJECT,
            reviewed_by=" ",
            is_formal=True,
            review_note="Verification note.",
        )



def test_qualification_review_rolls_back_if_audit_fails(
    service,
    repository,
    monkeypatch,
):
    add_qualification(repository)

    qualification_filter = {
        "tenant_id": TENANT,
        "teacher_id": TEACHER,
        "subject_code": SUBJECT,
    }

    before = repository.find_one(
        "teacher_qualifications",
        qualification_filter,
    )
    assert before is not None

    original_insert_one = repository.insert_one

    def failing_insert_one(collection, document):
        if collection == "audit_logs":
            raise RuntimeError("Simulated audit storage failure.")
        return original_insert_one(collection, document)

    monkeypatch.setattr(repository, "insert_one", failing_insert_one)

    with pytest.raises(RuntimeError):
        service.review_teacher_qualification(
            teacher_id=TEACHER,
            subject_code=SUBJECT,
            reviewed_by=ADMIN,
            is_formal=True,
            review_note="Qualification verification test.",
        )

    after = repository.find_one(
        "teacher_qualifications",
        qualification_filter,
    )

    # The qualification update must roll back with the failed audit insert.
    assert after == before
    assert repository.count_documents("audit_logs") == 0


# =========================================================
# 2. Teaching assignment lifecycle
# =========================================================

def test_create_teaching_assignment(service, repository):
    result = service.create_teaching_assignment(
        teacher_id=TEACHER,
        subject_code=SUBJECT,
        class_id=CLASS_ID,
        created_by=ADMIN,
        source_note="School-approved assignment request.",
    )

    assert result["status"] == "PENDING"
    assert result["teacher_id"] == TEACHER
    assert result["subject_code"] == SUBJECT
    assert result["class_id"] == CLASS_ID
    assert result["approval_id"]

    assert repository.count_documents(
        "approved_teaching_assignments"
    ) == 1

    assert repository.count_documents("audit_logs") == 1


def test_approve_teaching_assignment(service):
    created = service.create_teaching_assignment(
        teacher_id=TEACHER,
        subject_code=SUBJECT,
        class_id=CLASS_ID,
        created_by=ADMIN,
    )

    result = service.approve_teaching_assignment(
        approval_id=created["approval_id"],
        approved_by=ADMIN,
        approval_note="Approved by academic administrator.",
    )

    assert result["status"] == "APPROVED"
    assert result["approved_by"] == ADMIN
    assert result["approved_at"]


def test_cannot_approve_already_approved_assignment(service):
    created = service.create_teaching_assignment(
        teacher_id=TEACHER,
        subject_code=SUBJECT,
        class_id=CLASS_ID,
        created_by=ADMIN,
    )

    service.approve_teaching_assignment(
        approval_id=created["approval_id"],
        approved_by=ADMIN,
        approval_note="Approved.",
    )

    with pytest.raises(AdminManagementError):
        service.approve_teaching_assignment(
            approval_id=created["approval_id"],
            approved_by=ADMIN,
            approval_note="Attempted second approval.",
        )


def test_revoke_teaching_assignment(service):
    created = service.create_teaching_assignment(
        teacher_id=TEACHER,
        subject_code=SUBJECT,
        class_id=CLASS_ID,
        created_by=ADMIN,
    )

    service.approve_teaching_assignment(
        approval_id=created["approval_id"],
        approved_by=ADMIN,
        approval_note="Approved.",
    )

    result = service.revoke_teaching_assignment(
        approval_id=created["approval_id"],
        revoked_by=ADMIN,
        revocation_note="Permission withdrawn.",
    )

    assert result["status"] == "REVOKED"

    # Revocation preserves the original assignment record.
    assert service.repo.count_documents(
        "approved_teaching_assignments"
    ) == 1


def test_cannot_revoke_pending_assignment(service):
    created = service.create_teaching_assignment(
        teacher_id=TEACHER,
        subject_code=SUBJECT,
        class_id=CLASS_ID,
        created_by=ADMIN,
    )

    with pytest.raises(AdminManagementError):
        service.revoke_teaching_assignment(
            approval_id=created["approval_id"],
            revoked_by=ADMIN,
            revocation_note="Attempted revocation.",
        )


# =========================================================
# 3. Teacher availability
# =========================================================

def test_confirm_teacher_available(service, repository):
    result = service.confirm_teacher_availability(
        teacher_id=TEACHER,
        availability_date=SCHOOL_DATE,
        period_index=3,
        status="CONFIRMED_AVAILABLE",
        confirmed_by=ADMIN,
        confirmation_note="Teacher confirmed availability.",
    )

    assert result["status"] == "CONFIRMED_AVAILABLE"
    assert result["confirmed_by"] == ADMIN
    assert result["confirmed_at"]

    assert repository.count_documents(
        "teacher_availability"
    ) == 1


def test_confirm_teacher_unavailable(service):
    result = service.confirm_teacher_availability(
        teacher_id=TEACHER,
        availability_date=SCHOOL_DATE,
        period_index=4,
        status="CONFIRMED_UNAVAILABLE",
        confirmed_by=ADMIN,
        confirmation_note="Teacher is unavailable.",
    )

    assert result["status"] == "CONFIRMED_UNAVAILABLE"


def test_availability_update_uses_existing_record(
    service,
    repository,
):
    first = service.confirm_teacher_availability(
        teacher_id=TEACHER,
        availability_date=SCHOOL_DATE,
        period_index=3,
        status="CONFIRMED_AVAILABLE",
        confirmed_by=ADMIN,
        confirmation_note="Initial confirmation.",
    )

    second = service.confirm_teacher_availability(
        teacher_id=TEACHER,
        availability_date=SCHOOL_DATE,
        period_index=3,
        status="CONFIRMED_UNAVAILABLE",
        confirmed_by=ADMIN,
        confirmation_note="Availability changed.",
    )

    assert first["availability_id"] == second["availability_id"]
    assert second["status"] == "CONFIRMED_UNAVAILABLE"

    assert repository.count_documents(
        "teacher_availability"
    ) == 1


@pytest.mark.parametrize(
    "invalid_date",
    [
        "2026-11-14",  # Saturday
        "2026-11-15",  # Sunday
        "invalid-date",
    ],
)
def test_availability_rejects_invalid_school_date(
    service,
    invalid_date,
):
    with pytest.raises(ValueError):
        service.confirm_teacher_availability(
            teacher_id=TEACHER,
            availability_date=invalid_date,
            period_index=3,
            status="CONFIRMED_AVAILABLE",
            confirmed_by=ADMIN,
            confirmation_note="Test invalid date.",
        )


@pytest.mark.parametrize(
    "period",
    [0, 10, -1],
)
def test_availability_rejects_invalid_period(service, period):
    with pytest.raises(ValueError):
        service.confirm_teacher_availability(
            teacher_id=TEACHER,
            availability_date=SCHOOL_DATE,
            period_index=period,
            status="CONFIRMED_AVAILABLE",
            confirmed_by=ADMIN,
            confirmation_note="Test invalid period.",
        )


def test_availability_rejects_unconfirmed_status(service):
    with pytest.raises(AdminManagementError):
        service.confirm_teacher_availability(
            teacher_id=TEACHER,
            availability_date=SCHOOL_DATE,
            period_index=3,
            status="PENDING",
            confirmed_by=ADMIN,
            confirmation_note="Pending is not a confirmation.",
        )


# =========================================================
# 4. Original lesson group mapping
# =========================================================

def test_verify_original_lesson_group(service, repository):
    add_immutable_base_lesson(repository)

    result = service.verify_lesson_group(
        timetable_id="tt_test",
        base_version_id="ver_test_base",
        lesson_id="lesson_test_001",
        group_name="Media",
        verified_by=ADMIN,
        verification_note="Verified using the original timetable.",
    )

    assert result["status"] == "ACTIVE"
    assert result["group_name"] == "Media"
    assert result["verified_by"] == ADMIN
    assert result["verified_at"]


def test_group_mapping_requires_immutable_base(service):
    with pytest.raises(AdminManagementError):
        service.verify_lesson_group(
            timetable_id="tt_missing",
            base_version_id="ver_missing",
            lesson_id="lesson_test_001",
            group_name="Media",
            verified_by=ADMIN,
            verification_note="Test invalid base.",
        )


def test_group_mapping_requires_original_lesson(
    service,
    repository,
):
    add_immutable_base_lesson(repository)

    with pytest.raises(AdminManagementError):
        service.verify_lesson_group(
            timetable_id="tt_test",
            base_version_id="ver_test_base",
            lesson_id="lesson_not_in_base",
            group_name="Media",
            verified_by=ADMIN,
            verification_note="Test unknown lesson.",
        )


def test_revoke_lesson_group_mapping(service, repository):
    add_immutable_base_lesson(repository)

    created = service.verify_lesson_group(
        timetable_id="tt_test",
        base_version_id="ver_test_base",
        lesson_id="lesson_test_001",
        group_name="Media",
        verified_by=ADMIN,
        verification_note="Verified mapping.",
    )

    result = service.revoke_lesson_group_mapping(
        mapping_id=created["mapping_id"],
        revoked_by=ADMIN,
        revocation_note="Mapping needs correction.",
    )

    assert result["status"] == "REVOKED"

    # Revocation preserves the mapping record.
    assert repository.count_documents(
        "lesson_group_mappings"
    ) == 1


# =========================================================
# 5. Tenant isolation
# =========================================================

def test_service_cannot_review_another_tenants_qualification(
    service,
    repository,
):
    add_qualification(
        repository,
        tenant_id="another_school",
        teacher_id=TEACHER,
        subject_code=SUBJECT,
    )

    with pytest.raises(AdminManagementError):
        service.review_teacher_qualification(
            teacher_id=TEACHER,
            subject_code=SUBJECT,
            reviewed_by=ADMIN,
            is_formal=True,
            review_note="Attempted cross-tenant review.",
        )


def test_service_cannot_revoke_another_tenants_assignment(
    service,
    repository,
):
    other_assignment = ApprovedTeachingAssignmentDoc(
        tenant_id="another_school",
        approval_id="approval_other_001",
        teacher_id=TEACHER,
        subject_code=SUBJECT,
        class_id=CLASS_ID,
        status="APPROVED",
        approved_by="other_admin",
        approved_at="2026-11-13T10:00:00+00:00",
    )

    repository.insert_one(
        "approved_teaching_assignments",
        other_assignment,
    )

    with pytest.raises(AdminManagementError):
        service.revoke_teaching_assignment(
            approval_id="approval_other_001",
            revoked_by=ADMIN,
            revocation_note="Attempted cross-tenant revocation.",
        )


# =========================================================
# 6. Atomic audit rollback
# =========================================================

def test_assignment_creation_rolls_back_if_audit_fails(
    service,
    repository,
    monkeypatch,
):
    original_insert_one = repository.insert_one

    def failing_insert_one(collection, document):
        if collection == "audit_logs":
            raise RuntimeError(
                "Simulated audit storage failure."
            )

        return original_insert_one(collection, document)

    monkeypatch.setattr(
        repository,
        "insert_one",
        failing_insert_one,
    )

    with pytest.raises(RuntimeError):
        service.create_teaching_assignment(
            teacher_id=TEACHER,
            subject_code=SUBJECT,
            class_id=CLASS_ID,
            created_by=ADMIN,
        )

    # Assignment must roll back when audit logging fails.
    assert repository.count_documents(
        "approved_teaching_assignments"
    ) == 0

    assert repository.count_documents("audit_logs") == 0


# =========================================================
# 7. Audit logging
# =========================================================

def test_all_assignment_actions_are_audited(
    service,
    repository,
):
    created = service.create_teaching_assignment(
        teacher_id=TEACHER,
        subject_code=SUBJECT,
        class_id=CLASS_ID,
        created_by=ADMIN,
    )

    service.approve_teaching_assignment(
        approval_id=created["approval_id"],
        approved_by=ADMIN,
        approval_note="Approved.",
    )

    service.revoke_teaching_assignment(
        approval_id=created["approval_id"],
        revoked_by=ADMIN,
        revocation_note="Revoked.",
    )

    logs = repository.find(
        "audit_logs",
        {"tenant_id": TENANT},
    )

    actions = {
        log["action"]
        for log in logs
    }

    assert "TEACHING_ASSIGNMENT_CREATED" in actions
    assert "TEACHING_ASSIGNMENT_APPROVED" in actions
    assert "TEACHING_ASSIGNMENT_REVOKED" in actions

    assert all(
        log["actor_user_id"] == ADMIN
        for log in logs
    )
