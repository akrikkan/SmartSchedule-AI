
import unittest
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from types import SimpleNamespace

from phase1.database.repository import InMemoryRepository
from phase2.services.recommendation_service import (
    PendingRecommendationsExistError,
    RecommendationService,
)
from phase2.services.replacement_optimizer import (
    RecommendedAssignment,
    OptimizationResult,
    UnassignedLesson,
)


class FakeWorkflowService:
    """Controlled workflow for testing recommendation storage."""

    tenant_id = "test_school"
    timetable_id = "test_timetable"
    base_version_id = "test_base_version"

    def __init__(self, recommendations=None, absence_map=None):
        self.recommendations = recommendations or []
        self.absence_map = absence_map or {}
        self.called = False

    def optimize_date(
        self,
        replacement_date,
        candidate_teacher_ids,
        group_names_by_lesson=None,
    ):
        self.called = True

        return SimpleNamespace(
            date=replacement_date,
            status="SUCCESS",
            absence_ids=["absence_001"],
            processed_absence_count=1,
            affected_lesson_ids=["lesson_001"],
            absence_by_lesson_id=self.absence_map,
            optimization_result=OptimizationResult(
                date=replacement_date,
                status="SUCCESS",
                solver_status="OPTIMAL",
                recommendations=self.recommendations,
                unassigned_lessons=[],
                objective_value=100.0,
            ),
        )


def make_recommendation(
    lesson_id="lesson_001",
    replacement_teacher_id="teacher_002",
):
    return RecommendedAssignment(
        lesson_id=lesson_id,
        replacement_teacher_id=replacement_teacher_id,
        date="2026-11-16",
        day_of_week="Monday",
        period_index=2,
        classes=["Grade 10A"],
        subjects=["MAT"],
        group_name=None,
        score=90.0,
        validation_reasons=[],
    )


class RecommendationServiceTests(unittest.TestCase):

    def setUp(self):
        self.repository = InMemoryRepository(
            tenant_id="test_school"
        )

        self.workflow = FakeWorkflowService(
            recommendations=[make_recommendation()],
            absence_map={
                "lesson_001": "absence_001"
            },
        )

        self.service = RecommendationService(
            repository=self.repository,
            workflow_service=self.workflow,
        )

    def test_workflow_is_called_to_generate_recommendations(self):
        self.service.generate_recommendations(
            replacement_date="2026-11-16",
            candidate_teacher_ids=["teacher_002"],
        )

        self.assertTrue(self.workflow.called)

    def test_recommendation_is_stored_as_pending(self):
        result = self.service.generate_recommendations(
            replacement_date="2026-11-16",
            candidate_teacher_ids=["teacher_002"],
        )

        recommendations = result["recommendations"]

        self.assertEqual(len(recommendations), 1)
        self.assertEqual(
            recommendations[0]["status"],
            "PENDING",
        )

    def test_concurrent_generation_keeps_one_pending_set(self):
        original_optimize = self.workflow.optimize_date
        both_optimized = Barrier(2)

        def synchronized_optimize(*args, **kwargs):
            result = original_optimize(*args, **kwargs)
            both_optimized.wait(timeout=5)
            return result

        self.workflow.optimize_date = synchronized_optimize

        def generate():
            try:
                self.service.generate_recommendations(
                    replacement_date="2026-11-16",
                    candidate_teacher_ids=["teacher_002"],
                )
                return "created"
            except PendingRecommendationsExistError:
                return "already_pending"

        with ThreadPoolExecutor(max_workers=2) as executor:
            results = list(executor.map(lambda _: generate(), range(2)))

        self.assertCountEqual(results, ["created", "already_pending"])
        self.assertEqual(
            self.repository.count_documents("replacement_recommendations"),
            1,
        )

    def test_recommendation_gets_unique_server_generated_id(self):
        self.workflow.recommendations = [
            make_recommendation(
                lesson_id="lesson_001",
                replacement_teacher_id="teacher_002",
            ),
            make_recommendation(
                lesson_id="lesson_002",
                replacement_teacher_id="teacher_003",
            ),
        ]

        self.workflow.absence_map = {
            "lesson_001": "absence_001",
            "lesson_002": "absence_002",
        }

        result = self.service.generate_recommendations(
            replacement_date="2026-11-16",
            candidate_teacher_ids=[
                "teacher_002",
                "teacher_003",
            ],
        )

        ids = [
            item["recommendation_id"]
            for item in result["recommendations"]
        ]

        self.assertEqual(len(ids), 2)
        self.assertEqual(len(set(ids)), 2)

        for recommendation_id in ids:
            self.assertTrue(
                recommendation_id.startswith("rec_")
            )

    def test_recommendation_is_linked_to_correct_absence(self):
        result = self.service.generate_recommendations(
            replacement_date="2026-11-16",
            candidate_teacher_ids=["teacher_002"],
        )

        recommendation = result["recommendations"][0]

        self.assertEqual(
            recommendation["absence_id"],
            "absence_001",
        )

        self.assertEqual(
            recommendation["lesson_id"],
            "lesson_001",
        )

    def test_unlinked_recommendation_is_rejected(self):
        self.workflow.absence_map = {}

        with self.assertRaises(ValueError):
            self.service.generate_recommendations(
                replacement_date="2026-11-16",
                candidate_teacher_ids=["teacher_002"],
            )

        self.assertEqual(
            self.repository.count_documents(
                "replacement_recommendations"
            ),
            0,
        )

    def test_pending_recommendation_can_be_retrieved(self):
        result = self.service.generate_recommendations(
            replacement_date="2026-11-16",
            candidate_teacher_ids=["teacher_002"],
        )

        recommendation_id = (
            result["recommendations"][0]["recommendation_id"]
        )

        stored = self.service.get_pending_recommendation(
            recommendation_id
        )

        self.assertEqual(
            stored["recommendation_id"],
            recommendation_id,
        )

        self.assertEqual(stored["status"], "PENDING")

    def test_unknown_recommendation_id_is_rejected(self):
        with self.assertRaises(ValueError):
            self.service.get_pending_recommendation(
                "rec_unknown"
            )


if __name__ == "__main__":
    unittest.main()
