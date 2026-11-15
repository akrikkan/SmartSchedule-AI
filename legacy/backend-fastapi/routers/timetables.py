"""Timetable routes. /generate is unchanged apart from requiring a signed-in user;
the CRUD routes are now scoped to the authenticated owner."""
import traceback
from datetime import datetime

import pymongo
from bson import ObjectId
from bson.errors import InvalidId
from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.encoders import jsonable_encoder
from pytz import timezone

from auth import AuthUser, get_current_user
from config import settings
from db import get_timetables as timetables_collection
from generator import generate_from_input, TimetableError, validate_workload_assignments
from models import InputTeacher, InputWorkload
from schemas import TimetableRequest

router = APIRouter()


def _now_iso() -> str:
    return datetime.now(timezone(settings.APP_TIMEZONE)).isoformat()


def _oid(value: str) -> ObjectId:
    try:
        return ObjectId(value)
    except (InvalidId, TypeError):
        raise HTTPException(status_code=400, detail="Invalid timetable id.")


def _owned_filter(timetable_id: str, user: AuthUser) -> dict:
    """Owners see their own timetables; admins can act on any. Others get 404 (no existence leak)."""
    flt = {"_id": _oid(timetable_id)}
    if not user.is_admin:
        flt["userId"] = user.id
    return flt


@router.post("/generate", dependencies=[Depends(get_current_user)])
async def generate_timetable(request: TimetableRequest):
    try:
        print(f"Received request: {request}")
        
        input_teachers = []
        for teacher in request.teachers:
            subjects_by_class = {}
            for period in teacher.periods:
                class_name = period.class_name
                subject = period.subject
                no_of_periods = period.noOfPeriods
                if class_name not in subjects_by_class:
                    subjects_by_class[class_name] = {}
                if period.group_name is None:
                    subjects_by_class[class_name][subject] = (
                        subjects_by_class[class_name].get(subject, 0) + no_of_periods
                    )
            
            lab_subjects = []
            if teacher.labPeriod and teacher.labPeriod != "Select Lab Period":
                lab_subjects = [teacher.labPeriod]
            
            input_teacher = InputTeacher(
                name=teacher.name,
                subjects_by_class=subjects_by_class,
                main_subject=teacher.mainSubject,
                assigned_class=teacher.assigned_class if teacher.assigned_class != "Select Class" else None,
                lab_subjects=lab_subjects,
                unavailable_slots=teacher.unavailable_slots or [],
                workloads=[
                    InputWorkload(
                        class_name=period.class_name,
                        subject=period.subject,
                        no_of_periods=period.noOfPeriods,
                        group_name=period.group_name,
                    )
                    for period in teacher.periods
                ],
            )
            input_teachers.append(input_teacher)
        
        print(f"Converted input teachers: {input_teachers}")

        workload_errors = validate_workload_assignments(
            input_teachers, request.classes, request.class_groups
        )
        if workload_errors:
            raise TimetableError(
                message="[Error] Workload validation failed:\n" + "\n".join(
                    f"  - {error['message']}" for error in workload_errors
                ),
                error_type="INPUT_VALIDATION_FAILED",
                details={"constraint_errors": workload_errors},
            )
        
        class_timetable, teacher_timetable = generate_from_input(
            input_teachers, 
            request.classes, 
            request.workingDays,
            request.periods,
            request.class_groups,
        )

        if not class_timetable.data:
            return {
                "message": "❌ Timetable generation failed. No feasible solution found.",
                "class_timetable": {},
                "teacher_timetable": {},
                "status": "INFEASIBLE",
                "error_type": "UNKNOWN",
                "error_details": {}
            }

        return {
            "class_timetable": class_timetable.data,
            "teacher_timetable": teacher_timetable.data,
            "message": "✅ Timetable generated successfully",
            "status": "FEASIBLE",
            "userId": request.userId,
            "title": request.title,
            "versionName": request.versionName or "v1",
            "parentGroupId": request.parentGroupId,
            "teacherData": request.teachers,
            "classes": request.classes,
            "subjects": request.subjects,
            "workingDays": request.workingDays,
            "periods": request.periods,
            "class_groups": request.class_groups,
        }

    except TimetableError as te:
        # Handle custom timetable errors with detailed information
        print(f"Timetable generation error: {te.message}")
        print(f"Error type: {te.error_type}")
        print(f"Error details: {te.details}")
        
        return {
            "message": te.message,
            "class_timetable": {},
            "teacher_timetable": {},
            "status": "ERROR",
            "error_type": te.error_type,
            "error_details": te.details
        }
    
    except ValueError as ve:
        # Handle other value errors
        error_message = str(ve)
        print(f"Value error: {error_message}")
        
        return {
            "message": f"❌ Input validation failed: {error_message}",
            "class_timetable": {},
            "teacher_timetable": {},
            "status": "ERROR",
            "error_type": "VALUE_ERROR",
            "error_details": {"original_error": error_message}
        }
    
    except Exception as e:
        # Handle any other unexpected errors
        error_message = str(e)
        print(f"Unexpected error generating timetable: {error_message}")
        print(traceback.format_exc())
        
        return {
            "message": f"❌ Timetable generation failed due to unexpected error: {error_message}",
            "class_timetable": {},
            "teacher_timetable": {},
            "status": "ERROR",
            "error_type": "UNEXPECTED_ERROR",
            "error_details": {
                "original_error": error_message,
                "traceback": traceback.format_exc()
            }
        }


@router.post("/add")
async def add_timetable(request: Request, user: AuthUser = Depends(get_current_user)):
    data = await request.json()
    if not isinstance(data, dict):
        raise HTTPException(status_code=422, detail="Body must be a JSON object.")
    data.pop("_id", None)
    data["userId"] = user.id  # never trust a client-supplied owner
    data["createdAt"] = _now_iso()
    collection = timetables_collection()
    result = collection.insert_one(data)
    inserted_doc = collection.find_one({"_id": result.inserted_id})
    inserted_doc["_id"] = str(inserted_doc["_id"])
    return jsonable_encoder(inserted_doc)


@router.get("/get-timetables/{user_id}")
def get_timetables(user_id: str, user: AuthUser = Depends(get_current_user)):
    if user_id != user.id and not user.is_admin:
        raise HTTPException(status_code=403, detail="You can only list your own timetables.")
    data = []
    for doc in timetables_collection().find({"userId": user_id}).sort("createdAt", pymongo.DESCENDING):
        doc["_id"] = str(doc["_id"])
        if isinstance(doc.get("createdAt"), datetime):
            doc["createdAt"] = doc["createdAt"].isoformat()
        data.append(doc)
    return data


@router.get("/get-timetable/{timetable_id}")
def get_timetable(timetable_id: str, user: AuthUser = Depends(get_current_user)):
    """Load one timetable without exposing records owned by another user."""
    doc = timetables_collection().find_one(_owned_filter(timetable_id, user))
    if doc is None:
        raise HTTPException(status_code=404, detail="Timetable not found.")
    doc["_id"] = str(doc["_id"])
    if isinstance(doc.get("createdAt"), datetime):
        doc["createdAt"] = doc["createdAt"].isoformat()
    return jsonable_encoder(doc)


@router.put("/update-timetable/{timetable_id}")
async def update_timetable(timetable_id: str, request: Request, user: AuthUser = Depends(get_current_user)):
    data = await request.json()
    missing = [k for k in ("class_timetable", "teacher_timetable", "teacherData") if k not in data]
    if missing:
        raise HTTPException(status_code=422, detail=f"Missing required fields: {', '.join(missing)}")

    update_fields = {
        "class_timetable": data["class_timetable"],
        "teacher_timetable": data["teacher_timetable"],
        "createdAt": _now_iso(),
        "teacherData": data["teacherData"],
    }
    for optional in ("versionName", "parentGroupId", "title"):
        if optional in data:
            update_fields[optional] = data[optional]

    updated_doc = timetables_collection().find_one_and_update(
        _owned_filter(timetable_id, user),
        {"$set": update_fields},
        return_document=pymongo.ReturnDocument.AFTER,
    )
    if updated_doc is None:
        raise HTTPException(status_code=404, detail="Timetable not found.")
    updated_doc["_id"] = str(updated_doc["_id"])
    return jsonable_encoder(updated_doc)


@router.delete("/delete-timetable/{timetable_id}")
async def delete_timetable(timetable_id: str, user: AuthUser = Depends(get_current_user)):
    result = timetables_collection().delete_one(_owned_filter(timetable_id, user))
    if result.deleted_count == 1:
        return {"message": "Deleted"}
    raise HTTPException(status_code=404, detail="Timetable not found.")
