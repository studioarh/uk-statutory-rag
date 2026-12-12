# `uk-statutory-rag`

[![PyPI version](https://img.shields.io/pypi/v/uk-statutory-rag.svg)](https://pypi.org/project/uk-statutory-rag/)
[![Python 3.12+](https://img.shields.io/badge/python-3.12%2B-blue.svg)](https://www.python.org/downloads/)
[![License: MIT](https://img.shields.io/badge/license-MIT-green.svg)](LICENSE)
[![Typing: PEP 561](https://img.shields.io/badge/typing-typed-blue.svg)](src/uk_statutory_rag/py.typed)
[![DOI](https://zenodo.org/badge/DOI/10.5281/zenodo.24919497.svg)](https://doi.org/10.5281/zenodo.24919497)

**Deterministic, zero-LLM primitives and Model Context Protocol (MCP) server for UK statutory & regulatory Retrieval-Augmented Generation (RAG) pipelines.**

<p align="center">
  <img src="docs/demo.gif" alt="uk-statutory-rag MCP server parsing FCA statutory graph edges and catching an unverified citation in VS Code" width="860" />
</p>

Extracted from the **RegIntel** evaluation and architecture stack ([`studioarh/regintel-benchmarks`](https://github.com/studioarh/regintel-benchmarks)), `uk-statutory-rag` provides four production-tested building blocks for LegalTech, Governance, Risk, and Compliance (GRC), and UK Financial Conduct Authority (FCA) Handbook workflows:

1. **Statutory Cross-Reference Graph Parser (`statutory_parser`):** Recognizes all **33 FCA Handbook sourcebooks** (`PRIN`, `SYSC`, `DISP`, `ESG`, `MAR`, `SUP`, `CONC`, `MCOB`, `COBS`, `MIFIDPRU`, etc.), extracts canonical primary rule codes, and classifies cross-references (`AMENDS`, `SUPERSEDES`, `EXEMPTS`, `REFERENCES`) via clause-bounded verb windows—zero LLM tokens spent at ingestion time.
2. **Layout-Aware Multi-Page PDF & HTML Table Stitcher (`table_extraction`):** Reconstructs HTML `<table>` elements and PyMuPDF PDF tables, stitches column headers automatically across multi-page continuations, repeats headers every 10 rows (`[REGULATORY TABLE]` blocks) so chunkers never orphan numeric thresholds, and parses Markdown tables back into structured JSON metadata.
3. **Deterministic Temporal Lookback Parser (`freshness`):** Parses 10+ natural-language UK time-window phrasings (`"last 30 days"`, `"past couple of weeks"`, `"since March 2025"`, `"last Friday"`, `"published today"`), strips temporal phrases cleanly before keyword/BM25 search, and checks chunk publication dates deterministically.
4. **Verbatim Citation Substring Verifier (`citation_verifier`):** Enforces whitespace-normalized exact substring grounding of LLM-emitted citations against retrieved source chunks.

---

## Installation

```bash
# Core package (statutory parser, HTML tables, temporal freshness, citation verifier)
pip install uk-statutory-rag

# Include PyMuPDF support for multi-page PDF table extraction
pip install "uk-statutory-rag[pdf]"

# Include the Model Context Protocol (MCP) server
pip install "uk-statutory-rag[mcp]"

# Install both PDF + MCP support
pip install "uk-statutory-rag[all]"
```

---

## Quickstart

### 1. Parse UK Statutory Rule Codes & Graph Edges

```python
from uk_statutory_rag import extract_primary_rule_code, extract_statutory_references

passage = (
    "SYSC 15A.2.1R amends SYSC 15A.1.3G on operational resilience tolerances, "
    "supersedes DISP 1.6.1G for incident reporting, "
    "exempts eligible firms from ESG 4.3.1R, and operates alongside PRIN 2A.9.4G."
)

primary = extract_primary_rule_code(passage)
# -> "SYSC 15A.2.1R"

refs = extract_statutory_references(passage)
for ref in refs:
    print(ref.canonical_code, "->", ref.relation_type.value)
# SYSC 15A.2.1R -> references
# SYSC 15A.1.3G -> amends
# DISP 1.6.1G   -> supersedes
# ESG 4.3.1R    -> exempts
# PRIN 2A.9.4G  -> references
```

### 2. Reconstruct HTML & Multi-Page PDF Regulatory Tables

```python
from bs4 import BeautifulSoup
from uk_statutory_rag import extract_html_table, extract_pdf_tables_from_bytes

soup = BeautifulSoup(
    "<table><thead><tr><th>Rule</th><th>Requirement</th><th>Deadline</th></tr></thead>"
    "<tbody><tr><td>DISP 1.6.2R</td><td>Final response</td><td>8 weeks</td></tr></tbody></table>",
    "html.parser",
)
table = extract_html_table(soup.find("table"))
if table:
    print(table.markdown)
    print(table.to_metadata())

# Multi-page PDFs (requires `uk-statutory-rag[pdf]`):
# tables = extract_pdf_tables_from_bytes(Path("policy_statement.pdf").read_bytes())
```

### 3. Temporal Window Extraction & Query Stripping

```python
from datetime import date
from uk_statutory_rag import (
    extract_requested_window_days,
    is_chunk_within_window,
    strip_time_window,
)

query = "What SYSC operational resilience changes were published in the last 30 days?"

days = extract_requested_window_days(query)  # -> 30
clean_query = strip_time_window(
    query
)  # -> "What SYSC operational resilience changes were published?"
is_fresh = is_chunk_within_window(
    publication_date=date(2026, 11, 20),
    query=query,
    reference_date=date(2026, 12, 1),
)  # -> True
```

### 4. Deterministic Verbatim Citation Verification

```python
from uk_statutory_rag import verify_citations

chunks = {
    "chunk-1": "Under DISP 1.6.2R, firms must send a final response within 8 weeks.",
}
result = verify_citations(
    citations=[("chunk-1", "send a final response within 8 weeks")],
    chunks_by_id=chunks,
)
assert result.is_valid
assert result.verified_count == 1
```

---

## Command-Line Interface

```bash
# Parse FCA rules and cross-reference edge types from text
uk-statutory-rag parse-rules --text "SYSC 15A.2.1R amends SYSC 15A.1.3G and references PRIN 2A.9.4G."

# Extract structured tables from an HTML or PDF regulatory document
uk-statutory-rag extract-tables --file schedule.html --format json

# Inspect temporal lookback window and check document freshness
uk-statutory-rag check-freshness --query "Updates in the last 30 days?" --published-at 2026-11-25

# Start the Model Context Protocol (MCP) server over stdio
uk-statutory-rag mcp --transport stdio
```

---

## Model Context Protocol (MCP) Server

Expose all four deterministic UK FCA regulatory primitives as read-only, idempotent MCP tools (`read_only_hint=True`, `open_world_hint=False`) for **Claude Desktop**, **Cursor**, **Antigravity**, **Windsurf**, or any MCP-compatible agent gateway.

### One-Line Install in Claude Code

```bash
claude mcp add --transport stdio uk-statutory-rag -- uvx --from "uk-statutory-rag[mcp]" uk-statutory-rag-mcp
```

### Zero-Install Execution with `uvx`

```bash
uvx --from "uk-statutory-rag[mcp]" uk-statutory-rag-mcp
```

Or with PDF table extraction enabled (pin `pymupdf<2` on macOS/Python 3.14 if source builds fail on `pymupdf 2.2`):

```bash
uvx --with "pymupdf<2" --from "uk-statutory-rag[mcp]" uk-statutory-rag-mcp
```

### VS Code (`MCP: Open User Configuration` or `.vscode/mcp.json`)

```json
{
  "servers": {
    "uk-statutory-rag": {
      "type": "stdio",
      "command": "uvx",
      "args": ["--from", "uk-statutory-rag[mcp]", "uk-statutory-rag-mcp"]
    }
  }
}
```

### Claude Desktop / Cursor / Antigravity `mcpServers` Config

```json
{
  "mcpServers": {
    "uk-statutory-rag": {
      "command": "uvx",
      "args": ["--from", "uk-statutory-rag[mcp]", "uk-statutory-rag-mcp"]
    }
  }
}
```

### Exposed MCP Tools & Resources

| Primitive | Type | What It Does |
| :--- | :--- | :--- |
| `parse_uk_statutory_citations` | Tool (read-only) | Extracts canonical FCA rule codes across 33 sourcebooks + classifies `amends` / `supersedes` / `exempts` / `references` graph edges |
| `verify_statutory_citations` | Tool (read-only) | Verifies `(chunk_id, excerpt)` citations verbatim against retrieved source chunks |
| `extract_regulatory_html_tables` | Tool (read-only) | Reconstructs HTML regulatory tables (`rowspan`/`colspan`) into `[REGULATORY TABLE]` Markdown + JSON |
| `extract_regulatory_pdf_tables` | Tool (read-only) | Decodes base64 PDFs and stitches multi-page continuation headers (`uk-statutory-rag[pdf]`) |
| `parse_statutory_temporal_window` | Tool (read-only) | Parses natural-language UK lookback windows, strips temporal clauses, and checks publication freshness |
| `fca://sourcebooks` | Resource (`application/json`) | Returns the canonical list of 33 supported UK FCA Handbook sourcebooks |

---

## Companion Benchmark Dataset & Empirical Results

Evaluated on the companion 100-task stratified UK FCA benchmark dataset ([`studioarh/uk-fca-statutory-rag-benchmark-100`](https://huggingface.co/datasets/studioarh/uk-fca-statutory-rag-benchmark-100), DOI: [`10.57967/hf/12222`](https://doi.org/10.57967/hf/12222)):

| Metric | Vector Baseline | 2-Way Hybrid RRF | 3-Way Statutory Graph-RRF + Substring Gate |
| :--- | :---: | :---: | :---: |
| **Retrieval Recall@5** (70 grounded tasks) | 47.14% | 52.14% | **62.86% (+33.35% rel)** |
| **Verbatim Citation Correctness** | 11.83% | 13.76% | **100.00%** |
| **Unsupported Claims** (100 tasks) | 128 | 120 | **0 (-100.00%)** |
| **Escalation Recall** (30 adversarial tasks) | 100.00% | 100.00% | **100.00%** |

---

## License & Citation

Released under the **MIT License** (see [LICENSE](LICENSE)).

```bibtex
@software{rehman2026ukstatutoryrag,
  author       = {Rehman, Abdul},
  title        = {uk-statutory-rag: Deterministic UK FCA Statutory Parsing, Table Stitching, Temporal Freshness, Citation Verification and MCP Server},
  year         = {2026},
  version      = {0.2.0},
  doi          = {10.5281/zenodo.24919497},
  url          = {https://github.com/studioarh/uk-statutory-rag}
}
```
