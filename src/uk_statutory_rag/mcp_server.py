from __future__ import annotations

import argparse
import base64
import binascii
import json
import sys
from collections.abc import Sequence
from datetime import date
from typing import TYPE_CHECKING, Any, Literal

from uk_statutory_rag.citation_verifier import verify_citations
from uk_statutory_rag.freshness import (
    extract_requested_window_days,
    is_chunk_within_window,
    strip_time_window,
)
from uk_statutory_rag.statutory_parser import (
    FCA_SOURCEBOOKS,
    extract_primary_rule_code,
    extract_statutory_references,
)
from uk_statutory_rag.table_extraction import (
    ExtractedTable,
    extract_html_table,
    extract_pdf_tables_from_bytes,
)

if TYPE_CHECKING:
    from mcp.server.mcpserver import MCPServer

TransportMode = Literal["stdio", "sse", "streamable-http"]


def _package_version() -> str:
    from uk_statutory_rag import __version__

    return __version__


def parse_uk_statutory_citations(
    text: str,
    section_heading: str | None = None,
) -> dict[str, Any]:
    """Extract primary FCA Handbook rule code and classified cross-reference edges from text."""
    primary = extract_primary_rule_code(text, section_heading=section_heading)
    refs = extract_statutory_references(text)
    return {
        "primary_rule_code": primary,
        "reference_count": len(refs),
        "references": [
            {
                "canonical_code": r.canonical_code,
                "sourcebook": r.sourcebook,
                "chapter": r.chapter,
                "section": r.section,
                "rule_number": r.rule_number,
                "provision_type": r.provision_type,
                "relation_type": r.relation_type.value,
                "char_offset": r.char_offset,
            }
            for r in refs
        ],
    }


def verify_statutory_citations(
    citations: list[dict[str, str]],
    chunks_by_id: dict[str, str],
) -> dict[str, Any]:
    """Verify `(chunk_id, excerpt)` citation pairs verbatim against retrieved source chunks."""
    pairs: list[tuple[str, str]] = []
    malformed_reasons: list[str] = []

    for idx, item in enumerate(citations):
        chunk_id = item.get("chunk_id") if isinstance(item, dict) else None
        excerpt = item.get("excerpt") if isinstance(item, dict) else None
        if not isinstance(chunk_id, str) or not isinstance(excerpt, str):
            malformed_reasons.append(
                f"Citation entry at index {idx} must contain string 'chunk_id' and 'excerpt' fields."
            )
            continue
        pairs.append((chunk_id, excerpt))

    if malformed_reasons:
        return {
            "is_valid": False,
            "verified_count": 0,
            "total_citations": len(citations),
            "failed_reasons": malformed_reasons,
        }

    result = verify_citations(pairs, chunks_by_id)
    return {
        "is_valid": result.is_valid,
        "verified_count": result.verified_count,
        "total_citations": len(citations),
        "failed_reasons": list(result.failed_reasons),
    }


def extract_regulatory_html_tables(html: str) -> dict[str, Any]:
    """Extract top-level HTML regulatory tables into structured metadata and Markdown."""
    from bs4 import BeautifulSoup, Tag

    soup = BeautifulSoup(html, "html.parser")
    tables: list[ExtractedTable] = []
    for tag in soup.find_all("table"):
        if not isinstance(tag, Tag):
            continue
        if tag.find_parent("table") is not None:
            continue
        extracted = extract_html_table(tag)
        if extracted is not None:
            tables.append(extracted)

    return {
        "table_count": len(tables),
        "tables": [{**tbl.to_metadata(), "markdown": tbl.markdown} for tbl in tables],
    }


def extract_regulatory_pdf_tables(pdf_base64: str) -> dict[str, Any]:
    """Decode a base64 PDF payload and extract multi-page stitched regulatory tables."""
    try:
        pdf_bytes = base64.b64decode(pdf_base64, validate=True)
    except (binascii.Error, ValueError) as exc:
        raise ValueError("Invalid base64-encoded PDF payload.") from exc

    tables = extract_pdf_tables_from_bytes(pdf_bytes)
    return {
        "table_count": len(tables),
        "tables": [{**tbl.to_metadata(), "markdown": tbl.markdown} for tbl in tables],
    }


def parse_statutory_temporal_window(
    query: str,
    published_at: str | None = None,
    reference_date: str | None = None,
    default_staleness_days: int = 365,
) -> dict[str, Any]:
    """Parse natural-language UK lookback windows, strip them from queries, and check freshness."""
    try:
        ref = date.fromisoformat(reference_date) if reference_date else date.today()
    except ValueError as exc:
        raise ValueError(
            f"Invalid reference_date '{reference_date}'. Expected ISO YYYY-MM-DD."
        ) from exc

    requested_days = extract_requested_window_days(query, reference_date=ref)
    stripped_query = strip_time_window(query)

    payload: dict[str, Any] = {
        "requested_window_days": requested_days,
        "stripped_query": stripped_query,
        "reference_date": ref.isoformat(),
    }

    if published_at is not None:
        try:
            pub_date = date.fromisoformat(published_at)
        except ValueError as exc:
            raise ValueError(
                f"Invalid published_at '{published_at}'. Expected ISO YYYY-MM-DD."
            ) from exc

        payload["published_at"] = pub_date.isoformat()
        payload["is_within_window"] = is_chunk_within_window(
            publication_date=pub_date,
            query=query,
            reference_date=ref,
            default_staleness_days=default_staleness_days,
        )

    return payload


def get_fca_sourcebooks_json() -> str:
    """Return the canonical list of 33 UK FCA Handbook sourcebook codes as JSON."""
    return json.dumps(
        {"count": len(FCA_SOURCEBOOKS), "sourcebooks": list(FCA_SOURCEBOOKS)},
        indent=2,
    )


def create_mcp_server() -> MCPServer[None]:
    """Construct and configure the `uk-statutory-rag` MCPServer with read-only deterministic tools."""
    try:
        from mcp.server.mcpserver import MCPServer
        from mcp.types import ToolAnnotations
    except ImportError as exc:
        raise ImportError(
            'MCP server support requires the optional "mcp" extra. '
            'Install with: pip install "uk-statutory-rag[mcp]"'
        ) from exc

    server: MCPServer[None] = MCPServer(
        name="uk-statutory-rag",
        title="UK Statutory RAG",
        description=(
            "Deterministic UK FCA statutory citation graph parser, layout-aware PDF/HTML "
            "table stitcher, temporal lookback parser, and verbatim citation verifier."
        ),
        instructions=(
            "Use these deterministic zero-LLM tools to parse UK FCA Handbook rule citations "
            "across all 33 sourcebooks, extract layout-preserved regulatory HTML/PDF tables, "
            "parse temporal lookback windows, and verify verbatim statutory citations "
            "against retrieved source chunks."
        ),
        website_url="https://github.com/studioarh/uk-statutory-rag",
        version=_package_version(),
    )

    server.tool(
        name="parse_uk_statutory_citations",
        title="Parse UK FCA Statutory Citations",
        description=(
            "Extract canonical FCA Handbook rule codes across 33 sourcebooks and classify "
            "statutory cross-references (amends, supersedes, exempts, references)."
        ),
        annotations=ToolAnnotations(
            title="Parse UK FCA Statutory Citations",
            read_only_hint=True,
            destructive_hint=False,
            idempotent_hint=True,
            open_world_hint=False,
        ),
    )(parse_uk_statutory_citations)

    server.tool(
        name="verify_statutory_citations",
        title="Verify Verbatim Statutory Citations",
        description=(
            "Deterministically verify `(chunk_id, excerpt)` citation pairs against retrieved "
            "statutory source chunks using whitespace-normalized exact substring matching."
        ),
        annotations=ToolAnnotations(
            title="Verify Verbatim Statutory Citations",
            read_only_hint=True,
            destructive_hint=False,
            idempotent_hint=True,
            open_world_hint=False,
        ),
    )(verify_statutory_citations)

    server.tool(
        name="extract_regulatory_html_tables",
        title="Extract Regulatory HTML Tables",
        description=(
            "Parse HTML regulatory tables (including rowspan/colspan headers) into "
            "self-contained [REGULATORY TABLE] Markdown blocks and structured JSON."
        ),
        annotations=ToolAnnotations(
            title="Extract Regulatory HTML Tables",
            read_only_hint=True,
            destructive_hint=False,
            idempotent_hint=True,
            open_world_hint=False,
        ),
    )(extract_regulatory_html_tables)

    server.tool(
        name="extract_regulatory_pdf_tables",
        title="Extract Multi-Page Regulatory PDF Tables",
        description=(
            "Decode a base64-encoded PDF and extract layout-preserved, multi-page stitched "
            "regulatory tables using PyMuPDF (`uk-statutory-rag[pdf]`)."
        ),
        annotations=ToolAnnotations(
            title="Extract Multi-Page Regulatory PDF Tables",
            read_only_hint=True,
            destructive_hint=False,
            idempotent_hint=True,
            open_world_hint=False,
        ),
    )(extract_regulatory_pdf_tables)

    server.tool(
        name="parse_statutory_temporal_window",
        title="Parse Statutory Temporal Lookback Window",
        description=(
            "Extract natural-language UK lookback windows (e.g. 'last 30 days', 'since March 2025'), "
            "strip temporal phrases before search, and evaluate document publication freshness."
        ),
        annotations=ToolAnnotations(
            title="Parse Statutory Temporal Lookback Window",
            read_only_hint=True,
            destructive_hint=False,
            idempotent_hint=True,
            open_world_hint=False,
        ),
    )(parse_statutory_temporal_window)

    server.resource(
        "fca://sourcebooks",
        name="fca_sourcebooks",
        title="33 UK FCA Handbook Sourcebooks",
        description="Canonical list of all 33 UK FCA Handbook sourcebook prefixes supported by the parser.",
        mime_type="application/json",
    )(get_fca_sourcebooks_json)

    return server


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="uk-statutory-rag-mcp",
        description="Run the uk-statutory-rag Model Context Protocol (MCP) server.",
    )
    parser.add_argument(
        "--transport",
        choices=("stdio", "sse", "streamable-http"),
        default="stdio",
        help="MCP transport protocol to serve (default: stdio).",
    )
    parser.add_argument(
        "--version",
        action="version",
        version=f"%(prog)s {_package_version()}",
    )
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(list(argv) if argv is not None else None)
    try:
        server = create_mcp_server()
    except ImportError as exc:
        print(json.dumps({"error": str(exc)}), file=sys.stderr)
        return 1

    transport: TransportMode = args.transport
    server.run(transport=transport)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
