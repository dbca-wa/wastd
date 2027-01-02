"""Classify Dependabot PRs using trusted policy and reviewed GitHub advisories.

Merge risk and fixed-advisory severity are independent, not permission to merge.
Unrecognised/grouped titles, inconsistent branch names and version formats fail
conservatively to high risk. Do not run code or read files from the PR head.
"""

import json
import os
import re
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import quote, urlencode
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


def parse_update(title, branch):
    match = TITLE.fullmatch(title)
    if not match:
        return None, "Unrecognised or grouped Dependabot update"
    ecosystem, raw_name, old, new = match.groups()
    ecosystem = ecosystem.lower()
    raw_name = raw_name.lower()
    name = raw_name.split("[", 1)[0]
    # Dependabot sanitises extras in branch names, e.g. sentry-sdk-django--3.1.0.
    branch_name = re.sub(r"[^a-z0-9./_-]", "-", raw_name)
    prefix = f"dependabot/{ECOSYSTEM[ecosystem]}/{branch_name}-"
    if not branch.lower().startswith(prefix) or branch[len(prefix):].lower() != new.lower():
        return None, "Title and Dependabot branch disagree"
    before, after = VERSION.fullmatch(old), VERSION.fullmatch(new)
    if not before or not after:
        return None, "Unrecognised version format"
    if ecosystem != "docker" and (before[4] or after[4]):
        return None, "Prerelease or nonstandard version"
    if before[4] != after[4]:
        return None, "Image variant changed"
    a, b = (tuple(int(m[i] or 0) for i in (1, 2, 3)) for m in (before, after))
    if b <= a:
        return None, "Non-increasing or ambiguous version"
    change = "major" if a[0] != b[0] else "minor" if a[1] != b[1] else "patch"
    return (ecosystem, name, old, new, change), None


def classify(title, branch, policy):
    update, error = parse_update(title, branch)
    if update is None:
        return "high", error
    ecosystem, name, _, _, change = update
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

    def request(self, method, path, body=None, *, global_api=False):
        data = json.dumps(body).encode() if body is not None else None
        base = "https://api.github.com" if global_api else self.base
        req = Request(base + path, data=data, headers=self.headers, method=method)
        with urlopen(req, timeout=30) as response:
            raw = response.read()
            return json.loads(raw) if raw else None

    def advisories(self, ecosystem, name, version):
        # The reviewed public advisory database is the same source used by
        # Dependabot. No PAT, additional permission or new scanner is required.
        # The API filters affected package/version, not the entire repository.
        query = urlencode({
            "ecosystem": ecosystem, "affects": f"{name}@{version}",
            "type": "reviewed", "is_withdrawn": "false", "per_page": 100,
        })
        rows = self.request("GET", f"/advisories?{query}", global_api=True)
        # Do not silently infer fixes from an incomplete/invalid response.
        if not isinstance(rows, list) or len(rows) >= 100:
            raise ValueError("Incomplete advisory lookup")
        if any(not isinstance(row, dict) or not row.get("ghsa_id") for row in rows):
            raise ValueError("Invalid advisory lookup")
        return {row["ghsa_id"]: row.get("severity", "unknown").lower() for row in rows}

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


SEVERITIES = ("low", "medium", "high", "critical")
LEGACY_LABELS = {"risk: low", "risk: medium", "risk: high"}


def vulnerability_severity(api, title, branch):
    update, error = parse_update(title, branch)
    if update is None:
        return "unverified", error
    ecosystem, name, old, new, _ = update
    if ecosystem not in {"python", "actions"}:
        return "unverified", "Docker image advisories require digest/Trivy evidence"
    advisory_ecosystem = {"python": "pip", "actions": "actions"}[ecosystem]
    # GitHub Actions advisory versions are semver rather than image tags.
    old, new = old.removeprefix("v"), new.removeprefix("v")
    try:
        before = api.advisories(advisory_ecosystem, name, old)
        after = api.advisories(advisory_ecosystem, name, new)
    except (URLError, TimeoutError, ValueError, TypeError, AttributeError) as exc:
        return "unverified", f"Advisory lookup incomplete ({type(exc).__name__})"
    fixed = before.keys() - after.keys()
    if not fixed:
        return "unverified", "No reviewed advisory verified as fixed by this update"
    severities = {before[ghsa] for ghsa in fixed}
    evidence = ", ".join(sorted(fixed))
    if "critical" in severities:
        return "critical", evidence
    if not severities.issubset(SEVERITIES):
        return "unverified", f"Missing advisory severity: {evidence}"
    return max(severities, key=SEVERITIES.index), evidence


def apply_risk(api, pr, policy):
    title, branch = pr["title"], pr["head"]["ref"]
    risk, reason = classify(title, branch, policy)
    severity, evidence = vulnerability_severity(api, title, branch)
    definitions = [policy["labels"][risk], policy["vulnerability_labels"][severity]]
    desired = {definition["name"] for definition in definitions}
    managed = LEGACY_LABELS | {
        item["name"]
        for key in ("labels", "vulnerability_labels")
        for item in policy[key].values()
    }
    current = {item["name"] for item in pr.get("labels", [])}
    number = pr["number"]
    for definition in definitions:
        if definition["name"] not in current:
            api.ensure_label(definition)
    if desired - current:
        api.request("POST", f"/issues/{number}/labels", {"labels": sorted(desired - current)})
    # Add before removing; preserve all unrelated labels. Legacy labels are
    # removed only from eligible open Dependabot PRs, not from the repository.
    for stale in sorted((current & managed) - desired):
        try:
            api.request("DELETE", f"/issues/{number}/labels/{quote(stale, safe='')}")
        except HTTPError as exc:
            if exc.code != 404:
                raise
    print(f"PR #{number}: merge-risk: {risk} ({reason}); vuln: {severity} ({evidence})")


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
