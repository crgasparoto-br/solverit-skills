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
    version = report.get("specification_version")
    if type(version) is not int or version != 3:
        raise ValueError("unsupported specification version")
    if report.get("repository") != "crgasparoto-br/solverskills" or report.get("issue") != 3:
        raise ValueError("wrong scope")
    if report.get("measurement_mode") != "static Git bytes; not timing, sessions, or CI":
        raise ValueError("wrong measurement mode")
    checkpoints = report["checkpoints"]
    ids = [row["id"] for row in checkpoints]
    if len(ids) != len(SUBJECTS) or set(ids) != set(SUBJECTS):
        raise ValueError("missing or duplicate checkpoint")
    count = 0
    for c in checkpoints:
        sha = SUBJECTS[c["id"]]
        tree = git(root, "rev-parse", f"{sha}^{{tree}}").decode().strip()
        if c["commit"] != sha or c["tree"] != tree:
            raise ValueError("wrong checkpoint identity")
        if c["normalized_case_denominator"] is not None:
            raise ValueError("static measurement does not justify a test denominator")
        rows = c["static_context_bytes"]
        if len(rows) != len(PATHS) or {row["path"] for row in rows} != PATHS:
            raise ValueError("missing or duplicate projected path")
        for row in rows:
            locator = f"{sha}:{row['path']}"
            blob = git(root, "rev-parse", locator).decode().strip()
            size = len(git(root, "cat-file", "blob", blob))
            if row["blob_sha"] != blob or type(row["bytes"]) is not int or row["bytes"] != size:
                raise ValueError("wrong blob or raw byte count")
            count += 1
    return count


if __name__ == "__main__":
    root = Path(__file__).resolve().parents[1]
    data = json.loads(
        (root / "docs/governance/local-baseline.json").read_text(encoding="utf-8"),
        object_pairs_hook=unique_object,
    )
    print(f"Verified {verify(root, data)} static measurements")
