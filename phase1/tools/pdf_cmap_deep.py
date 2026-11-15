"""Deep CMap analysis and alternative decoding strategies.

Examines the actual CMap content to understand the font encoding.
Also tries to extract text from the PDF content streams using different
approaches including ActualText, ActualText spans, and direct byte analysis.
"""

import re
import zlib
from pathlib import Path

PDF_PATH = Path(__file__).parents[1] / "source" / "original-weekly-teacher-timetable-2026-05-14.pdf"


def decompress(data: bytes) -> bytes:
    try:
        return zlib.decompress(data)
    except Exception:
        return zlib.decompress(data, -15)


def read_objects(raw: bytes):
    pattern = re.compile(
        rb"(\d+)\s+\d+\s+obj\s*(.*?)\s*stream\r?\n(.*?)\r?\nendstream",
        re.DOTALL
    )
    objects = {}
    for m in pattern.finditer(raw):
        num = int(m.group(1))
        objects[num] = (m.group(2), m.group(3))
    
    # Also read non-stream objects
    non_stream_pattern = re.compile(
        rb"(\d+)\s+\d+\s+obj\s*(.*?)\s*endobj",
        re.DOTALL
    )
    non_stream = {}
    for m in non_stream_pattern.finditer(raw):
        num = int(m.group(1))
        content = m.group(2)
        if b"stream" not in content:
            non_stream[num] = content
    
    return objects, non_stream


def main():
    raw = Path(PDF_PATH).read_bytes()
    objects, non_stream = read_objects(raw)
    
    print("=== NON-STREAM OBJECTS ===")
    for num in sorted(non_stream.keys())[:20]:
        content = non_stream[num].decode("latin-1", errors="replace")
        if len(content) < 500:
            print(f"Obj {num}: {content[:300]}")
            print()
    
    print("\n=== CMAP ANALYSIS ===")
    for num, (header, stream) in objects.items():
        hdr_text = header.decode("latin-1", errors="replace")
        if "CIDFontType" in hdr_text or "FontFile" in hdr_text:
            continue
        
        filters_m = re.search(rb"/Filter\s*(/\w+|\[.*?\])", header)
        filters = []
        if filters_m:
            fl = filters_m.group(1).decode()
            filters = [fl.strip("[]").strip()]
        
        data = stream
        for fl in filters:
            if "FlateDecode" in fl:
                try:
                    data = decompress(data)
                except Exception:
                    pass
        
        text = data.decode("latin-1", errors="replace")
        if "begincmap" in text.lower() or "beginbfchar" in text.lower():
            print(f"\n--- CMap Object {num} ---")
            print(text[:3000])
            print()
    
    print("\n=== CONTENT STREAM ANALYSIS (Page 1 object) ===")
    # The page content streams are objects 29, 32, 35...
    # Let's look at obj 29 (page 1) in detail
    for page_obj in [29, 27]:
        if page_obj not in objects:
            continue
        header, stream = objects[page_obj]
        
        filters_m = re.search(rb"/Filter\s*(/\w+|\[.*?\])", header)
        filters = []
        if filters_m:
            fl = filters_m.group(1).decode()
            filters = [fl.strip("[]").strip()]
        
        data = stream
        for fl in filters:
            if "FlateDecode" in fl:
                try:
                    data = decompress(data)
                    print(f"Object {page_obj}: decompressed to {len(data)} bytes")
                except Exception:
                    pass
        
        text = data.decode("latin-1", errors="replace")
        print(f"\n--- Object {page_obj} first 3000 chars ---")
        print(text[:3000])
        
        # Look for hex strings
        hex_strings = re.findall(r"<([0-9A-Fa-f\s]{4,})>", text)
        print(f"\nHex strings found: {len(hex_strings)}")
        for hs in hex_strings[:20]:
            clean = hs.replace(" ", "").replace("\n", "")
            if len(clean) >= 4:
                chars = [clean[i:i+4] for i in range(0, len(clean), 4)]
                print(f"  <{hs[:40]}> => glyph IDs: {chars[:10]}")


if __name__ == "__main__":
    main()

