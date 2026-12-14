"""Check the Solverskills #3 static baseline without a network connection."""
from __future__ import annotations

import json
import subprocess
from pathlib import Path

SUBJECTS = {
    "B0": "5fda9e8a2dca0024976959dcd1089128460d46d1",
    "B1": "bb518ef9cd95ab10cd45138b38234c2a9742e7d8",
    "G0": "3d33ec49e9a9b0028831a535e22614575cbfb5a3",
}
PATHS = {"entregar-issue/SKILL.md", "auditar-issue/SKILL.md"}
MAX_REPORT_BYTES = 16 * 1024
MAX_BLOB_BYTES = 1024 * 1024


def load_report(path: Path) -> dict:
    with path.open("rb") as stream:
        raw = stream.read(MAX_REPORT_BYTES + 1)
    if len(raw) > MAX_REPORT_BYTES:
        raise ValueError("baseline report exceeds the read limit")
    return json.loads(raw.decode("utf-8"), object_pairs_hook=unique_object)


def git(root: Path, *args: str) -> bytes:
    return subprocess.check_output(["git", "-C", str(root), *args])


def unique_object(pairs: list[tuple[str, object]]) -> dict:
    obj: dict = {}
    for k, v in pairs:
        if k in obj:
            raise ValueError(f"duplicate JSON key: {k}")
        obj[k] = v
    return obj


def require_keys(value: object, expected: set[str], error: str) -> dict:
    if not isinstance(value, dict) or set(value) != expected:
        raise ValueError(error)
    return value


def validate_checkpoints(value: object) -> list[dict]:
    if not isinstance(value, list):
        raise ValueError("invalid checkpoint schema")
    keys = {
        "id", "commit", "tree", "static_context_bytes",
        "normalized_case_denominator", "denominator_reason",
    }
    for row in value:
        checkpoint = require_keys(row, keys, "invalid checkpoint schema")
        if checkpoint["normalized_case_denominator"] is not None:
            raise ValueError("static measurement does not justify a test denominator")
        if not isinstance(checkpoint["id"], str):
            raise ValueError("invalid checkpoint schema")
        if not isinstance(checkpoint["commit"], str) or not isinstance(checkpoint["tree"], str):
            raise ValueError("invalid checkpoint schema")
        if not isinstance(checkpoint["denominator_reason"], str) or not checkpoint["denominator_reason"].strip():
            raise ValueError("invalid checkpoint schema")
        if not isinstance(checkpoint["static_context_bytes"], list):
            raise ValueError("invalid checkpoint schema")
    ids = [row["id"] for row in value]
    if len(ids) != len(SUBJECTS) or set(ids) != set(SUBJECTS):
        raise ValueError("missing or duplicate checkpoint")
    return value


def validate_static_rows(value: object) -> list[dict]:
    if not isinstance(value, list) or len(value) != len(PATHS):
        raise ValueError("missing or duplicate projected path")
    keys = {"path", "blob_sha", "bytes"}
    paths = set()
    for row in value:
        item = require_keys(row, keys, "missing or duplicate projected path")
        if not isinstance(item["path"], str) or not isinstance(item["blob_sha"], str):
            raise ValueError("missing or duplicate projected path")
        if type(item["bytes"]) is not int:
            raise ValueError("missing or duplicate projected path")
        if item["path"] in paths:
            raise ValueError("missing or duplicate projected path")
        paths.add(item["path"])
    if paths != PATHS:
        raise ValueError("missing or duplicate projected path")
    return value


def validate_report(report: object) -> list[dict]:
    data = require_keys(
        report,
        {"repository", "issue", "specification_version", "measurement_mode", "checkpoints"},
        "invalid baseline report schema",
    )
    version = data.get("specification_version")
    if type(version) is not int or version != 3:
        raise ValueError("unsupported specification version")
    if data.get("repository") != "crgasparoto-br/solverskills":
        raise ValueError("wrong scope")
    if type(data.get("issue")) is not int or data["issue"] != 3:
        raise ValueError("wrong scope")
    if data.get("measurement_mode") != "static Git bytes; not timing, sessions, or CI":
        raise ValueError("wrong measurement mode")
    return validate_checkpoints(data["checkpoints"])


def verify_blob(root: Path, sha: str, row: dict) -> None:
    locator = f"{sha}:{row['path']}"
    blob = git(root, "rev-parse", locator).decode().strip()
    size = int(git(root, "cat-file", "-s", blob))
    if size > MAX_BLOB_BYTES:
        raise ValueError("projected blob exceeds the read limit")
    content = git(root, "cat-file", "blob", blob)
    if row["blob_sha"] != blob or row["bytes"] != size or len(content) != size:
        raise ValueError("wrong blob or raw byte count")


def verify(root: Path, report: dict) -> int:
    checkpoints = validate_report(report)
    count = 0
    for checkpoint in checkpoints:
        sha = SUBJECTS[checkpoint["id"]]
        tree = git(root, "rev-parse", f"{sha}^{{tree}}").decode().strip()
        if checkpoint["commit"] != sha or checkpoint["tree"] != tree:
            raise ValueError("wrong checkpoint identity")
        rows = validate_static_rows(checkpoint["static_context_bytes"])
        for row in rows:
            verify_blob(root, sha, row)
            count += 1
    return count


if __name__ == "__main__":
    root = Path(__file__).resolve().parents[1]
    data = load_report(root / "docs/governance/local-baseline.json")
    print(f"Verified {verify(root, data)} static measurements")
