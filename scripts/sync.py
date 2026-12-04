#!/usr/bin/env python3
"""Refresh the portfolio's public GitHub inventory. Python 3.10+, GH_TOKEN or gh auth."""

import argparse
import base64
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timedelta, timezone
import json
import os
from pathlib import Path
import re
import subprocess
import tempfile
import time
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

LOGIN = "damienheiser"
FOUNDRY = "arf-io"
BASE = "https://api.github.com"
PROFILE = Path(__file__).resolve().parents[1] / "data" / "profile.json"
REPO_FIELDS = "nameWithOwner visibility isFork"
PAGE = "pageInfo { hasNextPage endCursor }"


class GitHubResponseError(RuntimeError):
    def __init__(self, path, status, message):
        super().__init__(f"GitHub {path}: {status} {message[:300]}")
        self.status = status
        self.message = message


class GitHub:
    def __init__(self):
        self.token = os.environ.get("GH_TOKEN") or os.environ.get("GITHUB_TOKEN")
        if not self.token:
            self.token = subprocess.check_output(["gh", "auth", "token"], text=True).strip()

    def request(self, path, data=None):
        headers = {"Authorization": "Bearer " + self.token, "Accept": "application/vnd.github+json",
                   "X-GitHub-Api-Version": "2022-11-28", "User-Agent": "afterhours-public-portfolio"}
        body = None if data is None else json.dumps(data).encode()
        for attempt in range(5):
            try:
                with urlopen(Request(BASE + path, data=body, headers=headers), timeout=75) as response:
                    return json.load(response)
            except HTTPError as error:
                message = error.read().decode()
                if error.code in (403, 429) and "rate limit" in message.lower():
                    wait = max(1, int(error.headers.get("Retry-After", "60")))
                    if error.headers.get("X-RateLimit-Remaining") == "0":
                        wait = max(wait, int(error.headers["X-RateLimit-Reset"]) - int(time.time()) + 2)
                elif error.code in (429, 500, 502, 503, 504):
                    wait = 2 ** attempt
                else:
                    raise GitHubResponseError(path, error.code, message) from error
            except (TimeoutError, URLError) as error:
                if attempt == 4:
                    raise
                wait = 2 ** attempt
            if attempt == 4:
                raise RuntimeError(f"GitHub request exhausted retries: {path}")
            time.sleep(wait)

    def rest_pages(self, path, **query):
        page = 1
        while True:
            result = self.request(path + "?" + urlencode({**query, "page": page, "per_page": 100}))
            yield from result
            if len(result) < 100:
                return
            page += 1

    def graphql(self, query, **variables):
        payload = self.request("/graphql", {"query": query, "variables": variables})
        if payload.get("errors"):
            raise RuntimeError("GitHub GraphQL: " + json.dumps(payload["errors"])[:600])
        return payload["data"]

    def user_connection(self, field, arguments, node_fields):
        after = None
        query = ("query($login:String!, $after:String) {user(login:$login) {"
                 + field + "(first:100,after:$after" + arguments + "){nodes{" + node_fields + "}" + PAGE + "}}}")
        while True:
            result = self.graphql(query, login=LOGIN, after=after)["user"][field]
            yield from result["nodes"]
            if not result["pageInfo"]["hasNextPage"]:
                return
            after = result["pageInfo"]["endCursor"]

    def issue_search(self, term, start, end):
        # Split a saturated search before pagination to cover GitHub's 1,000-result search limit.
        query = f"{term} is:public created:{start}..{end}"
        for page in range(1, 11):
            path = "/search/issues?" + urlencode({"q": query, "per_page": 100, "page": page})
            result = self.request(path)
            if result.get("incomplete_results"):
                raise RuntimeError("GitHub returned an incomplete search: " + query)
            if result["total_count"] > 1000:
                if start == end:
                    raise RuntimeError("One day exceeds GitHub's search limit: " + query)
                mid = start + (end - start) // 2
                yield from self.issue_search(term, start, mid)
                yield from self.issue_search(term, mid + timedelta(days=1), end)
                return
            yield from result["items"]
            if page * 100 >= result["total_count"]:
                return


def public(repo):
    return repo and repo.get("visibility", "").lower() == "public"


def annual_commits(api, start, end):
    query = """query($login:String!, $start:DateTime!, $end:DateTime!) {
      user(login:$login){contributionsCollection(from:$start,to:$end){
        commitContributionsByRepository(maxRepositories:100){
          repository {nameWithOwner visibility isFork} contributions(first:1) {nodes {url}}
        }
      }}
    }"""
    result = api.graphql(query, login=LOGIN, start=start.isoformat()+"T00:00:00Z",
                         end=end.isoformat()+"T23:59:59Z")
    groups = result["user"]["contributionsCollection"]["commitContributionsByRepository"]
    if len(groups) == 100:
        if start == end:
            raise RuntimeError(f"Commit contribution query saturated on {start}")
        mid = start + (end - start) // 2
        yield from annual_commits(api, start, mid)
        yield from annual_commits(api, mid + timedelta(days=1), end)
        return
    for group in groups:
        if public(group["repository"]):
            yield group["repository"]["nameWithOwner"], group["contributions"]["nodes"][0]["url"]


def fork_commit(api, repo):
    # Commit search does not index every feature branch. Query the history of each unique
    # public branch tip, default first, until one linked author commit proves participation.
    name = repo["full_name"]
    try:
        branches = sorted(api.rest_pages(f"/repos/{name}/branches"),
                          key=lambda item: item["name"] != repo["default_branch"])
    except GitHubResponseError as error:
        if error.status == 409 and "empty" in error.message.lower():
            return name, None
        raise
    tips = dict.fromkeys(item["commit"]["sha"] for item in branches)
    for sha in tips:
        path = f"/repos/{name}/commits?" + urlencode({"sha": sha, "author": LOGIN, "per_page": 1})
        commits = api.request(path)
        if commits:
            return name, commits[0]["html_url"]
    return name, None


def refresh(api):
    readme = api.request(f"/repos/{LOGIN}/{LOGIN}/readme")
    markdown = base64.b64decode(readme["content"]).decode()
    section = re.search(r"^##\s+Projects\s*$", markdown, re.M | re.I)
    if not section:
        raise ValueError("The profile README needs a Projects heading to delimit the introduction.")
    intro, project_text = markdown[:section.start()].rstrip(), markdown[section.start():]
    repo_url = re.compile(r"https://github\.com/([\w.-]+/[\w.-]+?)(?=[/#?\s)|]|$)", re.I)
    readme_names = {m.group(1).lower() for m in repo_url.finditer(project_text)}
    repos = {}
    evidence = {}
    def record(name, url):
        evidence.setdefault(name.lower(), url)

    for owner in (LOGIN, FOUNDRY):
        listing = list(api.rest_pages(f"/users/{owner}/repos", type="owner", sort="full_name"))
        owner_profile = api.request(f"/users/{owner}")
        if len(listing) != owner_profile["public_repos"]:
            raise RuntimeError(f"{owner} owner listing disagrees with the public repository count")
        for repo in listing:
            if public(repo):
                repos[repo["full_name"].lower()] = repo

    user = api.request(f"/users/{LOGIN}")
    year = int(user["created_at"][:4])
    today = datetime.now(timezone.utc).date()
    external_fork_heads = set()
    for pr in api.user_connection("pullRequests", "", f"url repository{{{REPO_FIELDS}}} headRepository{{{REPO_FIELDS}}}"):
        if public(pr["repository"]):
            record(pr["repository"]["nameWithOwner"], pr["url"])
            head = pr.get("headRepository")
            if public(head) and head["isFork"]:
                name = head["nameWithOwner"]
                if name.split("/")[0].lower() in (LOGIN, FOUNDRY):
                    record(name, pr["url"])
                else:
                    external_fork_heads.add(name.lower())

    for first in range(year, today.year + 1):
        start = date(first, 1, 1)
        end = min(date(first, 12, 31), today)
        for name, url in annual_commits(api, start, end):
            record(name, url)

    for repo in api.user_connection("repositoriesContributedTo",
            ",includeUserRepositories:false,contributionTypes:[COMMIT,PULL_REQUEST,PULL_REQUEST_REVIEW,REPOSITORY]",
            REPO_FIELDS):
        if public(repo):
            record(repo["nameWithOwner"], f"https://github.com/{repo['nameWithOwner']}")

    review_evidence = {}
    issue_evidence = {}
    for term, findings in ((f"reviewed-by:{LOGIN} is:pr", review_evidence),
                           (f"author:{LOGIN} is:issue", issue_evidence)):
        for item in api.issue_search(term, date(year, 1, 1), today):
            name = item["repository_url"].removeprefix(BASE + "/repos/").lower()
            findings.setdefault(name, item["html_url"])
    for name, url in review_evidence.items():
        if name not in evidence or evidence[name].rstrip("/").lower() == f"https://github.com/{name}":
            evidence[name] = url

    for name in readme_names:
        record(name, readme["html_url"])
    candidates = sorted((set(evidence) | set(issue_evidence) | readme_names | external_fork_heads) - set(repos))
    def resolve(name):
        try:
            return api.request(f"/repos/{name}")
        except GitHubResponseError as error:
            if error.status == 404:
                return None
            raise

    with ThreadPoolExecutor(max_workers=4) as pool:
        for old_name, repo in zip(candidates, pool.map(resolve, candidates)):
            if public(repo):
                canonical = repo["full_name"].lower()
                repos[canonical] = repo
                if canonical != old_name:
                    if old_name in evidence:
                        record(canonical, evidence[old_name])
                    if old_name in issue_evidence:
                        issue_evidence.setdefault(canonical, issue_evidence[old_name])

    for name, url in issue_evidence.items():
        if repos.get(name, {}).get("fork"):
            record(name, url)

    pending = [r for name, r in repos.items() if r["fork"] and evidence.get(name) in (None, readme["html_url"])
               and (r["owner"]["login"].lower() in (LOGIN, FOUNDRY) or name in external_fork_heads)]
    print(f"Checking {len(pending)} remaining forks for commits on public branches.", flush=True)
    with ThreadPoolExecutor(max_workers=6) as pool:
        for name, url in pool.map(lambda r: fork_commit(api, r), pending):
            if url:
                evidence[name.lower()] = url

    projects = []
    for name, repo in sorted(repos.items()):
        owner = repo["owner"]["login"].lower()
        if repo["fork"]:
            if name not in evidence:
                continue
            category = "Contributed fork"
        elif owner == LOGIN:
            category = "Personal"
        elif owner == FOUNDRY:
            category = "Augment Research Foundry"
        elif name in evidence:
            category = "Upstream contribution"
        else:
            continue
        projects.append({"full_name": repo["full_name"], "name": repo["name"], "url": repo["html_url"],
                         "description": repo["description"] or "", "language": repo["language"] or "",
                         "archived": repo["archived"], "fork": repo["fork"], "category": category,
                         "evidence_url": evidence.get(name, repo["html_url"])})
    counts = {category: sum(r["category"] == category for r in projects)
              for category in ("Personal", "Augment Research Foundry", "Contributed fork", "Upstream contribution")}
    return {"login": LOGIN, "readme_url": readme["html_url"], "readme_sha": readme["sha"],
            "intro_markdown": intro, "projects": projects, "counts": counts}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=PROFILE)
    args = parser.parse_args()
    data = refresh(GitHub())
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(mode="w", dir=args.output.parent, delete=False, encoding="utf-8") as draft:
        json.dump(data, draft, indent=2, ensure_ascii=False)
        draft.write("\n")
    os.replace(draft.name, args.output)
    print(json.dumps(data["counts"]), flush=True)
