"""Refresh the profile's public, original-repository snapshot."""
import json
import os
import re
import sys
from datetime import datetime, timezone
from pathlib import Path
from tempfile import NamedTemporaryFile
from urllib.error import URLError
from urllib.request import Request, urlopen
from xml.sax.saxutils import escape

OUTPUT = Path(__file__).resolve().parents[1] / "assets/generated/activity.svg"
LOGIN = re.compile(r"[A-Za-z0-9]+(?:-[A-Za-z0-9]+)*", re.ASCII)
PAGE_LIMIT = 100


def fetch_counts(username, token):
    if not LOGIN.fullmatch(username) or len(username) > 39:
        raise ValueError("GH_USERNAME must be a valid GitHub login")
    headers = {"Accept": "application/vnd.github+json", "User-Agent": "profile-activity"}
    if token:
        headers["Authorization"] = f"Bearer {token}"

    counts = {}
    endpoint = f"https://api.github.com/users/{username}/repos"
    for page in range(1, PAGE_LIMIT + 1):
        url = f"{endpoint}?type=owner&per_page=100&page={page}"
        with urlopen(Request(url, headers=headers), timeout=15) as response:
            repositories = json.load(response)
            more = bool(re.search(r';\s*rel="next"', response.headers.get("Link", "")))
        if not isinstance(repositories, list):
            raise ValueError("Expected a repository list")
        for repository in repositories:
            if not isinstance(repository, dict):
                raise ValueError("Invalid repository entry")
            fork, private = repository.get("fork"), repository.get("private")
            if type(fork) is not bool or type(private) is not bool:
                raise ValueError("Missing repository visibility or fork status")
            if fork or private:
                continue
            repo_id, stars = repository.get("id"), repository.get("stargazers_count")
            if type(repo_id) is not int or type(stars) is not int or stars < 0:
                raise ValueError("Invalid repository ID or star count")
            counts[repo_id] = stars
        if not more:
            return len(counts), sum(counts.values())
    raise ValueError("Public repository pagination limit exceeded")


def render_svg(username, repos, stars, date):
    account = escape(username)
    return f'''<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 900 175" role="img">
  <title>Public repository snapshot for {account}</title>
  <desc>{repos} original public repositories and {stars} stars across them as of {date} UTC. Forks excluded.</desc>
  <rect width="900" height="175" rx="14" fill="#0D1117"/>
  <rect x="24" y="24" width="852" height="127" rx="14" fill="#161B22" stroke="#44345E"/>
  <text x="48" y="60" fill="#C4B5FD" font-family="monospace" font-size="19">PUBLIC REPOSITORY SNAPSHOT</text>
  <text x="852" y="60" text-anchor="end" fill="#B3B0C2" font-family="monospace" font-size="17">{date} UTC</text>
  <text x="48" y="111" fill="#F5F3FF" font-family="Arial,sans-serif" font-size="26">{repos} original public repositories</text>
  <text x="852" y="111" text-anchor="end" fill="#F5F3FF" font-family="Arial,sans-serif" font-size="26">{stars} stars across those repositories</text>
</svg>
'''


def main():
    try:
        username = os.environ.get("GH_USERNAME", "")
        repos, stars = fetch_counts(username, os.environ.get("GH_TOKEN"))
        snapshot = render_svg(username, repos, stars, datetime.now(timezone.utc).date())
        with NamedTemporaryFile(
            mode="w", encoding="utf-8", newline="\n", dir=OUTPUT.parent, delete=False
        ) as file:
            temporary = Path(file.name)
            try:
                file.write(snapshot)
                file.close()
                temporary.replace(OUTPUT)
            finally:
                temporary.unlink(missing_ok=True)
    except (OSError, URLError, ValueError) as error:
        # Report the status or error type without dumping request details.
        status = getattr(error, "code", type(error).__name__)
        print(f"Public activity refresh failed ({status}).", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
