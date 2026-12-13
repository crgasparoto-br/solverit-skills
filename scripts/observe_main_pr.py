#!/usr/bin/env python3
"""Read-only technical observation for pull requests targeting main."""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import sys
import urllib.error
import urllib.parse
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(ROOT / "entregar-issue" / "scripts"))

from verify_github_completion import github  # noqa: E402 - repository-owned script path
from verify_independent_pr_audit import (  # noqa: E402 - repository-owned legacy gate path
    APP_ID,
    EXPECTED_WORKFLOWS,
    SHA,
    TECHNICAL,
    _authenticated_blob_bytes,
    official_job_matches,
    trusted_workflow_check,
)

POLICY_PATH = ".github/main-branch-review-policy.json"
PENDING = 75
BLOCKED = 2
READY = 0
PENDING_CONCLUSIONS = {None}
PENDING_STATUSES = {"queued", "pending", "in_progress", "requested", "waiting"}


def digest(value: Any) -> str:
    raw = json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def now() -> str:
    return datetime.now(UTC).isoformat().replace("+00:00", "Z")


def strict_object(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f"duplicate policy key: {key}")
        result[key] = value
    return result


def validate_technical_policy(technical: object) -> None:
    if not isinstance(technical, dict) or set(technical) != {
        "mode",
        "required_checks",
        "trusted_app_id",
        "event",
        "exact_head",
        "legacy_handoff_required",
    }:
        raise ValueError("main review technical observation policy is incomplete")
    checks = technical["required_checks"]
    if (
        technical["mode"] != "read-only"
        or technical["trusted_app_id"] != APP_ID
        or technical["event"] != "pull_request"
        or technical["exact_head"] is not True
        or technical["legacy_handoff_required"] is not False
        or not isinstance(checks, list)
        or [item.get("name") for item in checks if isinstance(item, dict)] != list(TECHNICAL)
        or any(
            not isinstance(item, dict)
            or set(item) != {"name", "workflow_path"}
            or EXPECTED_WORKFLOWS.get(item["name"]) != item["workflow_path"]
            for item in checks
        )
    ):
        raise ValueError("main review policy does not select the two official technical jobs")


def validate_independent_policy(independent: object) -> None:
    if (
        not isinstance(independent, dict)
        or set(independent) != {
            "required_for_integration",
            "mode",
            "assurance",
            "acknowledgement",
            "operators",
            "same_candidate_cannot_approve",
            "exact_repository_pull_request_base_head_preview_policy",
            "revocation_reread_required",
            "findings_and_disposition_required",
            "enforcement",
        }
        or independent.get("mode") != "operator-attested-session-review"
        or independent.get("assurance") != "operator-attested-session-review"
        or independent.get("acknowledgement")
        != "separate-context-declared-not-cryptographically-proven"
        or independent.get("required_for_integration") is not True
        or independent.get("same_candidate_cannot_approve") is not True
        or independent.get("exact_repository_pull_request_base_head_preview_policy") is not True
        or independent.get("revocation_reread_required") is not True
        or independent.get("findings_and_disposition_required") is not True
        or independent.get("operators") != [
            {"id": 255721831, "login": "crgasparoto-br"}
        ]
        or independent.get("enforcement")
        != "blocked-until-administrative-bootstrap-and-pilot"
    ):
        raise ValueError("main review policy weakens operator-attested identity or revocation")


def validate_authority_policy(decision: object, installation: object) -> None:
    if (
        not isinstance(decision, dict)
        or set(decision) != {"mode", "automatic", "status", "reasons"}
        or decision.get("mode") != "repository-administrator"
        or decision.get("automatic") is not False
        or decision.get("status") != "blocked"
        or not isinstance(decision.get("reasons"), list)
        or not decision["reasons"]
        or any(not isinstance(reason, str) or not reason.strip()
               for reason in decision["reasons"])
        or not isinstance(installation, dict)
        or set(installation) != {
            "candidate_authority",
            "implementation_installation_and_operational_proof_separate",
            "main_only",
        }
        or installation.get("candidate_authority") is not False
        or installation.get("implementation_installation_and_operational_proof_separate") is not True
        or installation.get("main_only") is not True
    ):
        raise ValueError("main review policy grants forbidden candidate or automatic authority")


def validate_policy(raw: bytes, repository: str) -> dict[str, Any]:
    try:
        policy = json.loads(raw, object_pairs_hook=strict_object)
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise ValueError("main review policy is not valid JSON") from exc
    expected_top = {
        "schema_version",
        "repository",
        "base_ref",
        "mode",
        "technical_observation",
        "independent_review",
        "integration_decision",
        "installation",
    }
    if not isinstance(policy, dict) or set(policy) != expected_top:
        raise ValueError("main review policy has an invalid top-level schema")
    if (
        policy["schema_version"] != 1
        or policy["repository"] != repository
        or policy["base_ref"] != "main"
        or policy["mode"] not in {"prospective-inactive", "active"}
    ):
        raise ValueError("main review policy binds a foreign repository, base or mode")
    validate_technical_policy(policy["technical_observation"])
    validate_independent_policy(policy["independent_review"])
    validate_authority_policy(policy["integration_decision"], policy["installation"])
    return policy


def load_policy(
    repository: str,
    base_sha: str,
    token: str,
    source: Path | None = None,
) -> tuple[dict[str, Any], dict[str, Any]]:
    if source is not None:
        if source.resolve() != (ROOT / POLICY_PATH).resolve():
            raise ValueError("pilot policy must be the repository policy at the canonical path")
        raw = source.read_bytes()
        origin = {"kind": "candidate-pilot-working-tree", "path": POLICY_PATH}
    else:
        blob = github(f"/repos/{repository}/contents/{POLICY_PATH}?ref={base_sha}", token)
        raw = _authenticated_blob_bytes(blob)
        origin = {"kind": "authenticated-base", "sha": base_sha, "path": POLICY_PATH}
    policy = validate_policy(raw, repository)
    origin["sha256"] = hashlib.sha256(raw).hexdigest()
    return policy, origin


def _require_sha(value: object, field: str) -> str:
    if not isinstance(value, str) or not SHA.fullmatch(value):
        raise ValueError(f"invalid {field}")
    return value


def read_identity(repository: str, number: int, base_sha: str, api: Any) -> dict[str, Any]:
    pr = api(f"/repos/{repository}/pulls/{number}")
    if not isinstance(pr, dict) or pr.get("state") != "open":
        raise ValueError("pull request is not open")
    base = pr.get("base")
    head = pr.get("head")
    if not isinstance(base, dict) or not isinstance(head, dict):
        raise ValueError("pull request identity is incomplete")
    if (
        base.get("ref") != "main"
        or (base.get("repo") or {}).get("full_name") != repository
        or (head.get("repo") or {}).get("full_name") != repository
        or base.get("sha") != base_sha
    ):
        raise ValueError("pull request repository, base ref or trusted base SHA changed")
    head_sha = _require_sha(head.get("sha"), "PR HEAD")
    preview_sha = pr.get("merge_commit_sha")
    if preview_sha is None:
        raise ValueError("live merge preview unavailable; evidence is incomplete")
    preview_sha = _require_sha(preview_sha, "merge preview")
    commits = {}
    for label, sha in (("base", base_sha), ("head", head_sha), ("preview", preview_sha)):
        commit = api(f"/repos/{repository}/git/commits/{sha}")
        if (
            not isinstance(commit, dict)
            or commit.get("sha") != sha
            or not isinstance(commit.get("tree"), dict)
        ):
            raise ValueError(f"authenticated {label} commit is unavailable")
        commits[label] = {
            "sha": sha,
            "tree_sha": _require_sha(commit["tree"].get("sha"), f"{label} tree"),
        }
    return {
        "repository": repository,
        "pull_request": number,
        "base_ref": "main",
        "base_sha": base_sha,
        "head_sha": head_sha,
        "merge_preview_sha": preview_sha,
        "draft": pr.get("draft") is True,
        "commits": commits,
    }


def _contents_bytes(repository: str, path: str, ref: str, api: Any) -> bytes:
    blob = api(f"/repos/{repository}/contents/{path}?ref={ref}")
    return _authenticated_blob_bytes(blob)


def strict_workflow_source(
    repository: str,
    path: str,
    base_sha: str,
    head_sha: str,
    api: Any,
) -> str:
    base = _contents_bytes(repository, path, base_sha, api)
    head = _contents_bytes(repository, path, head_sha, api)
    if base != head:
        raise ValueError(f"required workflow differs from trusted base: {path}")
    return hashlib.sha256(head).hexdigest()


def check_provenance(
    repository: str,
    number: int,
    name: str,
    check: dict[str, Any],
    identity: dict[str, Any],
    api: Any,
) -> dict[str, Any]:
    details = check.get("details_url")
    if not isinstance(details, str):
        raise ValueError("official check details URL unavailable")
    parsed = urllib.parse.urlsplit(details)
    match = re.fullmatch(
        rf"/{re.escape(repository)}/actions/runs/([1-9][0-9]*)/job/([1-9][0-9]*)",
        parsed.path,
    )
    if parsed.scheme != "https" or parsed.netloc != "github.com" or parsed.query or parsed.fragment:
        raise ValueError("official check details URL is not trusted GitHub")
    if match is None:
        raise ValueError("official check details URL is not an Actions run/job URL")
    run_id, job_id = (int(value) for value in match.groups())
    run = api(f"/repos/{repository}/actions/runs/{run_id}")
    job = api(f"/repos/{repository}/actions/jobs/{job_id}")
    if not official_job_matches(
        repository,
        number,
        name,
        check,
        run,
        job,
        identity["head_sha"],
        identity["base_sha"],
        int(check.get("id") or 0),
        run_id,
        job_id,
    ):
        raise ValueError("official Actions run/job identity does not match the check")
    attempt = run.get("run_attempt")
    if type(attempt) is not int or attempt < 1 or job.get("run_attempt") != attempt:
        raise ValueError("official Actions run attempt is missing or inconsistent")
    return {
        "app_id": (check.get("app") or {}).get("id"),
        "check_id": check.get("id"),
        "run_id": run_id,
        "run_attempt": attempt,
        "job_id": job_id,
        "workflow_path": run.get("path", "").split("@", 1)[0],
        "run_status": run.get("status"),
        "run_conclusion": run.get("conclusion"),
        "job_status": job.get("status"),
        "job_conclusion": job.get("conclusion"),
    }


def required_check_observation(
    repository: str,
    number: int,
    identity: dict[str, Any],
    required: dict[str, Any],
    token: str,
    api: Any,
    runs: list[dict[str, Any]],
    authenticate: Any,
) -> dict[str, Any]:
    name = required["name"]
    named = [
        check
        for check in runs
        if check.get("name") == name and check.get("head_sha") == identity["head_sha"]
    ]
    observation: dict[str, Any] = {
        "name": name,
        "workflow_path": required["workflow_path"],
    }
    if not named:
        observation.update(state="missing", diagnosis="required exact-HEAD check unavailable")
        return observation
    published = [check for check in named if (check.get("app") or {}).get("id") == APP_ID]
    if not published:
        observation.update(state="blocked", diagnosis="required check lacks trusted publisher")
        return observation
    trusted: list[dict[str, Any]] = []
    for check in published:
        try:
            strict_workflow_source(
                repository,
                required["workflow_path"],
                identity["base_sha"],
                identity["head_sha"],
                api,
            )
            if authenticate(
                repository,
                number,
                name,
                check,
                identity["head_sha"],
                identity["base_sha"],
                token,
            ):
                provenance = check_provenance(
                    repository, number, name, check, identity, api)
                trusted.append({**check, "_provenance": provenance})
        except (OSError, ValueError, TypeError, KeyError, urllib.error.HTTPError) as exc:
            observation.update(state="blocked", diagnosis=str(exc))
    if observation.get("state") == "blocked":
        return observation
    if not trusted:
        observation.update(state="blocked", diagnosis="no trusted exact-HEAD run/job")
        return observation
    selected = max(trusted, key=lambda check: int(check.get("id") or 0))
    provenance = selected.pop("_provenance")
    observation.update(
        state=(
            "pending"
            if selected.get("status") in PENDING_STATUSES
            and selected.get("conclusion") in PENDING_CONCLUSIONS
            else "ready"
            if selected.get("status") == "completed"
            and selected.get("conclusion") == "success"
            else "blocked"
        ),
        check_status=selected.get("status"),
        conclusion=selected.get("conclusion"),
        provenance=provenance,
    )
    if observation["state"] == "blocked":
        observation["diagnosis"] = "latest trusted check is not a completed success"
    return observation


def check_snapshot(
    repository: str,
    number: int,
    identity: dict[str, Any],
    policy: dict[str, Any],
    token: str,
    api: Any,
    authenticate: Any = None,
) -> dict[str, Any]:
    inventory = api(f"/repos/{repository}/commits/{identity['head_sha']}/check-runs?per_page=100")
    if not isinstance(inventory, dict) or not isinstance(inventory.get("check_runs"), list):
        return {
            "state": "blocked",
            "inventory_complete": False,
            "diagnosis": "check-run inventory missing or malformed",
            "required_checks": [],
        }
    runs = inventory["check_runs"]
    if any(not isinstance(item, dict) for item in runs):
        return {
            "state": "blocked",
            "inventory_complete": False,
            "diagnosis": "check-run inventory contains a malformed item",
            "required_checks": [],
        }
    total = inventory.get("total_count", len(runs))
    if type(total) is not int or total < 0 or total > len(runs):
        return {
            "state": "blocked",
            "inventory_complete": False,
            "diagnosis": "check-run inventory truncated or inconsistent",
            "required_checks": [],
        }
    authenticator = authenticate or trusted_workflow_check
    observations = [
        required_check_observation(
            repository, number, identity, required, token, api, runs, authenticator
        )
        for required in policy["technical_observation"]["required_checks"]
    ]
    if any(item["state"] == "blocked" for item in observations):
        state = "blocked"
    elif any(item["state"] == "missing" or item["state"] == "pending" for item in observations):
        state = "pending"
    else:
        state = "ready"
    return {
        "state": state,
        "inventory_complete": True,
        "total_count": total,
        "required_checks": observations,
    }


def optional_read(api: Any, path: str) -> Any:
    try:
        return {"state": "present", "value": api(path)}
    except urllib.error.HTTPError as exc:
        if exc.code == 404:
            return {"state": "absent"}
        return {"state": "unknown", "http_status": exc.code}
    except (OSError, ValueError, TypeError, KeyError) as exc:
        return {"state": "unknown", "error": str(exc)}


def protection_snapshot(repository: str, api: Any) -> dict[str, Any]:
    rules = optional_read(api, f"/repos/{repository}/rules/branches/main")
    branch = optional_read(api, f"/repos/{repository}/branches/main/protection")
    contexts: set[str] = set()
    if rules["state"] == "present" and isinstance(rules["value"], list):
        for rule in rules["value"]:
            if not isinstance(rule, dict) or rule.get("type") != "required_status_checks":
                continue
            parameters = rule.get("parameters")
            if not isinstance(parameters, dict):
                continue
            checks = parameters.get("required_status_checks")
            if not isinstance(checks, list):
                continue
            for check in checks:
                if isinstance(check, dict) and isinstance(check.get("context"), str):
                    contexts.add(check["context"])
    if branch["state"] == "present" and isinstance(branch["value"], dict):
        required = branch["value"].get("required_status_checks")
        if isinstance(required, dict) and isinstance(required.get("contexts"), list):
            contexts.update(
                context for context in required["contexts"] if isinstance(context, str)
            )
    enforced = set(TECHNICAL).issubset(contexts)
    return {
        "effective_rules": rules,
        "branch_protection": branch,
        "required_check_contexts": sorted(contexts),
        "technical_checks_enforced": enforced,
        "configured": enforced,
    }


def observe(
    repository: str,
    number: int,
    base_sha: str,
    token: str,
    *,
    pilot_policy_path: Path | None = None,
    api: Any = None,
    authenticate: Any = None,
) -> dict[str, Any]:
    if token == "":
        raise ValueError("authenticated GitHub token unavailable")
    if not re.fullmatch(r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+", repository):
        raise ValueError("invalid repository")
    if number < 1 or not SHA.fullmatch(base_sha):
        raise ValueError("invalid pull request or trusted base SHA")
    reader = api or (lambda path: github(path, token))
    policy, policy_origin = load_policy(
        repository, base_sha, token, source=pilot_policy_path)
    initial_identity = read_identity(repository, number, base_sha, reader)
    initial_checks = check_snapshot(
        repository, number, initial_identity, policy, token, reader, authenticate)
    initial_protection = protection_snapshot(repository, reader)

    final_identity = read_identity(repository, number, base_sha, reader)
    final_checks = check_snapshot(
        repository, number, final_identity, policy, token, reader, authenticate)
    final_protection = protection_snapshot(repository, reader)
    identity_stable = digest(initial_identity) == digest(final_identity)
    protection_stable = digest(initial_protection) == digest(final_protection)

    technical_state = final_checks["state"]
    if not identity_stable:
        technical_state = "blocked"
    if not protection_stable:
        technical_state = "blocked"
    integration_reasons = list(policy["integration_decision"]["reasons"])
    if not final_protection["configured"]:
        integration_reasons.append("effective-main-protection-not-observed")
    if policy["independent_review"]["enforcement"] != "enabled-and-demonstrated":
        integration_reasons.append("operator-attestation-not-enabled-and-demonstrated")
    integration_reasons = sorted(set(integration_reasons))
    return {
        "schema_version": 1,
        "assurance": "technical-observation-only",
        "approval_claimed": False,
        "write_actions": [],
        "observed_at": now(),
        "policy": {
            **policy_origin,
            "mode": policy["mode"],
            "base_ref": policy["base_ref"],
        },
        "identity": {
            **final_identity,
            "stable_across_bounded_readback": identity_stable,
        },
        "technical_observation": {
            **final_checks,
            "state": technical_state,
            "initial_state": initial_checks["state"],
        },
        "protection": {
            **final_protection,
            "stable_across_bounded_readback": protection_stable,
        },
        "independent_review": {
            "state": "not-evaluated-by-technical-observer",
            "required_for_integration": True,
            "revocation_reread_required": True,
            "current_policy_status": policy["independent_review"]["enforcement"],
        },
        "integration_decision": {
            "authorized": False,
            "state": "blocked",
            "automatic": False,
            "reasons": integration_reasons,
        },
    }


def exit_code(report: dict[str, Any]) -> int:
    state = report["technical_observation"]["state"]
    if state == "ready":
        return READY
    if state == "pending" or state == "missing":
        return PENDING
    return BLOCKED


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--repo", required=True)
    parser.add_argument("--pr", required=True, type=int)
    parser.add_argument("--base-sha", required=True)
    parser.add_argument(
        "--pilot-policy",
        action="store_true",
        help="Read the candidate working-tree policy explicitly; never grants authority.",
    )
    args = parser.parse_args()
    token = os.environ.get("GH_TOKEN") or os.environ.get("GITHUB_TOKEN")
    try:
        if not token:
            raise ValueError("authenticated GitHub token unavailable")
        report = observe(
            args.repo,
            args.pr,
            args.base_sha,
            token,
            pilot_policy_path=(ROOT / POLICY_PATH) if args.pilot_policy else None,
        )
    except (OSError, ValueError, TypeError, KeyError, urllib.error.HTTPError) as exc:
        print(f"BLOCK: {exc}", file=sys.stderr)
        return BLOCKED
    print(json.dumps(report, ensure_ascii=False, sort_keys=True))
    return exit_code(report)


if __name__ == "__main__":
    raise SystemExit(main())
