
"""
Phase 2F: Secure server-side recommendation storage.

Responsibilities:
- Run the existing absence-linked optimization workflow.
- Store only genuine optimizer-generated recommendations.
- Assign each recommendation a unique server-generated ID.
- Link each recommendation to its teacher absence.
- Maintain PENDING status until an administrator decides.
- Keep all operations in InMemoryRepository dry-run mode.

This service does not approve replacements or modify the
immutable original timetable.
"""

from dataclasses import asdict, is_dataclass
from datetime import datetime, timezone
from uuid import uuid4


class PendingRecommendationsExistError(ValueError):
    """Raised when a date already has pending recommendations."""


class RecommendationService:
    def __init__(self, repository, workflow_service):
        self.repository = repository
        self.workflow = workflow_service

        self.tenant_id = workflow_service.tenant_id
        self.timetable_id = workflow_service.timetable_id
        self.base_version_id = workflow_service.base_version_id

        self.repository.register_collection(
            "replacement_recommendations",
            indexes=[
                {
                    "name": "unique_recommendation_id",
                    "keys": [("recommendation_id", 1)],
                    "unique": True,
                }
            ],
        )

    @staticmethod
    def _now():
        return datetime.now(timezone.utc).isoformat()

    @staticmethod
    def _to_dict(item):
        if is_dataclass(item):
            return asdict(item)

        if isinstance(item, dict):
            return dict(item)

        raise ValueError("Invalid recommendation object.")

    def generate_recommendations(
        self,
        replacement_date,
        candidate_teacher_ids,
        group_names_by_lesson=None,
    ):
        """
        Run the authoritative workflow and store its genuine
        optimizer-generated recommendations.

        The client cannot submit recommendation objects.
        """

        result = self.workflow.optimize_date(
            replacement_date=replacement_date,
            candidate_teacher_ids=candidate_teacher_ids,
            group_names_by_lesson=group_names_by_lesson,
        )

        stored_recommendations = []

        with self.repository.atomic():
            existing = self.repository.find(
                "replacement_recommendations",
                {
                    "tenant_id": self.tenant_id,
                    "date": replacement_date,
                    "status": "PENDING",
                },
            )

            if existing:
                raise PendingRecommendationsExistError(
                    "Pending recommendations already exist for this date. "
                    "Review or reject them before generating again."
                )

            for recommendation in result.optimization_result.recommendations:
                recommendation_data = self._to_dict(recommendation)
                lesson_id = recommendation_data.get("lesson_id")
                absence_id = result.absence_by_lesson_id.get(lesson_id)

                if not absence_id:
                    raise ValueError(
                        "Optimizer recommendation is not linked "
                        "to a pending teacher absence."
                    )

                if recommendation_data.get("date") != replacement_date:
                    raise ValueError(
                        "Optimizer recommendation date mismatch."
                    )

                record = {
                    "tenant_id": self.tenant_id,
                    "recommendation_id": f"rec_{uuid4().hex}",
                    "date": replacement_date,
                    "absence_id": absence_id,
                    "original_timetable_id": self.timetable_id,
                    "original_version_id": self.base_version_id,
                    "lesson_id": lesson_id,
                    "replacement_teacher_id": (
                        recommendation_data["replacement_teacher_id"]
                    ),
                    "day_of_week": recommendation_data["day_of_week"],
                    "period_index": recommendation_data["period_index"],
                    "classes": list(recommendation_data["classes"]),
                    "subjects": list(recommendation_data["subjects"]),
                    "group_name": (
                        recommendation_data.get("group_name") or "__ALL__"
                    ),
                    "score": float(recommendation_data.get("score") or 0),
                    "validation_reasons": list(
                        recommendation_data.get("validation_reasons") or []
                    ),
                    "solver_status": result.optimization_result.solver_status,
                    "status": "PENDING",
                    "created_at": self._now(),
                }

                self.repository.insert_one(
                    "replacement_recommendations",
                    record,
                )
                stored_recommendations.append(record)

        return {
            "date": result.date,
            "status": result.status,
            "solver_status": result.optimization_result.solver_status,
            "absence_ids": result.absence_ids,
            "processed_absence_count": result.processed_absence_count,
            "affected_lesson_ids": result.affected_lesson_ids,
            "recommendations": stored_recommendations,
            "unassigned_lessons": [
                self._to_dict(item)
                for item in result.optimization_result.unassigned_lessons
            ],
        }

    def get_pending_recommendation(self, recommendation_id):
        """Retrieve one pending recommendation within this tenant."""

        if not isinstance(recommendation_id, str) or not recommendation_id.strip():
            raise ValueError("A valid recommendation ID is required.")

        record = self.repository.find_one(
            "replacement_recommendations",
            {
                "tenant_id": self.tenant_id,
                "recommendation_id": recommendation_id,
                "status": "PENDING",
            },
        )

        if not record:
            raise ValueError(
                "Pending recommendation was not found."
            )

        return record
