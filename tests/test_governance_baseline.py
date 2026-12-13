"""Regression controls for the issue #3 governance dossier."""
from __future__ import annotations

import base64
import copy
import hashlib
import importlib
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
    snapshots = baseline.load_snapshots(ROOT)
    matrix = load("docs/governance/obligation-matrix.json")
    checkpoints = load("docs/governance/baseline-checkpoints.json")

    baseline.validate_hashes(snapshots)
    baseline.validate_matrix(ROOT, snapshots, matrix)
    baseline.validate_checkpoints(ROOT, checkpoints)

    assert len(snapshots["origins"]) == 49
    assert {row["number"] for row in snapshots["epics"]} == {212, 244}
    assert [row["id"] for row in checkpoints["checkpoints"]] == ["B0", "B1", "G0"]


def test_source_hash_tampering_is_rejected():
    snapshots = baseline.load_snapshots(ROOT)
    original = baseline.decoded(snapshots["origins"][0]["body"]["text_base64"])
    snapshots["origins"][0]["body"]["text_base64"] = baseline.encoded(original + "\n# changed")

    with pytest.raises(ValueError, match="hash do corpo"):
        baseline.validate_hashes(snapshots)


def test_duplicate_origin_cannot_hide_as_a_different_owner():
    snapshots = baseline.load_snapshots(ROOT)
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
    snapshots = baseline.load_snapshots(ROOT)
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


def test_snapshot_shards_round_trip_and_fit_github_contents_api(tmp_path):
    snapshots = baseline.load_snapshots(ROOT)
    baseline.write_snapshots(tmp_path, snapshots)

    assert baseline.load_snapshots(tmp_path) == snapshots
    for path in (tmp_path / baseline.DOSSIER).glob("*.json"):
        assert path.stat().st_size < 1024 * 1024


def test_snapshot_shards_reject_missing_or_modified_files(tmp_path):
    snapshots = baseline.load_snapshots(ROOT)
    baseline.write_snapshots(tmp_path, snapshots)
    shard = tmp_path / baseline.DOSSIER / "source-origins-01.json"
    original = shard.read_bytes()
    shard.write_bytes(original + b" ")
    with pytest.raises(ValueError, match="hash ou tamanho divergente"):
        baseline.load_snapshots(tmp_path)
    shard.unlink()
    with pytest.raises(FileNotFoundError):
        baseline.load_snapshots(tmp_path)


def test_trusted_review_freezes_all_snapshot_files(monkeypatch):
    monkeypatch.syspath_prepend(str(ROOT / "scripts"))
    reviewer = importlib.import_module("verify_session_review")
    paths = [baseline.SNAPSHOTS, *(
        path.relative_to(ROOT) for path in sorted((ROOT / baseline.DOSSIER).glob("source-origins-*.json"))
    )]

    def contents_api(endpoint):
        prefix = "/repos/owner/repo/contents/"
        assert endpoint.startswith(prefix)
        path = endpoint[len(prefix):].split("?", 1)[0]
        data = (ROOT / path).read_bytes()
        return {
            "type": "file",
            "encoding": "base64" if len(data) < 1024 * 1024 else "none",
            "content": base64.b64encode(data).decode("ascii") if len(data) < 1024 * 1024 else "",
            "sha": "a" * 40,
        }

    monkeypatch.setattr(reviewer, "api", contents_api)
    files = [{"status": "added", "filename": str(path)} for path in paths]
    frozen, _ = reviewer.freeze_files("owner/repo", files, "b" * 40, "a" * 40)
    assert len(frozen) == len(paths)
    for path in paths:
        assert frozen[f"head/{path}"] == (ROOT / path).read_text(encoding="utf-8")


@pytest.mark.parametrize("mutation", ["blob", "base", "empty", "credit", "duplicate", "detail"])
def test_matrix_refuses_false_credit_and_drift(mutation):
    snapshots = baseline.load_snapshots(ROOT)
    matrix = load("docs/governance/obligation-matrix.json")
    row = matrix["rows"][0]
    if mutation == "blob":
        row["main_paths"][0]["blob_sha"] = "0" * 40
    elif mutation == "base":
        row["main_identity"]["head_sha"] = "0" * 40
    elif mutation == "empty":
        row["main_paths"] = []
        row["main_tests"] = []
    elif mutation == "credit":
        row["disposition"] = "integrated-baseline"
    elif mutation == "duplicate":
        row["obligations"].append(row["obligations"][0])
    else:
        row["obligation_details"][0]["disposition"] = "accepted"
    with pytest.raises(ValueError):
        baseline.validate_matrix(ROOT, snapshots, matrix)


def test_coordinated_omission_of_extracted_obligation_is_rejected():
    snapshots = baseline.load_snapshots(ROOT)
    snapshots["origins"][0]["obligations"].pop()
    with pytest.raises(ValueError, match="obrigações extraídas"):
        baseline.validate_hashes(snapshots)


@pytest.mark.parametrize("mutation", ["job", "run", "denominator", "fixture", "metric"])
def test_checkpoint_rejects_mixed_or_fabricated_attribution(mutation):
    checkpoints = load("docs/governance/baseline-checkpoints.json")
    row = checkpoints["checkpoints"][0]
    if mutation == "job":
        row["jobs"].append(copy.deepcopy(row["jobs"][0]))
    elif mutation == "run":
        row["workflow"]["run_id"] = checkpoints["checkpoints"][1]["workflow"]["run_id"]
    elif mutation == "denominator":
        row["attribution"]["operations"]["denominator_identity"]["passed_cases"] = -1
    elif mutation == "fixture":
        row["attribution"]["fixture_flows"]["not_observed_in_run"] = False
    else:
        row["metric_coverage"]["subprocesses"] = {"status": "observed", "value": 0}
    with pytest.raises(ValueError):
        baseline.validate_checkpoints(ROOT, checkpoints)


def test_full_source_coverage_is_rederived():
    snapshots = baseline.load_snapshots(ROOT)
    coverage = load("docs/governance/source-coverage.json")
    baseline.validate_coverage(snapshots, coverage)
    assert len(coverage["rows"]) == 53
    assert any(span[2] == "UNKNOWN" for row in coverage["rows"]
               for document in row["documents"] for span in document["spans"])
    coverage["rows"][0]["documents"][0]["spans"].pop()
    with pytest.raises(ValueError, match="trecho omitido"):
        baseline.validate_coverage(snapshots, coverage)


def test_individual_candidate_evidence_is_not_approval():
    snapshots = baseline.load_snapshots(ROOT)
    matrix = load("docs/governance/obligation-matrix.json")
    row = next(row for row in matrix["rows"] if row["source_number"] == 245)
    detail = next(item for item in row["obligation_details"] if "candidate_evidence" in item)
    assert detail["disposition"] == "UNKNOWN"
    detail["candidate_evidence"]["main_test"]["symbol"] = "fake_test"
    with pytest.raises(ValueError, match="disposição individual divergente"):
        baseline.validate_matrix(ROOT, snapshots, matrix)


def test_static_context_bytes_cannot_be_fabricated():
    checkpoints = load("docs/governance/baseline-checkpoints.json")
    checkpoints["checkpoints"][0]["static_context_bytes"][0]["bytes"] += 1
    with pytest.raises(ValueError, match="orçamento estático"):
        baseline.validate_checkpoints(ROOT, checkpoints)


def test_manual_reconciliation_binds_omitted_source_lines():
    snapshots = baseline.load_snapshots(ROOT)
    coverage = load("docs/governance/source-coverage.json")
    manual = load("docs/governance/manual-obligations.json")
    baseline.validate_manual_obligations(ROOT, snapshots, coverage, manual)
    manual["rows"].pop()
    with pytest.raises(ValueError, match="âncora omitida"):
        baseline.validate_manual_obligations(ROOT, snapshots, coverage, manual)


def test_manual_obligation_refuses_changed_source_text():
    snapshots = baseline.load_snapshots(ROOT)
    coverage = load("docs/governance/source-coverage.json")
    manual = load("docs/governance/manual-obligations.json")
    manual["rows"][0]["text"] += " altered"
    with pytest.raises(ValueError, match="linha omitida"):
        baseline.validate_manual_obligations(ROOT, snapshots, coverage, manual)


def test_partial_readback_cannot_claim_full_source_coverage():
    snapshots = baseline.load_snapshots(ROOT)
    receipt = load("docs/governance/source-readback.json")
    baseline.validate_source_readback(snapshots, receipt)
    receipt["rows"].pop()
    receipt["scope"] = "partial-readback"
    receipt["remaining_sources"] = 0
    with pytest.raises(ValueError, match="denominador"):
        baseline.validate_source_readback(snapshots, receipt)


def test_complete_readback_cannot_claim_omitted_source_or_altered_comment():
    snapshots = baseline.load_snapshots(ROOT)
    receipt = load("docs/governance/source-readback.json")
    incomplete = copy.deepcopy(receipt)
    incomplete["rows"].pop()
    incomplete["remaining_sources"] = 1
    with pytest.raises(ValueError, match="denominador"):
        baseline.validate_source_readback(snapshots, incomplete)
    row = next(row for row in receipt["rows"] if row["comment_digests"])
    row["comment_digests"][0]["sha256"] = "0" * 64
    with pytest.raises(ValueError, match="digests de comentários"):
        baseline.validate_source_readback(snapshots, receipt)


def test_original_pytest_summary_cannot_be_reassigned():
    checkpoints = load("docs/governance/baseline-checkpoints.json")
    checkpoints["checkpoints"][0]["metrics_readback"]["run_id"] = checkpoints["checkpoints"][1]["workflow"]["run_id"]
    with pytest.raises(ValueError, match="outro material"):
        baseline.validate_checkpoints(ROOT, checkpoints)


@pytest.mark.parametrize("change", ["missing", "extra", "duplicate", "wrong-blob"])
def test_checkpoints_refuse_unbound_flow_scenarios(change):
    checkpoints = load("docs/governance/baseline-checkpoints.json")
    fixture = checkpoints["checkpoints"][0]["attribution"]["fixture_flows"]
    if change == "missing":
        fixture["scenarios"].remove("recovery")
    elif change == "extra":
        fixture["scenarios"].append("resume")
    elif change == "duplicate":
        fixture["scenarios"].append("recovery")
    else:
        fixture["source_blob_sha"] = "0" * 40
    with pytest.raises(ValueError, match="cenários ou origem da fixture divergem"):
        baseline.validate_checkpoints(ROOT, checkpoints)


def test_checkpoint_does_not_label_terminal_pytest_counts_as_junit_total():
    checkpoints = load("docs/governance/baseline-checkpoints.json")
    checkpoints["checkpoints"][0]["attribution"]["operations"]["denominator"] = "total JUnit"
    with pytest.raises(ValueError, match="escopo do denominador divergente"):
        baseline.validate_checkpoints(ROOT, checkpoints)


@pytest.mark.parametrize("change", ["body-hash", "wrong-comment-id", "omitted-comment"])
def test_manual_reconciliation_checks_comment_identity_and_coverage(change):
    snapshots = baseline.load_snapshots(ROOT)
    coverage = load("docs/governance/source-coverage.json")
    manual = load("docs/governance/manual-obligations.json")
    index = next(i for i, row in enumerate(manual["rows"]) if row["source_location"].startswith("comment:"))
    row = manual["rows"][index]
    if change == "body-hash":
        row["source_sha256"] = next(s["body"]["sha256"] for s in snapshots["origins"]
                                   if s["number"] == row["source_number"])
    elif change == "wrong-comment-id":
        row["id"] = row["id"].replace("C7292557144", "C7292593607")
    else:
        manual["rows"].pop(index)
    with pytest.raises(ValueError, match=r"origem divergente|identidade da âncora|âncora omitida"):
        baseline.validate_manual_obligations(ROOT, snapshots, coverage, manual)


@pytest.mark.parametrize("number", (88, 245))
def test_reviewed_gaps_are_specific_and_never_transfer_acceptance(number):
    sources = baseline.load_snapshots(ROOT)["origins"]
    source = next(row for row in sources if row["number"] == number)
    details = baseline.obligation_details(source)
    assert len(details) == len({row["reason"] for row in details}) == 35
    assert all(row["reason"] != baseline.REVIEW_REASON and row["disposition"] == "UNKNOWN" for row in details)

    changed = copy.deepcopy(source)
    changed["body"]["sha256"] = "0" * 64
    assert all(row["reason"] == baseline.REVIEW_REASON for row in baseline.obligation_details(changed))

    matrix = load("docs/governance/obligation-matrix.json")
    row = next(row for row in matrix["rows"] if row["source_number"] == number)
    row["obligation_details"][0]["reason"] = row["obligation_details"][1]["reason"]
    with pytest.raises(ValueError, match="disposição individual divergente"):
        baseline.validate_matrix(ROOT, baseline.load_snapshots(ROOT), matrix)
