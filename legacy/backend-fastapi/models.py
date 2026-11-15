from typing import Dict, List, Optional
from pydantic import BaseModel, Field
from dataclasses import dataclass

class InputWorkload(BaseModel):
    class_name: str
    subject: str
    no_of_periods: int
    group_name: Optional[str] = None


# Pydantic models for API input
class InputTeacher(BaseModel):
    name: str
    subjects_by_class: Dict[str, Dict[str, int]]  # class -> subject -> number of periods
    main_subject: str
    assigned_class: Optional[str] = None
    lab_subjects: Optional[List[str]] = []
    unavailable_slots: Optional[List[List[int]]] = []  # List of [dayIndex, periodIndex]
    workloads: Optional[List[InputWorkload]] = Field(default_factory=list)

# Dataclass models for internal use
@dataclass
class Teacher:
    name: str
    subjects_by_class: Dict[str, Dict[str, int]]  # class -> subject -> periods
    main_subject: str
    assigned_class: Optional[str] = None
    lab_subjects: set = None
    unavailable_slots: List[List[int]] = None
    workloads: List[InputWorkload] = None
    
    def __post_init__(self):
        if self.lab_subjects is None:
            self.lab_subjects = set()
        if self.unavailable_slots is None:
            self.unavailable_slots = []
        if self.workloads is None:
            self.workloads = []

@dataclass
class Timetable:
    data: Dict[str, List[List[Optional[str]]]]  # key: class or teacher -> [day][period]