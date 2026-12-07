from __future__ import annotations

from uk_statutory_rag import (
    FCA_SOURCEBOOKS,
    CitationRelationType,
    extract_primary_rule_code,
    extract_statutory_references,
    normalize_rule_code,
)


def test_sourcebook_inventory_contains_all_33_books() -> None:
    assert len(FCA_SOURCEBOOKS) == 33
    assert {"SYSC", "PRIN", "DISP", "ESG", "MAR", "SUP", "CONC", "MCOB"}.issubset(
        set(FCA_SOURCEBOOKS)
    )


def test_normalize_rule_code_uppercases_and_formats() -> None:
    assert normalize_rule_code("sysc", "15a", "2", "1", "r") == "SYSC 15A.2.1R"
    assert normalize_rule_code("prin", "2a", "9") == "PRIN 2A.9"


def test_extract_primary_rule_code_from_chunk_and_heading() -> None:
    chunk_text = "SYSC 15A.2.1R(2): A firm must identify its important business services."
    assert extract_primary_rule_code(chunk_text) == "SYSC 15A.2.1R"

    fallback_text = "A firm must ensure communications are fair, clear and not misleading."
    assert (
        extract_primary_rule_code(fallback_text, section_heading="PRIN 2A.5 Consumer Understanding")
        == "PRIN 2A.5"
    )
    assert extract_primary_rule_code(fallback_text, section_heading="General Introduction") is None


def test_extract_statutory_references_classifies_relations_without_comma_bleed() -> None:
    passage = (
        "SYSC 15A.2.1R(1)(a) amends SYSC 15A.1.3G to clarify impact tolerances, "
        "supersedes DISP 1.6.1G for incident reporting, "
        "exempts small firms from ESG 4.3.1R where thresholds apply, "
        "and operates alongside PRIN 2A.9.4G."
    )

    refs = extract_statutory_references(passage)
    by_code = {r.canonical_code: r for r in refs}

    assert "SYSC 15A.2.1R" in by_code
    assert by_code["SYSC 15A.2.1R"].relation_type == CitationRelationType.REFERENCES
    assert by_code["SYSC 15A.1.3G"].relation_type == CitationRelationType.AMENDS
    assert by_code["DISP 1.6.1G"].relation_type == CitationRelationType.SUPERSEDES
    assert by_code["ESG 4.3.1R"].relation_type == CitationRelationType.EXEMPTS
    assert by_code["PRIN 2A.9.4G"].relation_type == CitationRelationType.REFERENCES


def test_extract_statutory_references_empty_input() -> None:
    assert extract_statutory_references("") == []
