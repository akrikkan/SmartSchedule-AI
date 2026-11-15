
"""Phase 2C: Date-specific replacement optimization using OR-Tools CP-SAT.

This optimizer:
- Optimizes affected lessons for one school date.
- Evaluates teachers through Phase 2B EligibilityService.
- Assigns at most one teacher to each affected lesson.
- Prevents teachers from covering overlapping lessons.
- Enforces daily and weekly workload limits.
- Returns recommendations for administrator review.
- Does not modify the original timetable or write to the database.
"""

from dataclasses import dataclass, field
from datetime import date
from typing import Any, Dict, List, Optional, Sequence

from ortools.sat.python import cp_model

from phase2.services.eligibility_service import EligibilityService


@dataclass
class RecommendedAssignment:
    lesson_id: str
    replacement_teacher_id: str
    date: str
    day_of_week: str
    period_index: int
    classes: List[str]
    subjects: List[str]
    group_name: Optional[str]
    score: float
    validation_reasons: List[str] = field(default_factory=list)


@dataclass
class UnassignedLesson:
    lesson_id: str
    reason: str


@dataclass
class OptimizationResult:
    date: str
    status: str
    solver_status: str
    recommendations: List[RecommendedAssignment]
    unassigned_lessons: List[UnassignedLesson]
    objective_value: Optional[float] = None


class ReplacementOptimizer:
    """Optimize replacement recommendations for one school date."""

    def __init__(
        self,
        eligibility_service: EligibilityService,
        max_solver_seconds: int = 30,
    ):
        if max_solver_seconds <= 0:
            raise ValueError("max_solver_seconds must be greater than zero.")

        self.eligibility_service = eligibility_service
        self.repository = eligibility_service.repository
        self.tenant_id = eligibility_service.tenant_id
        self.max_solver_seconds = max_solver_seconds

    @staticmethod
    def _value(record: Any, key: str, default=None):
        if isinstance(record, dict):
            return record.get(key, default)

        return getattr(record, key, default)

    @staticmethod
    def _parse_date(value: Any) -> Optional[date]:
        if isinstance(value, date):
            return value

        if isinstance(value, str):
            try:
                return date.fromisoformat(value)
            except ValueError:
                return None

        return None

    def _approved_weekly_covers(
        self,
        teacher_id: str,
        target_date: date,
    ) -> int:
        """Count already-approved replacement lessons in the target week."""

        records = self.repository.find(
            "temporary_replacements",
            {
                "tenant_id": self.tenant_id,
                "replacement_teacher_id": teacher_id,
                "status": "APPROVED",
            },
        )

        count = 0

        for record in records:
            record_date = self._parse_date(
                self._value(record, "date")
            )

            if record_date is None:
                continue

            if (
                record_date.isocalendar()[:2]
                == target_date.isocalendar()[:2]
            ):
                count += 1

        return count

    def _base_weekly_periods(self, teacher_id: str) -> int:
        """Count recurring base timetable periods per week."""

        lessons = self.eligibility_service._base_lessons()

        return sum(
            1
            for lesson in lessons
            if self._value(lesson, "teacher_id") == teacher_id
        )

    def _evaluate_candidates(
        self,
        lessons: Sequence[Any],
        candidates: Sequence[str],
        replacement_date: str,
        group_names_by_lesson: Dict[str, str],
    ):
        """Evaluate every candidate against every affected lesson."""

        evaluations = {}
        eligible_pairs = []

        for lesson_index, lesson in enumerate(lessons):
            lesson_id = self._value(lesson, "lesson_id")
            group_name = group_names_by_lesson.get(lesson_id)

            for teacher_id in candidates:
                try:
                    evaluation = (
                        self.eligibility_service.evaluate_candidate(
                            teacher_id=teacher_id,
                            target_lesson=lesson,
                            replacement_date=replacement_date,
                            group_name=group_name,
                        )
                    )

                except (ValueError, KeyError) as exc:
                    evaluations[(lesson_index, teacher_id)] = exc
                    continue

                evaluations[(lesson_index, teacher_id)] = evaluation

                if evaluation.eligible:
                    eligible_pairs.append(
                        (lesson_index, teacher_id)
                    )

        return evaluations, eligible_pairs

    def _no_candidate_result(
        self,
        replacement_date: str,
        lessons: Sequence[Any],
        candidates: Sequence[str],
        evaluations: Dict,
    ) -> OptimizationResult:
        """Build a result when no teacher passes eligibility checks."""

        unassigned = []

        for lesson_index, lesson in enumerate(lessons):
            lesson_id = self._value(lesson, "lesson_id")
            reasons = []

            for teacher_id in candidates:
                evaluation = evaluations.get(
                    (lesson_index, teacher_id)
                )

                if evaluation is None:
                    continue

                if isinstance(evaluation, Exception):
                    reasons.append(str(evaluation))
                else:
                    reasons.extend(evaluation.reasons)

            reason = (
                "; ".join(dict.fromkeys(reasons))
                if reasons
                else "No candidate passed eligibility validation."
            )

            unassigned.append(
                UnassignedLesson(
                    lesson_id=lesson_id,
                    reason=reason,
                )
            )

        return OptimizationResult(
            date=replacement_date,
            status="NO_VALID_REPLACEMENT",
            solver_status="NOT_RUN",
            recommendations=[],
            unassigned_lessons=unassigned,
        )

    def optimize(
        self,
        replacement_date: str,
        affected_lessons: Sequence[Any],
        candidate_teacher_ids: Sequence[str],
        group_names_by_lesson: Optional[Dict[str, str]] = None,
    ) -> OptimizationResult:
        """Optimize replacement recommendations for one school date.

        Args:
            replacement_date:
                School date in YYYY-MM-DD format.

            affected_lessons:
                Original timetable lessons affected by absences.

            candidate_teacher_ids:
                Teacher IDs to evaluate as replacement candidates.

            group_names_by_lesson:
                Optional mapping of lesson_id to its required group name.

        Returns:
            OptimizationResult containing recommendations and
            unassigned lessons. No replacement is automatically approved.
        """

        # -----------------------------------------------------
        # 1. Validate date
        # -----------------------------------------------------

        target_date = self._parse_date(replacement_date)

        if target_date is None:
            raise ValueError(
                "Replacement date must be a valid ISO date."
            )

        if not isinstance(replacement_date, str):
            raise ValueError(
                "Replacement date must be an ISO date string."
            )

        if target_date.weekday() >= 5:
            raise ValueError(
                "Replacement date must be a school weekday."
            )

        group_names_by_lesson = group_names_by_lesson or {}

        # -----------------------------------------------------
        # 2. Validate affected lessons
        # -----------------------------------------------------

        lessons = list(affected_lessons or [])

        if not lessons:
            return OptimizationResult(
                date=replacement_date,
                status="NO_AFFECTED_LESSONS",
                solver_status="NOT_RUN",
                recommendations=[],
                unassigned_lessons=[],
            )

        lesson_ids = []
        expected_day = target_date.strftime("%A")

        for lesson in lessons:
            lesson_id = self._value(lesson, "lesson_id")

            if not lesson_id:
                raise ValueError(
                    "Every affected lesson must have a lesson_id."
                )

            lesson_ids.append(lesson_id)

            lesson_day = self._value(lesson, "day")

            if lesson_day != expected_day:
                raise ValueError(
                    f"Lesson {lesson_id} belongs to {lesson_day}, "
                    f"but the requested date is {expected_day}."
                )

            if self._value(
                lesson,
                "is_temporary_replacement",
                False,
            ):
                raise ValueError(
                    f"Lesson {lesson_id} is already a temporary replacement."
                )

        if len(lesson_ids) != len(set(lesson_ids)):
            raise ValueError(
                "Duplicate affected lesson IDs were supplied."
            )

        # -----------------------------------------------------
        # 3. Normalize candidate teacher IDs
        # -----------------------------------------------------

        candidates = sorted(
            {
                teacher_id.strip()
                for teacher_id in candidate_teacher_ids
                if isinstance(teacher_id, str)
                and teacher_id.strip()
            }
        )

        if not candidates:
            return OptimizationResult(
                date=replacement_date,
                status="NO_VALID_REPLACEMENT",
                solver_status="NOT_RUN",
                recommendations=[],
                unassigned_lessons=[
                    UnassignedLesson(
                        lesson_id=self._value(lesson, "lesson_id"),
                        reason="No candidate teachers were supplied.",
                    )
                    for lesson in lessons
                ],
            )

        # -----------------------------------------------------
        # 4. Evaluate candidates through Phase 2B
        # -----------------------------------------------------

        evaluations, eligible_pairs = self._evaluate_candidates(
            lessons=lessons,
            candidates=candidates,
            replacement_date=replacement_date,
            group_names_by_lesson=group_names_by_lesson,
        )

        if not eligible_pairs:
            return self._no_candidate_result(
                replacement_date=replacement_date,
                lessons=lessons,
                candidates=candidates,
                evaluations=evaluations,
            )

        # -----------------------------------------------------
        # 5. Create CP-SAT model and decision variables
        # -----------------------------------------------------

        model = cp_model.CpModel()
        assignment_vars = {}

        for lesson_index, teacher_id in eligible_pairs:
            assignment_vars[(lesson_index, teacher_id)] = (
                model.NewBoolVar(
                    f"assign_l{lesson_index}_t{len(assignment_vars)}"
                )
            )

        # -----------------------------------------------------
        # 6. Each lesson can have at most one replacement teacher
        # -----------------------------------------------------

        for lesson_index in range(len(lessons)):
            variables = [
                assignment_vars[(lesson_index, teacher_id)]
                for teacher_id in candidates
                if (lesson_index, teacher_id) in assignment_vars
            ]

            if variables:
                model.Add(sum(variables) <= 1)

        # -----------------------------------------------------
        # 7. Prevent teacher period conflicts
        # -----------------------------------------------------

        teacher_period_groups = {}

        for lesson_index, teacher_id in eligible_pairs:
            lesson = lessons[lesson_index]
            period_index = self._value(
                lesson,
                "period_index",
            )

            key = (teacher_id, period_index)

            teacher_period_groups.setdefault(
                key,
                [],
            ).append(
                assignment_vars[(lesson_index, teacher_id)]
            )

        for variables in teacher_period_groups.values():
            if len(variables) > 1:
                model.Add(sum(variables) <= 1)

        # -----------------------------------------------------
        # 8. Enforce teacher workload limits
        # -----------------------------------------------------

        for teacher_id in candidates:
            teacher = self.repository.find_one(
                "teachers",
                {
                    "tenant_id": self.tenant_id,
                    "teacher_id": teacher_id,
                },
            )

            if not teacher:
                continue

            teacher_vars = [
                assignment_vars[(lesson_index, teacher_id)]
                for lesson_index, candidate in eligible_pairs
                if candidate == teacher_id
            ]

            if not teacher_vars:
                continue

            teacher_evaluations = [
                evaluations[(lesson_index, teacher_id)]
                for lesson_index, candidate in eligible_pairs
                if candidate == teacher_id
            ]

            existing_daily_covers = max(
                (
                    evaluation.current_covers_today
                    for evaluation in teacher_evaluations
                ),
                default=0,
            )

            current_day_periods = max(
                (
                    evaluation.current_day_periods
                    for evaluation in teacher_evaluations
                ),
                default=0,
            )

            existing_weekly_covers = (
                self._approved_weekly_covers(
                    teacher_id,
                    target_date,
                )
            )

            current_week_periods = (
                self._base_weekly_periods(teacher_id)
                + existing_weekly_covers
            )

            max_cover_per_day = self._value(
                teacher,
                "max_cover_per_day",
                2,
            )

            max_cover_per_week = self._value(
                teacher,
                "max_cover_per_week",
                5,
            )

            max_periods_per_day = self._value(
                teacher,
                "max_periods_per_day",
                7,
            )

            max_periods_per_week = self._value(
                teacher,
                "max_periods_per_week",
                35,
            )

            # Daily replacement cover limit.
            model.Add(
                sum(teacher_vars) + existing_daily_covers
                <= max_cover_per_day
            )

            # Weekly replacement cover limit.
            model.Add(
                sum(teacher_vars) + existing_weekly_covers
                <= max_cover_per_week
            )

            # Daily teaching-period limit.
            model.Add(
                sum(teacher_vars)
                + current_day_periods
                + existing_daily_covers
                <= max_periods_per_day
            )

            # Weekly teaching-period limit.
            model.Add(
                sum(teacher_vars) + current_week_periods
                <= max_periods_per_week
            )

        # -----------------------------------------------------
        # 9. Maximize assignments, then candidate scores
        # -----------------------------------------------------

        score_values = {}

        for lesson_index, teacher_id in eligible_pairs:
            score = (
                evaluations[(lesson_index, teacher_id)].score
                or 0
            )

            try:
                score = float(score)
            except (TypeError, ValueError):
                score = 0.0

            score_values[(lesson_index, teacher_id)] = score

        max_score = max(score_values.values(), default=0.0)
        min_score = min(score_values.values(), default=0.0)
        score_range = max_score - min_score

        assignment_reward = (
            len(lessons) * max(1, len(candidates)) + 1
        )

        objective_terms = []

        for lesson_index, teacher_id in eligible_pairs:
            score = score_values[(lesson_index, teacher_id)]

            if score_range > 0:
                normalized_score = int(
                    round(
                        (
                            (score - min_score) / score_range
                        )
                        * max(1, len(candidates))
                    )
                )
            else:
                normalized_score = 0

            reward = assignment_reward + normalized_score

            objective_terms.append(
                reward * assignment_vars[(lesson_index, teacher_id)]
            )

        model.Maximize(sum(objective_terms))

        # -----------------------------------------------------
        # 10. Run OR-Tools CP-SAT
        # -----------------------------------------------------

        solver = cp_model.CpSolver()

        solver.parameters.max_time_in_seconds = (
            self.max_solver_seconds
        )

        solver.parameters.num_search_workers = 8

        solver_status_code = solver.Solve(model)
        solver_status = solver.StatusName(solver_status_code)

        if solver_status_code not in (
            cp_model.OPTIMAL,
            cp_model.FEASIBLE,
        ):
            return OptimizationResult(
                date=replacement_date,
                status="OPTIMIZATION_FAILED",
                solver_status=solver_status,
                recommendations=[],
                unassigned_lessons=[
                    UnassignedLesson(
                        lesson_id=self._value(
                            lesson,
                            "lesson_id",
                        ),
                        reason=(
                            "The optimizer did not find a feasible solution."
                        ),
                    )
                    for lesson in lessons
                ],
            )

        # -----------------------------------------------------
        # 11. Build recommendations
        # -----------------------------------------------------

        recommendations = []
        unassigned_lessons = []

        for lesson_index, lesson in enumerate(lessons):
            selected_teacher = None

            for teacher_id in candidates:
                variable = assignment_vars.get(
                    (lesson_index, teacher_id)
                )

                if (
                    variable is not None
                    and solver.Value(variable)
                ):
                    selected_teacher = teacher_id
                    break

            lesson_id = self._value(
                lesson,
                "lesson_id",
            )

            if selected_teacher is None:
                unassigned_lessons.append(
                    UnassignedLesson(
                        lesson_id=lesson_id,
                        reason=(
                            "No eligible teacher could be assigned within "
                            "the combined scheduling constraints."
                        ),
                    )
                )
                continue

            evaluation = evaluations[
                (lesson_index, selected_teacher)
            ]

            recommendations.append(
                RecommendedAssignment(
                    lesson_id=lesson_id,
                    replacement_teacher_id=selected_teacher,
                    date=replacement_date,
                    day_of_week=self._value(
                        lesson,
                        "day",
                    ),
                    period_index=self._value(
                        lesson,
                        "period_index",
                    ),
                    classes=list(
                        self._value(lesson, "classes", [])
                    ),
                    subjects=list(
                        self._value(lesson, "subjects", [])
                    ),
                    group_name=group_names_by_lesson.get(
                        lesson_id
                    ),
                    score=float(evaluation.score or 0),
                    validation_reasons=list(
                        evaluation.reasons
                    ),
                )
            )

        # -----------------------------------------------------
        # 12. Return optimization result
        # -----------------------------------------------------

        if recommendations and not unassigned_lessons:
            result_status = "SUCCESS"
        elif recommendations:
            result_status = "PARTIAL_SUCCESS"
        else:
            result_status = "NO_VALID_REPLACEMENT"

        return OptimizationResult(
            date=replacement_date,
            status=result_status,
            solver_status=solver_status,
            recommendations=recommendations,
            unassigned_lessons=unassigned_lessons,
            objective_value=solver.ObjectiveValue(),
        )
