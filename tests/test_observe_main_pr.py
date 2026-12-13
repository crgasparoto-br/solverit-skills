"""Read-only main-branch technical observation contract."""
from __future__ import annotations

import base64
import copy
import hashlib
import importlib.util
import json
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "observe_main_pr.py"
spec = importlib.util.spec_from_file_location("observe_main_pr", SCRIPT)
assert spec and spec.loader
observer = importlib.util.module_from_spec(spec)
spec.loader.exec_module(observer)

REPOSITORY = "crgasparoto-br/solverskills"
BASE = "b" * 40
HEAD = "a" * 40
PREVIEW = "c" * 40
API_ROOT = "https://" + "api." + "github.com"


def blob(data: bytes) -> dict:
    sha = hashlib.sha1(
        b"blob " + str(len(data)).encode("ascii") + b"\0" + data,
        usedforsecurity=False,
    ).hexdigest()
    return {
        "type": "file",
        "sha": sha,
        "encoding": "base64",
        "content": base64.b64encode(data).decode("ascii"),
    }


class Fixture:
    def __init__(self) -> None:
        self.calls: list[str] = []
        self.pr = {
            "state": "open",
            "draft": True,
            "base": {
                "ref": "main",
                "sha": BASE,
                "repo": {"full_name": REPOSITORY},
            },
            "head": {
                "sha": HEAD,
                "repo": {"full_name": REPOSITORY},
            },
            "merge_commit_sha": PREVIEW,
        }
        self.checks = {"total_count": 2, "check_runs": []}
        self.runs = {}
        self.jobs = {}
        for index, name in enumerate(observer.TECHNICAL, start=1):
            run_id, job_id, check_id = 100 + index, 200 + index, index
            self.checks["check_runs"].append({
                "id": check_id,
                "name": name,
                "head_sha": HEAD,
                "check_suite": {"id": 300 + index},
                "details_url": (
                    f"https://github.com/{REPOSITORY}/actions/runs/{run_id}/job/{job_id}"
                ),
                "app": {"id": observer.APP_ID},
                "status": "completed",
                "conclusion": "success",
            })
            self.runs[str(run_id)] = {
                "id": run_id,
                "path": observer.EXPECTED_WORKFLOWS[name] + "@refs/pull/1/merge",
                "head_sha": HEAD,
                "event": "pull_request",
                "check_suite_id": 300 + index,
                "run_attempt": 2,
                "status": "completed",
                "conclusion": "success",
                "pull_requests": [{"number": 1, "base": {"sha": BASE}}],
            }
            self.jobs[str(job_id)] = {
                "id": job_id,
                "run_id": run_id,
                "run_attempt": 2,
                "name": name,
                "status": "completed",
                "conclusion": "success",
                "check_run_url": (
                    f"{API_ROOT}/repos/{REPOSITORY}/check-runs/{check_id}"
                ),
            }
        self.workflow = {
            path: blob(f"name: official {Path(path).name}\n".encode())
            for path in observer.EXPECTED_WORKFLOWS.values()
        }
        self.rules = [{"type": "required_status_checks", "parameters": {}}]
        self.branch_protection = {"required_status_checks": {"contexts": list(observer.TECHNICAL)}}

    def api(self, path: str) -> object:
        self.calls.append(path)
        if path == f"/repos/{REPOSITORY}/pulls/1":
            return copy.deepcopy(self.pr)
        for tree_sha, sha in (("e" * 40, BASE), ("f" * 40, HEAD), ("1" * 40, PREVIEW)):
            if path == f"/repos/{REPOSITORY}/git/commits/{sha}":
                return {"sha": sha, "tree": {"sha": tree_sha}}
        if path.endswith(f"/commits/{HEAD}/check-runs?per_page=100"):
            return copy.deepcopy(self.checks)
        for path_name, data in self.workflow.items():
            if path == f"/repos/{REPOSITORY}/contents/{path_name}?ref={BASE}":
                return copy.deepcopy(data)
            if path == f"/repos/{REPOSITORY}/contents/{path_name}?ref={HEAD}":
                return copy.deepcopy(data)
        prefix = f"/repos/{REPOSITORY}/actions/runs/"
        if path.startswith(prefix):
            return copy.deepcopy(self.runs[path.removeprefix(prefix)])
        prefix = f"/repos/{REPOSITORY}/actions/jobs/"
        if path.startswith(prefix):
            return copy.deepcopy(self.jobs[path.removeprefix(prefix)])
        if path == f"/repos/{REPOSITORY}/rules/branches/main":
            return copy.deepcopy(self.rules)
        if path == f"/repos/{REPOSITORY}/branches/main/protection":
            return copy.deepcopy(self.branch_protection)
        raise AssertionError(f"unexpected API path: {path}")


def observe(fixture: Fixture) -> dict:
    return observer.observe(
        REPOSITORY,
        1,
        BASE,
        "read-only-fixture",
        pilot_policy_path=ROOT / observer.POLICY_PATH,
        api=fixture.api,
        authenticate=lambda *_args, **_kwargs: True,
    )


def test_positive_observation_is_bounded_and_never_claims_approval():
    fixture = Fixture()
    report = observe(fixture)
    assert report["assurance"] == "technical-observation-only"
    assert report["approval_claimed"] is False
    assert report["write_actions"] == []
    assert report["technical_observation"]["state"] == "ready"
    assert report["technical_observation"]["initial_state"] == "ready"
    assert report["identity"]["stable_across_bounded_readback"] is True
    assert report["identity"]["draft"] is True
    assert report["protection"]["stable_across_bounded_readback"] is True
    assert report["integration_decision"]["authorized"] is False
    assert report["integration_decision"]["state"] == "blocked"
    assert observer.exit_code(report) == observer.READY
    assert all(item["provenance"]["run_attempt"] == 2
               for item in report["technical_observation"]["required_checks"])
    assert fixture.calls.count(f"/repos/{REPOSITORY}/pulls/1") == 2
    assert fixture.calls.count(
        f"/repos/{REPOSITORY}/commits/{HEAD}/check-runs?per_page=100"
    ) == 2


@pytest.mark.parametrize("state,conclusion,expected", [
    ("in_progress", None, "pending"),
    ("queued", None, "pending"),
    ("completed", "failure", "blocked"),
    ("completed", "skipped", "blocked"),
    ("completed", "neutral", "blocked"),
])
def test_latest_official_check_state_is_discriminated(state, conclusion, expected):
    fixture = Fixture()
    fixture.checks["check_runs"][1].update(status=state, conclusion=conclusion)
    fixture.runs["102"].update(status=state, conclusion=conclusion)
    fixture.jobs["202"].update(status=state, conclusion=conclusion)
    assert observe(fixture)["technical_observation"]["state"] == expected


def test_missing_exact_head_check_is_not_success():
    fixture = Fixture()
    fixture.checks["total_count"] = 1
    fixture.checks["check_runs"].pop()
    report = observe(fixture)
    assert report["technical_observation"]["state"] == "pending"
    assert report["technical_observation"]["required_checks"][-1]["state"] == "missing"
    assert observer.exit_code(report) == observer.PENDING


def test_untrusted_publisher_and_truncated_inventory_are_blocked():
    fixture = Fixture()
    fixture.checks["check_runs"][0]["app"]["id"] = 999
    report = observe(fixture)
    assert report["technical_observation"]["state"] == "blocked"
    assert "publisher" in report["technical_observation"]["required_checks"][0]["diagnosis"]

    fixture = Fixture()
    fixture.checks["total_count"] = 3
    assert observe(fixture)["technical_observation"]["state"] == "blocked"
    assert "truncated" in observe(fixture)["technical_observation"]["diagnosis"]


def test_candidate_changed_workflow_is_rejected_even_with_green_check():
    fixture = Fixture()
    workflow = observer.EXPECTED_WORKFLOWS[observer.TECHNICAL[0]]
    fixture.workflow[workflow] = blob(b"trusted base\n")
    original_api = fixture.api

    def changed(path: str) -> object:
        if path == f"/repos/{REPOSITORY}/contents/{workflow}?ref={HEAD}":
            return blob(b"candidate changed\n")
        return original_api(path)

    fixture.api = changed
    report = observe(fixture)
    assert report["technical_observation"]["state"] == "blocked"
    assert "trusted base" in report["technical_observation"]["required_checks"][0]["diagnosis"]


def test_run_attempt_and_job_mismatch_are_blocked():
    fixture = Fixture()
    fixture.jobs["201"]["run_attempt"] = 1
    report = observe(fixture)
    assert report["technical_observation"]["state"] == "blocked"
    assert "attempt" in report["technical_observation"]["required_checks"][0]["diagnosis"]


def test_head_change_between_bounded_readbacks_blocks():
    fixture = Fixture()
    original = fixture.api
    pull_reads = 0

    def drift(path: str) -> object:
        nonlocal pull_reads
        if path == f"/repos/{REPOSITORY}/pulls/1":
            pull_reads += 1
            if pull_reads == 2:
                changed = copy.deepcopy(fixture.pr)
                changed["head"]["sha"] = "d" * 40
                return changed
        if path == f"/repos/{REPOSITORY}/git/commits/{'d' * 40}":
            return {"sha": "d" * 40, "tree": {"sha": "2" * 40}}
        if path == f"/repos/{REPOSITORY}/commits/{'d' * 40}/check-runs?per_page=100":
            return {"total_count": 0, "check_runs": []}
        return original(path)

    fixture.api = drift
    report = observe(fixture)
    assert report["identity"]["stable_across_bounded_readback"] is False
    assert report["technical_observation"]["state"] == "blocked"


def test_merge_preview_change_blocks_the_second_identity_read():
    fixture = Fixture()
    original = fixture.api
    pulls = 0

    def drift(path: str) -> object:
        nonlocal pulls
        if path == f"/repos/{REPOSITORY}/pulls/1":
            pulls += 1
            if pulls == 2:
                changed = copy.deepcopy(fixture.pr)
                changed["merge_commit_sha"] = "d" * 40
                return changed
        if path == f"/repos/{REPOSITORY}/git/commits/{'d' * 40}":
            return {"sha": "d" * 40, "tree": {"sha": "2" * 40}}
        return original(path)

    fixture.api = drift
    report = observe(fixture)
    assert report["identity"]["stable_across_bounded_readback"] is False
    assert report["technical_observation"]["state"] == "blocked"


def test_absent_protection_remains_non_authorizing(monkeypatch):
    fixture = Fixture()
    original = fixture.api

    def no_rule(path: str) -> object:
        if path == f"/repos/{REPOSITORY}/rules/branches/main":
            return []
        if path == f"/repos/{REPOSITORY}/branches/main/protection":
            return {}
        return original(path)

    fixture.api = no_rule
    report = observer.observe(
        REPOSITORY,
        1,
        BASE,
        "read-only-fixture",
        pilot_policy_path=ROOT / observer.POLICY_PATH,
        api=fixture.api,
        authenticate=lambda *_args, **_kwargs: True,
    )
    assert report["technical_observation"]["state"] == "ready"
    assert report["integration_decision"]["authorized"] is False
    assert "effective-main-protection-not-observed" in report["integration_decision"]["reasons"]


def test_effective_protection_must_name_both_technical_checks():
    fixture = Fixture()
    fixture.branch_protection["required_status_checks"]["contexts"] = [observer.TECHNICAL[0]]
    report = observe(fixture)
    assert report["technical_observation"]["state"] == "ready"
    assert report["protection"]["technical_checks_enforced"] is False
    assert report["integration_decision"]["authorized"] is False


@pytest.mark.parametrize("mutation,reason", [
    (lambda data: data.update(repository="crgasparoto-br/skill"), "foreign repository"),
    (lambda data: data["technical_observation"]["required_checks"].pop(), "two official"),
    (lambda data: data["independent_review"].update(same_candidate_cannot_approve=False),
     "operator-attested"),
    (lambda data: data["independent_review"].update(mode="single-operator"),
     "operator-attested"),
    (lambda data: data["independent_review"].update(operators=[]),
     "operator-attested"),
    (lambda data: data["integration_decision"].update(automatic=True), "automatic"),
])
def test_policy_rejects_authority_downgrades(mutation, reason):
    policy = json.loads((ROOT / observer.POLICY_PATH).read_text())
    mutation(policy)
    with pytest.raises(ValueError, match=reason):
        observer.validate_policy(json.dumps(policy).encode(), REPOSITORY)


def test_policy_rejects_duplicate_json_keys():
    raw = (ROOT / observer.POLICY_PATH).read_bytes()
    with pytest.raises(ValueError, match="duplicate"):
        observer.validate_policy(raw.replace(b'"schema_version": 1,',
                                            b'"schema_version": 1, "schema_version": 1,'),
                                 REPOSITORY)


def test_policy_and_read_only_observer_are_documented_at_both_authority_surfaces():
    policy = observer.POLICY_PATH
    command = "scripts/observe_main_pr.py"
    agents = (ROOT / "AGENTS.md").read_text(encoding="utf-8")
    security = (ROOT / "docs" / "SECURITY.md").read_text(encoding="utf-8")
    for document in (agents, security):
        assert policy in document
        assert command in document
    assert "ready" in agents and "nunca" in agents
    assert "não é autorização de integração" in security


@pytest.mark.parametrize("repository", [
    "crgasparoto-br/solverit-skills",
    "other-owner/solverskills",
])
def test_policy_requires_the_canonical_repo_after_rename(repository):
    raw = (ROOT / observer.POLICY_PATH).read_bytes()
    assert observer.validate_policy(raw, REPOSITORY)["repository"] == REPOSITORY
    with pytest.raises(ValueError, match="foreign repository"):
        observer.validate_policy(raw, repository)
