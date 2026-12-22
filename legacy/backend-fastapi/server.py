
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from config import settings

# Existing API routers
from routers import timetables, validation, phase2, ai_chat

# Preserve existing imports used by other modules and tests
from schemas import (
    EditValidationRequest,
    TeacherInput,
    TeacherPeriod,
    TimetableRequest,
)

from routers.validation import validate_edit
from routers.timetables import generate_timetable

# Phase 2 application initialization
from phase2.bootstrap import initialize_application


# ---------------------------------------------------------
# FASTAPI LIFESPAN
# ---------------------------------------------------------

@asynccontextmanager
async def lifespan(app: FastAPI):
    """
    Initialize Phase 2 inside the FastAPI server process.

    This ensures the API endpoints and Phase 2 services
    share the same in-memory repository.
    """

    print("\n========== PHASE 2 STARTUP ==========")

    try:
        context = initialize_application()

        repository = context["repository"]

        teacher_count = repository.count_documents("teachers")
        lesson_count = repository.count_documents("timetable_lessons")

        print("[OK] Phase 2 initialized inside FastAPI")
        print(f"Tenant: {context['tenant_id']}")
        print(f"Timetable: {context['timetable_id']}")
        print(f"Base version: {context['base_version_id']}")
        print(f"Teachers: {teacher_count}")
        print(f"Original lessons: {lesson_count}")
        print("Database mode: IN_MEMORY_DRY_RUN")
        print("MongoDB writes: DISABLED")

        print("=====================================\n")

    except Exception as exc:
        print("\n[ERROR] Phase 2 initialization failed.")
        print(f"Reason: {exc}")
        print("FastAPI startup cannot continue without Phase 2.\n")

        # Do not serve a partially initialized application.
        raise

    yield

    # No additional shutdown cleanup is currently required.


# ---------------------------------------------------------
# FASTAPI APPLICATION
# ---------------------------------------------------------

app = FastAPI(
    title="SmartSchedule AI API",
    description=(
        "SmartSchedule AI - IoT-Based Intelligent Teacher "
        "Attendance Monitoring and AI-Powered Automatic "
        "Timetable Rescheduling System"
    ),
    version="2.0.0",
    lifespan=lifespan,
)


# ---------------------------------------------------------
# CORS CONFIGURATION
# ---------------------------------------------------------

origins = [
    "http://localhost:5173",
    "http://127.0.0.1:5173",
    "http://localhost:3000",
    "http://127.0.0.1:3000",
]

if settings.FRONTEND_URL:
    origins.append(settings.FRONTEND_URL)

app.add_middleware(
    CORSMiddleware,
    allow_origins=origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# ---------------------------------------------------------
# API ROUTERS
# ---------------------------------------------------------

# Existing timetable routes
app.include_router(timetables.router)

# Existing validation routes
app.include_router(validation.router)

# Existing Phase 2 administration routes
app.include_router(phase2.router)

# Gemini AI conversational assistant
app.include_router(ai_chat.router)


# ---------------------------------------------------------
# ROOT ENDPOINT
# ---------------------------------------------------------

@app.api_route("/", methods=["GET", "HEAD"])
async def root():
    return {
        "message": "SmartSchedule AI API",
        "version": "2.0.0",
        "phase2": "enabled",
        "ai_assistant": "enabled",
        "database_mode": "IN_MEMORY_DRY_RUN",
        "mongo_writes_enabled": False,
    }


# ---------------------------------------------------------
# APPLICATION ENTRY POINT
# ---------------------------------------------------------

if __name__ == "__main__":
    import uvicorn

    uvicorn.run(
        "server:app",
        host="127.0.0.1",
        port=8000,
        reload=True,
    )
