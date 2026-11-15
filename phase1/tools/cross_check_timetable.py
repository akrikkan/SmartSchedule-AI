"""Cross-check Phase 1D PDF Timetable Extraction with Phase 1B Workload Data.

Compares:
  1. Teacher names in PDF vs Teachers in Workload XLSX
  2. Period counts per teacher (PDF occupied vs XLSX requested)
  3. Class coverage
  4. Parallel/Group lessons
  5. Unresolved teachers (e.g. Sinhala Teacher)
"""

from pathlib import Path
import json
from collections import defaultdict
from xml.etree import ElementTree
from zipfile import ZipFile
import re

from timetable_pdf_extractor import extract_all_timetables, WORKLOAD_XLSX_PATH

def load_workload_workbook(path: Path) -> dict:
    with ZipFile(path) as zf:
        # Shared strings
        shared_strings = []
        if "xl/sharedStrings.xml" in zf.namelist():
            ss_root = ElementTree.fromstring(zf.read("xl/sharedStrings.xml"))
            ns = "http://schemas.openxmlformats.org/spreadsheetml/2006/main"
            for si in ss_root.findall(f".//{{{ns}}}si"):
                texts = [t.text or "" for t in si.findall(f".//{{{ns}}}t")]
                shared_strings.append("".join(texts))

        # Sheet targets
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

def run_cross_check():
    pdf_data = extract_all_timetables()
    xlsx_data = load_workload_workbook(WORKLOAD_XLSX_PATH)

    pdf_teachers = {t["teacher_name"]: t for t in pdf_data["teachers"]}
    xlsx_teachers = set(xlsx_data["teachers"])

    print("=== 1. TEACHER ROSTER COMPARISON ===")
    print(f"Teachers in PDF: {len(pdf_teachers)}")
    print(f"Teachers in XLSX: {len(xlsx_teachers)}")
    
    missing_in_pdf = xlsx_teachers - set(pdf_teachers.keys())
    extra_in_pdf = set(pdf_teachers.keys()) - xlsx_teachers

    print(f"Missing in PDF: {missing_in_pdf}")
    print(f"Extra in PDF: {extra_in_pdf}")
    assert len(missing_in_pdf) == 0, "Some XLSX teachers not in PDF!"
    assert len(extra_in_pdf) == 0, "Some PDF teachers not in XLSX!"
    print("Exact 1-to-1 teacher match between PDF and XLSX!")

    print("\n=== 2. WORKLOAD PERIOD COMPARISON ===")
    # Calculate requested periods per teacher in XLSX
    xlsx_periods_per_teacher = defaultdict(int)
    for w in xlsx_data["workloads"]:
        xlsx_periods_per_teacher[w["teacher"]] += w["periods"]

    print(f"{'Teacher Name':<25} | {'PDF Occupied':>12} | {'XLSX Workload':>13} | {'Free Slots':>10}")
    print("-" * 68)
    for t_name in sorted(pdf_teachers.keys()):
        pdf_occ = pdf_teachers[t_name]["occupied_periods"]
        xlsx_req = xlsx_periods_per_teacher[t_name]
        pdf_free = pdf_teachers[t_name]["free_periods"]
        print(f"{t_name:<25} | {pdf_occ:>12} | {xlsx_req:>13} | {pdf_free:>10}")

    print("\n=== 3. UNRESOLVED PLACEHOLDER VERIFICATION ===")
    if "Sinhala Teacher" in pdf_teachers:
        st = pdf_teachers["Sinhala Teacher"]
        print(f"Sinhala Teacher verified on Page {st['source_page']}, {st['source_quadrant']}:")
        print(f"  Occupied periods: {st['occupied_periods']}, Free periods: {st['free_periods']}")
        print(f"  XLSX requested: {xlsx_periods_per_teacher['Sinhala Teacher']}")

    print("\n=== 4. FREE CLASSES IN XLSX (12Commerce, 13Commerce, 13 Years) ===")
    # Check what classes appear in the PDF assignments
    classes_in_pdf = set()
    for a in pdf_data["all_assignments"]:
        classes_in_pdf.update(a["classes"])
    print("Classes found in PDF assignments:", sorted(classes_in_pdf))
    for c in ["12Commerce", "13Commerce", "13 Years"]:
        count = sum(1 for a in pdf_data["all_assignments"] if c in a["classes"])
        print(f"  Class '{c}' in PDF: appears in {count} teacher lessons")

if __name__ == "__main__":
    run_cross_check()

