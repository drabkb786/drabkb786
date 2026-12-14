import json
import os
import re
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def api(path):
    headers = {"Accept": "application/vnd.github+json", "User-Agent": "github-profile-refresh"}
    if token := os.environ.get("GITHUB_TOKEN"):
        headers["Authorization"] = "Bearer " + token
    req = urllib.request.Request("https://api.github.com" + path, headers=headers)
    with urllib.request.urlopen(req, timeout=25) as response:
        return json.load(response)


def public_list(owner):
    records = {}
    for page in range(1, 1001):
        batch = api(f"/users/{owner}/repos?type=owner&sort=created&direction=desc&per_page=100&page={page}")
        if not isinstance(batch, list):
            raise ValueError("Invalid repository response")
        for item in batch:
            if item["owner"]["login"].lower() == owner.lower() and not item["private"]:
                records[item["id"]] = item
        if len(batch) < 100:
            return list(records.values())
    raise ValueError("Repository pagination incomplete")


def accessible(owner, entry):
    name = entry["name"]
    if not re.fullmatch("[A-Za-z0-9_.-]+", name) or name in (".", ".."):
        raise ValueError("Invalid repository name")
    try:
        repo = api(f"/repos/{owner}/{name}")
    except urllib.error.HTTPError as exc:
        if exc.code in (403, 451):
            reason = json.loads(exc.read())
            if reason.get("block") or reason.get("message") == "Repository access blocked":
                return None
        raise
    if (repo["id"] != entry["id"] or repo["name"] != name or repo["private"] or
            repo["visibility"] != "public" or repo["owner"]["login"].lower() != owner.lower()):
        raise ValueError("Repository inventory changed during refresh")
    return repo


def project(repo):
    return {"name": repo["name"], "language": repo.get("language") or "",
            "description": (repo.get("description") or "")[:240], "created_at": repo["created_at"],
            "fork": repo["fork"]}


def collect(owner, private):
    visible = []
    blocked = 0
    profile_found = False
    for item in public_list(owner):
        repo = accessible(owner, item)
        if repo is None:
            blocked += 1
        elif repo["name"].lower() == owner.lower():
            profile_found = True
        else:
            visible.append(project(repo))
    if not profile_found:
        raise ValueError("Profile repository missing from public inventory")
    visible.sort(key=lambda r: (r["created_at"], r["name"]), reverse=True)
    count = len(visible) + 1
    return {"public": count, "blocked": blocked, "private": private["private"],
            "total": count + blocked + private["private"], "verified_on": private["verified_on"],
            "projects": visible}


def refresh(owner, offline=False):
    if owner != "drabkb786":
        raise ValueError("Wrong account")
    cache = ROOT/"data/repository-counts.json"
    if offline:
        return json.loads(cache.read_text())
    private = json.loads((ROOT/"data/private-count.json").read_text())
    if type(private["private"]) != int or private["private"] < 0 or not re.fullmatch(r"\d{4}-\d{2}-\d{2}", private["verified_on"]):
        raise ValueError("Invalid private aggregate")
    data = collect(owner, private)
    cache.write_text(json.dumps(data, indent=2)+"\n")
    return data


if __name__ == "__main__":
    from update_profile import build
    profile = json.loads((ROOT/"profile.json").read_text())
    build(profile, json.loads((ROOT/"data/public-github.json").read_text()), refresh(profile["username"]))
