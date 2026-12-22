
"""Phase 2J: Administrator Management Service.

All operations use InMemoryRepository.
No live MongoDB writes are performed.

Responsibilities:
- Review teacher qualifications.
- Create, approve, and revoke teaching assignments.
- Confirm teacher availability for specific dates and periods.
- Verify and revoke original lesson group mappings.
- Record every administrative action in audit_logs.
"""

from __future__ import annotations

from copy import deepcopy
from datetime import datetime, timezone
from uuid import uuid4
from typing import Any, Type

from phase1.database.repository import InMemoryRepository
from phase1.database.schemas import (
    AuditLogDoc,
    TeacherQualificationDoc,
)
from phase2.models.eligibility import (
    ApprovedTeachingAssignmentDoc,
    TeacherAvailabilityDoc,
)
from phase2.models.admin import LessonGroupMappingDoc


class AdminManagementError(ValueError):
    """Raised when an administrator operation is invalid."""


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _new_id(prefix: str) -> str:
    return f"{prefix}_{uuid4().hex}"


class AdminManagementService:
    """Manage administrator-verified teacher eligibility records."""

    def __init__(
        self,
        repository: InMemoryRepository,
        tenant_id: str = "kankeyanodai_al_aqsha",
    ) -> None:
        if not isinstance(repository, InMemoryRepository):
            raise TypeError(
                "AdminManagementService requires InMemoryRepository."
            )

        if not tenant_id or not tenant_id.strip():
            raise ValueError("tenant_id must be non-empty.")

        self.repo = repository
        self.tenant_id = tenant_id.strip()

        # Ensure the service's collections exist.
        self.repo.register_collection("approved_teaching_assignments")
        self.repo.register_collection("teacher_availability")
        self.repo.register_collection("lesson_group_mappings")

    # ---------------------------------------------------------
    # Internal helpers
    # ---------------------------------------------------------

    def _require_admin(self, admin_id: str) -> str:
        """Require a verified administrator identity from the API layer."""
        if not isinstance(admin_id, str) or not admin_id.strip():
            raise AdminManagementError(
                "A verified administrator ID is required."
            )

        return admin_id.strip()

    def _require_text(self, value: str, field_name: str) -> str:
        if not isinstance(value, str) or not value.strip():
            raise AdminManagementError(
                f"{field_name} must be a non-empty string."
            )

        return value.strip()

    def _get_required(
        self,
        collection: str,
        filters: dict[str, Any],
        description: str,
    ) -> dict[str, Any]:
        document = self.repo.find_one(collection, filters)

        if document is None:
            raise AdminManagementError(f"{description} was not found.")

        return document

    def _validate_document(
        self,
        model_class: Type[Any],
        document: dict[str, Any],
    ) -> None:
        """Validate a complete document before repository updates."""
        try:
            model = model_class(**deepcopy(document))
            model.validate()
        except (TypeError, ValueError) as exc:
            raise AdminManagementError(
                f"Document validation failed: {exc}"
            ) from exc

    def _audit(
        self,
        *,
        admin_id: str,
        action: str,
        entity: str,
        entity_id: str,
        before_state: dict[str, Any] | None = None,
        after_state: dict[str, Any] | None = None,
        ip_address: str | None = None,
    ) -> None:
        """Insert an audit record within the current transaction."""
        audit = AuditLogDoc(
            tenant_id=self.tenant_id,
            log_id=_new_id("audit"),
            actor_user_id=admin_id,
            action=action,
            entity=entity,
            entity_id=entity_id,
            before_state=deepcopy(before_state),
            after_state=deepcopy(after_state),
            ip_address=ip_address,
            created_at=_utc_now(),
        )

        self.repo.insert_one("audit_logs", audit)

    def _update_validated(
        self,
        *,
        collection: str,
        filters: dict[str, Any],
        update_fields: dict[str, Any],
        model_class: Type[Any],
        description: str,
    ) -> dict[str, Any]:
        """Validate a complete updated document before saving."""
        current = self._get_required(
            collection,
            filters,
            description,
        )

        updated = deepcopy(current)
        updated.update(deepcopy(update_fields))

        self._validate_document(model_class, updated)

        updated_filters = {
            **filters,
        }

        if not self.repo.update_one(
            collection,
            updated_filters,
            update_fields,
        ):
            raise AdminManagementError(
                f"Could not update {description.lower()}."
            )

        return updated

    # ---------------------------------------------------------
    # 1. Teacher qualification review
    # ---------------------------------------------------------

    def review_teacher_qualification(
        self,
        *,
        teacher_id: str,
        subject_code: str,
        reviewed_by: str,
        is_formal: bool,
        review_note: str,
        ip_address: str | None = None,
    ) -> dict[str, Any]:
        """Review an imported or manually entered qualification.

        is_formal=True:
            Qualification is formally verified.

        is_formal=False:
            Qualification has been reviewed but is not accepted
            as a formal qualification.

        The review note is stored in the audit log.
        """
        admin_id = self._require_admin(reviewed_by)
        teacher_id = self._require_text(teacher_id, "teacher_id")
        subject_code = self._require_text(
            subject_code,
            "subject_code",
        )
        review_note = self._require_text(
            review_note,
            "review_note",
        )

        if not isinstance(is_formal, bool):
            raise AdminManagementError(
                "is_formal must be a boolean."
            )

        filters = {
            "tenant_id": self.tenant_id,
            "teacher_id": teacher_id,
            "subject_code": subject_code,
        }

        with self.repo.atomic():
            current = self._get_required(
                "teacher_qualifications",
                filters,
                "Teacher qualification",
            )

            # Do not silently overwrite an administrator's prior decision.
            if current.get("reviewed") is True:
                raise AdminManagementError(
                    "This qualification has already been reviewed. "
                    "Repeated reviews are not permitted."
                )

            before = deepcopy(current)

            updated = deepcopy(current)
            updated.update({
                "reviewed": True,
                "reviewed_by": admin_id,
                "reviewed_at": _utc_now(),
                "is_formal": is_formal,
            })

            self._validate_document(
                TeacherQualificationDoc,
                updated,
            )

            if not self.repo.update_one(
                "teacher_qualifications",
                filters,
                {
                    "reviewed": True,
                    "reviewed_by": admin_id,
                    "reviewed_at": updated["reviewed_at"],
                    "is_formal": is_formal,
                },
            ):
                raise AdminManagementError(
                    "Could not update teacher qualification."
                )

            self._audit(
                admin_id=admin_id,
                action=(
                    "QUALIFICATION_APPROVED"
                    if is_formal
                    else "QUALIFICATION_REVIEWED_NOT_FORMAL"
                ),
                entity="teacher_qualification",
                entity_id=f"{teacher_id}:{subject_code}",
                before_state=before,
                after_state={
                    **updated,
                    "review_note": review_note,
                },
                ip_address=ip_address,
            )

            return updated

    # ---------------------------------------------------------
    # 2. Teaching assignment management
    # ---------------------------------------------------------

    def create_teaching_assignment(
        self,
        *,
        teacher_id: str,
        subject_code: str,
        class_id: str,
        created_by: str,
        group_name: str | None = None,
        source_note: str | None = None,
        ip_address: str | None = None,
    ) -> dict[str, Any]:
        """Create a PENDING administrator teaching permission.

        Assignment insertion and audit logging are performed
        in one atomic transaction. If either operation fails,
        the repository rolls back both operations.
        """
        admin_id = self._require_admin(created_by)

        assignment = ApprovedTeachingAssignmentDoc(
            tenant_id=self.tenant_id,
            approval_id=_new_id("approval"),
            teacher_id=self._require_text(
                teacher_id,
                "teacher_id",
            ),
            subject_code=self._require_text(
                subject_code,
                "subject_code",
            ),
            class_id=self._require_text(
                class_id,
                "class_id",
            ),
            group_name=(
                group_name.strip()
                if isinstance(group_name, str) and group_name.strip()
                else None
            ),
            status="PENDING",
            source_note=source_note,
        )

        assignment.validate()

        # Keep insertion and audit logging in the same transaction.
        with self.repo.atomic():
            document = self.repo.insert_one(
                "approved_teaching_assignments",
                assignment,
            )

            self._audit(
                admin_id=admin_id,
                action="TEACHING_ASSIGNMENT_CREATED",
                entity="approved_teaching_assignment",
                entity_id=assignment.approval_id,
                after_state=document,
                ip_address=ip_address,
            )

            return document

    def approve_teaching_assignment(
        self,
        *,
        approval_id: str,
        approved_by: str,
        approval_note: str,
        ip_address: str | None = None,
    ) -> dict[str, Any]:
        """Approve a pending teaching permission."""
        admin_id = self._require_admin(approved_by)
        approval_id = self._require_text(
            approval_id,
            "approval_id",
        )
        approval_note = self._require_text(
            approval_note,
            "approval_note",
        )

        filters = {
            "tenant_id": self.tenant_id,
            "approval_id": approval_id,
        }

        with self.repo.atomic():
            current = self._get_required(
                "approved_teaching_assignments",
                filters,
                "Teaching assignment",
            )

            if current.get("status") != "PENDING":
                raise AdminManagementError(
                    "Only PENDING teaching assignments can be approved."
                )

            now = _utc_now()
            updated = deepcopy(current)
            updated.update({
                "status": "APPROVED",
                "approved_by": admin_id,
                "approved_at": now,
            })

            self._validate_document(
                ApprovedTeachingAssignmentDoc,
                updated,
            )

            if not self.repo.update_one(
                "approved_teaching_assignments",
                filters,
                {
                    "status": "APPROVED",
                    "approved_by": admin_id,
                    "approved_at": now,
                },
            ):
                raise AdminManagementError(
                    "Could not approve teaching assignment."
                )

            self._audit(
                admin_id=admin_id,
                action="TEACHING_ASSIGNMENT_APPROVED",
                entity="approved_teaching_assignment",
                entity_id=approval_id,
                before_state=current,
                after_state={
                    **updated,
                    "approval_note": approval_note,
                },
                ip_address=ip_address,
            )

            return updated

    def revoke_teaching_assignment(
        self,
        *,
        approval_id: str,
        revoked_by: str,
        revocation_note: str,
        ip_address: str | None = None,
    ) -> dict[str, Any]:
        """Revoke a permission without deleting its history."""
        admin_id = self._require_admin(revoked_by)
        approval_id = self._require_text(
            approval_id,
            "approval_id",
        )
        revocation_note = self._require_text(
            revocation_note,
            "revocation_note",
        )

        filters = {
            "tenant_id": self.tenant_id,
            "approval_id": approval_id,
        }

        with self.repo.atomic():
            current = self._get_required(
                "approved_teaching_assignments",
                filters,
                "Teaching assignment",
            )

            if current.get("status") != "APPROVED":
                raise AdminManagementError(
                    "Only APPROVED assignments can be revoked."
                )

            updated = deepcopy(current)
            updated["status"] = "REVOKED"

            self._validate_document(
                ApprovedTeachingAssignmentDoc,
                updated,
            )

            if not self.repo.update_one(
                "approved_teaching_assignments",
                filters,
                {"status": "REVOKED"},
            ):
                raise AdminManagementError(
                    "Could not revoke teaching assignment."
                )

            self._audit(
                admin_id=admin_id,
                action="TEACHING_ASSIGNMENT_REVOKED",
                entity="approved_teaching_assignment",
                entity_id=approval_id,
                before_state=current,
                after_state={
                    **updated,
                    "revocation_note": revocation_note,
                },
                ip_address=ip_address,
            )

            return updated

    # ---------------------------------------------------------
    # 3. Teacher date/period availability
    # ---------------------------------------------------------

    def confirm_teacher_availability(
        self,
        *,
        teacher_id: str,
        availability_date: str,
        period_index: int,
        status: str,
        confirmed_by: str,
        confirmation_note: str,
        ip_address: str | None = None,
    ) -> dict[str, Any]:
        """Create or update explicit availability for one date/period.

        Allowed statuses:
            CONFIRMED_AVAILABLE
            CONFIRMED_UNAVAILABLE

        A blank timetable cell is never treated as confirmation.
        """
        admin_id = self._require_admin(confirmed_by)
        teacher_id = self._require_text(
            teacher_id,
            "teacher_id",
        )
        confirmation_note = self._require_text(
            confirmation_note,
            "confirmation_note",
        )

        if status not in (
            "CONFIRMED_AVAILABLE",
            "CONFIRMED_UNAVAILABLE",
        ):
            raise AdminManagementError(
                "Availability status must be "
                "CONFIRMED_AVAILABLE or CONFIRMED_UNAVAILABLE."
            )

        if isinstance(period_index, bool) or not isinstance(
            period_index,
            int,
        ):
            raise AdminManagementError(
                "period_index must be an integer."
            )

        filters = {
            "tenant_id": self.tenant_id,
            "teacher_id": teacher_id,
            "date": availability_date,
            "period_index": period_index,
        }

        with self.repo.atomic():
            current = self.repo.find_one(
                "teacher_availability",
                filters,
            )

            now = _utc_now()

            if current:
                availability_id = current["availability_id"]
                before = deepcopy(current)

                updated = deepcopy(current)
                updated.update({
                    "status": status,
                    "confirmed_by": admin_id,
                    "confirmed_at": now,
                    "source_note": confirmation_note,
                })

                self._validate_document(
                    TeacherAvailabilityDoc,
                    updated,
                )

                if not self.repo.update_one(
                    "teacher_availability",
                    filters,
                    {
                        "status": status,
                        "confirmed_by": admin_id,
                        "confirmed_at": now,
                        "source_note": confirmation_note,
                    },
                ):
                    raise AdminManagementError(
                        "Could not update teacher availability."
                    )

            else:
                availability = TeacherAvailabilityDoc(
                    tenant_id=self.tenant_id,
                    availability_id=_new_id("availability"),
                    teacher_id=teacher_id,
                    date=availability_date,
                    period_index=period_index,
                    status=status,
                    confirmed_by=admin_id,
                    confirmed_at=now,
                    source_note=confirmation_note,
                )

                availability.validate()
                updated = self.repo.insert_one(
                    "teacher_availability",
                    availability,
                )
                availability_id = availability.availability_id
                before = None

            self._audit(
                admin_id=admin_id,
                action=f"TEACHER_AVAILABILITY_{status}",
                entity="teacher_availability",
                entity_id=availability_id,
                before_state=before,
                after_state=updated,
                ip_address=ip_address,
            )

            return updated

    # ---------------------------------------------------------
    # 4. Original lesson group verification
    # ---------------------------------------------------------

    def verify_lesson_group(
        self,
        *,
        timetable_id: str,
        base_version_id: str,
        lesson_id: str,
        group_name: str,
        verified_by: str,
        verification_note: str,
        ip_address: str | None = None,
    ) -> dict[str, Any]:
        """Verify a group mapping against an original base lesson."""
        admin_id = self._require_admin(verified_by)

        timetable_id = self._require_text(
            timetable_id,
            "timetable_id",
        )
        base_version_id = self._require_text(
            base_version_id,
            "base_version_id",
        )
        lesson_id = self._require_text(
            lesson_id,
            "lesson_id",
        )
        group_name = self._require_text(
            group_name,
            "group_name",
        )
        verification_note = self._require_text(
            verification_note,
            "verification_note",
        )

        version = self.repo.find_one(
            "timetable_versions",
            {
                "tenant_id": self.tenant_id,
                "timetable_id": timetable_id,
                "version_id": base_version_id,
            },
        )

        if (
            not version
            or version.get("kind") != "base"
            or version.get("is_immutable") is not True
        ):
            raise AdminManagementError(
                "Group mappings can only reference an immutable base timetable version."
            )

        lesson = self.repo.find_one(
            "timetable_lessons",
            {
                "tenant_id": self.tenant_id,
                "timetable_id": timetable_id,
                "version_id": base_version_id,
                "lesson_id": lesson_id,
            },
        )

        if not lesson:
            raise AdminManagementError(
                "The lesson does not belong to the specified "
                "original timetable version."
            )

        filters = {
            "tenant_id": self.tenant_id,
            "lesson_id": lesson_id,
        }

        with self.repo.atomic():
            current = self.repo.find_one(
                "lesson_group_mappings",
                filters,
            )

            now = _utc_now()

            if current:
                if (
                    current.get("timetable_id") != timetable_id
                    or current.get("base_version_id") != base_version_id
                ):
                    raise AdminManagementError(
                        "Existing group mapping references a different "
                        "timetable or base version."
                    )

                before = deepcopy(current)
                updated = deepcopy(current)
                updated.update({
                    "group_name": group_name,
                    "status": "ACTIVE",
                    "verified_by": admin_id,
                    "verified_at": now,
                    "source_note": verification_note,
                })

                self._validate_document(
                    LessonGroupMappingDoc,
                    updated,
                )

                if not self.repo.update_one(
                    "lesson_group_mappings",
                    filters,
                    {
                        "group_name": group_name,
                        "status": "ACTIVE",
                        "verified_by": admin_id,
                        "verified_at": now,
                        "source_note": verification_note,
                    },
                ):
                    raise AdminManagementError(
                        "Could not update lesson group mapping."
                    )

                mapping_id = current["mapping_id"]

            else:
                mapping = LessonGroupMappingDoc(
                    tenant_id=self.tenant_id,
                    mapping_id=_new_id("group_mapping"),
                    timetable_id=timetable_id,
                    base_version_id=base_version_id,
                    lesson_id=lesson_id,
                    group_name=group_name,
                    status="ACTIVE",
                    verified_by=admin_id,
                    verified_at=now,
                    source_note=verification_note,
                )

                mapping.validate()
                updated = self.repo.insert_one(
                    "lesson_group_mappings",
                    mapping,
                )
                mapping_id = mapping.mapping_id
                before = None

            self._audit(
                admin_id=admin_id,
                action="LESSON_GROUP_MAPPING_VERIFIED",
                entity="lesson_group_mapping",
                entity_id=mapping_id,
                before_state=before,
                after_state=updated,
                ip_address=ip_address,
            )

            return updated

    def revoke_lesson_group_mapping(
        self,
        *,
        mapping_id: str,
        revoked_by: str,
        revocation_note: str,
        ip_address: str | None = None,
    ) -> dict[str, Any]:
        """Revoke a group mapping without deleting its history."""
        admin_id = self._require_admin(revoked_by)
        mapping_id = self._require_text(
            mapping_id,
            "mapping_id",
        )
        revocation_note = self._require_text(
            revocation_note,
            "revocation_note",
        )

        filters = {
            "tenant_id": self.tenant_id,
            "mapping_id": mapping_id,
        }

        with self.repo.atomic():
            current = self._get_required(
                "lesson_group_mappings",
                filters,
                "Lesson group mapping",
            )

            if current.get("status") != "ACTIVE":
                raise AdminManagementError(
                    "Only ACTIVE group mappings can be revoked."
                )

            updated = deepcopy(current)
            updated["status"] = "REVOKED"

            self._validate_document(
                LessonGroupMappingDoc,
                updated,
            )

            if not self.repo.update_one(
                "lesson_group_mappings",
                filters,
                {"status": "REVOKED"},
            ):
                raise AdminManagementError(
                    "Could not revoke lesson group mapping."
                )

            self._audit(
                admin_id=admin_id,
                action="LESSON_GROUP_MAPPING_REVOKED",
                entity="lesson_group_mapping",
                entity_id=mapping_id,
                before_state=current,
                after_state={
                    **updated,
                    "revocation_note": revocation_note,
                },
                ip_address=ip_address,
            )

            return updated
