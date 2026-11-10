from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from config import settings
from routers import timetables, validation

# Re-exported so existing imports (and test_validation.py) keep working.
from schemas import EditValidationRequest, TeacherInput, TeacherPeriod, TimetableRequest  # noqa: F401
from routers.validation import validate_edit  # noqa: F401
from routers.timetables import generate_timetable  # noqa: F401

app = FastAPI(title="SmartSchedule AI API")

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

app.include_router(timetables.router)
app.include_router(validation.router)


@app.api_route("/", methods=["GET", "HEAD"])
async def root():
    return {"message": "SmartSchedule AI API"}


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000)
