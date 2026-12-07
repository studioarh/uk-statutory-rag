from __future__ import annotations

from uk_statutory_rag import (
    normalize_whitespace,
    verify_citation_exact_match,
    verify_citations,
)


def test_normalize_whitespace() -> None:
    assert normalize_whitespace("  SYSC\n  15A.2.1R \t rule  ") == "SYSC 15A.2.1R rule"


def test_verify_citation_exact_match() -> None:
    chunks = [
        "Firms must respond\n  to eligible   complaints within 8 weeks.",
        "Under DISP rules, a final response letter is mandatory.",
    ]
    assert verify_citation_exact_match("respond to eligible complaints within 8 weeks", chunks)
    assert verify_citation_exact_match("respond\nto eligible complaints", chunks)
    assert not verify_citation_exact_match("respond within 12 weeks", chunks)
    assert not verify_citation_exact_match("", chunks)
    assert not verify_citation_exact_match("   \n\t  ", chunks)


def test_verify_citations_valid_and_failure_modes() -> None:
    chunks_by_id = {
        "c1": "Under SYSC 15A.2.1R, a firm must identify\n  each important business service.",
        "c2": "Under DISP 1.6.2R, firms must send a final response within 8 weeks.",
    }

    ok = verify_citations(
        citations=[
            ("c1", "identify each important business service"),
            ("c2", "final response within 8 weeks"),
        ],
        chunks_by_id=chunks_by_id,
    )
    assert ok.is_valid is True
    assert ok.verified_count == 2
    assert ok.failed_reasons == ()

    empty = verify_citations(citations=[], chunks_by_id=chunks_by_id)
    assert empty.is_valid is False
    assert empty.verified_count == 0
    assert len(empty.failed_reasons) == 1

    bad = verify_citations(
        citations=[
            ("c1", "identify each important business service"),
            ("c999", "missing chunk"),
            ("c2", "final response within 4 weeks"),
        ],
        chunks_by_id=chunks_by_id,
    )
    assert bad.is_valid is False
    assert bad.verified_count == 1
    assert len(bad.failed_reasons) == 2
