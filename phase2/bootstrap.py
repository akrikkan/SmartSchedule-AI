
"""
Phase 2 Application Bootstrap

Responsibilities:
1. Import the original timetable using the Phase 1 dry-run importer.
2. Keep the data in one shared InMemoryRepository.
3. Initialize all Phase 2 services.
4. Initialize administrator management services.
5. Expose application context and service access helpers.

IMPORTANT:
- No MongoDB writes.
- No live database connection.
- Original timetable remains immutable.
- Import runs once per application process.
"""

from __future__ import annotations

import threading
from pathlib import Path
from typing import Any

from phase1.database.importer import DryRunImporter
from phase1.database.repository import InMemoryRepository

# Reuse the backend's centralized environment configuration.
from config import settings

from phase2.services.absence_service import AbsenceService
from phase2.services.eligibility_service import EligibilityService
from phase2.services.replacement_optimizer import ReplacementOptimizer
from phase2.services.replacement_workflow_service import (
    ReplacementWorkflowService,
)
from phase2.services.recommendation_service import RecommendationService
from phase2.services.replacement_approval_service import (
    ReplacementApprovalService,
)
from phase2.services.timetable_publishing_service import (
    TimetablePublishingService,
)
from phase2.services.admin_management_service import (
    AdminManagementService,
)


# ---------------------------------------------------------
# APPLICATION CONFIGURATION
# ---------------------------------------------------------

TENANT_ID = settings.SMARTSCHEDULE_TENANT_ID

TIMETABLE_ID = "tt_alaqsha_2026_main"

BASE_VERSION_ID = "ver_alaqsha_2026_base"

PROJECT_ROOT = Path(__file__).resolve().parents[1]

PDF_JSON_PATH = (
    PROJECT_ROOT
    / "phase1"
    / "reports"
    / "original-teacher-timetable-data.json"
)


# ---------------------------------------------------------
# APPLICATION STATE
# ---------------------------------------------------------

_initialization_lock = threading.Lock()

_application_context: dict[str, Any] | None = None


# ---------------------------------------------------------
# SOURCE VALIDATION
# ---------------------------------------------------------

def validate_source_file() -> Path:
    """
    Verify that the extracted original timetable JSON exists.
    """

    path = PDF_JSON_PATH.resolve()

    if not path.is_file():
        raise FileNotFoundError(
            f"Original timetable JSON was not found: {path}"
        )

    return path


# ---------------------------------------------------------
# APPLICATION INITIALIZATION
# ---------------------------------------------------------

def initialize_application() -> dict[str, Any]:
    """
    Initialize the Phase 1 import and all Phase 2 services.

    This function is safe to call more than once in the same
    application process. It returns the existing context after
    successful initialization.
    """

    global _application_context

    with _initialization_lock:

        if _application_context is not None:
            return _application_context

        print("\n========== SMARTSCHEDULE INITIALIZATION ==========")

        # 1. Verify source JSON
        pdf_json_path = validate_source_file()

        print(f"[OK] Source JSON: {pdf_json_path}")

        # 2. Create one shared in-memory repository
        repository = InMemoryRepository(tenant_id=TENANT_ID)

        print("[OK] In-memory repository created")

        # 3. Import original timetable
        importer = DryRunImporter(
            repository=repository,
            tenant_id=TENANT_ID,
            owner_id="admin_clerk_system",
        )

        import_result = importer.run_dry_run_import(
            pdf_json_path=pdf_json_path,
            excel_path=None,
        )

        if import_result.status != "dry_run":
            raise RuntimeError(
                "Unexpected timetable import status: "
                f"{import_result.status}"
            )

        if import_result.timetable_id != TIMETABLE_ID:
            raise RuntimeError(
                "Imported timetable ID does not match configuration."
            )

        if import_result.base_version_id != BASE_VERSION_ID:
            raise RuntimeError(
                "Imported base version ID does not match configuration."
            )

        print("[OK] Original timetable imported")

        # 4. Validate immutable base version
        base_versions = repository.find(
            "timetable_versions",
            {
                "tenant_id": TENANT_ID,
                "timetable_id": TIMETABLE_ID,
                "version_id": BASE_VERSION_ID,
            },
        )

        if len(base_versions) != 1:
            raise RuntimeError(
                "Expected exactly one original base timetable version."
            )

        base_version = base_versions[0]

        if base_version.get("kind") != "base":
            raise RuntimeError(
                "Imported timetable version is not a base version."
            )

        if base_version.get("is_immutable") is not True:
            raise RuntimeError(
                "Original timetable version is not immutable."
            )

        # 5. Validate original timetable lessons
        original_lessons = repository.find(
            "timetable_lessons",
            {
                "tenant_id": TENANT_ID,
                "timetable_id": TIMETABLE_ID,
                "version_id": BASE_VERSION_ID,
                "is_temporary_replacement": False,
            },
        )

        if not original_lessons:
            raise RuntimeError(
                "No original timetable lessons were imported."
            )

        print(
            f"[OK] Immutable base version verified: "
            f"{len(original_lessons)} lessons"
        )

        # 6. Initialize absence service
        absence_service = AbsenceService(
            repository,
            tenant_id=TENANT_ID,
            timetable_id=TIMETABLE_ID,
            base_version_id=BASE_VERSION_ID,
        )

        # 7. Initialize eligibility service
        eligibility_service = EligibilityService(
            repository,
            tenant_id=TENANT_ID,
            timetable_id=TIMETABLE_ID,
            base_version_id=BASE_VERSION_ID,
        )

        # 8. Initialize OR-Tools optimizer
        optimizer = ReplacementOptimizer(
            eligibility_service=eligibility_service,
            max_solver_seconds=30,
        )

        # 9. Initialize replacement workflow
        workflow_service = ReplacementWorkflowService(
            repository,
            optimizer,
            tenant_id=TENANT_ID,
            timetable_id=TIMETABLE_ID,
            base_version_id=BASE_VERSION_ID,
        )

        # 10. Initialize recommendation storage
        recommendation_service = RecommendationService(
            repository,
            workflow_service,
        )

        # 11. Initialize approval service
        approval_service = ReplacementApprovalService(
            repository,
            workflow_service,
            recommendation_service,
        )

        # 12. Initialize daily timetable publishing
        publishing_service = TimetablePublishingService(
            repository,
            workflow_service,
            approval_service,
        )

        # 13. Initialize administrator management service
        admin_management_service = AdminManagementService(
            repository,
            tenant_id=TENANT_ID,
        )

        # 14. Store all services in one application context
        context = {
            "tenant_id": TENANT_ID,
            "timetable_id": TIMETABLE_ID,
            "base_version_id": BASE_VERSION_ID,

            "repository": repository,
            "importer": importer,
            "import_result": import_result,

            "absence_service": absence_service,
            "eligibility_service": eligibility_service,
            "optimizer": optimizer,
            "workflow_service": workflow_service,
            "recommendation_service": recommendation_service,
            "approval_service": approval_service,
            "publishing_service": publishing_service,
            "admin_management_service": admin_management_service,

            "original_lesson_count": len(original_lessons),
            "base_version_immutable": True,
            "database_mode": "IN_MEMORY_DRY_RUN",
            "mongo_writes_enabled": False,
        }

        # Cache only after successful initialization
        _application_context = context

        print("\n========== INITIALIZATION SUCCESS ==========")
        print(f"Tenant: {TENANT_ID}")
        print(f"Timetable: {TIMETABLE_ID}")
        print(f"Base version: {BASE_VERSION_ID}")
        print(f"Teachers: {import_result.counts.get('teachers', 0)}")
        print(f"Lessons: {len(original_lessons)}")
        print("Database mode: IN_MEMORY_DRY_RUN")
        print("MongoDB writes: DISABLED")
        print("Phase 2 services: 8 initialized")
        print("Admin management: INITIALIZED")
        print("============================================\n")

        return context


# ---------------------------------------------------------
# APPLICATION CONTEXT ACCESS
# ---------------------------------------------------------

def get_application_context() -> dict[str, Any]:
    """
    Return the initialized application context.
    """

    if _application_context is None:
        raise RuntimeError(
            "Application is not initialized. "
            "Call initialize_application() first."
        )

    return _application_context


def get_repository() -> InMemoryRepository:
    """
    Return the shared in-memory repository.
    """

    return get_application_context()["repository"]


def get_service(service_name: str) -> Any:
    """
    Retrieve a Phase 2 service by its registered name.
    """

    context = get_application_context()

    allowed_services = {
        "absence_service",
        "eligibility_service",
        "optimizer",
        "workflow_service",
        "recommendation_service",
        "approval_service",
        "publishing_service",
        "admin_management_service",
    }

    if service_name not in allowed_services:
        raise ValueError(
            f"Unknown Phase 2 service: {service_name}"
        )

    return context[service_name]


# ---------------------------------------------------------
# INITIALIZATION SUMMARY
# ---------------------------------------------------------

def get_initialization_summary() -> dict[str, Any]:
    """
    Return a safe summary of the current application state.
    """

    context = get_application_context()

    import_result = context["import_result"]

    return {
        "status": "INITIALIZED",
        "tenant_id": context["tenant_id"],
        "timetable_id": context["timetable_id"],
        "base_version_id": context["base_version_id"],
        "database_mode": context["database_mode"],
        "mongo_writes_enabled": False,
        "base_version_immutable": context[
            "base_version_immutable"
        ],
        "original_lesson_count": context[
            "original_lesson_count"
        ],
        "import_status": import_result.status,
        "import_counts": import_result.counts,
        "import_conflicts": len(import_result.conflicts),
        "services_initialized": [
            "absence_service",
            "eligibility_service",
            "optimizer",
            "workflow_service",
            "recommendation_service",
            "approval_service",
            "publishing_service",
            "admin_management_service",
        ],
    }


# ---------------------------------------------------------
# TEST SUPPORT
# ---------------------------------------------------------

def reset_application_context_for_tests() -> None:
    """
    Reset the application context for isolated tests only.

    Do not call this during normal application operation.
    """

    global _application_context

    with _initialization_lock:
        _application_context = None
