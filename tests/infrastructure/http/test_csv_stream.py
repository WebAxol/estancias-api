import csv
import io
from datetime import date, datetime, timezone

from src.infrastructure.controllers.csv_stream import BOM, encode_rows, guard_cell


def encode(header, rows):
    return "".join(encode_rows(header, iter(rows)))


def test_starts_with_bom_and_uses_crlf():
    text = encode(["a", "b"], [(1, "x")])
    assert text.startswith(BOM)
    assert text == BOM + "a,b\r\n1,x\r\n"


def test_quotes_commas_quotes_and_line_breaks():
    text = encode(["v"], [('a,b',), ('say "hi"',), ("two\nlines",)])
    cells = list(csv.reader(io.StringIO(text[1:], newline="")))
    assert cells == [["v"], ["a,b"], ['say "hi"'], ["two\nlines"]]
    assert '"a,b"' in text and '"say ""hi"""' in text


def test_formula_guard_prefixes_text_only():
    for start in ("=", "+", "-", "@", "\t", "\r"):
        assert guard_cell(start + "1") == "'" + start + "1"
    assert guard_cell("safe") == "safe"
    text = encode(["v"], [("=SUM(A1)",), (-5,), (-1.5,)])
    assert "'=SUM(A1)" in text
    assert "\r\n-5\r\n" in text and "\r\n-1.5\r\n" in text


def test_dates_none_and_bool():
    d = datetime(2025, 1, 2, 3, 4, tzinfo=timezone.utc)
    text = encode(["a", "b", "c", "d"], [(date(2025, 1, 2), d, None, True)])
    assert text.endswith("2025-01-02,2025-01-02T03:04:00+00:00,,true\r\n")


def test_chunks_large_input_and_closes_source():
    closed = []

    def source():
        try:
            yield from ((i,) for i in range(450))
        finally:
            closed.append(True)

    gen = source()
    chunks = list(encode_rows(["n"], gen))
    assert len(chunks) > 2
    assert closed == [True]


def test_closes_source_when_consumer_stops_early():
    closed = []

    def source():
        try:
            yield from ((i,) for i in range(1000))
        finally:
            closed.append(True)

    stream = encode_rows(["n"], source())
    next(stream)
    next(stream)
    stream.close()
    assert closed == [True]
