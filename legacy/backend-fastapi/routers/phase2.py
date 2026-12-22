
"""
Phase 2 API Router.

All endpoints require an authenticated administrator.
Uses the Phase 2 in-memory bootstrap.
Does not write to MongoDB.

Existing endpoints:
- Status
- Teacher absences
- Replacement recommendations
- Recommendation approval/rejection
- Daily timetable publishing

Phase 2J.4 admin endpoints:
- Teacher qualification review
- Teaching assignment creation/approval/revocation
- Teacher availability confirmation
- Lesson group verification/revocation
"""

from pathlib import Path
import sys
from datetime import date as Date

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.encoders import jsonable_encoder
from pydantic import BaseModel, ConfigDict, field_validator

# Make the project root available when FastAPI starts
# from legacy/backend-fastapi.
PROJECT_ROOT = Path(__file__).resolve().parents[3]

if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from auth import AuthUser, require_school_admin

from phase2.bootstrap import (
    initialize_application,
    get_initialization_summary,
)
from phase2.services.recommendation_service import (
    PendingRecommendationsExistError,
)

from phase2.models.absence import (
    AbsenceCreateRequest,
    validate_school_date,
)


router = APIRouter(
    prefix="/api/phase2",
    tags=["Phase 2 - Teacher Absence and Rescheduling"],
)


# ---------------------------------------------------------
# COMMON REQUEST CONFIGURATION
# ---------------------------------------------------------

class StrictRequestModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


def _client_ip(request: Request) -> str | None:
    """
    Get the direct client address for audit logging.

    If the application is behind a trusted reverse proxy,
    configure proxy handling separately.
    """
    if request.client:
        return request.client.host

    return None


def _handle_service_error(exc: ValueError) -> None:
    """
    Convert service validation errors into HTTP responses.
    """
    message = str(exc)

    if "was not found" in message.lower():
        raise HTTPException(
            status_code=404,
            detail=message,
        )

    raise HTTPException(
        status_code=400,
        detail=message,
    )


# ---------------------------------------------------------
# EXISTING REQUEST MODELS
# ---------------------------------------------------------

class RecommendationDateRequest(StrictRequestModel):
    date: str

    @field_validator("date")
    @classmethod
    def validate_date(cls, value):
        validate_school_date(value)
        return value


class DecisionRequest(StrictRequestModel):
    decision_note: str | None = None


class RejectionRequest(StrictRequestModel):
    decision_note: str

    @field_validator("decision_note")
    def validate_note(cls, value):
        if not value or not value.strip():
            raise ValueError("A rejection reason is required.")

        return value.strip()


class PublishRequest(StrictRequestModel):
    note: str | None = None


# ---------------------------------------------------------
# PHASE 2J.4 ADMIN REQUEST MODELS
# ---------------------------------------------------------

class QualificationReviewRequest(StrictRequestModel):
    teacher_id: str
    subject_code: str
    is_formal: bool
    review_note: str

    @field_validator("teacher_id", "subject_code", "review_note")
    def validate_required_text(cls, value):
        if not value or not value.strip():
            raise ValueError("This field cannot be empty.")

        return value.strip()


class TeachingAssignmentCreateRequest(StrictRequestModel):
    teacher_id: str
    subject_code: str
    class_id: str
    group_name: str | None = None
    source_note: str | None = None

    @field_validator("teacher_id", "subject_code", "class_id")
    def validate_required_text(cls, value):
        if not value or not value.strip():
            raise ValueError("This field cannot be empty.")

        return value.strip()

    @field_validator("group_name", "source_note")
    def normalize_optional_text(cls, value):
        if value is None:
            return None

        value = value.strip()

        return value or None


class TeachingAssignmentApprovalRequest(StrictRequestModel):
    approval_note: str

    @field_validator("approval_note")
    def validate_note(cls, value):
        if not value or not value.strip():
            raise ValueError("An approval note is required.")

        return value.strip()


class TeachingAssignmentRevocationRequest(StrictRequestModel):
    revocation_note: str

    @field_validator("revocation_note")
    def validate_note(cls, value):
        if not value or not value.strip():
            raise ValueError("A revocation reason is required.")

        return value.strip()


class TeacherAvailabilityRequest(StrictRequestModel):
    teacher_id: str
    availability_date: str
    period_index: int
    status: str
    confirmation_note: str

    @field_validator("teacher_id", "confirmation_note")
    def validate_required_text(cls, value):
        if not value or not value.strip():
            raise ValueError("This field cannot be empty.")

        return value.strip()

    @field_validator("availability_date")
    def validate_date(cls, value):
        validate_school_date(value)
        return value

    @field_validator("period_index")
    def validate_period(cls, value):
        if isinstance(value, bool) or not 1 <= value <= 9:
            raise ValueError(
                "period_index must be between 1 and 9."
            )

        return value

    @field_validator("status")
    def validate_status(cls, value):
        allowed = {
            "CONFIRMED_AVAILABLE",
            "CONFIRMED_UNAVAILABLE",
        }

        if value not in allowed:
            raise ValueError(
                "Status must be CONFIRMED_AVAILABLE "
                "or CONFIRMED_UNAVAILABLE."
            )

        return value


class LessonGroupVerificationRequest(StrictRequestModel):
    timetable_id: str
    base_version_id: str
    lesson_id: str
    group_name: str
    verification_note: str

    @field_validator(
        "timetable_id",
        "base_version_id",
        "lesson_id",
        "group_name",
        "verification_note",
    )
    def validate_required_text(cls, value):
        if not value or not value.strip():
            raise ValueError("This field cannot be empty.")

        return value.strip()


class LessonGroupRevocationRequest(StrictRequestModel):
    revocation_note: str

    @field_validator("revocation_note")
    def validate_note(cls, value):
        if not value or not value.strip():
            raise ValueError("A revocation reason is required.")

        return value.strip()


# ---------------------------------------------------------
# APPLICATION CONTEXT
# ---------------------------------------------------------

def _get_context():
    """
    Initialize Phase 2 on its first API request.

    Existing legacy API routes do not require Phase 2
    initialization to succeed.
    """

    try:
        return initialize_application()

    except Exception as exc:
        # Do not expose internal exception details to API clients.
        print(f"[PHASE2 INITIALIZATION ERROR] {exc}")

        raise HTTPException(
            status_code=503,
            detail="Phase 2 initialization failed.",
        )


def _get_admin_service(context):
    return context["admin_management_service"]


# ---------------------------------------------------------
# STATUS
# ---------------------------------------------------------

@router.get("/status")
def phase2_status(
    user: AuthUser = Depends(require_school_admin),
):
    _get_context()

    return get_initialization_summary()


# ---------------------------------------------------------
# RECORD TEACHER ABSENCE
# ---------------------------------------------------------

@router.post("/absences")
def create_teacher_absence(
    request: AbsenceCreateRequest,
    user: AuthUser = Depends(require_school_admin),
):
    context = _get_context()

    service = context["absence_service"]

    try:
        result = service.record_absence(
            absence_date=request.date,
            teacher_id=request.teacher_id,
            recorded_by=user.id,
            reason=request.reason,
        )

        return jsonable_encoder(result)

    except ValueError as exc:
        _handle_service_error(exc)


# ---------------------------------------------------------
# GENERATE REPLACEMENT RECOMMENDATIONS
# ---------------------------------------------------------

@router.post("/recommendations")
def generate_recommendations(
    request: RecommendationDateRequest,
    user: AuthUser = Depends(require_school_admin),
):
    context = _get_context()

    repository = context["repository"]
    service = context["recommendation_service"]

    # Prevent duplicate pending recommendations for a date.
    existing = repository.find(
        "replacement_recommendations",
        {
            "tenant_id": context["tenant_id"],
            "date": request.date,
            "status": "PENDING",
        },
    )

    if existing:
        raise HTTPException(
            status_code=409,
            detail=(
                "Pending recommendations already exist for this date. "
                "Review or reject them before generating again."
            ),
        )

    # Candidate IDs are sourced from trusted imported teacher records.
    teachers = repository.find(
        "teachers",
        {
            "tenant_id": context["tenant_id"],
        },
    )

    candidate_teacher_ids = [
        teacher["teacher_id"]
        for teacher in teachers
        if teacher.get("active") is True
        and teacher.get("is_placeholder") is not True
        and teacher.get("teacher_id")
    ]

    candidate_teacher_ids = sorted(set(candidate_teacher_ids))

    try:
        result = service.generate_recommendations(
            replacement_date=request.date,
            candidate_teacher_ids=candidate_teacher_ids,
        )

        return jsonable_encoder(result)

    except PendingRecommendationsExistError as exc:
        raise HTTPException(
            status_code=409,
            detail=str(exc),
        )

    except ValueError as exc:
        _handle_service_error(exc)


# ---------------------------------------------------------
# GET ONE PENDING RECOMMENDATION
# ---------------------------------------------------------

@router.get("/recommendations/{recommendation_id}")
def get_recommendation(
    recommendation_id: str,
    user: AuthUser = Depends(require_school_admin),
):
    context = _get_context()

    service = context["recommendation_service"]

    try:
        result = service.get_pending_recommendation(
            recommendation_id
        )

        return jsonable_encoder(result)

    except ValueError as exc:
        _handle_service_error(exc)


# ---------------------------------------------------------
# APPROVE RECOMMENDATION
# ---------------------------------------------------------

@router.post("/recommendations/{recommendation_id}/approve")
def approve_recommendation(
    recommendation_id: str,
    request: DecisionRequest,
    user: AuthUser = Depends(require_school_admin),
):
    context = _get_context()

    service = context["approval_service"]

    try:
        result = service.approve_stored_recommendation(
            recommendation_id=recommendation_id,
            decided_by=user.id,
            decision_note=request.decision_note,
        )

        return jsonable_encoder({
            "message": "Replacement recommendation approved.",
            "replacement": result,
        })

    except ValueError as exc:
        _handle_service_error(exc)


# ---------------------------------------------------------
# REJECT RECOMMENDATION
# ---------------------------------------------------------

@router.post("/recommendations/{recommendation_id}/reject")
def reject_recommendation(
    recommendation_id: str,
    request: RejectionRequest,
    user: AuthUser = Depends(require_school_admin),
):
    context = _get_context()

    service = context["approval_service"]

    try:
        result = service.reject_stored_recommendation(
            recommendation_id=recommendation_id,
            decided_by=user.id,
            decision_note=request.decision_note,
        )

        return jsonable_encoder({
            "message": "Replacement recommendation rejected.",
            "replacement": result,
        })

    except ValueError as exc:
        _handle_service_error(exc)


# ---------------------------------------------------------
# PUBLISH DAILY TEMPORARY TIMETABLE
# ---------------------------------------------------------

@router.post("/timetables/{timetable_date}/publish")
def publish_daily_timetable(
    timetable_date: str,
    request: PublishRequest,
    user: AuthUser = Depends(require_school_admin),
):
    context = _get_context()

    service = context["publishing_service"]

    try:
        result = service.publish_daily_timetable(
            timetable_date=timetable_date,
            published_by=user.id,
            note=request.note,
        )

        return jsonable_encoder(result)

    except ValueError as exc:
        _handle_service_error(exc)


# =========================================================
# PHASE 2J.4 - ADMIN MANAGEMENT ENDPOINTS
# =========================================================


# ---------------------------------------------------------
# 1. REVIEW TEACHER QUALIFICATION
# ---------------------------------------------------------

@router.post("/admin/qualifications/review")
def review_teacher_qualification(
    request: QualificationReviewRequest,
    http_request: Request,
    user: AuthUser = Depends(require_school_admin),
):
    context = _get_context()
    service = _get_admin_service(context)

    try:
        result = service.review_teacher_qualification(
            teacher_id=request.teacher_id,
            subject_code=request.subject_code,
            reviewed_by=user.id,
            is_formal=request.is_formal,
            review_note=request.review_note,
            ip_address=_client_ip(http_request),
        )

        return jsonable_encoder({
            "message": "Teacher qualification review completed.",
            "qualification": result,
        })

    except ValueError as exc:
        _handle_service_error(exc)


# ---------------------------------------------------------
# 2. LIST TEACHING ASSIGNMENTS (READ-ONLY)
# ---------------------------------------------------------

@router.get("/admin/teaching-assignments")
def list_teaching_assignments(
    user: AuthUser = Depends(require_school_admin),
):
    """Return this tenant's teaching assignment records.

    Admin-only and read-only. Includes PENDING, APPROVED, and REVOKED
    records so an administrator can inspect IDs and current statuses.
    """
    context = _get_context()
    repository = context["repository"]

    assignments = repository.find(
        "approved_teaching_assignments",
        {"tenant_id": context["tenant_id"]},
    )

    return jsonable_encoder({
        "count": len(assignments),
        "assignments": assignments,
    })


# ---------------------------------------------------------
# LIST TEACHER QUALIFICATIONS (READ-ONLY)
# ---------------------------------------------------------

@router.get("/admin/qualifications")
def list_teacher_qualifications(
    user: AuthUser = Depends(require_school_admin),
):
    """Return this tenant's teacher qualification records.

    Admin-only and read-only. Does not modify qualification records.
    """
    context = _get_context()
    repository = context["repository"]

    qualifications = repository.find(
        "teacher_qualifications",
        {"tenant_id": context["tenant_id"]},
    )

    return jsonable_encoder({
        "count": len(qualifications),
        "qualifications": qualifications,
    })


# ---------------------------------------------------------
# LIST HISTORICAL TEACHING ASSIGNMENTS (READ-ONLY)
# ---------------------------------------------------------

@router.get("/admin/historical-teaching-assignments")
def list_historical_teaching_assignments(
    user: AuthUser = Depends(require_school_admin),
):
    """Return imported historical assignments for this tenant.

    These records are historical evidence only; they do not grant
    administrator-approved teaching authorization.
    """
    context = _get_context()
    repository = context["repository"]

    records = repository.find(
        "teacher_subject_assignments",
        {"tenant_id": context["tenant_id"]},
    )

    return jsonable_encoder({
        "count": len(records),
        "assignments": records,
        "warning": (
            "Historical records only. They do not represent "
            "admin-approved teaching authorization."
        ),
        "read_only": True,
    })


# ---------------------------------------------------------
# PHASE 2L — QUALIFICATION AUDIT HISTORY (READ-ONLY)
# ---------------------------------------------------------

@router.get("/admin/qualifications/audit")
def list_qualification_audit_history(
    user: AuthUser = Depends(require_school_admin),
):
    """
    Return qualification review audit history for the current tenant.

    Admin-only and read-only.
    Does not modify qualifications or audit records.
    """
    context = _get_context()
    repository = context["repository"]

    records = repository.find(
        "audit_logs",
        {
            "tenant_id": context["tenant_id"],
            "entity": "teacher_qualification",
        },
    )

    # Newest records first. created_at is stored as an ISO timestamp.
    records.sort(
        key=lambda record: record.get("created_at") or "",
        reverse=True,
    )

    # Return only the fields needed for the review history.
    audit_history = [
        {
            "log_id": record.get("log_id"),
            "actor_user_id": record.get("actor_user_id"),
            "action": record.get("action"),
            "entity_id": record.get("entity_id"),
            "before_state": record.get("before_state"),
            "after_state": record.get("after_state"),
            "created_at": record.get("created_at"),
        }
        for record in records
    ]

    return jsonable_encoder({
        "count": len(audit_history),
        "audit_history": audit_history,
        "read_only": True,
    })


# ---------------------------------------------------------
# 2. CREATE TEACHING ASSIGNMENT
# ---------------------------------------------------------

@router.post("/admin/teaching-assignments")
def create_teaching_assignment(
    request: TeachingAssignmentCreateRequest,
    http_request: Request,
    user: AuthUser = Depends(require_school_admin),
):
    context = _get_context()
    service = _get_admin_service(context)

    try:
        result = service.create_teaching_assignment(
            teacher_id=request.teacher_id,
            subject_code=request.subject_code,
            class_id=request.class_id,
            created_by=user.id,
            group_name=request.group_name,
            source_note=request.source_note,
            ip_address=_client_ip(http_request),
        )

        return jsonable_encoder({
            "message": "Teaching assignment created.",
            "assignment": result,
        })

    except ValueError as exc:
        _handle_service_error(exc)


# ---------------------------------------------------------
# 3. APPROVE TEACHING ASSIGNMENT
# ---------------------------------------------------------

@router.post(
    "/admin/teaching-assignments/{approval_id}/approve"
)
def approve_teaching_assignment(
    approval_id: str,
    request: TeachingAssignmentApprovalRequest,
    http_request: Request,
    user: AuthUser = Depends(require_school_admin),
):
    context = _get_context()
    service = _get_admin_service(context)

    try:
        result = service.approve_teaching_assignment(
            approval_id=approval_id,
            approved_by=user.id,
            approval_note=request.approval_note,
            ip_address=_client_ip(http_request),
        )

        return jsonable_encoder({
            "message": "Teaching assignment approved.",
            "assignment": result,
        })

    except ValueError as exc:
        _handle_service_error(exc)


# ---------------------------------------------------------
# 4. REVOKE TEACHING ASSIGNMENT
# ---------------------------------------------------------

@router.post(
    "/admin/teaching-assignments/{approval_id}/revoke"
)
def revoke_teaching_assignment(
    approval_id: str,
    request: TeachingAssignmentRevocationRequest,
    http_request: Request,
    user: AuthUser = Depends(require_school_admin),
):
    context = _get_context()
    service = _get_admin_service(context)

    try:
        result = service.revoke_teaching_assignment(
            approval_id=approval_id,
            revoked_by=user.id,
            revocation_note=request.revocation_note,
            ip_address=_client_ip(http_request),
        )

        return jsonable_encoder({
            "message": "Teaching assignment revoked.",
            "assignment": result,
        })

    except ValueError as exc:
        _handle_service_error(exc)


# ---------------------------------------------------------
# 5. CONFIRM TEACHER AVAILABILITY
# ---------------------------------------------------------

@router.post("/admin/availability")
def confirm_teacher_availability(
    request: TeacherAvailabilityRequest,
    http_request: Request,
    user: AuthUser = Depends(require_school_admin),
):
    context = _get_context()
    service = _get_admin_service(context)

    try:
        result = service.confirm_teacher_availability(
            teacher_id=request.teacher_id,
            availability_date=request.availability_date,
            period_index=request.period_index,
            status=request.status,
            confirmed_by=user.id,
            confirmation_note=request.confirmation_note,
            ip_address=_client_ip(http_request),
        )

        return jsonable_encoder({
            "message": "Teacher availability confirmed.",
            "availability": result,
        })

    except ValueError as exc:
        _handle_service_error(exc)


# ---------------------------------------------------------
# 6. VERIFY ORIGINAL LESSON GROUP
# ---------------------------------------------------------

@router.post("/admin/lesson-groups/verify")
def verify_lesson_group(
    request: LessonGroupVerificationRequest,
    http_request: Request,
    user: AuthUser = Depends(require_school_admin),
):
    context = _get_context()
    service = _get_admin_service(context)

    # Only the configured original timetable can be mapped.
    if request.timetable_id != context["timetable_id"]:
        raise HTTPException(
            status_code=400,
            detail="Invalid timetable ID.",
        )

    if request.base_version_id != context["base_version_id"]:
        raise HTTPException(
            status_code=400,
            detail="Invalid original base version ID.",
        )

    try:
        result = service.verify_lesson_group(
            timetable_id=request.timetable_id,
            base_version_id=request.base_version_id,
            lesson_id=request.lesson_id,
            group_name=request.group_name,
            verified_by=user.id,
            verification_note=request.verification_note,
            ip_address=_client_ip(http_request),
        )

        return jsonable_encoder({
            "message": "Lesson group mapping verified.",
            "mapping": result,
        })

    except ValueError as exc:
        _handle_service_error(exc)


# ---------------------------------------------------------
# 7. REVOKE LESSON GROUP MAPPING
# ---------------------------------------------------------

@router.post(
    "/admin/lesson-groups/{mapping_id}/revoke"
)
def revoke_lesson_group_mapping(
    mapping_id: str,
    request: LessonGroupRevocationRequest,
    http_request: Request,
    user: AuthUser = Depends(require_school_admin),
):
    context = _get_context()
    service = _get_admin_service(context)

    try:
        result = service.revoke_lesson_group_mapping(
            mapping_id=mapping_id,
            revoked_by=user.id,
            revocation_note=request.revocation_note,
            ip_address=_client_ip(http_request),
        )

        return jsonable_encoder({
            "message": "Lesson group mapping revoked.",
            "mapping": result,
        })

    except ValueError as exc:
        _handle_service_error(exc)



@router.get("/admin/absences")
def list_teacher_absences(
    date: str | None = None,
    user: AuthUser = Depends(require_school_admin),
):
    """List teacher absence records. Read-only admin endpoint."""

    context = _get_context()
    repo = context["repository"]
    tenant_id = context["tenant_id"]

    filters = {"tenant_id": tenant_id}

    if date is not None:
        try:
            validate_school_date(date)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc))

        filters["date"] = date

    absences = repo.find("teacher_absences", filters)

    return jsonable_encoder({
        "count": len(absences),
        "absences": absences,
        "read_only": True,
    })

# ---------------------------------------------------------
# PHASE 2K — READ-ONLY ELIGIBILITY REVIEW
# ---------------------------------------------------------

@router.get("/admin/eligibility-review")
def review_replacement_eligibility(
    date: str,
    user: AuthUser = Depends(require_school_admin),
):
    """
    Review replacement teacher eligibility for a school date.

    Read-only:
    - Does not generate recommendations.
    - Does not approve replacements.
    - Does not publish timetables.
    - Does not modify the original timetable.
    """

    # Validate the requested school date.
    try:
        validate_school_date(date)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))

    context = _get_context()
    repo = context["repository"]
    eligibility_service = context["eligibility_service"]

    tenant_id = context["tenant_id"]
    timetable_id = context["timetable_id"]
    base_version_id = context["base_version_id"]

    day_name = Date.fromisoformat(date).strftime("%A")

    # 1. Retrieve absences for the requested date.
    all_absences = repo.find(
        "teacher_absences",
        {
            "tenant_id": tenant_id,
            "date": date,
        },
    )

    active_absences = [
        absence
        for absence in all_absences
        if absence.get("status") in {
            "RECORDED",
            "PARTIALLY_SOLVED",
        }
    ]

    # Never allow an absent teacher to become a candidate.
    absent_teacher_ids = {
        absence.get("teacher_id")
        for absence in all_absences
        if absence.get("status") != "CANCELLED"
    }

    # 2. Retrieve eligible candidate teacher records.
    teachers = repo.find(
        "teachers",
        {
            "tenant_id": tenant_id,
            "active": True,
        },
    )

    candidate_teachers = [
        teacher
        for teacher in teachers
        if teacher.get("is_placeholder") is not True
        and teacher.get("teacher_id") not in absent_teacher_ids
    ]

    # 3. Review every affected original lesson.
    lesson_reviews = []
    processed_lessons = set()

    for absence in active_absences:
        for lesson_id in absence.get("affected_lesson_ids", []):

            # Avoid duplicate lesson reviews.
            if lesson_id in processed_lessons:
                continue

            processed_lessons.add(lesson_id)

            # Retrieve the authoritative original lesson.
            lesson = repo.find_one(
                "timetable_lessons",
                {
                    "tenant_id": tenant_id,
                    "timetable_id": timetable_id,
                    "version_id": base_version_id,
                    "lesson_id": lesson_id,
                    "teacher_id": absence["teacher_id"],
                    "day": day_name,
                    "is_temporary_replacement": False,
                },
            )

            if not lesson:
                lesson_reviews.append({
                    "lesson_id": lesson_id,
                    "absence_id": absence["absence_id"],
                    "original_teacher_id": absence["teacher_id"],
                    "review_status": "LESSON_NOT_FOUND",
                    "message": (
                        "The affected lesson could not be verified "
                        "against the original timetable."
                    ),
                    "candidates": [],
                })
                continue

            # 4. Resolve the verified group mapping.
            group_name = None
            group_mapping_status = "NOT_REQUIRED"

            if lesson.get("is_group_or_parallel") is True:

                mappings = repo.find(
                    "lesson_group_mappings",
                    {
                        "tenant_id": tenant_id,
                        "timetable_id": timetable_id,
                        "base_version_id": base_version_id,
                        "lesson_id": lesson_id,
                        "status": "ACTIVE",
                    },
                )

                if len(mappings) == 1:
                    mapping = mappings[0]

                    if (
                        mapping.get("verified_by")
                        and mapping.get("verified_at")
                        and mapping.get("group_name")
                    ):
                        group_name = mapping["group_name"]
                        group_mapping_status = "VERIFIED"
                    else:
                        group_mapping_status = "INVALID_MAPPING"

                elif len(mappings) == 0:
                    group_mapping_status = "MISSING_MAPPING"

                else:
                    group_mapping_status = "AMBIGUOUS_MAPPING"

            # 5. Evaluate every candidate using existing rules.
            candidates = []

            for teacher in candidate_teachers:
                candidate_id = teacher.get("teacher_id")

                try:
                    evaluation = eligibility_service.evaluate_candidate(
                        teacher_id=candidate_id,
                        target_lesson=lesson,
                        replacement_date=date,
                        group_name=group_name,
                    )

                    candidates.append({
                        "teacher_id": evaluation.teacher_id,
                        "eligible": evaluation.eligible,
                        "reasons": evaluation.reasons,
                        "has_verified_qualification":
                            evaluation.has_verified_qualification,
                        "has_approved_teaching_assignment":
                            evaluation.has_approved_teaching_assignment,
                        "is_formal_degree":
                            evaluation.is_formal_degree,
                        "is_confirmed_available":
                            evaluation.is_confirmed_available,
                        "current_day_periods":
                            evaluation.current_day_periods,
                        "current_covers_today":
                            evaluation.current_covers_today,
                        "score": evaluation.score,
                    })

                except ValueError as exc:
                    candidates.append({
                        "teacher_id": candidate_id,
                        "eligible": False,
                        "reasons": [str(exc)],
                    })

            # Eligible candidates first, then highest score.
            candidates.sort(
                key=lambda item: (
                    item.get("eligible", False),
                    item.get("score", 0),
                ),
                reverse=True,
            )

            eligible_count = sum(
                1 for item in candidates
                if item.get("eligible") is True
            )

            lesson_reviews.append({
                "lesson_id": lesson_id,
                "absence_id": absence["absence_id"],
                "original_teacher_id": absence["teacher_id"],
                "date": date,
                "day": day_name,
                "period_index": lesson.get("period_index"),
                "classes": lesson.get("classes", []),
                "subjects": lesson.get("subjects", []),
                "is_group_or_parallel":
                    lesson.get("is_group_or_parallel", False),
                "group_mapping_status": group_mapping_status,
                "verified_group_name": group_name,
                "review_status": (
                    "ELIGIBLE_CANDIDATES_FOUND"
                    if eligible_count > 0
                    else "NO_VALID_REPLACEMENT"
                ),
                "eligible_candidate_count": eligible_count,
                "candidates": candidates,
            })

    # 6. Return read-only results.
    return jsonable_encoder({
        "message": "Eligibility review completed.",
        "review_date": date,
        "day": day_name,
        "timetable_id": timetable_id,
        "base_version_id": base_version_id,
        "absence_count": len(active_absences),
        "affected_lesson_count": len(lesson_reviews),
        "candidate_teacher_count": len(candidate_teachers),
        "eligible_lesson_count": sum(
            1 for item in lesson_reviews
            if item.get("eligible_candidate_count", 0) > 0
        ),
        "lessons": lesson_reviews,
        "read_only": True,
        "original_timetable_modified": False,
    })
