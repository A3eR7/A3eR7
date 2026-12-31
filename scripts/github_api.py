"""GitHub REST reads shared by the two public dashboards."""

import json
import os
import time
from email.utils import parsedate_to_datetime
from http.client import IncompleteRead
from math import ceil
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

USERNAME = "A3eR7"
TIMEOUT = 15
MAX_ATTEMPTS = 3
MAX_WAIT = 90  # Total sleep budget per request, in seconds.


class APIUnavailable(RuntimeError):
    """A temporary failure for which the previous dashboards can be reused."""


def retry_delay(error, attempt):
    """Return a safe delay, or None for a permanent HTTP error."""
    status = error.code
    headers = error.headers or {}
    retry_after = headers.get("Retry-After")
    remaining = headers.get("X-RateLimit-Remaining")
    reset = headers.get("X-RateLimit-Reset")
    if status == 403 and not (remaining == "0" or retry_after):
        # A regular permission denial also carries rate-limit headers.
        body = error.read(4096).lower()
        if b"rate limit" not in body and b"abuse detection" not in body:
            return None
    if status not in (403, 429) and not 500 <= status < 600:
        return None

    delays = []
    if retry_after:
        try:
            delays.append(int(retry_after))
        except ValueError:
            try:
                date = parsedate_to_datetime(retry_after)
                delays.append(ceil(date.timestamp() - time.time()))
            except (TypeError, ValueError, OverflowError):
                pass

    # A non-exhausted primary quota has a reset time even on secondary limits.
    limited = status in (403, 429)
    if reset and reset.isdecimal() and (remaining == "0" or (limited and remaining is None)):
        delays.append(ceil(int(reset) - time.time()) + 1)

    if delays:
        return max(1, *delays)
    return (60 if limited else 2) * 2 ** (attempt - 1)


def github_api(endpoint):
    token = os.environ.get("GITHUB_TOKEN")
    if not token and os.environ.get("GITHUB_ACTIONS") == "true":
        raise RuntimeError("Missing GITHUB_TOKEN in Actions")

    request = Request(f"https://api.github.com/{endpoint}", headers={
        "Accept": "application/vnd.github+json",
        "User-Agent": "Obsidian-Profile-Engine",
        "X-GitHub-Api-Version": "2022-11-28",
    })
    if token:
        # urllib must never forward the bearer token on a redirect.
        request.add_unredirected_header("Authorization", f"Bearer {token}")

    budget = MAX_WAIT
    for attempt in range(1, MAX_ATTEMPTS + 1):
        try:
            with urlopen(request, timeout=TIMEOUT) as response:
                return json.load(response)
        except HTTPError as error:
            with error:
                delay = retry_delay(error, attempt)
            reason = f"HTTP {error.code}"
            if delay is None:
                raise RuntimeError(f"GitHub API request failed ({reason})") from None
        except (URLError, TimeoutError, ConnectionError, IncompleteRead, ValueError):
            reason = "network error or invalid JSON"
            delay = 2 ** attempt

        if attempt == MAX_ATTEMPTS or delay > budget:
            # Never shorten a server-mandated wait to fit the budget.
            raise APIUnavailable(f"GitHub API unavailable ({reason})")
        print(f"GitHub API: {reason}. Retrying in {delay}s ({attempt}/{MAX_ATTEMPTS}).")
        time.sleep(delay)
        budget -= delay


def fetch_profile():
    profile = github_api(f"users/{USERNAME}")
    if not isinstance(profile, dict) or not all(
        type(profile.get(k)) is int and profile[k] >= 0 for k in ("public_repos", "followers")
    ):
        raise APIUnavailable("Invalid public profile data")
    return profile


def fetch_repositories():
    """Fetch one complete snapshot, including the profile and archived repos."""
    repositories = []
    seen = set()
    page = 1
    while True:
        batch = github_api(f"users/{USERNAME}/repos?type=owner&per_page=100&page={page}")
        if not isinstance(batch, list):
            raise APIUnavailable("Invalid repository page")
        for repo in batch:
            if not isinstance(repo, dict) or "private" not in repo or "visibility" not in repo:
                raise APIUnavailable("Invalid repository metadata")
            if repo["private"] is not False or repo["visibility"] != "public":
                continue
            name = repo.get("name")
            if not isinstance(name, str) or not name or not all(
                type(repo.get(k)) is int and repo[k] >= 0 for k in ("stargazers_count", "forks_count")
            ):
                raise APIUnavailable("Invalid public repository data")
            if name in seen:
                raise APIUnavailable("Duplicate repository in paginated response")
            seen.add(name)
            repositories.append(repo)
        if len(batch) < 100:
            return repositories
        page += 1
