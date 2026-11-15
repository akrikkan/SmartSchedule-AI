"""Map content objects to actual stream objects in the PDF.

The PDF has /Contents [28 0 R] but the stream obj might be at a different number.
This probe finds all stream objects, their filters, and approximate content type.
"""
import re
import zlib
from pathlib import Path

PDF_PATH = Path(__file__).parents[1] / "source" / "original-weekly-teacher-timetable-2026-05-14.pdf"

def decompress(data):
    try:
        return zlib.decompress(data)
    except Exception:
        return zlib.decompress(data, -15)

raw = PDF_PATH.read_bytes()

# Find ALL objects including those with streams
# Note: some PDFs use object streams (compressed object streams)
# Let's first list every object number present

all_obj_starts = {}
for m in re.finditer(rb"(\d+)\s+\d+\s+obj", raw):
    num = int(m.group(1))
    all_obj_starts[num] = m.start()

print("All object numbers found:", sorted(all_obj_starts.keys()))

# Find stream objects
stream_pattern = re.compile(
    rb"(\d+)\s+\d+\s+obj\s*(.*?)\s*stream\r?\n(.*?)\r?\nendstream",
    re.DOTALL
)

stream_objs = {}
for m in stream_pattern.finditer(raw):
    num = int(m.group(1))
    stream_objs[num] = (m.group(2), m.group(3))

print("Stream object numbers:", sorted(stream_objs.keys()))

# Check if obj 28 is actually in the file (not as a stream)
raw_text = raw.decode("latin-1", errors="replace")
for n in [27, 28, 29, 30, 31, 32]:
    pattern = rf"\b{n}\s+\d+\s+obj\b"
    matches = re.findall(pattern, raw_text)
    print(f"Object {n} occurrences: {matches}")

# Check the page objects
print("\n=== Page objects ===")
for m in re.finditer(r"(\d+)\s+\d+\s+obj\s*<<[^<]*?/Type\s*/Page", raw_text):
    page_obj_num = m.group(1)
    # Find full object
    obj_m = re.search(rf"{page_obj_num}\s+\d+\s+obj\s*(<<.*?>>)\s*endobj", raw_text, re.DOTALL)
    if obj_m:
        print(f"Page obj {page_obj_num}:")
        print(f"  {obj_m.group(1)[:400]}")
        print()

# Check resources objects
print("\n=== Resource/content stream mapping ===")
for n in sorted(stream_objs.keys()):
    header, stream_data = stream_objs[n]
    hdr_text = header.decode("latin-1", errors="replace")
    
    # Identify content streams (high printable after decompression)
    filters_m = re.search(rb"/Filter\s*(/\w+|\[.*?\])", header)
    filters = []
    if filters_m:
        fl = filters_m.group(1).decode("latin-1")
        if "FlateDecode" in fl:
            filters = ["FlateDecode"]
    
    data = stream_data
    for fl in filters:
        if "FlateDecode" in fl:
            try:
                data = decompress(stream_data)
                break
            except Exception:
                pass
    
    decoded = data.decode("latin-1", errors="replace")
    has_bt = "BT" in decoded and ("TJ" in decoded or "Tj" in decoded)
    has_cmap = "begincmap" in decoded
    subtype_m = re.search(rb"/Subtype\s*(/\w+)", header)
    subtype = subtype_m.group(1).decode() if subtype_m else None
    
    print(f"Obj {n:3d}: len={len(data):7d}  subtype={subtype:15s}  has_BT={has_bt}  has_cmap={has_cmap}")
    if has_bt and not has_cmap:
        # Print first BT block
        bt_m = re.search(r"BT\s*(.*?)\s*ET", decoded, re.DOTALL)
        if bt_m:
            print(f"         First BT block: {bt_m.group(1)[:200]}")

