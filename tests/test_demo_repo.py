import json
import os
import re
import subprocess
import sys
from pathlib import Path

import pytest
import yaml

from triage.dataset import CASE_LABELS
from triage.github import FAILED_CONCLUSIONS

ROOT = Path(__file__).resolve().parent.parent
DEMO = ROOT / "demo-app"
WORKFLOWS = ROOT / ".github" / "workflows"
SAMPLES = ROOT / "samples"
PYTEST_BIN = Path(sys.executable).parent / "pytest"

# Words that would tell the model the answer. None of them may appear in anything the model reads.
LEAK = re.compile(
    r"flak|real[_ ]?bug|real[_ ]?failure|infra|dependency[_ ]?(?:missing|env)|regression|simulat|scenario|"
    r"needs_human_review",
    re.I,
)


def run_demo_tests(case, attempt="1", *extra):
    # Use the pytest executable, as the workflow does: `python -m pytest` would put the cwd on sys.path
    # and hide a missing `pythonpath` setting.
    if not PYTEST_BIN.exists():
        pytest.skip("pytest executable not found next to the interpreter")
    env = {**os.environ, "CASE": case, "GITHUB_RUN_ATTEMPT": attempt}
    return subprocess.run([str(PYTEST_BIN), "-q", "-p", "no:cacheprovider", *extra],
                          cwd=DEMO, env=env, capture_output=True, text=True)


def load(name):
    workflow = yaml.safe_load((WORKFLOWS / name).read_text())
    workflow["_on"] = workflow.get("on", workflow.get(True))  # YAML 1.1 parses the key `on` as True
    return workflow


def test_demo_passes_with_no_case():
    result = run_demo_tests("none")
    assert result.returncode == 0, result.stdout


def test_case_a_fails_deterministically():
    for attempt in ("1", "2"):
        result = run_demo_tests("case_a", attempt)
        assert result.returncode != 0 and "test_apply_discount" in result.stdout


def test_case_b_fails_on_first_attempt_and_passes_on_rerun():
    first = run_demo_tests("case_b", "1")
    assert first.returncode != 0 and "TimeoutError" in first.stdout
    assert run_demo_tests("case_b", "2").returncode == 0


def test_every_dispatchable_case_has_a_label():
    options = load("ci.yml")["_on"]["workflow_dispatch"]["inputs"]["case"]["options"]
    assert set(options) - {"none"} == set(CASE_LABELS)
    assert load("ci.yml")["run-name"].startswith("CI (")


def test_ci_workflow_runs_in_the_demo_app():
    assert load("ci.yml")["jobs"]["test"]["defaults"]["run"]["working-directory"] == "demo-app"


def test_triage_workflow_watches_ci_and_only_reacts_to_failures():
    workflow = load("triage.yml")
    trigger = workflow["_on"]["workflow_run"]
    assert trigger["workflows"] == [load("ci.yml")["name"]]
    assert trigger["types"] == ["completed"]
    # The same conclusions the code treats as failed (triage.github.FAILED_CONCLUSIONS), and no others.
    conclusion = "github.event.workflow_run.conclusion"
    assert workflow["jobs"]["triage"]["if"] == " || ".join(f"{conclusion} == '{c}'" for c in FAILED_CONCLUSIONS)
    assert workflow["permissions"] == {"actions": "read", "contents": "read", "id-token": "write"}


def test_triage_workflow_never_checks_out_the_failed_runs_code():
    text = (WORKFLOWS / "triage.yml").read_text()
    assert "head_sha" not in text and "head_branch" not in text and "pull_request" not in text
    steps = load("triage.yml")["jobs"]["triage"]["steps"]
    checkouts = [s for s in steps if str(s.get("uses", "")).startswith("actions/checkout")]
    assert len(checkouts) == 1 and "with" not in checkouts[0]


# --- The answer must not leak into the model's input -------------------------------------------------


def test_no_label_words_in_the_workflow_or_run_title():
    # Step scripts and env values are printed into the job log; the run title reaches the model as metadata.
    assert not LEAK.search((WORKFLOWS / "ci.yml").read_text())


@pytest.mark.parametrize("path", sorted(p for p in DEMO.rglob("*") if p.is_file() and p.suffix in {".py", ".txt", ".ini"}))
def test_no_label_words_in_demo_source(path):
    # Tracebacks can print any line of the app or test code.
    assert not LEAK.search(path.read_text()), path


@pytest.mark.parametrize("case", ["none", *CASE_LABELS])
def test_no_label_words_in_demo_test_output(case):
    result = run_demo_tests(case, "1", "-v", "--tb=long")
    assert not LEAK.search(result.stdout + result.stderr)


def test_no_label_words_in_sample_logs_or_metadata():
    for entry in json.loads((SAMPLES / "labels.json").read_text()):
        assert not LEAK.search((SAMPLES / entry["log"]).read_text()), entry["id"]
        assert not LEAK.search(json.dumps(entry.get("meta", {}))), entry["id"]


def test_leak_check_would_catch_the_old_names():
    for old in ("SCENARIO: flaky", "CI (real_bug)", "infra_timeout", "dependency_missing", "# Simulated flake"):
        assert LEAK.search(old), old


# --- The sandbox deploy job -------------------------------------------------------------------------------


def test_ci_also_runs_on_the_prepared_sandbox_branches():
    assert load("ci.yml")["_on"]["push"]["branches"] == ["main", "sandbox/**"]


def test_deploy_job_runs_only_after_passing_tests_and_only_when_configured():
    deploy = load("ci.yml")["jobs"]["deploy"]
    assert deploy["needs"] == "test"
    condition = deploy["if"]
    assert "success()" in condition and "vars.AWS_DEPLOY_ROLE_ARN != ''" in condition
    assert '["none", "case_e"]' in condition


def test_only_the_deploy_job_may_request_a_cloud_token():
    workflow = load("ci.yml")
    assert workflow["permissions"] == {"contents": "read"}  # the default for every job, set explicitly
    assert workflow["jobs"]["deploy"]["permissions"] == {"id-token": "write", "contents": "read"}
    assert "permissions" not in workflow["jobs"]["test"]  # the test job keeps the read-only default


def test_tests_workflow_is_read_only_and_gives_the_api_key_to_one_step_only():
    workflow = load("tests.yml")
    assert workflow["permissions"] == {"contents": "read"}
    assert "env" not in workflow
    for job in workflow["jobs"].values():
        assert "env" not in job and "permissions" not in job and job["timeout-minutes"] <= 15
    steps = [step for job in workflow["jobs"].values() for step in job["steps"]]
    with_key = [step for step in steps if "ANTHROPIC_API_KEY" in str(step.get("env", {}))]
    assert [step["name"] for step in with_key] == ["Golden set, with the model"]
    # Without the secret the step must skip itself before it calls the model.
    script = with_key[0]["run"]
    assert script.index('[ -z "$ANTHROPIC_API_KEY" ]') < script.index("triage check --mode hybrid")


def test_third_party_actions_are_pinned_to_a_full_commit_sha():
    # A tag such as v4 can be moved to different code later; a 40-character commit SHA cannot.
    steps = yaml.safe_load((ROOT / "action.yml").read_text())["runs"]["steps"]
    for path in sorted(WORKFLOWS.glob("*.yml")):
        for job in load(path.name)["jobs"].values():
            steps = steps + job["steps"]
    used = [step["uses"] for step in steps if "uses" in step]
    assert len(used) >= 8
    for reference in used:
        assert reference == "./" or re.fullmatch(r"[\w.-]+/[\w.-]+@[0-9a-f]{40}", reference), reference


def test_deploy_uses_a_role_from_a_repo_variable_and_no_stored_keys():
    text = (WORKFLOWS / "ci.yml").read_text()
    assert "vars.AWS_DEPLOY_ROLE_ARN" in text and "role-to-assume" in text
    assert not re.search(r"AWS_(ACCESS_KEY_ID|SECRET_ACCESS_KEY)|secrets\.AWS", text)
    steps = load("ci.yml")["jobs"]["deploy"]["steps"]
    # repository variables reach the shell through env, never by interpolation into the script
    assert all("${{" not in step.get("run", "") for step in steps)


def test_deploy_is_the_last_step_in_the_cloud_case_and_the_case_is_labelled_as_cloud_trouble():
    from triage.models import INFRA_FAILURE
    assert CASE_LABELS["case_e"] == INFRA_FAILURE
    from triage.dataset import BRANCH_LABELS
    assert BRANCH_LABELS == {"sandbox/change-1": "real_failure"}
    assert not LEAK.search(" ".join(BRANCH_LABELS)), "the branch name reaches the model"
