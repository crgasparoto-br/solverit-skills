#!/usr/bin/env python3
"""Capture and validate the immutable governance dossier for issue #3."""
from __future__ import annotations

import argparse
import ast
import base64
import hashlib
import json
import math
import re
import subprocess
import sys
import unicodedata
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
DOSSIER = Path("docs") / "governance"
SNAPSHOTS = DOSSIER / "source-snapshots.json"
MATRIX = DOSSIER / "obligation-matrix.json"
CHECKPOINTS = DOSSIER / "baseline-checkpoints.json"
COVERAGE = DOSSIER / "source-coverage.json"
MANUAL_OBLIGATIONS = DOSSIER / "manual-obligations.json"
SOURCE_READBACK = DOSSIER / "source-readback.json"
SOURCE_REPOSITORY = "crgasparoto-br/skill"
DESTINATION_REPOSITORY = "crgasparoto-br/solverskills"
GITHUB_HOST = base64.b64decode("Z2l0aHViLmNvbQ==").decode("ascii")
EPICS = (212, 244)
SHA = re.compile(r"[0-9a-f]{40}\Z")
MAX_INPUT = 64 * 1024 * 1024
MAX_CONTENT_FILE = 1024 * 1024
ORIGINS_PER_SHARD = 7

OWNER_MAP: dict[int, tuple[int, ...]] = {
    1: (119, 114, 127, 318),
    3: (245, 88),
    4: (314,),
    5: (198, 301, 305, 321, 225, 238),
    6: (186, 188, 159, 295, 171, 281, 175),
    7: (194, 243, 304, 125, 110, 95, 154),
    8: (112, 241),
    9: (209, 282),
    10: (167, 169, 173, 79),
    11: (246, 183),
    12: (247, 288),
    13: (248, 179),
    14: (191, 213, 214),
    15: (215, 216),
    16: (66, 235, 237),
}
ORIGINS = tuple(number for numbers in OWNER_MAP.values() for number in numbers)

EVIDENCE_MAP: dict[int, dict[str, tuple[str, ...]]] = {
    1: {
        "paths": (
            "AGENTS.md",
            "docs/SECURITY.md",
            "docs/WEB_INDEPENDENT_AUDIT.md",
            ".github/main-branch-review-policy.json",
            "scripts/observe_main_pr.py",
        ),
        "tests": ("tests/test_observe_main_pr.py", "tests/test_main_native_session_route.py"),
    },
    3: {
        "paths": (
            "entregar-issue/scripts/report_controller_baseline.py",
            "entregar-issue/references/controller-baseline-history.json",
            "entregar-issue/references/controller-baseline-g0.json",
            "scripts/measure_controller_baseline_ci.py",
        ),
        "tests": ("entregar-issue/tests/test_controller_baseline.py", "tests/test_validation_parity.py"),
    },
    4: {
        "paths": (
            "entregar-issue/references/controller-loop-protocol.md",
            "entregar-issue/references/controller-execution-efficiency.md",
            "entregar-issue/references/controller-single-invocation.md",
        ),
        "tests": ("entregar-issue/tests/test_controller_state_tools.py",),
    },
    5: {
        "paths": (
            "entregar-issue/references/handoff.md",
            "entregar-issue/references/implementation-entrega.md",
            "auditar-issue/references/handoff.md",
        ),
        "tests": ("tests/test_main_evidence_packet.py", "tests/test_publish_actions_handoff.py"),
    },
    6: {
        "paths": (
            "scripts/verify_session_review.py",
            "scripts/session_review.py",
            "scripts/session_review_github.py",
            "docs/WEB_INDEPENDENT_AUDIT.md",
        ),
        "tests": ("tests/test_session_review_runner.py", "tests/test_session_review_fork_point.py"),
    },
    7: {
        "paths": (
            "entregar-issue/references/implementation-workflow.md",
            "entregar-issue/references/critical-closure-gates.md",
            "entregar-issue/references/controller-loop-protocol.md",
        ),
        "tests": ("entregar-issue/tests/test_adversarial_regressions.py",),
    },
    8: {
        "paths": (
            "config/hygiene-policy.json",
            "scripts/validate_hygiene.py",
            "entregar-issue/references/controller-evidence-contract.md",
        ),
        "tests": ("tests/test_test_governance.py", "tests/test_main_evidence_isolation.py"),
    },
    9: {
        "paths": (
            "entregar-issue/scripts/report_controller_baseline.py",
            "baseline-facts.json",
            "baseline-identity.json",
            "junit.xml",
        ),
        "tests": ("entregar-issue/tests/test_controller_baseline.py",),
    },
    10: {
        "paths": (
            ".github/workflows/validate.yml",
            ".github/workflows/controller-baseline.yml",
            "scripts/validate_workflow_classification.py",
        ),
        "tests": ("tests/test_validation_parity.py", "tests/test_workflow_classification.py"),
    },
    11: {
        "paths": (
            "entregar-issue/references/controller-execution-efficiency.md",
            "entregar-issue/references/input-parser-gate.md",
            "entregar-issue/references/controller-loop-protocol.md",
        ),
        "tests": ("entregar-issue/tests/test_controller_input_parser_controls.py",),
    },
    12: {
        "paths": (
            "entregar-issue/references/controller-adversarial-evidence.md",
            "auditar-issue/references/adversarial-review.md",
        ),
        "tests": ("entregar-issue/tests/test_adversarial_regressions.py",),
    },
    13: {
        "paths": (
            "entregar-issue/references/controller-baseline-history.json",
            "entregar-issue/references/controller-baseline-cohorts.json",
            "baseline.json",
        ),
        "tests": ("entregar-issue/tests/test_controller_baseline.py",),
    },
    14: {
        "paths": (
            "design-interface/SKILL.md",
            "design-interface/references/design-system-contract.md",
            "entregar-issue/references/visual-gate.md",
        ),
        "tests": ("design-interface/tests/test_design_system_resolution.py",),
    },
    15: {
        "paths": (
            "design-interface/references/accessibility.md",
            "design-interface/references/visual-validation.md",
            "auditar-issue/references/visual-acceptance.md",
        ),
        "tests": ("design-interface/tests/test_visual_validation.py",),
    },
    16: {
        "paths": (
            "adapters",
            "integrations/github-audit-mcp",
            "docs/RELEASE.md",
            "scripts/validate_adapters.py",
        ),
        "tests": ("tests/test_adapters.py", "integrations/github-audit-mcp/test_operational_check.py"),
    },
}

CHECKPOINTS_DEFINITION = (
    ("B0", "bootstrap-before-pr-17", "5fda9e8a2dca0024976959dcd1089128460d46d1"),
    ("B1", "post-pr-17", "bb518ef9cd95ab10cd45138b38234c2a9742e7d8"),
    ("G0", "pre-issue-3", "3d33ec49e9a9b0028831a535e22614575cbfb5a3"),
)
CHECKPOINT_MATERIAL_INPUTS = (
    "config/context-budget.json",
    "pytest.ini",
    ".github/workflows/validate.yml",
    "scripts/measure_controller_baseline_ci.py",
    "entregar-issue/scripts/report_controller_baseline.py",
    "entregar-issue/references/controller-baseline-flows.json",
)

NORMATIVE_HEADINGS = (
    "escopo",
    "requisitos",
    "requisitos funcionais",
    "requisitos nao funcionais",
    "criterios de aceite",
    "criterio complementar",
    "invariantes",
    "seguranca",
    "entregaveis",
    "marcos obrigatorios",
    "regras de prontidao",
    "acceptance criteria",
    "scope",
    "requirements",
    "functional requirements",
    "security",
)


def read_json(path: Path) -> dict[str, Any]:
    raw = path.read_bytes()
    if len(raw) > MAX_INPUT:
        raise ValueError(f"{path}: entrada excede {MAX_INPUT} bytes")
    try:
        value = json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise ValueError(f"{path}: JSON inválido: {exc}") from exc
    if not isinstance(value, dict):
        raise ValueError(f"{path}: raiz deve ser objeto")
    return value


def write_json(path: Path, value: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def write_snapshots(root: Path, snapshots: dict[str, Any]) -> None:
    origins = snapshots["origins"]
    if len(origins) != len(ORIGINS):
        raise ValueError("source-snapshots: inventário de origens incompleto")
    shards = []
    for start in range(0, len(origins), ORIGINS_PER_SHARD):
        name = f"source-origins-{start // ORIGINS_PER_SHARD + 1:02d}.json"
        data = (json.dumps({"origins": origins[start:start + ORIGINS_PER_SHARD]},
                           ensure_ascii=False, indent=2) + "\n").encode("utf-8")
        if len(data) >= MAX_CONTENT_FILE:
            raise ValueError(f"source-snapshots: {name} excede o limite de conteúdo do GitHub")
        shards.append({"path": name, "sha256": hashlib.sha256(data).hexdigest(),
                       "count": len(origins[start:start + ORIGINS_PER_SHARD])})
        path = root / DOSSIER / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
    manifest = {key: value for key, value in snapshots.items() if key != "origins"}
    manifest["origin_shards"] = shards
    data = (json.dumps(manifest, ensure_ascii=False, indent=2) + "\n").encode("utf-8")
    if len(data) >= MAX_CONTENT_FILE:
        raise ValueError("source-snapshots: manifesto excede o limite de conteúdo do GitHub")
    (root / SNAPSHOTS).write_bytes(data)


def load_snapshots(root: Path) -> dict[str, Any]:
    manifest = read_json(root / SNAPSHOTS)
    shards = manifest.pop("origin_shards", None)
    count = (len(ORIGINS) + ORIGINS_PER_SHARD - 1) // ORIGINS_PER_SHARD
    if not isinstance(shards, list) or len(shards) != count:
        raise ValueError("source-snapshots: inventário de fragmentos incompleto")
    origins = []
    for index, shard in enumerate(shards, 1):
        name = f"source-origins-{index:02d}.json"
        if not isinstance(shard, dict) or shard.get("path") != name:
            raise ValueError("source-snapshots: fragmento duplicado ou caminho inválido")
        path = root / DOSSIER / name
        data = path.read_bytes()
        if len(data) >= MAX_CONTENT_FILE or hashlib.sha256(data).hexdigest() != shard.get("sha256"):
            raise ValueError(f"source-snapshots: hash ou tamanho divergente em {name}")
        rows = read_json(path).get("origins")
        if not isinstance(rows, list) or len(rows) != shard.get("count") or len(rows) != ORIGINS_PER_SHARD:
            raise ValueError(f"source-snapshots: contagem divergente em {name}")
        origins.extend(rows)
    manifest["origins"] = origins
    return manifest


def sha256_text(value: str) -> str:
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def encoded(text: str) -> str:
    return base64.b64encode(text.encode("utf-8")).decode("ascii")


def decoded(value: str) -> str:
    try:
        return base64.b64decode(value, validate=True).decode("utf-8")
    except (ValueError, UnicodeDecodeError) as exc:
        raise ValueError("source-snapshots: conteúdo Base64 inválido") from exc


def normalize(value: str) -> str:
    text = unicodedata.normalize("NFKD", value).encode("ascii", "ignore").decode("ascii")
    return re.sub(r"[^a-z0-9]+", " ", text.lower()).strip()


def run_json(command: list[str], *, input_text: str | None = None) -> Any:
    result = subprocess.run(
        command, cwd=ROOT, check=False, capture_output=True, text=True, input=input_text, timeout=180,
    )
    if result.returncode:
        message = (result.stderr or result.stdout).strip()
        raise RuntimeError(f"comando falhou ({result.returncode}): {' '.join(command[:4])}: {message}")
    try:
        return json.loads(result.stdout)
    except json.JSONDecodeError as exc:
        raise RuntimeError(f"saída JSON inválida de {' '.join(command[:4])}") from exc


def graph_query(repository: str, numbers: tuple[int, ...]) -> str:
    owner, name = repository.split("/", 1)
    fields = """
      number title url state body createdAt updatedAt closedAt
      author { login }
      comments(first:100) {
        totalCount
        pageInfo { hasNextPage endCursor }
        nodes { databaseId url body createdAt updatedAt author { login } authorAssociation }
      }
    """
    aliases = "\n".join(
        f"i{number}: issue(number: {number}) {{ {fields} }}" for number in numbers
    )
    return f"""query {{
      repository(owner: {json.dumps(owner)}, name: {json.dumps(name)}) {{
        {aliases}
      }}
    }}"""


def fetch_issues(repository: str, numbers: tuple[int, ...]) -> list[dict[str, Any]]:
    payload = run_json(["gh", "api", "graphql", "-f", f"query={graph_query(repository, numbers)}"])
    data = payload.get("data", {}).get("repository")
    if not isinstance(data, dict):
        raise RuntimeError(f"GitHub não devolveu o repositório {repository}")
    issues = []
    for number in numbers:
        issue = data.get(f"i{number}")
        if not isinstance(issue, dict):
            raise RuntimeError(f"issue ausente no inventário: {repository}#{number}")
        page = issue["comments"]
        if page["pageInfo"]["hasNextPage"]:
            raise RuntimeError(f"issue {repository}#{number} excede 100 comentários no snapshot")
        issues.append(issue)
    return issues


def is_obligation_list_line(line: str) -> bool:
    return bool(re.match(r"^\s*(?:[-*+]|\d+[.)]|-\s\[[ xX]\])\s+\S", line))


def extract_obligations(issue_number: int, body: str, comments: list[dict[str, Any]]) -> list[dict[str, Any]]:
    sources = [("body", body)] + [(f"comment:{comment['databaseId']}", comment["body"]) for comment in comments]
    obligations: list[dict[str, Any]] = []
    for location, text in sources:
        active = False
        for raw_line in text.splitlines():
            line = raw_line.strip()
            if line.startswith("#"):
                heading = normalize(re.sub(r"^#+\s*", "", line))
                active = any(heading.startswith(item) for item in NORMATIVE_HEADINGS)
                continue
            if active and is_obligation_list_line(line):
                cleaned = re.sub(r"^\s*(?:-\s\[[ xX]\]|[-*+]|\d+[.)])\s+", "", line).strip()
                if cleaned:
                    obligations.append({
                        "id": f"OBS-{issue_number}-{len(obligations) + 1:03d}",
                        "source_location": location,
                        "text": cleaned,
                        "sha256": sha256_text(cleaned),
                    })
    return obligations


def references_from_text(text: str) -> dict[str, list[str]]:
    github = re.escape(GITHUB_HOST)
    prefix = "https://" + github
    return {
        "pull_requests": sorted(set(re.findall(
            prefix + r"/crgasparoto-br/skill/pull/\d+", text,
        ))),
        "commits": sorted(set(re.findall(r"\b[0-9a-f]{40}\b", text))),
        "runs": sorted(set(re.findall(
            prefix + r"/crgasparoto-br/skill/actions/runs/\d+", text,
        ))),
        "artifacts": sorted(set(re.findall(
            prefix + r"/crgasparoto-br/skill/actions/(?:runs/\d+/artifacts/|artifacts/)\d+",
            text,
        ))),
    }


def normalize_snapshot(issue: dict[str, Any], *, kind: str) -> dict[str, Any]:
    comments = issue["comments"]["nodes"]
    text = "\n".join([issue.get("body") or "", *(comment.get("body") or "" for comment in comments)])
    body = issue.get("body") or ""
    captured_comments = []
    for comment in comments:
        comment_body = comment.get("body") or ""
        captured_comments.append({
            "id": str(comment["databaseId"]),
            "url": comment["url"],
            "created_at": comment["createdAt"],
            "updated_at": comment["updatedAt"],
            "author": (comment.get("author") or {}).get("login"),
            "association": comment["authorAssociation"],
            "classification": (
                "owner-normative-comment"
                if comment["authorAssociation"] in {"OWNER", "MEMBER", "COLLABORATOR"}
                else "external-context-comment"
            ),
            "sha256": sha256_text(comment_body),
            "utf8_bytes": len(comment_body.encode("utf-8")),
            "body_base64": encoded(comment_body),
        })
    number = int(issue["number"])
    match = list(re.finditer(r"specification_version:\s*(\d+)", body))
    return {
        "kind": kind,
        "repository": SOURCE_REPOSITORY if kind != "destination" else DESTINATION_REPOSITORY,
        "number": number,
        "url": issue["url"],
        "title": issue["title"],
        "state": issue["state"].lower(),
        "author": (issue.get("author") or {}).get("login"),
        "created_at": issue["createdAt"],
        "updated_at": issue["updatedAt"],
        "closed_at": issue.get("closedAt"),
        "specification_version": int(match[-1].group(1)) if match else 1,
        "body": {
            "sha256": sha256_text(body),
            "utf8_bytes": len(body.encode("utf-8")),
            "text_base64": encoded(body),
        },
        "comments": captured_comments,
        "normative_comments": [
            comment["id"] for comment in captured_comments
            if comment["classification"] == "owner-normative-comment"
        ],
        "obligations": [
            {
                **{key: value for key, value in obligation.items() if key != "text"},
                "text_base64": encoded(obligation["text"]),
            }
            for obligation in extract_obligations(number, body, comments)
        ],
        "historical_references": references_from_text(text),
    }


def git(root: Path, *arguments: str) -> str:
    result = subprocess.run(
        ["git", "-C", str(root), *arguments], check=False, capture_output=True, text=True, timeout=60,
    )
    if result.returncode:
        raise RuntimeError(f"git {' '.join(arguments)}: {(result.stderr or result.stdout).strip()}")
    return result.stdout.strip()


def evidence_rows(root: Path, owner: int, base_sha: str) -> tuple[list[dict[str, str]], list[dict[str, str]]]:
    rows: list[dict[str, str]] = []
    tests: list[dict[str, str]] = []
    for kind, paths in (("path", EVIDENCE_MAP[owner]["paths"]), ("test", EVIDENCE_MAP[owner]["tests"])):
        for relative in paths:
            try:
                blob = git(root, "rev-parse", f"{base_sha}:{relative}")
                if git(root, "cat-file", "-t", blob) != "blob":
                    continue
            except RuntimeError:
                continue
            item = {
                "path": relative,
                "blob_sha": blob,
                "url": (
                    "https://" + GITHUB_HOST + "/" + DESTINATION_REPOSITORY
                    + f"/blob/{base_sha}/{relative}"
                    if blob != "UNKNOWN" else "UNKNOWN"
                ),
                "kind": kind,
            }
            (tests if kind == "test" else rows).append(item)
    return rows, tests


def disposition(owner: int, issue: int) -> tuple[str, str]:
    if issue == 88:
        return ("not-planned-architecture-residual-controls-open",
                "Arquitetura VPS/orquestrador not_planned; controles residuais permanecem em análise individual.")
    if issue == 175:
        return "deferred-opt-in", "alternativa histórica opt-in fora do caminho crítico"
    if issue == 318:
        return "historical-consultation", "diagnóstico apenas consultivo, sem transferência de parecer"
    if owner == 1:
        return ("unverified-owner-scope",
                "Material candidato do owner; nenhuma obrigação recebe crédito sem prova discriminante.")
    if owner == 3 and issue == 245:
        return ("unverified-owner-scope",
                "Material candidato do owner; nenhuma obrigação recebe crédito sem prova discriminante.")
    return f"residual-owner-{owner}", f"owner primário #{owner}; nenhuma aprovação da origem é transferida"


REVIEW_REASON = "Sem prova discriminante por obrigação; referências do owner são apenas pistas de investigação."
ARCHITECTURE_OR_MIXED_88 = {3, 5, 6, 15, 16, 21, 27, 28, 29, 30, 31, 32, 33, 34, 35}
RUN_IDS = (49094698008, 49098532409, 49116701652)
UNKNOWN_METRICS = (
    "context_tokens",
    "loaded_references",
    "pytest_collection",
    "junit_case_total",
    "junit_setup_call_teardown",
    "fixture_runtime",
    "mcp_integration_cases",
    "skipped_xfailed_uncollected",
    "hotspot_ranking",
    "workflow_overlap",
    "controller_phase_cost",
    "github_calls",
    "subprocesses",
    "operation_retries",
    "material_cycles",
    "resume_events",
    "recoverable_failures",
    "limit_consumption",
    "repeated_operations",
    "runner_accumulated_minutes",
)


def unknown(reason: str) -> dict[str, str]:
    return {"status": "UNKNOWN", "reason": reason}


# Individually inspected, narrow source-code capabilities, never accepted obligations.
BASELINE_SOURCE_BODY_SHA = "966b9542d55a9b60f63034a861196aee08e615b5fc7c6ee3880f4ba243c48ed8"
BASELINE_CODE_PATH = "entregar-issue/scripts/report_controller_baseline.py"
BASELINE_TEST_PATH = "entregar-issue/tests/test_controller_baseline.py"
BASELINE_CODE_BLOB = "e11c641ccb935c7744752ba80b6c9d529af591db"
BASELINE_TEST_BLOB = "b7e6a175ff947c9482f74d98419d45006d41919b"
BASELINE_FACETS = {
    "OBS-245-004": ("context_cost", "test_measures_context_suite_and_workflows", "Medição estática de contexto; demais indicadores não demonstrados."),
    "OBS-245-006": ("flow_baseline", "test_flows_are_reported_as_fixture_and_unknown_observation", "Separação de fixture e observação; execução real não demonstrada."),
    "OBS-245-009": ("budgets_report", "test_budgets_mark_within_exceeded_and_unknown", "Contrato de orçamento e UNKNOWN; consumo histórico não autenticado."),
    "OBS-245-011": ("parse_junit", "test_declared_tests_above_cases_do_not_become_subtests_without_facts", "Tratamento do denominador JUnit; inventário histórico não reconciliado."),
    "OBS-245-012": ("module_totals", "test_module_without_time_is_unknown_not_zero", "Agregação de tempos por módulo; tempos históricos não autenticados."),
    "OBS-245-013": ("workflow_inventory", "test_workflow_rows_carry_material_isolation_authority_and_gate", "Inventário de workflows; ranking e sobreposição reais não demonstrados."),
    "OBS-245-024": ("context_cost", "test_allowance_must_be_an_actual_measurement", "Controle de bytes e orçamento; checkpoints medem somente bytes estáticos."),
    "OBS-245-025": ("artifact_record", "test_stale_artifact_digest_is_rejected", "Recusa de artefato stale; não comprova todos os negativos."),
    "OBS-245-028": ("budgets_report", "test_budgets_mark_within_exceeded_and_unknown", "Contrato de orçamento e ausência; cenários reais não autenticados."),
    "OBS-245-029": ("parse_junit", "test_duplicate_case_id_is_rejected", "Recusa de duplicação de casos; não prova deduplicação entre controladores."),
    "OBS-245-030": ("reconcile_totals", "test_declared_failure_totals_must_match_parsed_cases", "Reconciliação de contagens declaradas; JUnit original não inspecionado."),
    "OBS-245-031": ("wall_comparison", "test_wall_below_case_sum_is_overlap_not_gain", "Separação de tempo de parede e soma de casos; outros negativos requerem prova."),
    "OBS-245-034": ("classify_scenario", "test_scenarios_classify_required_work_and_avoidable_repetition", "Classificação em fixture; não equivale a eventos observados."),
    "OBS-245-035": ("cohorts_record", "test_cli_rejects_mixed_cohort", "Contrato de coortes; não comprova comparabilidade histórica."),
}


def candidate_evidence(source: dict[str, Any], item: dict[str, Any]) -> dict[str, Any] | None:
    if source["number"] != 245 or source["body"]["sha256"] != BASELINE_SOURCE_BODY_SHA:
        return None
    facet = BASELINE_FACETS.get(item["id"])
    if facet is None:
        return None
    code, test, scope = facet
    return {"source_obligation_sha256": item["sha256"],
            "main_path": {"path": BASELINE_CODE_PATH, "blob_sha": BASELINE_CODE_BLOB, "symbol": code},
            "main_test": {"path": BASELINE_TEST_PATH, "blob_sha": BASELINE_TEST_BLOB, "symbol": test},
            "scope": scope, "status": "source-inspected-not-acceptance"}


def verify_baseline_facets(root: Path, base_sha: str) -> None:
    for path, blob, column in ((BASELINE_CODE_PATH, BASELINE_CODE_BLOB, 0),
                               (BASELINE_TEST_PATH, BASELINE_TEST_BLOB, 1)):
        if git(root, "rev-parse", f"{base_sha}:{path}") != blob:
            raise ValueError("obligation-matrix: blob de capacidade divergente")
        module = ast.parse(git(root, "show", f"{base_sha}:{path}"))
        names = {node.name for node in ast.walk(module) if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))}
        if any(facet[column] not in names for facet in BASELINE_FACETS.values()):
            raise ValueError("obligation-matrix: símbolo de capacidade ausente")


# Reviewed on frozen issue bodies only; these are gaps, never acceptance.
REVIEWED_BODY_HASHES = {
    88: "ed8349aae768609400bb0d544c93c453185ce0cfad3d552d5e15277603ef4806",
    245: "966b9542d55a9b60f63034a861196aee08e615b5fc7c6ee3880f4ba243c48ed8",
}
REVIEWED_GAPS = {
    88: {
        "OBS-88-001": "A leitura existe em perfil separado; não há prova de homologação de um publicador de escrita na arquitetura descartada.",
        "OBS-88-002": "O MCP de auditoria observado não demonstra ingestão de requisitos e plano de entrega por um perfil de escrita.",
        "OBS-88-003": "Origem obrigatória em develop pertence à arquitetura antiga; a main única preserva a exigência de branch protegida sem equivalência automática.",
        "OBS-88-004": "Uso de SHA esperado em ações específicas não é homologação de escrita concorrente em todo o perfil.",
        "OBS-88-005": "Destino develop pertence ao fluxo anterior; ainda se exige vínculo issue/PR e CI na rota main do sucessor.",
        "OBS-88-006": "O runner hospedado executa CI, mas não equivale a validação do executor e de seus limites no projeto histórico.",
        "OBS-88-007": "Regras atuais de main bloqueiam force-push e exclusão; não provam veto por ferramenta ou política de merge em todo cliente.",
        "OBS-88-008": "Registro de CI e PR não prova trilha OAuth por operação nem minimização de conteúdo em todos os logs.",
        "OBS-88-009": "Há escopo de leitura em um MCP; não se concede por inferência privilégios Contents/PR ou Issues de escrita.",
        "OBS-88-010": "A autenticação do MCP de leitura é evidência de uma interface; perfis de escrita e suas autorizações seguem sem prova.",
        "OBS-88-011": "Existe allowlist de repositórios e validação de leitura; faltam invariantes de escrita em arquivos sensitivos e shells.",
        "OBS-88-012": "O escopo visto é de leitura; rotação, revogação e bloqueio de replay não foram certificados para escrita.",
        "OBS-88-013": "Allowlist limita recursos, mas não comprova que instruções de dados externos não afetam todos os operadores.",
        "OBS-88-014": "Não confundir atestação de operador único com independência de identidade; nenhum perfil pode certificar seu candidato.",
        "OBS-88-015": "O servidor de escrita na VPS foi abandonado; as quatro superfícies de leitura têm continuidade própria, não prova desse servidor.",
        "OBS-88-016": "Manuais de deployment na VPS ficaram sem aplicação; manter explícitos o escopo de escrita e o procedimento de rollback vigente.",
        "OBS-88-017": "Testes de autorização de leitura não certificam a matriz de recusa completa do antigo perfil de escrita.",
        "OBS-88-018": "CI disponível confirma escopos testados; nenhuma homologação ponta a ponta do serviço histórico pode ser transferida.",
        "OBS-88-019": "Faltam recibos de observação material em todas as operações de escrita, não apenas estado final de PR.",
        "OBS-88-020": "O código preserva superfície de leitura; requer evidência contemporânea de funcionamento operacional sem escrita.",
        "OBS-88-021": "O encadeamento com develop na VPS é histórico; necessidade de demonstrar operação do sucessor é separada e em main.",
        "OBS-88-022": "Negativos de leitura sem OAuth não demonstram o endpoint de escrita do serviço que não foi ativado.",
        "OBS-88-023": "Ruleset da main não valida isoladamente todas as chamadas, exclusões de arquivos ou repositórios externos.",
        "OBS-88-024": "Um compare-and-set por operação não prova que todas as rotas bloqueiam concorrência silenciosa.",
        "OBS-88-025": "Não ver segredo nos registros amostrados não prova ausência em todos os retornos, logs e commits.",
        "OBS-88-026": "CI verde é observação separada da auditoria exact-SHA do candidato que publicou a evidência.",
        "OBS-88-027": "Plano de deployment e reversão na VPS aposentado; o sucessor requer sua própria prova quando aplicável.",
        "OBS-88-028": "O workspace remoto de training-system com branch develop não faz parte da main única; compatibilidade externa exige recorte próprio.",
        "OBS-88-029": "Runner GitHub registra logs de CI; não comprova workspace da VPS nem disponibilização de todos os resultados ao Chat.",
        "OBS-88-030": "Não homologar remediação automatizada por evidência de um CI saudável; trilha de falha e correção segue sem verificação.",
        "OBS-88-031": "Isolamento do host da VPS não é aplicável à rota adotada; o controle residual de não expor credenciais permanece.",
        "OBS-88-032": "Ruleset da main não testa executor aposentado; nenhuma evidência deve autorizar escrita direta.",
        "OBS-88-033": "Recuperação de job e disponibilidade do SSH eram obrigações do executor VPS não adotado; não presumir idempotência da rota atual.",
        "OBS-88-034": "Reinício do serviço VPS não foi homologado; no sucessor a trilha retomável deve ser demonstrada separadamente.",
        "OBS-88-035": "Não existe aceite transferível do piloto histórico; fluxo ponta a ponta na rota autorizada precisa de sua própria evidência.",
    },
    245: {
        "OBS-245-001": "Inventário de workflows e bytes estáticos disponível; falta medir operações e custos dos dois control planes sob workload comparável.",
        "OBS-245-002": "Há checkpoints Git e run fixados; falta baseline por fase e perfil com amostra observada sem incluir conteúdo de sessão.",
        "OBS-245-003": "Resumo agregado do pytest não dá coleta, duração por caso, setup/teardown ou repetição entre etapas.",
        "OBS-245-004": "Bytes estáticos já têm unidade fonte; referências lidas, delegações e tempos de sessão não foram instrumentados.",
        "OBS-245-005": "Falta prova de paridade do relatório de eficiência com o esquema existente em uma execução observada, com todos os denominadores.",
        "OBS-245-006": "Fixture do mesmo blob e digests publicados estão identificados; ainda faltam bytes autenticados do JUnit para cobertura completa.",
        "OBS-245-007": "A execução disponível não oferece ranking de hotspots por contribuição e risco; não remover teste por duração agregada.",
        "OBS-245-008": "O validador do dossiê é reproduzível, mas não demonstra paridade da saída humana e por agente no relatório oficial.",
        "OBS-245-009": "A configuração fornece certos limites; consumo observado por fase, causa de recusa e ownership ainda não foram reconciliados.",
        "OBS-245-010": "Contagem de workflows não mede retry lógico, reconciliação remota, cache ou espera externa por fase.",
        "OBS-245-011": "Sem JUnit original autenticado, não separam-se testes executados, subtestes, casos ignorados e integrações MCP.",
        "OBS-245-012": "Resumo terminal mede duração agregada; faltam spans por caso e módulo e medidas de coleta, subprocesso e espera.",
        "OBS-245-013": "Inventário inicial não comprova sobreposição de trabalho entre avaliadores, nem atribuição de hotspots por identidade.",
        "OBS-245-014": "Falta provar consumo do mesmo relatório por #247 e #248 com mapeamento autenticado de teste, risco e oráculo.",
        "OBS-245-015": "A coorte da Skill está registrada à parte; falta reconciliação de custódia histórica e de todas as configurações e regras da intervenção.",
        "OBS-245-016": "Classificação em fixture não comprova repetição, desvio de plano ou retomada de uma sessão real.",
        "OBS-245-017": "Denominador terminal do pytest está separado do JUnit desconhecido; não há recibo autorizado de sessão nem métricas privadas.",
        "OBS-245-018": "Há B0/B1/G0, mas falta inventário completo de ambiente, orçamento e observáveis em cada intervenção relevante.",
        "OBS-245-019": "Vários campos já são UNKNOWN; falta confirmar que todos os indicadores faltantes têm motivo e independência de denominador.",
        "OBS-245-020": "As coletas registradas não provam proporcionalidade global, nem ausência de conteúdo sensível em todo o pipeline.",
        "OBS-245-021": "Não há integração observada que prove a restrição de todas as rotas; a convenção não autoriza VPS nem credencial externa.",
        "OBS-245-022": "Os checks técnicos não autenticam por si a separação da revisão ou enforcement de toda a linhagem.",
        "OBS-245-023": "Há reuso de mecanismo; falta uma matriz de responsabilidade que demonstre que nenhum requisito canônico foi substituído.",
        "OBS-245-024": "Os bytes das duas Skills são registrados; falta comprovar a reprodução do relatório completo e sua separação operacional.",
        "OBS-245-025": "Alguns negativos existem, mas ainda não há uma matriz autenticada de todos os eixos de recusa e respectivos testes.",
        "OBS-245-026": "Quatro cenários da fixture estão fixados; falta duração observada por etapa e reprodução pelo consumidor subsequente.",
        "OBS-245-027": "O SHA atual ainda precisa de parecer independente para o delta; checks técnicos não são substituto.",
        "OBS-245-028": "A fixture contém limit e recovery; consumo real de orçamento por cenário e operacionalidade de falhas ficam desconhecidos.",
        "OBS-245-029": "Deduplicação local de IDs JUnit não prova atribuição única entre entregar-issue e corrigir-ci.",
        "OBS-245-030": "Sem inventário nominal autenticado em JUnit, resumo não permite distinguir módulos, casos ignorados ou integrações MCP.",
        "OBS-245-031": "Há negativos parciais no código; faltam evidências comparáveis de cobertura conjunta para runner, coorte e total de testes.",
        "OBS-245-032": "Não há demonstração de #247 e #248 consumindo a mesma baseline com workload equivalente.",
        "OBS-245-033": "Preservação histórica não é reconstrução do que estava indisponível; readbacks G0 ainda exigem matriz de custódia.",
        "OBS-245-034": "Eventos fixture sintetizados não demonstram os cinco comportamentos em sessão observada nem um ganho real.",
        "OBS-245-035": "Identidades B0/B1/G0 estão separadas; não há amostragem e atribuição individual da totalidade das intervenções.",
    },
}


def reviewed_gap(source: dict[str, Any], item: dict[str, Any]) -> str:
    number = source["number"]
    if source["body"]["sha256"] != REVIEWED_BODY_HASHES.get(number):
        return REVIEW_REASON
    return REVIEWED_GAPS.get(number, {}).get(item["id"], REVIEW_REASON)


def obligation_details(source: dict[str, Any]) -> list[dict[str, Any]]:
    rows = []
    for item in source["obligations"]:
        classification = "unverified"
        if source["number"] == 88:
            classification = ("legacy-architecture-or-mixed"
                              if int(item["id"].rsplit("-", 1)[1]) in ARCHITECTURE_OR_MIXED_88
                              else "residual-write-control")
        detail = {"id": item["id"], "disposition": "UNKNOWN", "classification": classification,
                  "reason": reviewed_gap(source, item), "main_paths": [], "main_tests": []}
        evidence = candidate_evidence(source, item)
        if evidence is not None:
            detail["candidate_evidence"] = evidence
        rows.append(detail)
    return rows


def source_coverage(snapshots: dict[str, Any]) -> dict[str, Any]:
    """Index all nonblank source lines, including paragraphs and all comments.

    Non-list spans stay UNKNOWN; this is a semantic review queue, not approval.
    """
    rows = []
    for source in snapshots["origins"] + snapshots["epics"] + snapshots["destination_issues"]:
        body = source["body"]
        documents = [("body", body["sha256"], body["text_base64"])]
        documents += [(f"comment:{c['id']}", c["sha256"], c["body_base64"]) for c in source["comments"]]
        obligations = iter(source["obligations"])
        indexed = []
        for location, digest, content in documents:
            lines = decoded(content).splitlines()
            spans = []
            active = False
            start = None
            for number, raw in enumerate(lines, 1):
                line = raw.strip()
                if not line:
                    if start is not None:
                        spans.append([start, number - 1, "UNKNOWN"])
                        start = None
                    continue
                if line.startswith("#"):
                    heading = normalize(re.sub(r"^#+\s*", "", line))
                    active = any(heading.startswith(item) for item in NORMATIVE_HEADINGS)
                elif active and is_obligation_list_line(line):
                    cleaned = re.sub(r"^\s*(?:-\s\[[ xX]\]|[-*+]|\d+[.)])\s+", "", line).strip()
                    if cleaned:
                        item = next(obligations, None)
                        if item is None or item["source_location"] != location or decoded(item["text_base64"]) != cleaned:
                            raise ValueError("source-coverage: obrigação divergente")
                        if start is not None:
                            spans.append([start, number - 1, "UNKNOWN"])
                            start = None
                        spans.append([number, number, item["id"]])
                        continue
                if start is None:
                    start = number
            if start is not None:
                spans.append([start, len(lines), "UNKNOWN"])
            indexed.append({"location": location, "sha256": digest, "spans": spans})
        if next(obligations, None) is not None:
            raise ValueError("source-coverage: obrigação omitida")
        rows.append({"repository": source["repository"], "number": source["number"], "documents": indexed})
    return {"schema_version": 1, "captured_at": snapshots["captured_at"],
            "meaning": "[start_line,end_line,obligation_id_or_UNKNOWN]; every nonblank line is indexed; UNKNOWN is a review queue, not semantic reconciliation or approval",
            "rows": rows}


def validate_coverage(snapshots: dict[str, Any], coverage: dict[str, Any]) -> None:
    if coverage != source_coverage(snapshots):
        raise ValueError("source-coverage: trecho omitido, duplicado ou divergente")


def static_context_bytes(root: Path, sha: str) -> list[dict[str, Any]]:
    config = json.loads(git(root, "show", f"{sha}:config/context-budget.json"))
    rows = []
    for path in ("entregar-issue/SKILL.md", "auditar-issue/SKILL.md"):
        blob = git(root, "rev-parse", f"{sha}:{path}")
        rows.append({"path": path, "blob_sha": blob, "bytes": int(git(root, "cat-file", "-s", blob)),
                     "effective_budget_bytes": config.get("allowances", {}).get(path, {}).get(
                         "max_bytes", config["defaults"]["control_plane"]["max_bytes"]),
                     "kind": "static-bytes-not-tokens"})
    return rows


CONTROLLER_FIXTURE = "entregar-issue/references/controller-baseline-flows.json"
PYTEST_DENOMINATOR = "resumo terminal do pytest verificado; total de casos JUnit não reconciliado"


def fixture_flow_inventory(root: Path, checkpoint_sha: str) -> dict[str, Any]:
    blob = git(root, "rev-parse", f"{checkpoint_sha}:{CONTROLLER_FIXTURE}")
    fixture = json.loads(git(root, "cat-file", "blob", blob))
    rows = fixture.get("scenarios")
    if not isinstance(rows, list) or not rows or any(not isinstance(row, dict) for row in rows):
        raise ValueError("baseline-checkpoints: catálogo de cenários da fixture inválido")
    ids = [row.get("id") for row in rows]
    if any(not isinstance(item, str) or not item or item.strip() != item for item in ids):
        raise ValueError("baseline-checkpoints: identificador de cenário inválido")
    if len(ids) != len(set(ids)):
        raise ValueError("baseline-checkpoints: identificador de cenário duplicado")
    return {"status": "fixture-reference", "source": CONTROLLER_FIXTURE, "source_blob_sha": blob,
            "scenarios": ids, "not_observed_in_run": True}


def denominator_identity(row: dict[str, Any]) -> dict[str, Any]:
    workflow, metrics = row["workflow"], row["metrics"]
    return {"run_id": workflow["run_id"], "attempt": workflow["attempt"],
            "job_ids": [job["id"] for job in row["jobs"]],
            "passed_cases": metrics.get("passed"), "passed_subtests": metrics.get("subtests"),
            "case_total": unknown("JUnit original não reconciliado."), "aggregation": "separate-no-sum"}


def metric_coverage() -> dict[str, Any]:
    return {key: unknown("Não autenticada individualmente; ausência não equivale a zero.")
            for key in UNKNOWN_METRICS}


def artifact_metadata(artifact: dict[str, Any]) -> dict[str, Any]:
    digest = artifact.get("digest")
    if not isinstance(digest, str) or not re.fullmatch(r"sha256:[0-9a-f]{64}", digest):
        digest = "UNKNOWN"
    return {"digest": digest,
            "digest_status": "github-published-metadata" if digest != "UNKNOWN" else "UNKNOWN",
            "bytes_verification": unknown("ZIP original não inspecionado.")}


def fetch_run(repository: str, head_sha: str) -> tuple[dict[str, Any], dict[str, Any], list[dict[str, Any]]]:
    runs = run_json([
        "gh", "api", "-X", "GET",
        f"repos/{repository}/actions/runs?head_sha={head_sha}&per_page=100",
    ])
    matches = [run for run in runs.get("workflow_runs", []) if run.get("name") == "Validate skills"]
    if len(matches) != 1:
        raise RuntimeError(f"esperado um único Validate skills para {head_sha}; encontrados {len(matches)}")
    run = matches[0]
    jobs = run_json(["gh", "api", f"repos/{repository}/actions/runs/{run['id']}/jobs?per_page=100"])
    artifacts = run_json(["gh", "api", f"repos/{repository}/actions/runs/{run['id']}/artifacts?per_page=100"])
    return run, jobs, artifacts.get("artifacts", [])


def run_log_summary(run_id: int) -> dict[str, Any]:
    result = subprocess.run(
        ["gh", "run", "view", str(run_id), "--repo", DESTINATION_REPOSITORY, "--log"],
        cwd=ROOT, check=False, capture_output=True, text=True, timeout=180,
    )
    if result.returncode:
        return {"status": "UNKNOWN", "reason": f"logs indisponíveis (exit {result.returncode})"}
    pattern = re.compile(r"(\d+) passed,.*?(\d+) subtests? passed in ([0-9.]+)s")
    matches = list(pattern.finditer(result.stdout))
    if not matches:
        return {"status": "UNKNOWN", "reason": "resumo pytest não encontrado no log oficial"}
    last = matches[-1]
    return {
        "status": "observed",
        "passed": int(last.group(1)),
        "subtests": int(last.group(2)),
        "pytest_seconds": float(last.group(3)),
    }


def material_inputs(root: Path, head_sha: str) -> list[dict[str, str]]:
    rows = []
    for relative in CHECKPOINT_MATERIAL_INPUTS:
        result = subprocess.run(
            ["git", "-C", str(root), "show", f"{head_sha}:{relative}"],
            check=False, capture_output=True, timeout=60,
        )
        if result.returncode:
            rows.append({
                "path": relative,
                "status": "UNKNOWN",
                "reason": f"blob ausente no checkpoint {head_sha}",
            })
            continue
        rows.append({
            "path": relative,
            "status": "observed",
            "sha256": hashlib.sha256(result.stdout).hexdigest(),
            "url": (
                "https://" + GITHUB_HOST + "/" + DESTINATION_REPOSITORY
                + f"/blob/{head_sha}/{relative}"
            ),
        })
    return rows


def checkpoint_records(root: Path) -> list[dict[str, Any]]:
    records = []
    for checkpoint_id, cohort, head_sha in CHECKPOINTS_DEFINITION:
        run, jobs_payload, artifacts = fetch_run(DESTINATION_REPOSITORY, head_sha)
        jobs = jobs_payload.get("jobs", [])
        started = datetime.fromisoformat(run["run_started_at"])
        updated = datetime.fromisoformat(run["updated_at"])
        summary = run_log_summary(int(run["id"]))
        created = datetime.fromisoformat(run["created_at"])
        queue_seconds = max(0.0, (started - created).total_seconds())
        records.append({
            "id": checkpoint_id,
            "cohort": cohort,
            "phase": "pre-intervention" if checkpoint_id == "G0" else "historical-original",
            "identity": {
                "repository": DESTINATION_REPOSITORY,
                "subject_sha": head_sha,
                "tree_sha": git(root, "rev-parse", f"{head_sha}^{{tree}}"),
                "base_branch": "main",
            },
            "workflow": {
                "name": run["name"],
                "run_id": run["id"],
                "run_url": (
                    "https://" + GITHUB_HOST + "/" + DESTINATION_REPOSITORY
                    + f"/actions/runs/{run['id']}"
                ),
                "event": run["event"],
                "attempt": run["run_attempt"],
                "status": run["status"],
                "conclusion": run["conclusion"],
                "started_at": run["run_started_at"],
                "updated_at": run["updated_at"],
                "wall_seconds": (updated - started).total_seconds(),
                "created_at": run["created_at"],
                "queue_seconds": queue_seconds,
            },
            "jobs": [
                {
                    "id": job["id"],
                    "name": job["name"],
                    "conclusion": job["conclusion"],
                    "started_at": job["started_at"],
                    "completed_at": job["completed_at"],
                    "steps": len(job.get("steps", [])),
                }
                for job in jobs
            ],
            "metrics": summary,
            "attribution": {
                "suite": {
                    "kind": "operation",
                    "status": "observed",
                    "run_id": run["id"],
                    "attempt": run["run_attempt"],
                },
                "fixture_flows": fixture_flow_inventory(root, head_sha),
                "operations": {
                    "runs": 1,
                    "jobs": len(jobs),
                    "workflow_prior_attempts": run["run_attempt"] - 1,
                    "retries": unknown("Tentativas do workflow não são retries do controlador."),
                    "subprocesses": {
                        "status": "UNKNOWN",
                        "reason": "o run oficial não instrumenta processos transitivos",
                    },
                    "github_operations": {
                        "status": "UNKNOWN",
                        "reason": "chamadas GitHub não são instrumentadas pelo workflow",
                    },
                    "suite_errors": unknown("Conclusão do workflow não demonstra contagem de erros do runner."),
                    "denominator": PYTEST_DENOMINATOR,
                },
            },
            "material_inputs": material_inputs(root, head_sha),
            "artifacts": [
                {
                    "id": artifact["id"],
                    "name": artifact["name"],
                    "size_in_bytes": artifact["size_in_bytes"],
                    "expired": artifact["expired"],
                    **artifact_metadata(artifact),
                }
                for artifact in artifacts
            ],
            "mode": "fixture-versus-operation-separated",
            "provenance": "observed-original-run",
            "comparable": False,
            "comparison_reason": "identidades e intervenções distintas; não comparar automaticamente",
        })
    for row in records:
        row['attribution']['operations']['denominator_identity'] = denominator_identity(row)
        row['metric_coverage'] = metric_coverage()
        row['static_context_bytes'] = static_context_bytes(root, row['identity']['subject_sha'])
    return records


def capture(root: Path) -> None:
    if (root / SNAPSHOTS).exists():
        raise ValueError("snapshot congelado: recaptura exige disposição explícita; use --verify-origins")
    origins = fetch_issues(SOURCE_REPOSITORY, ORIGINS)
    epics = fetch_issues(SOURCE_REPOSITORY, EPICS)
    destinations = fetch_issues(DESTINATION_REPOSITORY, (2, 3))
    captured_at = datetime.now(UTC).replace(microsecond=0).isoformat().replace("+00:00", "Z")
    origin_rows = [normalize_snapshot(issue, kind="origin") for issue in origins]
    epic_rows = [normalize_snapshot(issue, kind="epic") for issue in epics]
    destination_rows = [normalize_snapshot(issue, kind="destination") for issue in destinations]
    base_sha = CHECKPOINTS_DEFINITION[-1][2]
    snapshot_payload = {
        "schema_version": 1,
        "captured_at": captured_at,
        "source_repository": SOURCE_REPOSITORY,
        "destination_repository": DESTINATION_REPOSITORY,
        "origin_count": len(origin_rows),
        "epic_count": len(epic_rows),
        "origins": origin_rows,
        "epics": epic_rows,
        "destination_issues": destination_rows,
    }
    matrix_rows = []
    snapshots_by_number = {row["number"]: row for row in origin_rows}
    for owner, source_numbers in sorted(OWNER_MAP.items()):
        paths, tests = evidence_rows(root, owner, base_sha)
        for source_number in source_numbers:
            source = snapshots_by_number[source_number]
            status, rationale = disposition(owner, source_number)
            matrix_rows.append({
                "source": f"{SOURCE_REPOSITORY}#{source_number}",
                "source_number": source_number,
                "source_state": source["state"],
                "source_updated_at": source["updated_at"],
                "source_body_sha256": source["body"]["sha256"],
                "specification_version": source["specification_version"],
                "destination_owner": f"{DESTINATION_REPOSITORY}#{owner}",
                "historical_references": source["historical_references"],
                "main_identity": {
                    "head_sha": base_sha,
                    "tree_sha": git(root, "rev-parse", f"{base_sha}^{{tree}}"),
                },
                "main_paths": paths,
                "main_tests": tests,
                "obligations": [item["id"] for item in source["obligations"]],
                "obligation_details": obligation_details(source),
                "disposition": status,
                "rationale": rationale,
                "approval": "not-transferred",
            })
    matrix_payload = {
        "schema_version": 2,
        "captured_at": captured_at,
        "parent": f"{DESTINATION_REPOSITORY}#2",
        "target": f"{DESTINATION_REPOSITORY}#3",
        "origin_count": len(matrix_rows),
        "rows": matrix_rows,
    }
    checkpoint_payload = {
        "schema_version": 2,
        "captured_at": captured_at,
        "target": f"{DESTINATION_REPOSITORY}#3",
        "historical_cohort": "skill@34cd305 / CI 46415950120",
        "historical_comparison": "not-automatic",
        "checkpoints": checkpoint_records(root),
    }
    write_snapshots(root, snapshot_payload)
    write_json(root / MATRIX, matrix_payload)
    write_json(root / COVERAGE, source_coverage(snapshot_payload))
    write_json(root / CHECKPOINTS, checkpoint_payload)


def validate_hashes(snapshots: dict[str, Any]) -> None:
    origins = snapshots.get("origins")
    epics = snapshots.get("epics")
    destinations = snapshots.get("destination_issues")
    if not all(isinstance(value, list) for value in (origins, epics, destinations)):
        raise ValueError("source-snapshots: origins, epics e destination_issues devem ser arrays")
    if len(origins) != 49 or {row["number"] for row in origins} != set(ORIGINS):
        raise ValueError("source-snapshots: inventário de 49 origens diverge")
    if len(epics) != 2 or {row["number"] for row in epics} != set(EPICS):
        raise ValueError("source-snapshots: as duas épicas históricas são obrigatórias")
    if len(destinations) != 2 or {row["number"] for row in destinations} != {2, 3}:
        raise ValueError("source-snapshots: #2 e #3 são obrigatórias")
    for row in origins + epics + destinations:
        body = row.get("body")
        if not isinstance(body, dict):
            raise ValueError(f"source-snapshots: hash do corpo diverge em #{row.get('number')}")
        body_text = decoded(str(body.get("text_base64", "")))
        if sha256_text(body_text) != body.get("sha256"):
            raise ValueError(f"source-snapshots: hash do corpo diverge em #{row.get('number')}")
        if len(body_text.encode("utf-8")) != body.get("utf8_bytes"):
            raise ValueError(f"source-snapshots: bytes do corpo divergem em #{row.get('number')}")
        comments = row.get("comments", [])
        comment_ids = [comment["id"] for comment in comments]
        if len(comment_ids) != len(set(comment_ids)):
            raise ValueError("source-snapshots: comentário duplicado")
        for comment in comments:
            comment_text = decoded(str(comment.get("body_base64", "")))
            if len(comment_text.encode("utf-8")) != comment.get("utf8_bytes"):
                raise ValueError("source-snapshots: bytes do comentário divergem")
            if sha256_text(comment_text) != comment.get("sha256"):
                raise ValueError(
                    f"source-snapshots: hash do comentário {comment.get('id')} diverge em #{row.get('number')}"
                )
        extracted = extract_obligations(row["number"], body_text, [
            {"databaseId": c["id"], "body": decoded(c["body_base64"])} for c in comments])
        expected = [{**{k: v for k, v in item.items() if k != "text"},
                     "text_base64": encoded(item["text"])} for item in extracted]
        if row.get("obligations") != expected:
            raise ValueError("source-snapshots: obrigações extraídas divergem do texto congelado")
        ids = [item.get("id") for item in row.get("obligations", [])]
        if len(ids) != len(set(ids)):
            raise ValueError(f"source-snapshots: obrigação duplicada em #{row['number']}")
        for obligation in row.get("obligations", []):
            if sha256_text(decoded(str(obligation.get("text_base64", "")))) != obligation.get("sha256"):
                raise ValueError(f"source-snapshots: hash de obrigação diverge em #{row['number']}")


def validate_matrix(root: Path, snapshots: dict[str, Any], matrix: dict[str, Any]) -> None:
    rows = matrix.get("rows")
    if not isinstance(rows, list) or len(rows) != 49:
        raise ValueError("obligation-matrix: deve haver exatamente 49 linhas")
    seen = [row.get("source_number") for row in rows]
    if len(seen) != len(set(seen)) or set(seen) != set(ORIGINS):
        raise ValueError("obligation-matrix: origem duplicada, omitida ou desconhecida")
    if matrix.get("schema_version") != 2 or matrix.get("captured_at") != snapshots.get("captured_at"):
        raise ValueError("obligation-matrix: versão ou corte temporal divergente")
    base_sha = CHECKPOINTS_DEFINITION[-1][2]
    identity = {"head_sha": base_sha, "tree_sha": git(root, "rev-parse", f"{base_sha}^{{tree}}")}
    evidence = {owner: evidence_rows(root, owner, base_sha) for owner in OWNER_MAP}
    verify_baseline_facets(root, base_sha)
    sources = {row["number"]: row for row in snapshots["origins"]}
    expected_owner = {number: owner for owner, numbers in OWNER_MAP.items() for number in numbers}
    for row in rows:
        number = row["source_number"]
        owner = expected_owner[number]
        if row.get("destination_owner") != f"{DESTINATION_REPOSITORY}#{owner}":
            raise ValueError(f"obligation-matrix: owner incorreto para #{number}")
        if row.get("approval") != "not-transferred":
            raise ValueError(f"obligation-matrix: aprovação histórica transferida em #{number}")
        source = sources[number]
        source_fields = {"source": f"{SOURCE_REPOSITORY}#{number}", "source_state": source["state"],
                         "source_updated_at": source["updated_at"], "source_body_sha256": source["body"]["sha256"],
                         "specification_version": source["specification_version"],
                         "historical_references": source["historical_references"]}
        if any(row.get(key) != value for key, value in source_fields.items()):
            raise ValueError(f"obligation-matrix: origem ou snapshot divergente em #{number}")
        if row.get("main_identity") != identity:
            raise ValueError(f"obligation-matrix: identidade da base divergente em #{number}")
        if row.get("obligations") != [item["id"] for item in source["obligations"]]:
            raise ValueError(f"obligation-matrix: cobertura de obrigações diverge em #{number}")
        paths, tests = evidence[owner]
        if row.get("main_paths") != paths or row.get("main_tests") != tests:
            raise ValueError(f"obligation-matrix: blob ou evidência da base divergente em #{number}")
        status, rationale = disposition(owner, number)
        if row.get("disposition") != status or row.get("rationale") != rationale:
            raise ValueError(f"obligation-matrix: disposição não demonstrada em #{number}")
        if row.get("obligation_details") != obligation_details(source):
            raise ValueError(f"obligation-matrix: disposição individual divergente em #{number}")


def validate_checkpoint_identity(
    root: Path, row: dict[str, Any], definition: tuple[str, str, str],
    expected_run: int, historical_cohort: Any,
) -> None:
    checkpoint_id, expected_cohort, expected_sha = definition
    identity = row.get("identity", {})
    if identity.get("subject_sha") != expected_sha:
        raise ValueError(f"baseline-checkpoints: SHA divergente em {checkpoint_id}")
    if identity.get("tree_sha") != git(root, "rev-parse", f"{expected_sha}^{{tree}}"):
        raise ValueError(f"baseline-checkpoints: tree divergente em {checkpoint_id}")
    if row.get("cohort") != expected_cohort or row.get("cohort") == historical_cohort:
        raise ValueError(f"baseline-checkpoints: coorte histórica misturada em {checkpoint_id}")
    if row.get("workflow", {}).get("status") != "completed":
        raise ValueError(f"baseline-checkpoints: run incompleto em {checkpoint_id}")
    if not isinstance(row.get("jobs"), list) or not row["jobs"]:
        raise ValueError(f"baseline-checkpoints: jobs ausentes em {checkpoint_id}")
    workflow = row["workflow"]
    if workflow.get("run_id") != expected_run or workflow.get("attempt") != 1:
        raise ValueError("baseline-checkpoints: run ou tentativa stale")


def validate_checkpoint_inventory(
    row: dict[str, Any], seen_jobs: set[int], seen_artifacts: set[int],
) -> None:
    for job in row["jobs"]:
        job_id = job.get("id")
        if type(job_id) is not int or job_id in seen_jobs:
            raise ValueError("baseline-checkpoints: job duplicado ou inválido")
        seen_jobs.add(job_id)
    for artifact in row.get("artifacts", []):
        artifact_id = artifact.get("id")
        if type(artifact_id) is not int or artifact_id in seen_artifacts:
            raise ValueError("baseline-checkpoints: artefato duplicado ou inválido")
        seen_artifacts.add(artifact_id)
        metadata = artifact_metadata(artifact)
        if any(artifact.get(key) != value for key, value in metadata.items()):
            raise ValueError("baseline-checkpoints: proveniência de digest inválida")


def validate_checkpoint_attribution(root: Path, row: dict[str, Any], expected_run: int) -> None:
    checkpoint_id = row["id"]
    attribution = row.get("attribution")
    if not isinstance(attribution, dict):
        raise ValueError(f"baseline-checkpoints: atribuição ausente em {checkpoint_id}")
    fixture_flows = attribution.get("fixture_flows", {})
    if fixture_flows.get("not_observed_in_run") is not True:
        raise ValueError("baseline-checkpoints: fixture misturada à operação")
    if fixture_flows != fixture_flow_inventory(root, row["identity"]["subject_sha"]):
        raise ValueError(f"baseline-checkpoints: cenários ou origem da fixture divergem em {checkpoint_id}")
    operations = attribution.get("operations", {})
    if "denominator" not in operations or not operations.get("denominator"):
        raise ValueError(f"baseline-checkpoints: denominador ausente em {checkpoint_id}")
    if operations["denominator"] != PYTEST_DENOMINATOR:
        raise ValueError("baseline-checkpoints: escopo do denominador divergente")
    if operations.get("denominator_identity") != denominator_identity(row):
        raise ValueError("baseline-checkpoints: identidade do denominador divergente")
    if operations.get("runs") != 1 or operations.get("jobs") != len(row["jobs"]) or operations.get("workflow_prior_attempts") != 0:
        raise ValueError("baseline-checkpoints: contagem de operações divergente")
    if attribution.get("suite") != {"kind": "operation", "status": "observed", "run_id": expected_run, "attempt": 1}:
        raise ValueError("baseline-checkpoints: atribuição stale")
    for missing in (operations.get("subprocesses"), operations.get("github_operations"),
                    operations.get("retries"), operations.get("suite_errors")):
        if not isinstance(missing, dict) or missing.get("status") != "UNKNOWN" or not missing.get("reason"):
            raise ValueError(f"baseline-checkpoints: indisponibilidade não justificada em {checkpoint_id}")


def validate_checkpoint_metrics(root: Path, row: dict[str, Any], expected_sha: str) -> None:
    checkpoint_id = row["id"]
    if row.get("static_context_bytes") != static_context_bytes(root, expected_sha):
        raise ValueError("baseline-checkpoints: bytes ou orçamento estático divergente")
    if row.get("metric_coverage") != metric_coverage():
        raise ValueError("baseline-checkpoints: cobertura de métricas UNKNOWN divergente")
    if not isinstance(row.get("material_inputs"), list) or not row["material_inputs"]:
        raise ValueError(f"baseline-checkpoints: configuração ausente em {checkpoint_id}")
    metrics = row.get("metrics", {})
    if metrics.get("status") == "observed":
        required = ("passed", "subtests", "pytest_seconds")
        if any(type(metrics.get(key)) not in (int, float) or not math.isfinite(metrics[key]) or metrics[key] < 0
               for key in required) or any(type(metrics.get(key)) is not int for key in ("passed", "subtests")):
            raise ValueError(f"baseline-checkpoints: métricas incompletas em {checkpoint_id}")
    elif not isinstance(metrics.get("reason"), str) or not metrics["reason"].strip():
        raise ValueError(f"baseline-checkpoints: UNKNOWN sem causa em {checkpoint_id}")


def validate_checkpoints(root: Path, checkpoints: dict[str, Any]) -> None:
    rows = checkpoints.get("checkpoints")
    if not isinstance(rows, list) or [row.get("id") for row in rows] != ["B0", "B1", "G0"]:
        raise ValueError("baseline-checkpoints: ordem B0/B1/G0 obrigatória")
    if checkpoints.get("schema_version") != 2 or checkpoints.get("historical_comparison") != "not-automatic":
        raise ValueError("baseline-checkpoints: versão ou comparação inválida")
    seen_jobs: set[int] = set()
    seen_artifacts: set[int] = set()
    for row, definition, expected_run in zip(rows, CHECKPOINTS_DEFINITION, RUN_IDS, strict=True):
        validate_checkpoint_identity(root, row, definition, expected_run, checkpoints.get("historical_cohort"))
        validate_checkpoint_inventory(row, seen_jobs, seen_artifacts)
        validate_checkpoint_attribution(root, row, expected_run)
        validate_checkpoint_metrics(root, row, definition[2])
        validate_metrics_readback(row)


MANUAL_LINES = {
    88: (40, 49, 52, 53, 54, 55, 58, 59, 60, 61, 62, 75),
    125: (5, 6, 7, 8, 9),
    179: (18, 19, 20, 21, 22, 24),
    245: (5, 7, 9, 11, 13, 15, 78, 81, 83, 86),
    282: (11, 15, 19, 23, 27, 28),
    295: (8, 11, 14, 17, 20, 21, 24, 27, 30, 33, 36),
    305: (9,),
}


MANUAL_COMMENT_LINES = {
    (245, "comment:7292557144"): (3, 23),
    (245, "comment:7292593607"): (14,),
    (245, "comment:7430486388"): (54, 78),
    (88, "comment:6289794139"): (10, 12),
}


def manual_source_document(source: dict[str, Any], location: str) -> tuple[str, str, str]:
    if location == "body":
        return "", source["body"]["sha256"], source["body"]["text_base64"]
    prefix, _, comment_id = location.partition(":")
    records = [comment for comment in source["comments"] if comment["id"] == comment_id]
    if prefix != "comment" or len(records) != 1:
        raise ValueError("manual-obligations: comentário de origem inválido")
    record = records[0]
    return f"C{comment_id}-", record["sha256"], record["body_base64"]


def validate_manual_anchor(row: dict[str, Any], source: dict[str, Any], owner: int,
                           unknown_lines: set[int]) -> None:
    number, line = row["source_number"], row["start_line"]
    label, digest, content = manual_source_document(source, row["source_location"])
    if row["id"] != f"MAN-{number}-{label}{line}" or type(line) is not int or row["end_line"] != line:
        raise ValueError("manual-obligations: identidade da âncora inválida")
    if row["source_sha256"] != digest:
        raise ValueError("manual-obligations: origem divergente")
    lines = decoded(content).splitlines()
    if line not in unknown_lines or row["text"] != lines[line - 1]:
        raise ValueError("manual-obligations: linha omitida, divergente ou já extraída")
    if row["destination_owner"] != f"{DESTINATION_REPOSITORY}#{owner}":
        raise ValueError("manual-obligations: owner divergente")
    if row["disposition"] != "UNKNOWN" or row["approval"] != "not-transferred" or not row["scope"]:
        raise ValueError("manual-obligations: disposição não demonstrada")


def validate_manual_evidence(root: Path, base: str, entries: list[dict[str, Any]],
                             cache: dict[str, tuple[str, set[str]]]) -> None:
    for entry in entries:
        path = entry["path"]
        if entry["kind"] not in {"code", "test"} or not path.endswith(".py"):
            raise ValueError("manual-obligations: tipo de referência inválido")
        if path not in cache:
            blob = git(root, "rev-parse", f"{base}:{path}")
            module = ast.parse(git(root, "show", f"{base}:{path}"))
            symbols = {node.name for node in ast.walk(module)
                       if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))}
            cache[path] = (blob, symbols)
        blob, symbols = cache[path]
        if entry["blob_sha"] != blob or entry["symbol"] not in symbols:
            raise ValueError("manual-obligations: blob ou símbolo divergente")


def manual_unknown_lines(coverage: dict[str, Any]) -> dict[tuple[int, str], set[int]]:
    return {
        (row["number"], document["location"]): {
            line for start, end, label in document["spans"]
            if label == "UNKNOWN" for line in range(start, end + 1)
        }
        for row in coverage["rows"] if row["repository"] == SOURCE_REPOSITORY
        for document in row["documents"]
    }


def validate_manual_obligations(root: Path, snapshots: dict[str, Any], coverage: dict[str, Any],
                                manual: dict[str, Any]) -> None:
    base = CHECKPOINTS_DEFINITION[-1][2]
    if manual.get("schema_version") != 1 or manual.get("base_sha") != base:
        raise ValueError("manual-obligations: base ou versão divergente")
    if manual.get("status") != "partial-semantic-reconciliation":
        raise ValueError("manual-obligations: não é aceite integral")
    rows = manual["rows"]
    keys = [(row["source_number"], row["source_location"], row["start_line"]) for row in rows]
    anchors = {(number, "body"): lines for number, lines in MANUAL_LINES.items()} | MANUAL_COMMENT_LINES
    expected = {(number, location, line) for (number, location), lines in anchors.items() for line in lines}
    if len(keys) != len(set(keys)) or set(keys) != expected:
        raise ValueError("manual-obligations: âncora omitida ou duplicada")
    sources = {row["number"]: row for row in snapshots["origins"]}
    owners = {number: owner for owner, numbers in OWNER_MAP.items() for number in numbers}
    unknowns = manual_unknown_lines(coverage)
    cache: dict[str, tuple[str, set[str]]] = {}
    for row in rows:
        number = row["source_number"]
        validate_manual_anchor(row, sources[number], owners[number], unknowns[number, row["source_location"]])
        validate_manual_evidence(root, base, row["evidence"], cache)


def validate_source_readback(snapshots: dict[str, Any], receipt: dict[str, Any]) -> None:
    """Validate linkage of a recorded observation, not live GitHub."""
    scope = receipt.get("scope")
    if receipt.get("schema_version") != 1 or scope not in ("partial-readback", "complete-readback"):
        raise ValueError("source-readback: escopo de observação inválido")
    sources = {(row["repository"], row["number"]): row
               for row in snapshots["origins"] + snapshots["epics"] + snapshots["destination_issues"]}
    keys = set()
    for row in receipt["rows"]:
        key = (row["repository"], row["number"])
        if key in keys or key not in sources:
            raise ValueError("source-readback: origem duplicada ou desconhecida")
        keys.add(key)
        source = sources[key]
        if (row["body_sha256"] != source["body"]["sha256"]
                or row["updated_at"] != source["updated_at"]
                or row["comment_count"] != len(source["comments"])):
            raise ValueError("source-readback: vínculo com snapshot divergente")
        if any(row.get(field) is not True for field in ("body_equal", "metadata_equal", "comments_equal")):
            raise ValueError("source-readback: divergência exige disposição explícita")
        if scope == "complete-readback":
            expected = [{"id": comment["id"], "sha256": comment["sha256"]} for comment in source["comments"]]
            if row.get("comment_digests") != expected:
                raise ValueError("source-readback: digests de comentários divergentes")
    missing = len(sources) - len(keys)
    if receipt["remaining_sources"] != missing or (scope == "complete-readback") != (missing == 0):
        raise ValueError("source-readback: denominador de cobertura divergente")


def validate_metrics_readback(row: dict[str, Any]) -> None:
    record = row.get("metrics_readback", {})
    if record.get("status") != "github-job-log-summary-read":
        raise ValueError("baseline-checkpoints: leitura do resumo oficial ausente")
    if (record["run_id"] != row["workflow"]["run_id"] or record["attempt"] != row["workflow"]["attempt"]
            or record["subject_sha"] != row["identity"]["subject_sha"]
            or record["job_id"] not in {job["id"] for job in row["jobs"]}):
        raise ValueError("baseline-checkpoints: resumo oficial de outro material")
    match = re.fullmatch(r"(\d+) passed, \d+ warnings?, (\d+) subtests? passed in ([0-9.]+)s \([^)]*\)",
                         record["summary_line"])
    metrics = row["metrics"]
    if not match or (int(match[1]), int(match[2]), float(match[3])) != (
            metrics.get("passed"), metrics.get("subtests"), metrics.get("pytest_seconds")):
        raise ValueError("baseline-checkpoints: resumo oficial diverge das métricas")
    if record["raw_log_digest"] != "UNKNOWN" or record["junit_bytes"] != "UNKNOWN":
        raise ValueError("baseline-checkpoints: crédito indevido de bytes")


def validate(root: Path) -> None:
    snapshots = load_snapshots(root)
    matrix = read_json(root / MATRIX)
    checkpoints = read_json(root / CHECKPOINTS)
    validate_hashes(snapshots)
    coverage = read_json(root / COVERAGE)
    validate_coverage(snapshots, coverage)
    validate_manual_obligations(root, snapshots, coverage, read_json(root / MANUAL_OBLIGATIONS))
    validate_source_readback(snapshots, read_json(root / SOURCE_READBACK))
    validate_matrix(root, snapshots, matrix)
    validate_checkpoints(root, checkpoints)
    print(
        "governance-baseline: OK "
        f"origins={len(snapshots['origins'])} epics={len(snapshots['epics'])} "
        f"checkpoints={len(checkpoints['checkpoints'])}"
    )


def verify_origins(root: Path) -> None:
    """Read back the 53 public sources; refuse drift without rewriting snapshots."""
    frozen = load_snapshots(root)
    validate_hashes(frozen)
    for key, repo, numbers, kind in (
        ("origins", SOURCE_REPOSITORY, ORIGINS, "origin"),
        ("epics", SOURCE_REPOSITORY, EPICS, "epic"),
        ("destination_issues", DESTINATION_REPOSITORY, (2, 3), "destination"),
    ):
        live = [normalize_snapshot(issue, kind=kind) for issue in fetch_issues(repo, numbers)]
        if live != frozen[key]:
            raise ValueError(f"source-snapshots: drift externo em {repo}; requer disposição explícita")
    print("governance-baseline: readback das 53 fontes sem divergência")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", default=str(ROOT))
    action = parser.add_mutually_exclusive_group(required=True)
    action.add_argument("--capture", action="store_true")
    action.add_argument("--check", action="store_true")
    action.add_argument("--verify-origins", action="store_true")
    args = parser.parse_args()
    root = Path(args.root).resolve()
    if args.capture:
        capture(root)
    elif args.verify_origins:
        verify_origins(root)
    else:
        validate(root)
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (OSError, RuntimeError, ValueError, KeyError, TypeError) as exc:
        print(f"governance-baseline: {exc}", file=sys.stderr)
        raise SystemExit(1) from exc
