import sys
sys.path.append(r"D:\SmartSchedule-AI")
from phase1.tools.timetable_pdf_extractor import extract_all_timetables

data = extract_all_timetables()
missing_class = [a for a in data["all_assignments"] if not a["classes"]]
missing_subject = [a for a in data["all_assignments"] if not a["subjects"]]

print(f"Total assignments: {len(data['all_assignments'])}")
print(f"Missing class count: {len(missing_class)}")
for a in missing_class:
    print(f"  {a['teacher']} on {a['day']} P{a['period_index']}: subjects={a['subjects']}, raw={a['raw_evidence']!r}")

print(f"Missing subject count: {len(missing_subject)}")
for a in missing_subject:
    print(f"  {a['teacher']} on {a['day']} P{a['period_index']}: classes={a['classes']}, raw={a['raw_evidence']!r}")

