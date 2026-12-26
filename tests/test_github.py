import json
import subprocess
from types import SimpleNamespace

import pytest

from triage import github
from triage.dataset import build_dataset
from triage.github import GitHubClient


class FakeSession:
    def __init__(self, routes):
        self.headers = {}
        self.routes = routes
        self.requested = []

    def get(self, url, params=None, timeout=None):
        path = url.replace("https://api.github.com", "")
        self.requested.append(path)
        body = self.routes[path]
        if isinstance(body, str):
            return SimpleNamespace(text=body, raise_for_status=lambda: None, json=lambda: None)
        return SimpleNamespace(json=lambda: body, text="", raise_for_status=lambda: None)


ROUTES = {
    "/repos/o/r/actions/runs/7": {"name": "CI", "event": "workflow_dispatch", "head_branch": "main",
                                  "run_attempt": 1, "conclusion": "failure"},
    "/repos/o/r/actions/runs/7/jobs": {"jobs": [
        {"id": 11, "name": "lint", "conclusion": "success", "steps": []},
        {"id": 12, "name": "test", "conclusion": "failure",
         "steps": [{"name": "Run tests", "conclusion": "failure"}, {"name": "Checkout", "conclusion": "success"}]},
    ]},
    "/repos/o/r/actions/jobs/12/logs": "2026-09-14T08:00:00.0000000Z FAILED tests/a.py::t\n",
}


def test_fetch_failure_collects_only_failed_jobs():
    gh = GitHubClient(token="t", session=FakeSession(ROUTES))
    meta, log = gh.fetch_failure("o/r", 7)
    assert meta["failed_jobs"] == ["test"] and meta["failed_steps"] == ["Run tests"]
    assert meta["run_attempt"] == 1
    assert "JOB: test" in log and "FAILED tests/a.py::t" in log
    assert "/repos/o/r/actions/jobs/11/logs" not in gh.session.requested


def test_run_without_failed_jobs_is_an_error():
    routes = {**ROUTES, "/repos/o/r/actions/runs/7/jobs": {"jobs": [{"id": 1, "name": "x", "conclusion": "success"}]}}
    with pytest.raises(ValueError):
        GitHubClient(token="t", session=FakeSession(routes)).fetch_failure("o/r", 7)


def test_build_dataset_labels_from_case_code_and_dedupes(tmp_path):
    routes = {
        **ROUTES,
        "/repos/o/r/actions/workflows/ci.yml/runs": {"workflow_runs": [
            {"id": 7, "display_title": "CI (case_a)"},
            {"id": 8, "display_title": "CI (push)"},
            {"id": 9, "display_title": "CI (real_bug)"},  # old naming: its log names the answer, so skip it
        ]},
    }
    gh = GitHubClient(token="t", session=FakeSession(routes))
    assert len(build_dataset(gh, "o/r", tmp_path)) == 1
    labels = json.loads((tmp_path / "labels.json").read_text())
    assert labels[0]["label"] == "real_failure" and (tmp_path / labels[0]["log"]).exists()
    assert build_dataset(gh, "o/r", tmp_path) == []
    assert len(json.loads((tmp_path / "labels.json").read_text())) == 1


def test_gh_token_lookup_gives_up_after_a_timeout(monkeypatch):
    monkeypatch.delenv("GITHUB_TOKEN", raising=False)
    monkeypatch.delenv("GH_TOKEN", raising=False)
    monkeypatch.setattr(github.shutil, "which", lambda name: "/usr/bin/gh")
    seen = {}

    def hangs(command, **kwargs):
        seen.update(kwargs)
        raise subprocess.TimeoutExpired(command, kwargs["timeout"])

    monkeypatch.setattr(github.subprocess, "run", hangs)
    assert github.find_token() is None
    assert seen["timeout"] == 10


def test_own_session_retries_github_server_errors_and_nothing_else():
    session = GitHubClient(token="t").session
    retry = session.get_adapter("https://api.github.com/repos/o/r").max_retries
    assert retry.total == 3 and set(retry.allowed_methods) == {"GET"}
    assert set(retry.status_forcelist) == {500, 502, 503, 504}  # not 401, 403 or 404: those will not change
    # Plain http is never used for the API, so it keeps the default: no retries.
    assert session.get_adapter("http://example.test").max_retries.total == 0
