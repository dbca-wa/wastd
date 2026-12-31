"""Classify Dependabot PRs, using trusted base-branch policy and GitHub metadata.

Risk describes functional regression, not CVE severity or permission to merge.
Unrecognised/grouped titles, inconsistent branch names and version formats fail
conservatively to high risk. Do not run code or read files from the PR head.
"""

import json
import os
import re
from pathlib import Path
from urllib.error import HTTPError
from urllib.parse import quote
from urllib.request import Request, urlopen

POLICY_PATH = Path(__file__).resolve().parents[2] / ".github/dependency-risk.json"
BOT = "dependabot[bot]"
BASES = {"main", "develop"}
TITLE = re.compile(r"^\[(python|actions|docker)\]\s+Bump\s+([^\s]+)\s+from\s+([^\s]+)\s+to\s+([^\s]+)$", re.I)
VERSION = re.compile(r"^v?(\d+)\.(\d+)(?:\.(\d+))?(-[a-z][a-z0-9.-]*)?$", re.I)
ECOSYSTEM = {"python": "uv", "actions": "github_actions", "docker": "docker"}


def eligible(pr, repo):
    return (
        pr.get("state") == "open"
        and pr.get("user", {}).get("login") == BOT
        and pr.get("base", {}).get("ref") in BASES
        and (pr.get("head", {}).get("repo") or {}).get("full_name") == repo
        and pr.get("head", {}).get("ref", "").startswith("dependabot/")
    )


def classify(title, branch, policy):
    match = TITLE.fullmatch(title)
    if not match:
        return "high", "Unrecognised or grouped Dependabot update"
    ecosystem, raw_name, old, new = match.groups()
    ecosystem = ecosystem.lower()
    raw_name = raw_name.lower()
    name = raw_name.split("[", 1)[0]
    # Dependabot sanitises extras in branch names, e.g. sentry-sdk-django--3.1.0.
    branch_name = re.sub(r"[^a-z0-9./_-]", "-", raw_name)
    prefix = f"dependabot/{ECOSYSTEM[ecosystem]}/{branch_name}-"
    if not branch.lower().startswith(prefix) or branch[len(prefix):].lower() != new.lower():
        return "high", "Title and Dependabot branch disagree"
    before, after = VERSION.fullmatch(old), VERSION.fullmatch(new)
    if not before or not after:
        return "high", "Unrecognised version format"
    if ecosystem != "docker" and (before[4] or after[4]):
        return "high", "Prerelease or nonstandard version"
    if before[4] != after[4]:
        return "high", "Image variant changed"
    a, b = (tuple(int(m[i] or 0) for i in (1, 2, 3)) for m in (before, after))
    if b <= a:
        return "high", "Non-increasing or ambiguous version"
    change = "major" if a[0] != b[0] else "minor" if a[1] != b[1] else "patch"
    rules = policy["dependencies"].get(f"{ecosystem}:{name}", policy["defaults"][ecosystem])
    return rules[change], f"{name}: {change} update"


class GitHub:
    def __init__(self, repo, token):
        self.base = f"https://api.github.com/repos/{repo}"
        self.headers = {
            "Authorization": f"Bearer {token}",
            "Accept": "application/vnd.github+json",
            "Content-Type": "application/json",
            "X-GitHub-Api-Version": "2022-11-28",
        }

    def request(self, method, path, body=None):
        data = json.dumps(body).encode() if body is not None else None
        req = Request(self.base + path, data=data, headers=self.headers, method=method)
        with urlopen(req, timeout=30) as response:
            raw = response.read()
            return json.loads(raw) if raw else None

    def open_prs(self):
        page = 1
        while True:
            prs = self.request("GET", f"/pulls?state=open&per_page=100&page={page}")
            yield from prs
            if len(prs) < 100:
                break
            page += 1

    def ensure_label(self, definition):
        name = quote(definition["name"], safe="")
        try:
            self.request("GET", f"/labels/{name}")
        except HTTPError as exc:
            if exc.code != 404:
                raise
            try:
                self.request("POST", "/labels", definition)
            except HTTPError as create_error:
                # Another run may have created this label.
                if create_error.code != 422:
                    raise
                self.request("GET", f"/labels/{name}")


def apply_risk(api, pr, policy):
    risk, reason = classify(pr["title"], pr["head"]["ref"], policy)
    definition = policy["labels"][risk]
    desired = definition["name"]
    managed = {item["name"] for item in policy["labels"].values()}
    current = {item["name"] for item in pr.get("labels", [])}
    number = pr["number"]
    if desired not in current:
        api.ensure_label(definition)
        api.request("POST", f"/issues/{number}/labels", {"labels": [desired]})
    # Add before removing; preserve all non-risk labels.
    for stale in sorted((current & managed) - {desired}):
        try:
            api.request("DELETE", f"/issues/{number}/labels/{quote(stale, safe='')}")
        except HTTPError as exc:
            if exc.code != 404:
                raise
    print(f"PR #{number}: {desired} ({reason})")


def main():
    policy = json.loads(POLICY_PATH.read_text())
    repo = os.environ["GITHUB_REPOSITORY"]
    api = GitHub(repo, os.environ["GITHUB_TOKEN"])
    event = json.loads(Path(os.environ["GITHUB_EVENT_PATH"]).read_text())
    if os.environ["GITHUB_EVENT_NAME"] == "workflow_dispatch":
        candidates = api.open_prs()
    else:
        candidates = [api.request("GET", f"/pulls/{event['pull_request']['number']}")]
    for pr in candidates:
        if eligible(pr, repo):
            apply_risk(api, pr, policy)


if __name__ == "__main__":
    main()
