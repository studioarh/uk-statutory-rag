from __future__ import annotations

import re
from collections.abc import Mapping, Sequence
from dataclasses import dataclass


def normalize_whitespace(text: str) -> str:
    """Collapse consecutive whitespace runs to single spaces and strip ends."""
    return re.sub(r"\s+", " ", text).strip()


@dataclass(frozen=True)
class CitationVerificationResult:
    is_valid: bool
    verified_count: int
    failed_reasons: tuple[str, ...] = ()


def verify_citation_exact_match(
    cited_excerpt: str,
    retrieved_chunk_texts: Sequence[str],
) -> bool:
    """Return True if `cited_excerpt` matches any retrieved chunk verbatim after whitespace normalization."""
    clean_citation = normalize_whitespace(cited_excerpt)
    if not clean_citation:
        return False
    return any(
        clean_citation in normalize_whitespace(chunk_text) for chunk_text in retrieved_chunk_texts
    )


def verify_citations(
    citations: Sequence[tuple[str, str]],
    chunks_by_id: Mapping[str, str],
) -> CitationVerificationResult:
    """Verify `(chunk_id, excerpt)` pairs against a mapping of retrieved source chunks."""
    if not citations:
        return CitationVerificationResult(
            is_valid=False,
            verified_count=0,
            failed_reasons=("Answered response must contain at least one citation.",),
        )

    verified = 0
    failures: list[str] = []

    for chunk_id, excerpt in citations:
        chunk_text = chunks_by_id.get(chunk_id)
        if chunk_text is None:
            failures.append(
                f"Citation references chunk_id '{chunk_id}' which was not part of the retrieval set."
            )
            continue

        norm_excerpt = normalize_whitespace(excerpt)
        norm_chunk = normalize_whitespace(chunk_text)
        if not norm_excerpt or norm_excerpt not in norm_chunk:
            failures.append(
                f"Citation excerpt for chunk '{chunk_id}' is not a verbatim substring of the stored chunk text."
            )
            continue

        verified += 1

    return CitationVerificationResult(
        is_valid=len(failures) == 0,
        verified_count=verified,
        failed_reasons=tuple(failures),
    )
