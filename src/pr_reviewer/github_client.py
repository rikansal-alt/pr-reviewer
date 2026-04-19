"""Thin async GitHub REST client. No external deps beyond httpx."""

from __future__ import annotations

import os
import re

import httpx

PR_URL_RE = re.compile(r"github\.com/([^/]+)/([^/]+)/pull/(\d+)")

API = "https://api.github.com"


def parse_pr_url(url: str) -> tuple[str, str, int]:
    m = PR_URL_RE.search(url)
    if not m:
        raise ValueError(f"Not a GitHub PR URL: {url!r}")
    owner, repo, num = m.groups()
    return owner, repo, int(num)


def _headers() -> dict[str, str]:
    token = os.environ.get("GITHUB_TOKEN")
    if not token:
        raise RuntimeError("GITHUB_TOKEN env var is required")
    return {
        "Authorization": f"Bearer {token}",
        "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28",
        "User-Agent": "langgraph-pr-reviewer",
    }


async def fetch_pr(owner: str, repo: str, number: int) -> dict:
    async with httpx.AsyncClient(timeout=30) as c:
        r = await c.get(f"{API}/repos/{owner}/{repo}/pulls/{number}", headers=_headers())
        r.raise_for_status()
        return r.json()


async def fetch_files(owner: str, repo: str, number: int) -> list[dict]:
    """Fetch all changed files (paginated, GitHub caps at 3000 files per PR)."""
    out: list[dict] = []
    async with httpx.AsyncClient(timeout=30) as c:
        for page in range(1, 31):  # 100 * 30 = 3000 max
            r = await c.get(
                f"{API}/repos/{owner}/{repo}/pulls/{number}/files",
                headers=_headers(),
                params={"per_page": 100, "page": page},
            )
            r.raise_for_status()
            batch = r.json()
            if not batch:
                break
            out.extend(batch)
            if len(batch) < 100:
                break
    return out


async def post_issue_comment(owner: str, repo: str, number: int, body: str) -> dict:
    async with httpx.AsyncClient(timeout=30) as c:
        r = await c.post(
            f"{API}/repos/{owner}/{repo}/issues/{number}/comments",
            headers=_headers(),
            json={"body": body},
        )
        r.raise_for_status()
        return r.json()
