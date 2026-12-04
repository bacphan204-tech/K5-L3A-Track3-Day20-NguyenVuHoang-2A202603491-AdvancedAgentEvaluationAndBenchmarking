"""Block 3.4 — build, validate and freeze baseline_manifest.yaml (Gate 4)."""
from __future__ import annotations

import hashlib
import json
import math
import re
import subprocess
from datetime import datetime, timedelta, timezone
from pathlib import Path

import yaml

from .common import BENCH_DIR, CONFIG, HARNESS_DIR, ROOT, SLICES, load_yaml
from .preflight import check_lockfile, sha256_file, tree_sha256, verify_checksums, verify_harness_pin, verify_pin

SHA1_RE = re.compile(r"^[0-9a-f]{40}$")
SHA256_RE = re.compile(r"^[0-9a-f]{64}$")
ICT = timezone(timedelta(hours=7))


def harness_commit_sha(path: Path = HARNESS_DIR) -> dict:
    """Commit SHA of the team harness.
    * inside a git work tree whose top level is this lab folder: ``git rev-parse HEAD`` + ``dirty`` =
      (``git status --porcelain -- <path>`` non-empty), source "git";
    * otherwise (e.g. a zip hand-out, or the lab unpacked inside some unrelated outer repository whose HEAD says
      nothing about this harness): sha1 of the tree_sha256 string of the harness folder, source "content-sha1",
      dirty False.
    Return {"sha": 40-hex, "source": ..., "dirty": bool}."""
    try:
        top = subprocess.run(["git", "rev-parse", "--show-toplevel"], cwd=path, capture_output=True, text=True,
                             check=True).stdout.strip()
        if Path(top).resolve() != ROOT.resolve():
            raise subprocess.CalledProcessError(1, "git")
        sha = subprocess.run(["git", "rev-parse", "HEAD"], cwd=path, capture_output=True, text=True,
                             check=True).stdout.strip()
        dirty = subprocess.run(["git", "status", "--porcelain", "--", "."], cwd=path, capture_output=True,
                               text=True, check=True).stdout.strip() != ""
        if SHA1_RE.match(sha):
            return {"sha": sha, "source": "git", "dirty": dirty}
    except (OSError, subprocess.CalledProcessError):
        pass
    return {"sha": hashlib.sha1(tree_sha256(path).encode()).hexdigest(), "source": "content-sha1", "dirty": False}


def compute_budget_cap(full_run_cost_usd: float, sprint_plan: dict) -> float:
    """Hard budget cap for N21-N23 = full_run_cost x (sum of sprint full_runs + regression_runs) x (1 + safety_margin),
    rounded UP to the next cent (beware float noise: round to 6 decimals before the ceiling)."""
    full_runs = sum(sprint["full_runs"] for sprint in sprint_plan["sprints"].values())
    full_runs += sprint_plan["regression_runs"]
    projected = full_run_cost_usd * full_runs * (1 + sprint_plan["safety_margin"])
    # Convert the six-decimal dollar amount to integer millionths before taking the cent ceiling.
    millionths = round(projected * 1_000_000)
    return ((millionths + 9_999) // 10_000) / 100


def build_manifest(team_name: str, baseline: dict, exclusions: list[dict], k: int, n_trials: int,
                   harness: str = "team", simulator: str = "ref", model: str = "team",
                   frozen_at: str | None = None) -> dict:
    """Assemble the manifest following the template in the lab guide (same keys, same order).

    * benchmark.repo_commit_sha  <- PIN.json commit_sha (only if the tree hash still matches PIN.json, else raise)
    * benchmark.task_ids_sha256  <- sha256 of the ORIGINAL slices/retail_dev_task_ids.json (must match SHA256SUMS)
    * benchmark.total_tasks      <- number of ids in that file; also add evaluated_tasks (after exclusions)
    * harness.git_commit_sha     <- harness_commit_sha() (the team's own commit) + sha_source + dirty
    * harness.release_sha / release_tree_match <- agent_harness/PIN.json and verify_harness_pin(HARNESS_DIR)
    * harness.system_prompt_sha256 <- sha256 of the prompt file of the harness used for the baseline
    * models.*                   <- SNAPSHOT ids (never aliases) + params from config/models.yaml
    * protocol.hard_budget_cap_usd_n21_n23 <- compute_budget_cap(baseline full_run_cost_usd, sprint_plan)
    * baseline_metrics           <- rounded: rates 4 d.p., USD 4 d.p., seconds 2 d.p.
    * environment                <- python version, requirements.lock sha256 and the INSTALLED versions
                                    (check_lockfile); refuse to build if the lockfile check fails
    """
    registry = load_yaml(CONFIG / "models.yaml")
    config = load_yaml(CONFIG / "eval_config.yaml")
    pin = verify_pin(BENCH_DIR)
    if not pin["ok"]:
        raise ValueError("benchmark tree does not match PIN.json")
    task_ids_path = SLICES / "retail_dev_task_ids.json"
    if not verify_checksums(SLICES / "SHA256SUMS").get(task_ids_path.name):
        raise ValueError("original retail slice does not match SHA256SUMS")
    lock_path = ROOT / "requirements.lock"
    lock = check_lockfile(lock_path)
    if not lock["ok"]:
        raise ValueError("installed packages do not match requirements.lock: " + "; ".join(lock["mismatches"]))
    harness_release = verify_harness_pin(HARNESS_DIR)
    if not harness_release["ok"]:
        raise ValueError("harness tree does not match the C-M1 release")
    commit = harness_commit_sha()
    task_slice = json.loads(task_ids_path.read_text(encoding="utf-8"))
    target = registry["targets"][model]
    user_sim = registry["simulators"][simulator]
    prompt = ROOT / registry["harnesses"][harness]["system_prompt"]
    sprint_plan = load_yaml(CONFIG / "sprint_plan.yaml")
    rel = baseline["reliability"]
    econ = baseline["economics"]
    return {
        "team_name": team_name,
        "frozen_at": frozen_at if frozen_at is not None else datetime.now(ICT).isoformat(timespec="seconds"),
        "benchmark": {
            "name": task_slice["benchmark"],
            "repo_commit_sha": pin["commit_sha"],
            "task_ids_file": task_ids_path.relative_to(ROOT).as_posix(),
            "task_ids_sha256": sha256_file(task_ids_path),
            "total_tasks": len(task_slice["task_ids"]),
            "evaluated_tasks": rel["N_tasks"],
            "audit_exclusions": exclusions,
        },
        "harness": {
            "git_commit_sha": commit["sha"],
            "sha_source": commit["source"],
            "dirty": commit["dirty"],
            "release_sha": harness_release["release_sha"],
            "release_tree_match": harness_release["ok"],
            "system_prompt_sha256": sha256_file(prompt),
        },
        "models": {
            "target_model": target["snapshot"],
            "target_model_params": target["params"],
            "user_simulator": user_sim["snapshot"],
            "user_simulator_params": user_sim["params"],
        },
        "protocol": {
            "k": k,
            "n_trials": n_trials,
            "seed": config["seed"],
            **config["guardrails"],
            "hard_budget_cap_usd_n21_n23": compute_budget_cap(econ["full_run_cost_usd"], sprint_plan),
        },
        "baseline_metrics": {
            "pass_1": round(rel["pass_1"], 4),
            "pass_k": round(rel["pass_k"], 4),
            "ci_95_pass_k": [round(value, 4) for value in rel["pass_k_bootstrap_ci"]],
            "cost_per_solved_task_usd": round(econ["cost_per_solved_task_usd"], 4),
            "latency_per_solved_task_sec": round(econ["latency_per_solved_task_sec"], 2),
            "p50_latency_sec": round(econ["p50_latency_sec"], 2),
            "p95_latency_sec": round(econ["p95_latency_sec"], 2),
            "eval_overhead_usd": round(econ["eval_overhead_usd"], 4),
        },
        "environment": {
            "python_version": lock["python"],
            "requirements_lock_sha256": sha256_file(lock_path),
            "packages": lock["packages"],
        },
    }


def validate_manifest(m: dict) -> list[str]:
    """Gate 4 checks. Return problems (empty == OK):
      * team_name set and not a template placeholder (contains '<' or '>');
      * frozen_at parses as ISO-8601 WITH a timezone offset;
      * benchmark.repo_commit_sha and harness.git_commit_sha are 40 lowercase hex;
        benchmark.task_ids_sha256 and harness.system_prompt_sha256 are 64 lowercase hex;
      * models.target_model / models.user_simulator present and contain neither 'latest' nor 'preview';
      * protocol: 1 <= k <= n_trials (ints) and hard_budget_cap_usd_n21_n23 > 0;
      * baseline_metrics: pass_1, pass_k in [0, 1]; ci_95_pass_k = [lo, hi] with lo <= pass_k <= hi;
        cost/latency/overhead values >= 0;
      * every audit_exclusions entry has id and reason in {Ambiguous-Instruction, Checker-Bug}.
      * harness.dirty is not True: a manifest frozen from uncommitted harness changes is not reproducible.
    """
    if not isinstance(m, dict):
        return ["manifest must be a mapping"]
    problems = []
    team = m.get("team_name")
    if not isinstance(team, str) or not team.strip() or "<" in team or ">" in team:
        problems.append("team_name must contain a personal identifier")
    frozen_at = m.get("frozen_at")
    try:
        if datetime.fromisoformat(frozen_at).utcoffset() is None:
            raise ValueError("missing offset")
    except (TypeError, ValueError):
        problems.append("frozen_at must be ISO-8601 with a timezone offset")

    sections = {}
    for name in ("benchmark", "harness", "models", "protocol", "baseline_metrics"):
        section = m.get(name)
        if not isinstance(section, dict):
            problems.append(f"{name} must be a mapping")
            section = {}
        sections[name] = section
    benchmark, harness, models, protocol, baseline = sections.values()
    for name, value, pattern in (
        ("benchmark.repo_commit_sha", benchmark.get("repo_commit_sha"), SHA1_RE),
        ("harness.git_commit_sha", harness.get("git_commit_sha"), SHA1_RE),
        ("benchmark.task_ids_sha256", benchmark.get("task_ids_sha256"), SHA256_RE),
        ("harness.system_prompt_sha256", harness.get("system_prompt_sha256"), SHA256_RE),
    ):
        if not isinstance(value, str) or pattern.fullmatch(value) is None:
            problems.append(f"{name} must be a {40 if pattern is SHA1_RE else 64}-digit lowercase hex hash")
    for name in ("target_model", "user_simulator"):
        model_id = models.get(name)
        if (not isinstance(model_id, str) or not model_id.strip()
                or any(alias in model_id.lower() for alias in ("latest", "preview"))):
            problems.append(f"models.{name} must be a fixed snapshot")

    def is_number(value):
        return type(value) is int or (type(value) is float and math.isfinite(value))

    k, n = protocol.get("k"), protocol.get("n_trials")
    if type(k) is not int or type(n) is not int or not 1 <= k <= n:
        problems.append("protocol must have integer 1 <= k <= n_trials")
    budget = protocol.get("hard_budget_cap_usd_n21_n23")
    if not is_number(budget) or budget <= 0:
        problems.append("protocol.hard_budget_cap_usd_n21_n23 must be positive")

    for key in ("pass_1", "pass_k"):
        rate = baseline.get(key)
        if not is_number(rate) or not 0 <= rate <= 1:
            problems.append(f"baseline_metrics.{key} must be in [0, 1]")
    ci = baseline.get("ci_95_pass_k")
    rate = baseline.get("pass_k")
    if (not isinstance(ci, list) or len(ci) != 2 or not all(map(is_number, ci))
            or not is_number(rate) or not 0 <= ci[0] <= rate <= ci[1] <= 1):
        problems.append("baseline_metrics.ci_95_pass_k must contain pass_k and stay in [0, 1]")
    for key in ("cost_per_solved_task_usd", "latency_per_solved_task_sec", "p95_latency_sec", "eval_overhead_usd"):
        value = baseline.get(key)
        if not is_number(value) or value < 0:
            problems.append(f"baseline_metrics.{key} must be a non-negative number")
    if "p50_latency_sec" in baseline:
        value = baseline["p50_latency_sec"]
        if not is_number(value) or value < 0:
            problems.append("baseline_metrics.p50_latency_sec must be a non-negative number")
    audit_exclusions = benchmark.get("audit_exclusions")
    if not isinstance(audit_exclusions, list):
        problems.append("benchmark.audit_exclusions must be a list")
    else:
        for entry in audit_exclusions:
            if (not isinstance(entry, dict) or not isinstance(entry.get("id"), str) or not entry["id"].strip()
                    or entry.get("reason") not in ("Ambiguous-Instruction", "Checker-Bug")):
                problems.append("each audit exclusion must have an id and a supported reason")
    if harness.get("dirty") is True:
        problems.append("cannot freeze a dirty harness")
    return problems


def write_manifest(m: dict, path: Path) -> None:
    problems = validate_manifest(m)
    if problems:
        raise ValueError("manifest invalid:\n - " + "\n - ".join(problems))
    path.write_text("# Frozen baseline contract — Milestone C-M1. Do NOT edit by hand after the freeze.\n"
                    + yaml.safe_dump(m, sort_keys=False, allow_unicode=True), encoding="utf-8")
