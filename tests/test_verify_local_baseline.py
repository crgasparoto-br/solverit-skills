"""Defensive controls for the standalone #3 baseline reader."""
from __future__ import annotations

from copy import deepcopy
from pathlib import Path

import pytest

from scripts import verify_local_baseline as baseline


@pytest.fixture
def report(monkeypatch: pytest.MonkeyPatch) -> dict:
    def fake_git(_root: Path, command: str, *args: str) -> bytes:
        if command == "cat-file":
            return b"7" if args[0] == "-s" else b"fixture"
        return b"tree" if args[0].endswith("^{tree}") else b"blob"

    monkeypatch.setattr(baseline, "git", fake_git)
    return {
        "repository": "crgasparoto-br/solverskills",
        "issue": 3,
        "specification_version": 3,
        "measurement_mode": "static Git bytes; not timing, sessions, or CI",
        "checkpoints": [
            {
                "id": point,
                "commit": sha,
                "tree": "tree",
                "normalized_case_denominator": None,
                "denominator_reason": "not supported by static Git measurements",
                "static_context_bytes": [
                    {"path": path, "blob_sha": "blob", "bytes": 7}
                    for path in sorted(baseline.PATHS)
                ],
            }
            for point, sha in baseline.SUBJECTS.items()
        ],
    }


def test_static_reader_accepts_separated_checkpoints(report: dict) -> None:
    assert baseline.verify(Path(), report) == 6


@pytest.mark.parametrize(
    ("field", "replacement", "message"),
    [
        ("commit", "f" * 40, "wrong checkpoint identity"),
        ("tree", "unrelated", "wrong checkpoint identity"),
        ("normalized_case_denominator", 0, "does not justify a test denominator"),
    ],
)
def test_static_reader_refuses_wrong_identity_and_denominator(
    report: dict, field: str, replacement: object, message: str
) -> None:
    report["checkpoints"][0][field] = replacement
    with pytest.raises(ValueError, match=message):
        baseline.verify(Path(), report)


def test_static_reader_refuses_double_count_and_misreported_bytes(report: dict) -> None:
    rows = report["checkpoints"][0]["static_context_bytes"]
    drift = deepcopy(report)
    drift["checkpoints"][0]["static_context_bytes"][0]["bytes"] += 1
    with pytest.raises(ValueError, match="wrong blob or raw byte count"):
        baseline.verify(Path(), drift)
    rows[1] = rows[0]
    with pytest.raises(ValueError, match="missing or duplicate projected path"):
        baseline.verify(Path(), report)


def test_static_reader_rejects_duplicate_json_key() -> None:
    with pytest.raises(ValueError, match="duplicate JSON key"):
        baseline.unique_object([("key", 1), ("key", 2)])


@pytest.mark.parametrize("version", [2, 4, 3.0, "3", None])
def test_static_reader_rejects_incompatible_specification(report: dict, version: object) -> None:
    report["specification_version"] = version
    with pytest.raises(ValueError, match="unsupported specification version"):
        baseline.verify(Path(), report)


def test_static_reader_rejects_duplicate_checkpoint(report: dict) -> None:
    report["checkpoints"][1] = deepcopy(report["checkpoints"][0])
    with pytest.raises(ValueError, match="missing or duplicate checkpoint"):
        baseline.verify(Path(), report)


def test_static_reader_rejects_wrong_blob(report: dict) -> None:
    report["checkpoints"][0]["static_context_bytes"][0]["blob_sha"] = "different"
    with pytest.raises(ValueError, match="wrong blob or raw byte count"):
        baseline.verify(Path(), report)


def test_static_reader_rejects_missing_schema_fields(report: dict) -> None:
    del report["checkpoints"][0]["denominator_reason"]
    with pytest.raises(ValueError, match="invalid checkpoint schema"):
        baseline.verify(Path(), report)


def test_static_reader_rejects_oversized_report(tmp_path: Path) -> None:
    path = tmp_path / "report.json"
    path.write_bytes(b" " * (baseline.MAX_REPORT_BYTES + 1))
    with pytest.raises(ValueError, match="report exceeds the read limit"):
        baseline.load_report(path)


def test_static_reader_rejects_oversized_blob(report: dict, monkeypatch: pytest.MonkeyPatch) -> None:
    original_git = baseline.git

    def fake_large_git(root: Path, command: str, *args: str) -> bytes:
        if command == "cat-file" and args[0] == "-s":
            return str(baseline.MAX_BLOB_BYTES + 1).encode()
        return original_git(root, command, *args)

    monkeypatch.setattr(baseline, "git", fake_large_git)
    with pytest.raises(ValueError, match="blob exceeds the read limit"):
        baseline.verify(Path(), report)
