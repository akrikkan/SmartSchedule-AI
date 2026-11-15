
"""
Phase 2E: Secure Administrator Approval and Rejection Service.

Responsibilities:
- Accept only server-stored optimizer recommendations.
- Use opaque recommendation IDs instead of client-supplied objects.
- Revalidate absence, lesson ownership and teacher eligibility.
- Prevent duplicate decisions.
- Save replacement decisions and audit records transactionally.
- Update recommendation lifecycle status.
- Never modify the immutable original timetable.

Designed for InMemoryRepository dry-run testing.
"""

from dataclasses import asdict
from datetime import datetime, timezone
from uuid import uuid4

from phase1.database.schemas import AuditLogDoc
from phase2.models.absence import TemporaryReplacementDoc


class ReplacementApprovalService:
    def __init__(
        self,
        repository,
        workflow_service,
        recommendation_service,
    ):
        self.repository = repository
        self.workflow = workflow_service
        self.recommendation_service = recommendation_service

        self.eligibility = (
            workflow_service.optimizer.eligibility_service
        )

        self.tenant_id = workflow_service.tenant_id
        self.timetable_id = workflow_service.timetable_id
        self.base_version_id = workflow_service.base_version_id

        # All services must share the same repository and workflow.
        if recommendation_service.repository is not repository:
            raise ValueError(
                "RecommendationService must use the same repository."
            )

        if recommendation_service.workflow is not workflow_service:
            raise ValueError(
                "RecommendationService must use the same workflow service."
            )

        if recommendation_service.tenant_id != self.tenant_id:
            raise ValueError(
                "RecommendationService tenant configuration mismatch."
            )

        if recommendation_service.timetable_id != self.timetable_id:
            raise ValueError(
                "RecommendationService timetable configuration mismatch."
            )

        if recommendation_service.base_version_id != self.base_version_id:
            raise ValueError(
                "RecommendationService base version configuration mismatch."
            )

        self.repository.register_collection("temporary_replacements")
        self.repository.register_collection("audit_logs")

    @staticmethod
    def _now():
        return datetime.now(timezone.utc).isoformat()

    @staticmethod
    def _validate_actor(decided_by):
        if not isinstance(decided_by, str) or not decided_by.strip():
            raise ValueError("A valid administrator ID is required.")

        return decided_by.strip()

    @staticmethod
    def _validate_note(decision_note, required=False):
        if decision_note is not None and not isinstance(
            decision_note, str
        ):
            raise ValueError("decision_note must be text.")

        if required and (
            not decision_note or not decision_note.strip()
        ):
            raise ValueError("A rejection reason is required.")

        return decision_note.strip() if decision_note else None

    def _get_stored_recommendation(self, recommendation_id):
        """
        Retrieve a genuine server-stored pending recommendation.

        No recommendation object or recommendation fields are
        accepted from the caller.
        """
        record = self.recommendation_service.get_pending_recommendation(
            recommendation_id
        )

        if record.get("tenant_id") != self.tenant_id:
            raise ValueError("Recommendation tenant mismatch.")

        if record.get("recommendation_id") != recommendation_id:
            raise ValueError("Recommendation ID mismatch.")

        if record.get("status") != "PENDING":
            raise ValueError("Recommendation is no longer pending.")

        return record

    def _validate_stored_recommendation(self, recommendation):
        """Validate stored recommendation against authoritative records."""

        replacement_date = recommendation.get("date")

        if not replacement_date:
            raise ValueError("Recommendation date is missing.")

        parsed_date = self.workflow._validate_date(replacement_date)
        expected_day = parsed_date.strftime("%A")

        self.workflow._validate_base_version()

        # Ensure the stored recommendation belongs to this timetable.
        if recommendation.get("original_timetable_id") != self.timetable_id:
            raise ValueError("Recommendation timetable mismatch.")

        if recommendation.get("original_version_id") != self.base_version_id:
            raise ValueError("Recommendation base version mismatch.")

        if recommendation.get("day_of_week") != expected_day:
            raise ValueError("Recommendation weekday mismatch.")

        # Only successful solver results can be approved or rejected.
        if recommendation.get("solver_status") not in (
            "OPTIMAL",
            "FEASIBLE",
        ):
            raise ValueError(
                "Recommendation was not produced by a successful solver result."
            )

        absence_id = recommendation.get("absence_id")
        lesson_id = recommendation.get("lesson_id")
        replacement_teacher_id = recommendation.get(
            "replacement_teacher_id"
        )

        if not absence_id or not lesson_id or not replacement_teacher_id:
            raise ValueError(
                "Stored recommendation is missing required fields."
            )

        absences = self.workflow._get_active_absences(
            replacement_date=replacement_date,
            expected_day=expected_day,
        )

        matching_absences = [
            absence
            for absence in absences
            if absence.get("absence_id") == absence_id
        ]

        if len(matching_absences) != 1:
            raise ValueError(
                "The active teacher absence was not found exactly once."
            )

        absence = matching_absences[0]

        if lesson_id not in absence.get("affected_lesson_ids", []):
            raise ValueError(
                "The recommended lesson is not linked to this absence."
            )

        original_teacher_id = absence.get("teacher_id")

        lesson = self.workflow._get_authoritative_lesson(
            lesson_id=lesson_id,
            original_teacher_id=original_teacher_id,
            expected_day=expected_day,
        )

        # Check every stored lesson detail against the original timetable.
        if recommendation.get("period_index") != lesson.get("period_index"):
            raise ValueError("Recommendation period does not match.")

        if recommendation.get("classes") != lesson.get("classes"):
            raise ValueError("Recommendation classes do not match.")

        if recommendation.get("subjects") != lesson.get("subjects"):
            raise ValueError("Recommendation subjects do not match.")

        group_name = recommendation.get("group_name")

        if not isinstance(group_name, str) or not group_name.strip():
            raise ValueError("Recommendation group information is invalid.")

        if not isinstance(recommendation.get("validation_reasons"), list):
            raise ValueError("Recommendation validation reasons are invalid.")

        try:
            score = float(recommendation.get("score", 0.0))
        except (TypeError, ValueError):
            raise ValueError("Recommendation score is invalid.")

        # Prevent an already approved replacement for the same lesson.
        existing = self.repository.find(
            "temporary_replacements",
            {
                "tenant_id": self.tenant_id,
                "date": replacement_date,
                "absence_id": absence_id,
                "original_lesson_id": lesson_id,
                "status": "APPROVED",
            },
        )

        if existing:
            raise ValueError(
                "This lesson already has an approved replacement."
            )

        return {
            "date": replacement_date,
            "absence_id": absence_id,
            "lesson_id": lesson_id,
            "original_teacher_id": original_teacher_id,
            "replacement_teacher_id": replacement_teacher_id,
            "group_name": group_name,
            "lesson": lesson,
            "score": score,
        }

    def _save_stored_decision(
        self,
        recommendation_id,
        decided_by,
        decision_note,
        status,
    ):
        """
        Approve or reject a stored recommendation.

        Replacement, audit log and recommendation status are
        updated inside one in-memory transaction.
        """
        actor_id = self._validate_actor(decided_by)

        decision_note = self._validate_note(
            decision_note,
            required=(status == "REJECTED"),
        )

        if status not in ("APPROVED", "REJECTED"):
            raise ValueError("Invalid decision status.")

        with self.repository.atomic():

            # Retrieve the pending recommendation inside the transaction.
            recommendation = self._get_stored_recommendation(
                recommendation_id
            )

            details = self._validate_stored_recommendation(
                recommendation
            )

            lesson = details["lesson"]
            replacement_teacher_id = details["replacement_teacher_id"]

            # Recheck eligibility at approval time.
            if status == "APPROVED":
                evaluation = self.eligibility.evaluate_candidate(
                    teacher_id=replacement_teacher_id,
                    target_lesson=lesson,
                    replacement_date=details["date"],
                    group_name=(
                        None
                        if details["group_name"] == "__ALL__"
                        else details["group_name"]
                    ),
                )

                if not evaluation.eligible:
                    reasons = "; ".join(evaluation.reasons)

                    raise ValueError(
                        "Approval rejected because the replacement "
                        f"teacher is no longer eligible: {reasons}"
                    )

            now = self._now()

            replacement = TemporaryReplacementDoc(
                tenant_id=self.tenant_id,
                replacement_id=f"rep_{uuid4().hex}",
                date=details["date"],
                day_of_week=lesson["day"],
                absence_id=details["absence_id"],
                original_timetable_id=self.timetable_id,
                original_version_id=self.base_version_id,
                original_lesson_id=details["lesson_id"],
                original_teacher_id=details["original_teacher_id"],
                replacement_teacher_id=replacement_teacher_id,
                period_index=lesson["period_index"],
                period_label=lesson["period_label"],
                period_time=lesson["period_time"],
                classes=list(lesson["classes"]),
                subjects=list(lesson["subjects"]),
                group_name=details["group_name"],
                status=status,
                validation_reasons=list(
                    recommendation["validation_reasons"]
                ),
                score=details["score"],
                alternative_candidates=[],
                decided_by=actor_id,
                decided_at=now,
                decision_note=decision_note,
                created_at=now,
            )

            replacement.validate()

            before_state = {
                "recommendation_id": recommendation_id,
                "recommendation_status": "PENDING",
                "replacement_teacher_id": replacement_teacher_id,
                "original_lesson_id": details["lesson_id"],
            }

            after_state = {
                "recommendation_id": recommendation_id,
                "recommendation_status": status,
                "replacement": asdict(replacement),
            }

            audit_log = AuditLogDoc(
                tenant_id=self.tenant_id,
                log_id=f"log_{uuid4().hex}",
                actor_user_id=actor_id,
                action=f"TEMPORARY_REPLACEMENT_{status}",
                entity="temporary_replacement",
                entity_id=replacement.replacement_id,
                before_state=before_state,
                after_state=after_state,
                created_at=now,
            )

            audit_log.validate()

            # Save the replacement decision.
            self.repository.insert_one(
                "temporary_replacements",
                replacement,
            )

            # Save the audit record.
            self.repository.insert_one(
                "audit_logs",
                audit_log,
            )

            # Complete the recommendation lifecycle.
            updated = self.repository.update_one(
                "replacement_recommendations",
                {
                    "tenant_id": self.tenant_id,
                    "recommendation_id": recommendation_id,
                    "status": "PENDING",
                },
                {
                    "status": status,
                    "decided_by": actor_id,
                    "decided_at": now,
                    "decision_note": decision_note,
                    "replacement_id": replacement.replacement_id,
                },
            )

            if not updated:
                raise ValueError(
                    "Recommendation could not be updated. "
                    "The transaction has been cancelled."
                )

            return asdict(replacement)

    def approve_stored_recommendation(
        self,
        recommendation_id,
        decided_by,
        decision_note=None,
    ):
        """Approve a pending server-stored recommendation by ID."""
        return self._save_stored_decision(
            recommendation_id=recommendation_id,
            decided_by=decided_by,
            decision_note=decision_note,
            status="APPROVED",
        )

    def reject_stored_recommendation(
        self,
        recommendation_id,
        decided_by,
        decision_note,
    ):
        """Reject a pending server-stored recommendation by ID."""
        return self._save_stored_decision(
            recommendation_id=recommendation_id,
            decided_by=decided_by,
            decision_note=decision_note,
            status="REJECTED",
        )
