"""Regression controls for the issue #3 governance dossier."""
from __future__ import annotations

import copy
import hashlib
import importlib.util
import json
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location(
    "governance_baseline", ROOT / "scripts" / "governance_baseline.py",
)
assert SPEC and SPEC.loader
baseline = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(baseline)


def digest(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def load(relative: str) -> dict:
    return json.loads((ROOT / relative).read_text(encoding="utf-8"))


def test_frozen_dossier_validates_49_unique_origins_and_checkpoints():
    snapshots = load("docs/governance/source-snapshots.json")
    matrix = load("docs/governance/obligation-matrix.json")
    checkpoints = load("docs/governance/baseline-checkpoints.json")

    baseline.validate_hashes(snapshots)
    baseline.validate_matrix(ROOT, snapshots, matrix)
    baseline.validate_checkpoints(ROOT, checkpoints)

    assert len(snapshots["origins"]) == 49
    assert {row["number"] for row in snapshots["epics"]} == {212, 244}
    assert [row["id"] for row in checkpoints["checkpoints"]] == ["B0", "B1", "G0"]


def test_source_hash_tampering_is_rejected():
    snapshots = load("docs/governance/source-snapshots.json")
    original = baseline.decoded(snapshots["origins"][0]["body"]["text_base64"])
    snapshots["origins"][0]["body"]["text_base64"] = baseline.encoded(original + "\n# changed")

    with pytest.raises(ValueError, match="hash do corpo"):
        baseline.validate_hashes(snapshots)


def test_duplicate_origin_cannot_hide_as_a_different_owner():
    snapshots = load("docs/governance/source-snapshots.json")
    matrix = load("docs/governance/obligation-matrix.json")
    matrix["rows"][1]["source_number"] = matrix["rows"][0]["source_number"]

    with pytest.raises(ValueError, match="duplicada, omitida ou desconhecida"):
        baseline.validate_matrix(ROOT, snapshots, matrix)


def test_stale_checkpoint_sha_and_tree_are_rejected():
    checkpoints = load("docs/governance/baseline-checkpoints.json")
    stale_sha = copy.deepcopy(checkpoints)
    stale_sha["checkpoints"][0]["identity"]["subject_sha"] = "a" * 40
    with pytest.raises(ValueError, match="SHA divergente"):
        baseline.validate_checkpoints(ROOT, stale_sha)

    stale_tree = copy.deepcopy(checkpoints)
    stale_tree["checkpoints"][1]["identity"]["tree_sha"] = "b" * 40
    with pytest.raises(ValueError, match="tree divergente"):
        baseline.validate_checkpoints(ROOT, stale_tree)


def test_checkpoint_without_denominator_cannot_be_counted():
    checkpoints = load("docs/governance/baseline-checkpoints.json")
    del checkpoints["checkpoints"][0]["attribution"]["operations"]["denominator"]

    with pytest.raises(ValueError, match="denominador ausente"):
        baseline.validate_checkpoints(ROOT, checkpoints)


def test_historical_approval_is_never_transferred():
    snapshots = load("docs/governance/source-snapshots.json")
    matrix = load("docs/governance/obligation-matrix.json")
    matrix["rows"][0]["approval"] = "accepted-in-successor"

    with pytest.raises(ValueError, match="aprovação histórica transferida"):
        baseline.validate_matrix(ROOT, snapshots, matrix)


def test_obligation_hash_is_bound_to_normalized_source_text():
    body = "- medir custo\n- rejeitar denominador inválido\n"
    rows = baseline.extract_obligations(3, "## Escopo\n" + body, [])

    assert [row["text"] for row in rows] == [
        "medir custo",
        "rejeitar denominador inválido",
    ]
    assert all(row["sha256"] == digest(row["text"]) for row in rows)
