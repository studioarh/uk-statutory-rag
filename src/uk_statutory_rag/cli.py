from __future__ import annotations

import argparse
import json
import sys
from collections.abc import Sequence
from datetime import date
from pathlib import Path
from typing import Any

from uk_statutory_rag.freshness import (
    extract_requested_window_days,
    is_chunk_within_window,
    strip_time_window,
)
from uk_statutory_rag.statutory_parser import (
    extract_primary_rule_code,
    extract_statutory_references,
)
from uk_statutory_rag.table_extraction import (
    ExtractedTable,
    extract_html_table,
    extract_pdf_tables_from_bytes,
)


def _cmd_parse_rules(args: argparse.Namespace) -> int:
    if args.file:
        path = Path(args.file)
        if not path.is_file():
            print(json.dumps({"error": f"File not found: {path}"}), file=sys.stderr)
            return 1
        text = path.read_text(encoding="utf-8")
    elif args.text is not None:
        text = args.text
    else:
        print(json.dumps({"error": "Provide either --text or --file."}), file=sys.stderr)
        return 1

    primary = extract_primary_rule_code(text, section_heading=args.heading)
    refs = extract_statutory_references(text)
    payload: dict[str, Any] = {
        "primary_rule_code": primary,
        "references": [
            {
                "canonical_code": r.canonical_code,
                "sourcebook": r.sourcebook,
                "relation_type": r.relation_type.value,
                "char_offset": r.char_offset,
            }
            for r in refs
        ],
    }
    print(json.dumps(payload, indent=2))
    return 0


def _cmd_extract_tables(args: argparse.Namespace) -> int:
    path = Path(args.file)
    if not path.is_file():
        print(json.dumps({"error": f"File not found: {path}"}), file=sys.stderr)
        return 1

    suffix = path.suffix.lower()
    tables: list[ExtractedTable] = []

    if suffix == ".pdf":
        try:
            tables = extract_pdf_tables_from_bytes(path.read_bytes())
        except ImportError as exc:
            print(json.dumps({"error": str(exc)}), file=sys.stderr)
            return 1
    elif suffix in {".html", ".htm"}:
        from bs4 import BeautifulSoup, Tag

        soup = BeautifulSoup(path.read_text(encoding="utf-8", errors="replace"), "html.parser")
        for tag in soup.find_all("table"):
            if not isinstance(tag, Tag):
                continue
            if tag.find_parent("table") is not None:
                continue
            tbl = extract_html_table(tag)
            if tbl is not None:
                tables.append(tbl)
    else:
        print(
            json.dumps(
                {"error": f"Unsupported file extension '{suffix}'. Expected .pdf or .html."}
            ),
            file=sys.stderr,
        )
        return 1

    if args.format == "markdown":
        output = "\n\n".join(tbl.markdown for tbl in tables if tbl.markdown)
        print(output)
        return 0

    payload = {
        "table_count": len(tables),
        "tables": [tbl.to_metadata() for tbl in tables],
    }
    print(json.dumps(payload, indent=2))
    return 0


def _cmd_check_freshness(args: argparse.Namespace) -> int:
    try:
        ref_date = date.fromisoformat(args.reference_date) if args.reference_date else date.today()
    except ValueError:
        print(
            json.dumps(
                {"error": f"Invalid --reference-date '{args.reference_date}'. Use YYYY-MM-DD."}
            ),
            file=sys.stderr,
        )
        return 1

    requested_days = extract_requested_window_days(args.query, reference_date=ref_date)
    stripped_query = strip_time_window(args.query)

    payload: dict[str, Any] = {
        "requested_window_days": requested_days,
        "stripped_query": stripped_query,
        "reference_date": ref_date.isoformat(),
    }

    if args.published_at is not None:
        payload["published_at"] = args.published_at
        payload["is_within_window"] = is_chunk_within_window(
            publication_date=args.published_at,
            query=args.query,
            reference_date=ref_date,
            default_staleness_days=args.default_days,
        )

    print(json.dumps(payload, indent=2))
    return 0


def _cmd_mcp(args: argparse.Namespace) -> int:
    from uk_statutory_rag.mcp_server import main as mcp_main

    return mcp_main(["--transport", str(args.transport)])


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="uk-statutory-rag",
        description="Deterministic UK FCA statutory parsing, table stitching, and freshness CLI.",
    )
    subparsers = parser.add_subparsers(dest="command", required=True)

    parse_p = subparsers.add_parser(
        "parse-rules", help="Extract FCA rule codes and relation edges."
    )
    parse_p.add_argument("--text", type=str, default=None, help="Raw statutory passage text.")
    parse_p.add_argument("--file", type=str, default=None, help="Path to UTF-8 text file.")
    parse_p.add_argument("--heading", type=str, default=None, help="Optional section heading.")
    parse_p.set_defaults(func=_cmd_parse_rules)

    tables_p = subparsers.add_parser(
        "extract-tables", help="Extract tables from an HTML or PDF regulatory file."
    )
    tables_p.add_argument("--file", type=str, required=True, help="Path to .html or .pdf file.")
    tables_p.add_argument(
        "--format",
        choices=("json", "markdown"),
        default="json",
        help="Output format (default: json).",
    )
    tables_p.set_defaults(func=_cmd_extract_tables)

    fresh_p = subparsers.add_parser(
        "check-freshness", help="Parse temporal window and evaluate publication freshness."
    )
    fresh_p.add_argument("--query", type=str, required=True, help="User query text.")
    fresh_p.add_argument(
        "--published-at",
        type=str,
        default=None,
        help="Optional publication date (YYYY-MM-DD).",
    )
    fresh_p.add_argument(
        "--reference-date",
        type=str,
        default=None,
        help="Optional reference date (YYYY-MM-DD, defaults to today).",
    )
    fresh_p.add_argument(
        "--default-days",
        type=int,
        default=365,
        help="Default staleness threshold when query has no explicit window.",
    )
    fresh_p.set_defaults(func=_cmd_check_freshness)

    mcp_p = subparsers.add_parser("mcp", help="Start the Model Context Protocol (MCP) server.")
    mcp_p.add_argument(
        "--transport",
        choices=("stdio", "sse", "streamable-http"),
        default="stdio",
        help="MCP transport protocol to serve (default: stdio).",
    )
    mcp_p.set_defaults(func=_cmd_mcp)

    return parser


def main(argv: Sequence[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(list(argv) if argv is not None else None)
    handler = args.func
    result: int = handler(args)
    return result


if __name__ == "__main__":
    raise SystemExit(main())
