"""Edit-validation route (logic moved unchanged from server.py; now requires sign-in)."""
from collections import defaultdict
import re

from fastapi import APIRouter, Depends

from auth import get_current_user
from schemas import EditValidationRequest

router = APIRouter()


def _assignments(entry):
    """Parse legacy and grouped multi-assignment cells without losing metadata."""
    if not entry or entry == "Free":
        return []
    result = []
    for raw in entry.split("||"):
        match = re.match(r"^(.*?)\s*(?:\[([^\]]+)\])?\(([^()]*)\)$", raw.strip())
        if match and match.group(1).strip() and match.group(3).strip():
            result.append({
                "subject": match.group(1).strip(),
                "group": match.group(2).strip() if match.group(2) else None,
                "teacher": match.group(3).strip(),
            })
    return result


@router.post("/validate-edit", dependencies=[Depends(get_current_user)])
async def validate_edit(request: EditValidationRequest):
    errors = []
    warnings = []
    
    class_tt = request.class_timetable
    teacher_tt = request.teacher_timetable
    working_days = request.workingDays
    periods_per_day = request.periods
    classes = request.classes
    teachers_input = request.teachers
    
    # 1. Map teachers to their lab subjects, class teacher assignments, and availability slots
    teacher_labs = {}
    class_teachers = {}  # class -> (teacher_name, main_subject)
    teacher_unavailability = {} # teacher_name -> list of [d, p]
    
    for t in teachers_input:
        lab_subjects = []
        if t.labPeriod and t.labPeriod != "Select Lab Period":
            lab_subjects = [t.labPeriod]
        teacher_labs[t.name] = lab_subjects
        
        if t.assigned_class and t.assigned_class != "Select Class":
            class_teachers[t.assigned_class] = (t.name, t.mainSubject)
            
        teacher_unavailability[t.name] = t.unavailable_slots or []
            
    # 2. Check for teacher unavailability slots (NEW)
    for d in range(working_days):
        for p in range(periods_per_day):
            for cls in classes:
                if cls not in class_tt:
                    continue
                if d >= len(class_tt[cls]) or p >= len(class_tt[cls][d]):
                    continue
                entry = class_tt[cls][d][p]
                for assignment in _assignments(entry):
                        tname = assignment["teacher"]
                        if tname in teacher_unavailability:
                            slots = teacher_unavailability[tname]
                            if [d, p] in slots:
                                day_names = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]
                                day_str = day_names[d] if d < len(day_names) else f"Day {d+1}"
                                errors.append(
                                    f"Teacher '{tname}' is scheduled in Class {cls} on {day_str}, Period {p+1}, "
                                    f"but is marked as unavailable during this slot."
                                )

    # 3. Check for teacher double-booking (double allocation in the same period)
    for d in range(working_days):
        for p in range(periods_per_day):
            teacher_slots = defaultdict(list)  # teacher_name -> list of classes
            for cls in classes:
                if cls not in class_tt:
                    continue
                if d >= len(class_tt[cls]) or p >= len(class_tt[cls][d]):
                    continue
                
                entry = class_tt[cls][d][p]
                for assignment in _assignments(entry):
                        teacher_slots[assignment["teacher"]].append(cls)
            
            for tname, classes_assigned in teacher_slots.items():
                if len(classes_assigned) > 1:
                    errors.append(
                        f"Teacher '{tname}' is double-booked on Day {d+1}, Period {p+1} "
                        f"for classes: {', '.join(classes_assigned)}."
                    )
                    
    # 4. Check for Daily Subject Cap (max 2 periods of a subject per day in a class)
    for cls in classes:
        if cls not in class_tt:
            continue
        for d in range(working_days):
            if d >= len(class_tt[cls]):
                continue
            subject_counts = defaultdict(int)
            for p in range(periods_per_day):
                if p >= len(class_tt[cls][d]):
                    continue
                entry = class_tt[cls][d][p]
                for assignment in _assignments(entry):
                        subject_counts[assignment["subject"]] += 1
                        
            for subject, count in subject_counts.items():
                if count > 2:
                    errors.append(
                        f"Class {cls} has {count} periods of '{subject}' on Day {d+1}. "
                        f"Maximum allowed is 2 periods per day."
                    )
                    
    # 5. Check for Lab consecutive block integrity
    for cls in classes:
        if cls not in class_tt:
            continue
        for d in range(working_days):
            if d >= len(class_tt[cls]):
                continue
            
            for p in range(periods_per_day):
                if p >= len(class_tt[cls][d]):
                    continue
                entry = class_tt[cls][d][p]
                for assignment in _assignments(entry):
                    subject = assignment["subject"]
                    tname = assignment["teacher"]
                    
                    if tname in teacher_labs and subject in teacher_labs[tname]:
                        has_prev = (p > 0 and any(a["subject"] == subject and a["teacher"] == tname for a in _assignments(class_tt[cls][d][p-1])))
                        has_next = (p < periods_per_day - 1 and p + 1 < len(class_tt[cls][d]) and any(a["subject"] == subject and a["teacher"] == tname for a in _assignments(class_tt[cls][d][p+1])))
                        
                        if not (has_prev or has_next):
                            errors.append(
                                f"Lab subject '{subject}' (Teacher: {tname}) in Class {cls} on Day {d+1}, "
                                f"Period {p+1} must be scheduled consecutively in a double period block."
                            )

    # 6. Check for Lab room double-booking (NEW)
    for d in range(working_days):
        for p in range(periods_per_day):
            lab_occupations = defaultdict(list)
            for cls in classes:
                if cls not in class_tt:
                    continue
                if d >= len(class_tt[cls]) or p >= len(class_tt[cls][d]):
                    continue
                entry = class_tt[cls][d][p]
                for assignment in _assignments(entry):
                    subject = assignment["subject"]
                    tname = assignment["teacher"]
                    
                    if tname in teacher_labs and subject in teacher_labs[tname]:
                        lab_occupations[subject].append(cls)
            
            for lab_sub, classes_occupying in lab_occupations.items():
                if len(classes_occupying) > 1:
                    day_names = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]
                    day_str = day_names[d] if d < len(day_names) else f"Day {d+1}"
                    errors.append(
                        f"Specialized Lab Room for '{lab_sub}' is double-booked on {day_str}, Period {p+1} "
                        f"by classes: {', '.join(classes_occupying)}."
                    )
                            
    # 7. Class Teacher Main Subject First Period Warning (Soft Constraint)
    for cls, (tname, main_subject) in class_teachers.items():
        if cls not in class_tt:
            continue
        
        first_period_assignments = 0
        total_main_subject_periods = 0
        
        for d in range(working_days):
            if d >= len(class_tt[cls]):
                continue
            
            for p in range(periods_per_day):
                if p >= len(class_tt[cls][d]):
                    continue
                entry = class_tt[cls][d][p]
                for assignment in _assignments(entry):
                    subject = assignment["subject"]
                    teacher = assignment["teacher"]
                    if subject == main_subject and teacher == tname:
                        total_main_subject_periods += 1
                        
            if len(class_tt[cls][d]) > 0:
                first_entry = class_tt[cls][d][0]
                if first_entry and first_entry != "Free" and "(" in first_entry and ")" in first_entry:
                    subject = first_entry.split("(")[0]
                    teacher = first_entry.split("(")[1].split(")")[0]
                    if subject == main_subject and teacher == tname:
                        first_period_assignments += 1
                        
        expected_first_periods = min(working_days, total_main_subject_periods)
        if first_period_assignments < expected_first_periods:
            warnings.append(
                f"Class teacher '{tname}' (Main Subject: '{main_subject}') has {first_period_assignments} "
                f"first periods assigned instead of the recommended {expected_first_periods} for Class {cls}."
            )
            
    return {
        "valid": len(errors) == 0,
        "errors": errors,
        "warnings": warnings
    }
