"""Check internal consistency of extracted timetable assignments.

1. Teacher conflict check: Does any teacher have conflicting assignments in the same (day, period)?
2. Class conflict check: In class timetable projection, does any class have conflicting assignments?
3. Group lesson check: Identify all parallel/bucket group assignments.
"""

from timetable_pdf_extractor import extract_all_timetables
from collections import defaultdict

data = extract_all_timetables()
assignments = data["all_assignments"]

print("=== 1. TEACHER CONFLICT CHECK ===")
# Check if a teacher has >1 assignment in the same day & period
teacher_day_period = defaultdict(list)
for a in assignments:
    teacher_day_period[(a["teacher"], a["day"], a["period_index"])].append(a)

conflicts = []
for (t, d, p), items in teacher_day_period.items():
    if len(items) > 1:
        conflicts.append((t, d, p, items))

print(f"Teacher conflicts (same teacher, same slot): {len(conflicts)}")
for t, d, p, items in conflicts[:5]:
    print(f"  {t} on {d} P{p}: {len(items)} items: {[i['classes'] for i in items]}")

print("\n=== 2. CLASS PROJECTION & OCCUPANCY ===")
class_day_period = defaultdict(list)
for a in assignments:
    for c in a["classes"]:
        class_day_period[(c, a["day"], a["period_index"])].append({
            "teacher": a["teacher"],
            "subject": a["subjects"],
            "raw": a["raw_evidence"],
        })

print(f"Total class-day-period lesson entries: {sum(len(v) for v in class_day_period.values())}")
unique_class_slots = len(class_day_period)
print(f"Unique (class, day, period) slots with lessons: {unique_class_slots}")

# Check class parallel/multi-teacher lessons
parallel_class_slots = {k: v for k, v in class_day_period.items() if len(v) > 1}
print(f"Class slots with simultaneous parallel teachers (e.g. bucket subjects): {len(parallel_class_slots)}")
for (c, d, p), entries in list(parallel_class_slots.items())[:8]:
    teachers = [e["teacher"] for e in entries]
    subjects = [e["subject"] for e in entries]
    print(f"  Class {c} on {d} P{p}: {len(entries)} teachers -> {teachers} ({subjects})")

print("\n=== 3. GROUP / BUCKET SUBJECT LESSONS ===")
group_lessons = [a for a in assignments if a["is_group_or_parallel"]]
print(f"Total group/parallel assignments: {len(group_lessons)}")
print("Sample group lessons:")
for g in group_lessons[:5]:
    print(f"  {g['teacher']} on {g['day']} {g['period_label']}: classes={g['classes']}, subjects={g['subjects']}")

