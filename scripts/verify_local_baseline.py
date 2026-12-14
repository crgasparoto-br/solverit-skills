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


def verify(root: Path, report: dict) -> int:
    if not isinstance(report, dict) or set(report) != {
        "repository", "issue", "specification_version", "measurement_mode", "checkpoints"
    }:
        raise ValueError("invalid baseline report schema")
    version = report.get("specification_version")
    if type(version) is not int or version != 3:
        raise ValueError("unsupported specification version")
    if (report.get("repository") != "crgasparoto-br/solverskills"
            or type(report.get("issue")) is not int or report["issue"] != 3):
        raise ValueError("wrong scope")
    if report.get("measurement_mode") != "static Git bytes; not timing, sessions, or CI":
        raise ValueError("wrong measurement mode")
    checkpoints = report["checkpoints"]
    if not isinstance(checkpoints, list):
        raise ValueError("invalid checkpoint schema")
    checkpoint_keys = {
        "id", "commit", "tree", "static_context_bytes",
        "normalized_case_denominator", "denominator_reason",
    }
    if any(not isinstance(row, dict) or set(row) != checkpoint_keys for row in checkpoints):
        raise ValueError("invalid checkpoint schema")
    if any(row["normalized_case_denominator"] is not None for row in checkpoints):
        raise ValueError("static measurement does not justify a test denominator")
    if any(
        not isinstance(row["id"], str)
        or not isinstance(row["commit"], str)
        or not isinstance(row["tree"], str)
        or not isinstance(row["denominator_reason"], str)
        or not row["denominator_reason"].strip()
        or not isinstance(row["static_context_bytes"], list)
        for row in checkpoints
    ):
        raise ValueError("invalid checkpoint schema")
    ids = [row["id"] for row in checkpoints]
    if len(ids) != len(SUBJECTS) or set(ids) != set(SUBJECTS):
        raise ValueError("missing or duplicate checkpoint")
    count = 0
    for c in checkpoints:
        sha = SUBJECTS[c["id"]]
        tree = git(root, "rev-parse", f"{sha}^{{tree}}").decode().strip()
        if c["commit"] != sha or c["tree"] != tree:
            raise ValueError("wrong checkpoint identity")
        rows = c["static_context_bytes"]
        if (len(rows) != len(PATHS)
                or any(not isinstance(row, dict)
                       or set(row) != {"path", "blob_sha", "bytes"}
                       or not isinstance(row["path"], str)
                       or not isinstance(row["blob_sha"], str)
                       or type(row["bytes"]) is not int
                       for row in rows)
                or {row["path"] for row in rows} != PATHS):
            raise ValueError("missing or duplicate projected path")
        for row in rows:
            locator = f"{sha}:{row['path']}"
            blob = git(root, "rev-parse", locator).decode().strip()
            size = int(git(root, "cat-file", "-s", blob))
            if size > MAX_BLOB_BYTES:
                raise ValueError("projected blob exceeds the read limit")
            content = git(root, "cat-file", "blob", blob)
            if (row["blob_sha"] != blob or row["bytes"] != size
                    or len(content) != size):
                raise ValueError("wrong blob or raw byte count")
            count += 1
    return count


if __name__ == "__main__":
    root = Path(__file__).resolve().parents[1]
    data = load_report(root / "docs/governance/local-baseline.json")
    print(f"Verified {verify(root, data)} static measurements")
