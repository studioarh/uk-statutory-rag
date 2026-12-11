from __future__ import annotations

import asyncio
import base64
import importlib.util
import json
import sys
from typing import Any

import pytest

from uk_statutory_rag import mcp_server


def _skip_if_no_mcp() -> None:
    if importlib.util.find_spec("mcp") is None:
        pytest.skip("mcp not installed")


def test_mcp_list_tools_and_annotations() -> None:
    _skip_if_no_mcp()
    server = mcp_server.create_mcp_server()
    tools = asyncio.run(server.list_tools())
    tool_names = {tool.name for tool in tools}
    assert tool_names == {
        "parse_uk_statutory_citations",
        "verify_statutory_citations",
        "extract_regulatory_html_tables",
        "extract_regulatory_pdf_tables",
        "parse_statutory_temporal_window",
    }
    for tool in tools:
        assert tool.annotations is not None
        assert tool.annotations.read_only_hint is True
        assert tool.annotations.destructive_hint is False
        assert tool.annotations.idempotent_hint is True
        assert tool.annotations.open_world_hint is False


def test_mcp_parse_uk_statutory_citations() -> None:
    _skip_if_no_mcp()
    server = mcp_server.create_mcp_server()
    passage = (
        "SYSC 15A.2.1R amends SYSC 15A.1.3G on operational resilience, "
        "supersedes DISP 1.6.1G, exempts eligible firms from ESG 4.3.1R, "
        "and references PRIN 2A.9.4G."
    )
    res: Any = asyncio.run(
        server.call_tool(
            "parse_uk_statutory_citations",
            {"text": passage, "section_heading": "SYSC 15A.2"},
        )
    )
    assert res.is_error is False
    payload = res.structured_content
    assert payload is not None
    assert payload["primary_rule_code"] == "SYSC 15A.2.1R"
    assert payload["reference_count"] == 5
    relations = {r["canonical_code"]: r["relation_type"] for r in payload["references"]}
    assert relations["SYSC 15A.1.3G"] == "amends"
    assert relations["DISP 1.6.1G"] == "supersedes"
    assert relations["ESG 4.3.1R"] == "exempts"
    assert relations["PRIN 2A.9.4G"] == "references"


def test_mcp_verify_statutory_citations_valid_and_invalid() -> None:
    _skip_if_no_mcp()
    server = mcp_server.create_mcp_server()
    chunks = {"c1": "Under DISP 1.6.2R, firms must send a final response within 8 weeks."}

    ok_res: Any = asyncio.run(
        server.call_tool(
            "verify_statutory_citations",
            {
                "citations": [{"chunk_id": "c1", "excerpt": "final response within 8 weeks"}],
                "chunks_by_id": chunks,
            },
        )
    )
    assert ok_res.is_error is False
    assert ok_res.structured_content == {
        "is_valid": True,
        "verified_count": 1,
        "total_citations": 1,
        "failed_reasons": [],
    }

    bad_res: Any = asyncio.run(
        server.call_tool(
            "verify_statutory_citations",
            {
                "citations": [{"chunk_id": "c1", "excerpt": "final response within 3 days"}],
                "chunks_by_id": chunks,
            },
        )
    )
    assert bad_res.is_error is False
    assert bad_res.structured_content is not None
    assert bad_res.structured_content["is_valid"] is False
    assert bad_res.structured_content["verified_count"] == 0
    assert len(bad_res.structured_content["failed_reasons"]) == 1

    malformed = mcp_server.verify_statutory_citations(
        citations=[{"chunk_id": "c1"}],
        chunks_by_id=chunks,
    )
    assert malformed["is_valid"] is False
    assert "excerpt" in malformed["failed_reasons"][0]


def test_mcp_extract_regulatory_html_tables() -> None:
    _skip_if_no_mcp()
    server = mcp_server.create_mcp_server()
    html = (
        "<html><body><table>"
        "<thead><tr><th>Rule</th><th>Deadline</th></tr></thead>"
        "<tbody><tr><td>DISP 1.6.2R</td><td>8 weeks</td></tr></tbody>"
        "</table></body></html>"
    )
    res: Any = asyncio.run(server.call_tool("extract_regulatory_html_tables", {"html": html}))
    assert res.is_error is False
    payload = res.structured_content
    assert payload is not None
    assert payload["table_count"] == 1
    tbl = payload["tables"][0]
    assert tbl["headers"] == ["Rule", "Deadline"]
    assert tbl["rows"] == [["DISP 1.6.2R", "8 weeks"]]
    assert "[REGULATORY TABLE]" in tbl["markdown"]


def test_mcp_extract_regulatory_pdf_tables() -> None:
    _skip_if_no_mcp()
    if importlib.util.find_spec("pymupdf") is None:
        pytest.skip("pymupdf not installed")

    import pymupdf

    doc = pymupdf.open()
    page = doc.new_page()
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
    pdf_b64 = base64.b64encode(doc.tobytes()).decode("ascii")
    doc.close()

    server = mcp_server.create_mcp_server()
    res: Any = asyncio.run(
        server.call_tool("extract_regulatory_pdf_tables", {"pdf_base64": pdf_b64})
    )
    assert res.is_error is False
    payload = res.structured_content
    assert payload is not None
    assert payload["table_count"] == 1
    tbl = payload["tables"][0]
    assert [h for h in tbl["headers"] if h] == ["Rule Code", "Limit"]
    assert [[c for c in row if c] for row in tbl["rows"]] == [["DISP 1.6.2R", "8 weeks"]]


def test_mcp_parse_statutory_temporal_window() -> None:
    _skip_if_no_mcp()
    server = mcp_server.create_mcp_server()
    res: Any = asyncio.run(
        server.call_tool(
            "parse_statutory_temporal_window",
            {
                "query": "What SYSC updates were published in the last 30 days?",
                "published_at": "2026-11-25",
                "reference_date": "2026-12-01",
            },
        )
    )
    assert res.is_error is False
    payload = res.structured_content
    assert payload is not None
    assert payload["requested_window_days"] == 30
    assert payload["stripped_query"] == "What SYSC updates were published?"
    assert payload["is_within_window"] is True


def test_mcp_fca_sourcebooks_resource() -> None:
    _skip_if_no_mcp()
    server = mcp_server.create_mcp_server()
    resources = asyncio.run(server.list_resources())
    assert [str(r.uri) for r in resources] == ["fca://sourcebooks"]

    resource_result: Any = asyncio.run(server.read_resource("fca://sourcebooks"))
    contents: list[Any] = list(resource_result)
    assert len(contents) == 1
    raw_content = contents[0].content
    assert isinstance(raw_content, str)
    data = json.loads(raw_content)
    assert data["count"] == 33
    assert "SYSC" in data["sourcebooks"]
    assert "CONC" in data["sourcebooks"]


def test_mcp_missing_dependency_error(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    monkeypatch.setitem(sys.modules, "mcp.server.mcpserver", None)
    with pytest.raises(ImportError, match=r"uk-statutory-rag\[mcp\]"):
        mcp_server.create_mcp_server()

    exit_code = mcp_server.main([])
    assert exit_code == 1
    err = json.loads(capsys.readouterr().err)
    assert "uk-statutory-rag[mcp]" in err["error"]
