"""Read the companion xlsx file extracted alongside the PDF.

The file 'original-weekly-teacher-timetable-2026-05-14.pdf.xlsx' is likely
the actual extracted timetable data. We read it as a zip/xlsx and dump all
worksheets.
"""

import re
import zlib
from pathlib import Path
from zipfile import ZipFile
from xml.etree import ElementTree

XLSX_PATH = Path(__file__).parents[1] / "source" / "original-weekly-teacher-timetable-2026-05-14.pdf.xlsx"


def read_xlsx_fully(path: Path) -> dict[str, list[list[str]]]:
    """Read all worksheets from an xlsx file. Returns {sheet_name: [[row_values]]}."""
    result = {}
    
    with ZipFile(path) as zf:
        # List all files
        print("Files in xlsx:")
        for name in zf.namelist():
            info = zf.getinfo(name)
            print(f"  {name:60s} {info.file_size:>8d} bytes")
        
        # Read workbook.xml to get sheet names and rIds
        wb_xml = zf.read("xl/workbook.xml")
        wb_root = ElementTree.fromstring(wb_xml)
        ns_main = "http://schemas.openxmlformats.org/spreadsheetml/2006/main"
        ns_r = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
        
        sheets_el = wb_root.find(f"{{{ns_main}}}sheets")
        sheet_infos = []
        if sheets_el is not None:
            for sh in sheets_el:
                name = sh.get("name", "")
                rid = sh.get(f"{{{ns_r}}}id", "")
                sheet_infos.append((name, rid))
        
        print(f"\nWorksheets: {[s[0] for s in sheet_infos]}")
        
        # Read relationships
        rel_path = "xl/_rels/workbook.xml.rels"
        rel_xml = zf.read(rel_path)
        rel_root = ElementTree.fromstring(rel_xml)
        rel_ns = "http://schemas.openxmlformats.org/package/2006/relationships"
        rid_to_target = {}
        for rel in rel_root:
            rid_to_target[rel.get("Id", "")] = rel.get("Target", "")
        
        # Read shared strings if present
        shared_strings: list[str] = []
        if "xl/sharedStrings.xml" in zf.namelist():
            ss_xml = zf.read("xl/sharedStrings.xml")
            ss_root = ElementTree.fromstring(ss_xml)
            for si in ss_root.findall(f".//{{{ns_main}}}si"):
                # Collect all 't' text nodes
                texts = [t.text or "" for t in si.findall(f".//{{{ns_main}}}t")]
                shared_strings.append("".join(texts))
            print(f"Shared strings: {len(shared_strings)}")
        
        # Parse each sheet
        for sheet_name, rid in sheet_infos:
            target = rid_to_target.get(rid, "")
            if not target.startswith("worksheets/"):
                target = "worksheets/" + target.split("/")[-1]
            
            sheet_path = f"xl/{target}"
            if sheet_path not in zf.namelist():
                # Try without xl/ prefix if target was absolute
                sheet_path = target
            
            if sheet_path not in zf.namelist():
                print(f"\nSheet '{sheet_name}': file '{sheet_path}' not found")
                continue
            
            sh_xml = zf.read(sheet_path)
            sh_root = ElementTree.fromstring(sh_xml)
            
            rows_data = []
            for row_el in sh_root.findall(f".//{{{ns_main}}}row"):
                row_num = int(row_el.get("r", 0))
                row_values = {}
                for cell_el in row_el.findall(f"{{{ns_main}}}c"):
                    ref = cell_el.get("r", "")
                    t = cell_el.get("t", "")  # cell type
                    v_el = cell_el.find(f"{{{ns_main}}}v")
                    is_el = cell_el.find(f".//{{{ns_main}}}t")
                    
                    value = ""
                    if t == "s" and v_el is not None:
                        # Shared string
                        idx = int(v_el.text)
                        value = shared_strings[idx] if idx < len(shared_strings) else f"[ss:{idx}]"
                    elif t == "inlineStr" and is_el is not None:
                        value = is_el.text or ""
                    elif v_el is not None:
                        value = v_el.text or ""
                    
                    # Extract column letter
                    col_match = re.match(r"([A-Z]+)", ref)
                    if col_match:
                        col_letter = col_match.group(1)
                        row_values[col_letter] = value
                
                rows_data.append((row_num, row_values))
            
            result[sheet_name] = rows_data
            
            # Print sheet summary
            print(f"\n=== Sheet: '{sheet_name}' ({len(rows_data)} rows) ===")
            for row_num, row_vals in rows_data[:30]:
                vals_str = " | ".join(f"{k}={v!r}" for k, v in sorted(row_vals.items()))
                print(f"  Row {row_num:3d}: {vals_str}")
            if len(rows_data) > 30:
                print(f"  ... and {len(rows_data) - 30} more rows")
    
    return result


if __name__ == "__main__":
    print(f"Reading: {XLSX_PATH}")
    data = read_xlsx_fully(XLSX_PATH)
    print(f"\nTotal sheets: {len(data)}")

