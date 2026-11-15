"""Extended PDF probe: inspect stream headers/filters and decompress content.

Reads the PDF binary structure to understand the encoding in use.
Read-only: file opened with 'rb'.
"""

import re
import zlib
from pathlib import Path

PDF_PATH = Path(__file__).parents[1] / "source" / "original-weekly-teacher-timetable-2026-05-14.pdf"

def probe(path: Path) -> None:
    raw = path.read_bytes()
    
    # Find all indirect objects with streams
    obj_pattern = re.compile(
        rb"(\d+)\s+\d+\s+obj\s*(.*?)\s*stream\r?\n(.*?)\r?\nendstream",
        re.DOTALL
    )
    
    objects = []
    for m in obj_pattern.finditer(raw):
        obj_num = int(m.group(1))
        header_raw = m.group(2)
        stream_data = m.group(3)
        
        # Parse key dict entries
        filters = re.findall(rb"/Filter\s*(/\w+|\[.*?\])", header_raw)
        length_m = re.search(rb"/Length\s+(\d+)", header_raw)
        length = int(length_m.group(1)) if length_m else None
        subtype_m = re.search(rb"/Subtype\s*(/\w+)", header_raw)
        subtype = subtype_m.group(1).decode() if subtype_m else None
        
        objects.append({
            "num": obj_num,
            "filters": [f.decode() for f in filters],
            "length": length,
            "subtype": subtype,
            "stream_data": stream_data,
        })
    
    print(f"Found {len(objects)} stream objects")
    print()
    
    all_text_tokens = []
    
    for obj in objects:
        print(f"Object {obj['num']:3d}: filters={obj['filters']} subtype={obj['subtype']} length={obj['length']}")
        
        data = obj["stream_data"]
        
        # Attempt decompression
        for fl in obj["filters"]:
            if "FlateDecode" in fl or "Flate" in fl:
                try:
                    data = zlib.decompress(data)
                    print(f"           -> FlateDecode OK, {len(data)} bytes")
                except Exception as e:
                    try:
                        data = zlib.decompress(data, -15)
                        print(f"           -> FlateDecode (raw) OK, {len(data)} bytes")
                    except Exception as e2:
                        print(f"           -> FlateDecode FAILED: {e} / {e2}")
                        break
            elif "ASCII85Decode" in fl:
                print(f"           -> ASCII85Decode (not auto-decoded)")
        
        # Try to find text
        text_decoded = data.decode("latin-1", errors="replace")
        
        # BT...ET extraction
        bt_blocks = re.findall(r"BT(.*?)ET", text_decoded, re.DOTALL)
        tokens = []
        for block in bt_blocks:
            # Tj strings
            for t in re.finditer(r"\(((?:[^\\)]|\\.)*)\)\s*Tj", block):
                tokens.append(t.group(1))
            # TJ arrays
            for t in re.finditer(r"\[([^\]]*)\]\s*TJ", block):
                for sub in re.finditer(r"\(((?:[^\\)]|\\.)*)\)", t.group(1)):
                    tokens.append(sub.group(1))
        
        if tokens:
            print(f"           -> {len(tokens)} text tokens extracted")
            print(f"           Sample: {tokens[:5]}")
            all_text_tokens.extend(tokens)
        
        # Look for text even without BT/ET
        if not tokens and len(data) > 10:
            printable = sum(1 for b in data if 0x20 <= b < 0x7F)
            print(f"           Printable ratio: {printable}/{len(data)} = {printable/len(data):.2%}")
            if printable / len(data) > 0.3:
                sample = text_decoded[:200].replace('\n', ' ').replace('\r', ' ')
                print(f"           Sample text: {repr(sample)}")
        print()
    
    if all_text_tokens:
        print(f"\n=== ALL EXTRACTED TEXT TOKENS ({len(all_text_tokens)}) ===")
        for t in all_text_tokens[:300]:
            print(repr(t))
    else:
        print("\n=== NO TEXT TOKENS EXTRACTED ===")
        print("PDF may use font encoding that requires CIDFont/ToUnicode mapping,")
        print("or content is fully image-based.")
        
        # Check for image XObjects
        img_count = len(re.findall(rb"/Subtype\s*/Image", raw))
        print(f"Image XObject count: {img_count}")
        
        # Check for font objects
        font_count = len(re.findall(rb"/Type\s*/Font\b", raw))
        print(f"Font object count: {font_count}")
        
        # Check for embedded fonts
        embedded = len(re.findall(rb"/FontFile|/FontFile2|/FontFile3", raw))
        print(f"Embedded font programs: {embedded}")
        
        # Check for ToUnicode
        to_unicode = len(re.findall(rb"/ToUnicode", raw))
        print(f"ToUnicode CMaps: {to_unicode}")

if __name__ == "__main__":
    probe(PDF_PATH)

