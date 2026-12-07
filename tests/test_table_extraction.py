from __future__ import annotations

import importlib.util

import pytest
from bs4 import BeautifulSoup, Tag

from uk_statutory_rag import (
    MAX_ROWS_PER_HEADER_BLOCK,
    extract_html_table,
    extract_pdf_page_tables,
    extract_pdf_tables_from_bytes,
    format_self_contained_markdown_table,
    parse_table_metadata_from_chunk_text,
)


def test_html_table_extraction_with_thead_and_pipes() -> None:
    html = """
    <table>
        <thead>
            <tr>
                <th>Rule Code</th>
                <th>Requirement</th>
                <th>Window</th>
            </tr>
        </thead>
        <tbody>
            <tr>
                <td>DISP 1.6.2R</td>
                <td>Final response | redress</td>
                <td>8 weeks</td>
            </tr>
            <tr>
                <td>SYSC 15A.2.1R</td>
                <td>Impact tolerance mapping</td>
                <td>365 days</td>
            </tr>
        </tbody>
    </table>
    """
    soup = BeautifulSoup(html, "html.parser")
    tag = soup.find("table")
    assert isinstance(tag, Tag)

    tbl = extract_html_table(tag)
    assert tbl is not None
    assert tbl.headers == ["Rule Code", "Requirement", "Window"]
    assert tbl.rows[0] == ["DISP 1.6.2R", "Final response \\| redress", "8 weeks"]
    assert "[REGULATORY TABLE]" in tbl.markdown

    parsed = parse_table_metadata_from_chunk_text(tbl.markdown)
    assert parsed is not None
    assert parsed["headers"] == ["Rule Code", "Requirement", "Window"]
    assert parsed["row_count"] == 2
    assert parsed["rows"][0][1] == "Final response \\| redress"


def test_html_table_without_thead_uses_th_or_first_row_fallback() -> None:
    th_html = "<table><tr><th>Col A</th><th>Col B</th></tr><tr><td>1</td><td>2</td></tr></table>"
    th_tag = BeautifulSoup(th_html, "html.parser").find("table")
    assert isinstance(th_tag, Tag)
    th_tbl = extract_html_table(th_tag)
    assert th_tbl is not None
    assert th_tbl.headers == ["Col A", "Col B"]
    assert th_tbl.rows == [["1", "2"]]

    td_html = (
        "<table><tr><td>Header 1</td><td>Header 2</td></tr><tr><td>v1</td><td>v2</td></tr></table>"
    )
    td_tag = BeautifulSoup(td_html, "html.parser").find("table")
    assert isinstance(td_tag, Tag)
    td_tbl = extract_html_table(td_tag)
    assert td_tbl is not None
    assert td_tbl.headers == ["Header 1", "Header 2"]
    assert td_tbl.rows == [["v1", "v2"]]


def test_self_contained_markdown_repeats_headers_every_10_rows() -> None:
    headers = ["Rule", "Threshold"]
    rows = [[f"SYSC 15A.{i}R", f"{i}%"] for i in range(1, MAX_ROWS_PER_HEADER_BLOCK + 3)]

    md = format_self_contained_markdown_table(headers=headers, rows=rows, page_number=4)
    assert "[REGULATORY TABLE - Page 4]" in md
    assert "[REGULATORY TABLE - Page 4 - Continued]" in md
    assert md.count("| Rule | Threshold |") == 2

    parsed = parse_table_metadata_from_chunk_text(md)
    assert parsed is not None
    assert parsed["headers"] == headers
    assert parsed["row_count"] == MAX_ROWS_PER_HEADER_BLOCK + 2


def test_pdf_multi_page_table_continuation_stitches_headers() -> None:
    class FakeTable:
        def __init__(self, grid: list[list[str]], bbox: tuple[float, float, float, float]) -> None:
            self._grid = grid
            self.bbox = bbox

        def extract(self) -> list[list[str]]:
            return self._grid

    class FakePage:
        def __init__(self, tables: list[FakeTable]) -> None:
            self._tables = tables

        def find_tables(self) -> list[FakeTable]:
            return self._tables

    page1 = FakePage(
        [
            FakeTable(
                grid=[
                    ["FCA Rule", "Complaint Category", "Resolution Window"],
                    ["DISP 1.6.2R", "Standard Governance", "8 weeks"],
                ],
                bbox=(50.0, 300.0, 550.0, 740.0),
            )
        ]
    )
    page2 = FakePage(
        [
            FakeTable(
                grid=[
                    ["DISP 1.6.2AR", "Special Review", "28 days"],
                ],
                bbox=(50.0, 65.0, 550.0, 200.0),
            )
        ]
    )
    page3 = FakePage(
        [
            FakeTable(
                grid=[
                    ["FCA Rule", "Complaint Category", "Resolution Window"],
                    ["SYSC 15A.2.1R", "Operational Resilience", "12 months"],
                ],
                bbox=(50.0, 90.0, 550.0, 240.0),
            )
        ]
    )

    p1_tables, headers_after_p1 = extract_pdf_page_tables(page1, page_number=1)
    assert len(p1_tables) == 1
    assert p1_tables[0].is_continuation is False

    p2_tables, headers_after_p2 = extract_pdf_page_tables(
        page2, page_number=2, prev_table_headers=headers_after_p1
    )
    assert len(p2_tables) == 1
    assert p2_tables[0].is_continuation is True
    assert p2_tables[0].headers == ["FCA Rule", "Complaint Category", "Resolution Window"]
    assert p2_tables[0].rows == [["DISP 1.6.2AR", "Special Review", "28 days"]]

    p3_tables, _ = extract_pdf_page_tables(
        page3, page_number=3, prev_table_headers=headers_after_p2
    )
    assert len(p3_tables) == 1
    assert p3_tables[0].is_continuation is True
    assert p3_tables[0].rows == [["SYSC 15A.2.1R", "Operational Resilience", "12 months"]]


def test_extract_pdf_tables_from_bytes_with_pymupdf() -> None:
    if importlib.util.find_spec("pymupdf") is None:
        pytest.skip("pymupdf not installed")

    import pymupdf

    doc = pymupdf.open()
    page = doc.new_page()
    # Draw an explicit 2x2 grid so PyMuPDF find_tables detects it cleanly
    x0, x1, x2 = 50, 220, 400
    y0, y1, y2 = 80, 110, 140
    for y in (y0, y1, y2):
        page.draw_line(pymupdf.Point(x0, y), pymupdf.Point(x2, y))
    for x in (x0, x1, x2):
        page.draw_line(pymupdf.Point(x, y0), pymupdf.Point(x, y2))
    page.insert_text(pymupdf.Point(x0 + 8, y0 + 20), "Rule Code")
    page.insert_text(pymupdf.Point(x1 + 8, y0 + 20), "Limit")
    page.insert_text(pymupdf.Point(x0 + 8, y1 + 20), "DISP 1.6.2R")
    page.insert_text(pymupdf.Point(x1 + 8, y1 + 20), "8 weeks")
    raw_pdf = doc.tobytes()
    doc.close()

    tables = extract_pdf_tables_from_bytes(raw_pdf)
    assert len(tables) == 1
    assert [h for h in tables[0].headers if h] == ["Rule Code", "Limit"]
    assert [[c for c in row if c] for row in tables[0].rows] == [["DISP 1.6.2R", "8 weeks"]]
