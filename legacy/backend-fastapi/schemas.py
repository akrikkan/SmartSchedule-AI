"""Pydantic request models (moved unchanged from server.py)."""
from typing import Dict, List, Optional
from pydantic import BaseModel, Field


class TeacherPeriod(BaseModel):
    class_name: str
    subject: str
    noOfPeriods: int
    group_name: Optional[str] = None


class TeacherInput(BaseModel):
    name: str
    subjects: List[str]
    mainSubject: str
    labPeriod: Optional[str] = None
    assigned_class: Optional[str] = None
    periods: List[TeacherPeriod]
    unavailable_slots: Optional[List[List[int]]] = []  # List of [dayIndex, periodIndex]


class TimetableRequest(BaseModel):
    workingDays: int
    periods: int
    classes: List[str]
    subjects: List[str]
    teachers: List[TeacherInput]
    userId: str
    title: Optional[str] = None
    versionName: Optional[str] = "v1"
    parentGroupId: Optional[str] = None
    class_groups: Dict[str, List[str]] = Field(default_factory=dict)


class EditValidationRequest(BaseModel):
    class_timetable: Dict[str, List[List[str]]]
    teacher_timetable: Dict[str, List[List[str]]]
    workingDays: int
    periods: int
    classes: List[str]
    subjects: List[str]
    teachers: List[TeacherInput]
