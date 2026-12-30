"""Tiny .xlsx / .csv reader (standard library only): first sheet, values as text."""
import csv
import io
import re
import zipfile
from xml.etree import ElementTree as ET

NS = {"m": "http://schemas.openxmlformats.org/spreadsheetml/2006/main"}
MAX_BYTES = 2_000_000


def _col_index(ref: str) -> int:
    letters = re.match(r"[A-Z]+", ref).group(0)
    n = 0
    for ch in letters:
        n = n * 26 + ord(ch) - 64
    return n - 1


def _csv_text(data: bytes) -> str:
    """ترميز ملف CSV: إكسل العربي على ويندوز بيحفظ cp1256، وإكسل الإنجليزي cp1252،
    وبعض الإصدارات UTF-8. بنجرّب بالترتيب بدل ما نرمي الملف."""
    for enc in ("utf-8-sig", "utf-8", "cp1256", "cp1252"):
        try:
            return data.decode(enc)
        except UnicodeDecodeError:
            continue
    return data.decode("utf-8", errors="replace")


def _csv_delimiter(text: str) -> str:
    """الفاصل من أول سطر فيه بيانات: فاصلة أو فاصلة منقوطة (إعدادات ويندوز العربية) أو tab."""
    first = ""
    for line in text.splitlines():
        if line.strip():
            first = line
            break
    counts = {d: first.count(d) for d in (",", ";", "\t")}
    best = max(counts, key=counts.get)
    return best if counts[best] > 0 else ","


def _csv_rows(data: bytes) -> list[list[str]]:
    text = _csv_text(data)
    sep = _csv_delimiter(text)
    rows = [[c.strip() for c in row] for row in csv.reader(io.StringIO(text), delimiter=sep)]
    return [row for row in rows if any(c for c in row)]


def read_rows(filename: str, data: bytes) -> list[list[str]]:
    if len(data) > MAX_BYTES:
        raise ValueError("File is too large (max 2 MB)")
    if filename.lower().endswith(".csv"):
        return _csv_rows(data)
    try:
        z = zipfile.ZipFile(io.BytesIO(data))
        names = z.namelist()
        if sum(i.file_size for i in z.infolist()) > 20_000_000:
            raise ValueError("File is too large")
        shared: list[str] = []
        if "xl/sharedStrings.xml" in names:
            root = ET.fromstring(z.read("xl/sharedStrings.xml"))
            for si in root.findall("m:si", NS):
                shared.append("".join(t.text or "" for t in si.iter(f"{{{NS['m']}}}t")))
        sheet = sorted(n for n in names if re.match(r"xl/worksheets/sheet\d+\.xml$", n))[0]
        root = ET.fromstring(z.read(sheet))
    except (zipfile.BadZipFile, IndexError, ET.ParseError, KeyError):
        raise ValueError("Not a valid .xlsx file") from None
    rows: list[list[str]] = []
    for row in root.iter(f"{{{NS['m']}}}row"):
        cells: dict[int, str] = {}
        for c in row.findall("m:c", NS):
            t = c.get("t")
            if t == "inlineStr":
                v = "".join(x.text or "" for x in c.iter(f"{{{NS['m']}}}t"))
            else:
                ve = c.find("m:v", NS)
                v = (ve.text or "") if ve is not None else ""
                if t == "s" and v != "":
                    v = shared[int(v)]
            cells[_col_index(c.get("r", "A1"))] = v.strip()
        if cells:
            rows.append([cells.get(i, "") for i in range(max(cells) + 1)])
    return rows
