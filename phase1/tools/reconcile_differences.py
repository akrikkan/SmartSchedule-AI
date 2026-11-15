import json
from collections import defaultdict
from pathlib import Path
from zipfile import ZipFile
from xml.etree import ElementTree
import re
import sys

sys.path.append(r"D:\SmartSchedule-AI")
from phase1.tools.timetable_pdf_extractor import extract_all_timetables, WORKLOAD_XLSX_PATH

def load_workload_workbook(path: Path) -> dict:
    with ZipFile(path) as zf:
        shared_strings = []
        if "xl/sharedStrings.xml" in zf.namelist():
            ss_root = ElementTree.fromstring(zf.read("xl/sharedStrings.xml"))
            ns = "http://schemas.openxmlformats.org/spreadsheetml/2006/main"
            for si in ss_root.findall(f".//{{{ns}}}si"):
                texts = [t.text or "" for t in si.findall(f".//{{{ns}}}t")]
                shared_strings.append("".join(texts))

        wb_root = ElementTree.fromstring(zf.read("xl/workbook.xml"))
        rel_root = ElementTree.fromstring(zf.read("xl/_rels/workbook.xml.rels"))
        rid_to_target = {r.get("Id"): r.get("Target") for r in rel_root}
        ns_main = "http://schemas.openxmlformats.org/spreadsheetml/2006/main"
        ns_r = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"

        sheets = {}
        for s in wb_root.find(f"{{{ns_main}}}sheets"):
            name = s.get("name")
            target = rid_to_target[s.get(f"{{{ns_r}}}id")].split("/")[-1]
            sheets[name] = f"xl/worksheets/{target}"

        def read_rows(sheet_name):
            xml_data = zf.read(sheets[sheet_name])
            root = ElementTree.fromstring(xml_data)
            rows = []
            for r in root.findall(f".//{{{ns_main}}}row"):
                vals = {}
                for c in r.findall(f"{{{ns_main}}}c"):
                    ref = c.get("r", "")
                    col = re.match(r"([A-Z]+)", ref).group(1)
                    t = c.get("t", "")
                    v = c.find(f"{{{ns_main}}}v")
                    is_t = c.find(f".//{{{ns_main}}}t")
                    val = ""
                    if t == "s" and v is not None:
                        val = shared_strings[int(v.text)]
                    elif t == "inlineStr" and is_t is not None:
                        val = is_t.text or ""
                    elif v is not None:
                        val = v.text or ""
                    vals[col] = val
                rows.append(vals)
            return rows

        classes = [r["A"] for r in read_rows("Classes")[1:] if "A" in r]
        teachers = [r["A"] for r in read_rows("Teachers")[1:] if "A" in r]
        workloads = []
        for r in read_rows("Workloads")[1:]:
            if "A" in r and "B" in r and "C" in r and "D" in r:
                workloads.append({
                    "teacher": r["A"],
                    "class": r["B"],
                    "subject": r["C"],
                    "periods": int(r["D"]) if r["D"].isdigit() else 0,
                })

        return {
            "classes": classes,
            "teachers": teachers,
            "workloads": workloads,
        }

def analyze_differences():
    pdf_data = extract_all_timetables()
    xlsx_data = load_workload_workbook(WORKLOAD_XLSX_PATH)

    # 1. Total requested periods in Excel Workloads
    total_xlsx_periods = sum(w["periods"] for w in xlsx_data["workloads"])
    print(f"Total XLSX workload rows: {len(xlsx_data['workloads'])}")
    print(f"Total XLSX requested periods: {total_xlsx_periods}")
    print(f"Total PDF assigned periods: {len(pdf_data['all_assignments'])}")
    print(f"Difference: {len(pdf_data['all_assignments']) - total_xlsx_periods} periods")

    # 2. Check classes missing from XLSX workloads
    xlsx_classes_with_workload = set(w["class"] for w in xlsx_data["workloads"])
    all_xlsx_classes = set(xlsx_data["classes"])
    empty_xlsx_classes = all_xlsx_classes - xlsx_classes_with_workload
    print(f"\nClasses configured in XLSX with 0 workload rows: {empty_xlsx_classes}")

    # Check how many PDF lessons belong to these classes
    lessons_in_empty_classes = defaultdict(int)
    for a in pdf_data["all_assignments"]:
        for c in a["classes"]:
            if c in empty_xlsx_classes:
                lessons_in_empty_classes[c] += 1
    print("PDF lessons taught to classes that had 0 workload rows in Excel:")
    total_empty_class_lessons = 0
    for c, count in sorted(lessons_in_empty_classes.items()):
        print(f"  {c}: {count} lessons")
        total_empty_class_lessons += count
    print(f"Total lessons in previously empty classes: {total_empty_class_lessons}")

    # 3. Check MRS.V.NIROJA
    niroja_pdf_lessons = sum(1 for a in pdf_data["all_assignments"] if a["teacher"] == "MRS.V.NIROJA")
    niroja_xlsx_periods = sum(w["periods"] for w in xlsx_data["workloads"] if w["teacher"] == "MRS.V.NIROJA")
    print(f"\nMRS.V.NIROJA: XLSX={niroja_xlsx_periods}, PDF={niroja_pdf_lessons}")

    # 4. Check breakdown per teacher
    xlsx_per_teacher = defaultdict(int)
    for w in xlsx_data["workloads"]:
        xlsx_per_teacher[w["teacher"]] += w["periods"]

    pdf_per_teacher = {t["teacher_name"]: t["occupied_periods"] for t in pdf_data["teachers"]}
    
    print("\nDetailed Teacher Variance:")
    print(f"{'Teacher':<25} | {'XLSX':>5} | {'PDF':>5} | {'Diff':>5} | Explanation")
    print("-" * 75)
    for t in sorted(pdf_per_teacher.keys()):
        x = xlsx_per_teacher[t]
        p = pdf_per_teacher[t]
        diff = p - x
        # Find which classes teacher teaches in PDF vs XLSX
        p_classes = set(c for a in pdf_data["all_assignments"] if a["teacher"] == t for c in a["classes"])
        x_classes = set(w["class"] for w in xlsx_data["workloads"] if w["teacher"] == t)
        extra_c = p_classes - x_classes
        explanation = f"+{diff} (teaches in {extra_c})" if extra_c else (f"{diff:+d}" if diff != 0 else "Exact")
        print(f"{t:<25} | {x:>5} | {p:>5} | {diff:>+5} | {explanation}")

if __name__ == "__main__":
    analyze_differences()
