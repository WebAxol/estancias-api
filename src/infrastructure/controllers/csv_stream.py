"""CSV encoding for report exports (design D8, requirement 14).

Rows are encoded lazily, so a large export never sits in memory as a whole.
"""
import csv
import io
from datetime import date, datetime
from typing import Any, Iterable, Iterator

BOM = "\ufeff"
CSV_MEDIA_TYPE = "text/csv; charset=utf-8"
_FORMULA_PREFIXES = ("=", "+", "-", "@", "\t", "\r")
_CHUNK_ROWS = 200


def guard_cell(text: str) -> str:
    """Prefix `'` when a text cell could be read as a spreadsheet formula."""
    if text.startswith(_FORMULA_PREFIXES):
        return "'" + text
    return text


def format_cell(value: Any) -> Any:
    """Convert a value to what the writer receives. Numbers stay numbers and are
    never guarded, so a negative number is not turned into text."""
    if value is None:
        return ""
    if isinstance(value, (date, datetime)):
        return value.isoformat()
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, (int, float)):
        return value
    return guard_cell(str(value))


def content_disposition(filename: str) -> str:
    return f'attachment; filename="{filename}"'


def encode_rows(header: Iterable[str], rows: Iterable[Iterable[Any]]) -> Iterator[str]:
    """Yield the CSV text in chunks: the BOM and header first, then the rows.

    Lines end with `\\r\\n`. Fields with commas, quotes or line breaks are quoted.
    Closes `rows` when it has a `close` method, also when the consumer stops early.
    """
    buffer = io.StringIO(newline="")
    writer = csv.writer(buffer, quoting=csv.QUOTE_MINIMAL, lineterminator="\r\n")

    def drain() -> str:
        text = buffer.getvalue()
        buffer.seek(0)
        buffer.truncate()
        return text

    try:
        writer.writerow([guard_cell(str(name)) for name in header])
        yield BOM + drain()
        count = 0
        for row in rows:
            writer.writerow([format_cell(cell) for cell in row])
            count += 1
            if count % _CHUNK_ROWS == 0:
                yield drain()
        remaining = drain()
        if remaining:
            yield remaining
    finally:
        close = getattr(rows, "close", None)
        if close is not None:
            close()
