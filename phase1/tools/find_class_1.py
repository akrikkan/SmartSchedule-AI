import sys
sys.path.append(r"D:\SmartSchedule-AI")
from phase1.tools.timetable_pdf_extractor import extract_all_timetables

data = extract_all_timetables()
for a in data["all_assignments"]:
    if "1" in a["classes"]:
        print(f"{a['teacher']} on {a['day']} P{a['period_index']}: classes={a['classes']}, subjects={a['subjects']}, evidence={a['raw_evidence']!r}")

