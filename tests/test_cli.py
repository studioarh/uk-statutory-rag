from __future__ import annotations

import json
from pathlib import Path

import pytest

from uk_statutory_rag.cli import main


def test_cli_parse_rules(capsys: pytest.CaptureFixture[str]) -> None:
    exit_code = main(
        [
            "parse-rules",
            "--text",
            "SYSC 15A.2.1R amends SYSC 15A.1.3G and operates alongside PRIN 2A.9.4G.",
        ]
    )
    assert exit_code == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["primary_rule_code"] == "SYSC 15A.2.1R"
    codes = {r["canonical_code"]: r["relation_type"] for r in payload["references"]}
    assert codes["SYSC 15A.1.3G"] == "amends"
    assert codes["PRIN 2A.9.4G"] == "references"


def test_cli_extract_tables_html(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    html_file = tmp_path / "schedule.html"
    html_file.write_text(
        "<html><body><table>"
        "<thead><tr><th>Rule</th><th>Deadline</th></tr></thead>"
        "<tbody><tr><td>DISP 1.6.2R</td><td>8 weeks</td></tr></tbody>"
        "</table></body></html>",
        encoding="utf-8",
    )

    exit_code = main(["extract-tables", "--file", str(html_file), "--format", "json"])
    assert exit_code == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["table_count"] == 1
    assert payload["tables"][0]["headers"] == ["Rule", "Deadline"]
    assert payload["tables"][0]["rows"] == [["DISP 1.6.2R", "8 weeks"]]


def test_cli_check_freshness(capsys: pytest.CaptureFixture[str]) -> None:
    exit_code = main(
        [
            "check-freshness",
            "--query",
            "What SYSC updates were published in the last 30 days?",
            "--published-at",
            "2026-11-25",
            "--reference-date",
            "2026-12-01",
        ]
    )
    assert exit_code == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["requested_window_days"] == 30
    assert payload["stripped_query"] == "What SYSC updates were published?"
    assert payload["is_within_window"] is True
