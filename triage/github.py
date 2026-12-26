from __future__ import annotations

import os
import shutil
import subprocess

import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

API = "https://api.github.com"
FAILED_CONCLUSIONS = ("failure", "timed_out")
# GitHub server errors that usually pass on their own. Only these are retried: a 401, 403 or 404 will not change.
RETRY_STATUSES = (500, 502, 503, 504)


def find_token() -> str | None:
    token = os.environ.get("GITHUB_TOKEN") or os.environ.get("GH_TOKEN")
    if token:
        return token
    if shutil.which("gh"):
        try:
            # The timeout stops a `gh` that waits for input (a login prompt, a keychain dialog) from hanging the run.
            result = subprocess.run(["gh", "auth", "token"], capture_output=True, text=True, timeout=10)
        except subprocess.TimeoutExpired:
            return None
        if result.returncode == 0 and result.stdout.strip():
            return result.stdout.strip()
    return None


class GitHubClient:
    def __init__(self, token: str | None = None, session=None):
        if session is None:
            session = requests.Session()
            # Try a GET again, up to 3 times with a growing pause, when the connection fails or GitHub answers
            # with a server error. Without this, one short GitHub hiccup means no diagnosis at all.
            retry = Retry(total=3, backoff_factor=1, status_forcelist=RETRY_STATUSES, allowed_methods=("GET",))
            session.mount("https://", HTTPAdapter(max_retries=retry))
        self.session = session
        token = token or find_token()
        if not token:
            raise RuntimeError("No GitHub token found. Set GITHUB_TOKEN, or log in with 'gh auth login'.")
        self.session.headers.update(
            {
                "Authorization": f"Bearer {token}",
                "Accept": "application/vnd.github+json",
                "X-GitHub-Api-Version": "2022-11-28",
            }
        )

    def _get(self, path: str, **params):
        response = self.session.get(f"{API}{path}", params=params or None, timeout=60)
        response.raise_for_status()
        return response

    def list_jobs(self, repo: str, run_id: int) -> list[dict]:
        jobs, page = [], 1
        while True:
            batch = self._get(f"/repos/{repo}/actions/runs/{run_id}/jobs", per_page=100, page=page).json()["jobs"]
            jobs.extend(batch)
            if len(batch) < 100:
                return jobs
            page += 1

    def job_log(self, repo: str, job_id: int) -> str:
        return self._get(f"/repos/{repo}/actions/jobs/{job_id}/logs").text

    def list_failed_runs(self, repo: str, workflow: str) -> list[dict]:
        data = self._get(f"/repos/{repo}/actions/workflows/{workflow}/runs", status="failure", per_page=100).json()
        return data["workflow_runs"]

    # ---- read-only lookups used by the agent's investigation tools
    def get_run(self, repo: str, run_id: int) -> dict:
        return self._get(f"/repos/{repo}/actions/runs/{run_id}").json()

    def _green_on(self, repo: str, run: dict, branch: str | None) -> dict | None:
        data = self._get(
            f"/repos/{repo}/actions/workflows/{run['workflow_id']}/runs", branch=branch, status="success", per_page=30
        ).json()
        for candidate in data["workflow_runs"]:
            if candidate["id"] != run["id"] and candidate.get("created_at", "") < run.get("created_at", ""):
                return candidate
        return None

    def last_green_run(self, repo: str, run: dict) -> dict | None:
        """The most recent successful run of the same workflow created before `run`: on the same branch, or, if
        that branch has none (a new feature branch), on the repository's default branch."""
        green = self._green_on(repo, run, run.get("head_branch"))
        if green is not None:
            return green
        default = self._get(f"/repos/{repo}").json().get("default_branch")
        if default and default != run.get("head_branch"):
            return self._green_on(repo, run, default)
        return None

    def list_commits(self, repo: str, sha: str, limit: int) -> list[dict]:
        return self._get(f"/repos/{repo}/commits", sha=sha, per_page=limit).json()

    def get_commit(self, repo: str, sha: str) -> dict:
        return self._get(f"/repos/{repo}/commits/{sha}").json()

    def compare(self, repo: str, base: str, head: str) -> dict:
        return self._get(f"/repos/{repo}/compare/{base}...{head}").json()

    def fetch_failure(self, repo: str, run_id: int) -> tuple[dict, str]:
        """Return (metadata, combined log of the failed jobs) for a run."""
        run = self._get(f"/repos/{repo}/actions/runs/{run_id}").json()
        failed_jobs = [j for j in self.list_jobs(repo, run_id) if j.get("conclusion") in FAILED_CONCLUSIONS]
        if not failed_jobs:
            raise ValueError(f"Run {run_id} has no failed jobs (conclusion: {run.get('conclusion')}).")

        parts, failed_steps = [], []
        for job in failed_jobs:
            steps = [s["name"] for s in job.get("steps", []) if s.get("conclusion") in FAILED_CONCLUSIONS]
            failed_steps.extend(steps)
            header = f"##### JOB: {job['name']} | failed step(s): {', '.join(steps) or 'unknown'} #####"
            parts.append(f"{header}\n{self.job_log(repo, job['id'])}")

        meta = {
            "repository": repo,
            "workflow": run.get("name"),
            "event": run.get("event"),
            "branch": run.get("head_branch"),
            "run_attempt": run.get("run_attempt"),
            "run_conclusion": run.get("conclusion"),
            "failed_jobs": [j["name"] for j in failed_jobs],
            "failed_steps": failed_steps,
        }
        return meta, "\n".join(parts)
