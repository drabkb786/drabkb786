#!/usr/bin/env python3
import datetime as dt
import json
import os
import re
import textwrap
import urllib.parse
import urllib.request
from update_profile import ROOT, atomic_write, svg, text, rect, esc, GREEN, CYAN, PURPLE, MUTED, INK

OWNER = "drabkb786"
CACHE = ROOT / "data/repository-counts.json"
PINNED = {OWNER, "secure-vps-panel", "sensor-off"}
OVERRIDES = {"Nooteen-": ("Nooteen+", "Android digital wellbeing and recovery tools. Public testing version.")}

def api(path, token=None):
    req = urllib.request.Request("https://api.github.com" + path, headers={
        "Accept": "application/vnd.github+json",
        "User-Agent": "GitHub-profile-repository-dashboard",
        "X-GitHub-Api-Version": "2022-11-28",
        **({"Authorization": "Bearer " + token} if token else {})
    })
    with urllib.request.urlopen(req, timeout=40) as response:
        return json.load(response)

def pages(path, token=None):
    result = []
    for page in range(1, 1001):
        batch = api(path + ("&" if "?" in path else "?") + f"per_page=100&page={page}", token)
        if not isinstance(batch, list):
            raise ValueError("Unexpected repository API response")
        result.extend(batch)
        if len(batch) < 100:
            return result
    raise ValueError("Repository pagination limit exceeded")

def owned(items):
    return [r for r in items if r["owner"]["login"].lower() == OWNER.lower()]

def project_card(repo):
    name = repo["name"]
    title, description = OVERRIDES.get(name, (name, repo.get("description") or "Public GitHub project."))
    description = " ".join(description.split())
    lines = textwrap.wrap(description, 42, max_lines=2, placeholder="…")
    lang = repo.get("language") or "Public"
    lang = lang[:20]
    title = title[:58]
    out = [text(25, 33, name[:50], 12.5, MUTED), rect(25,49,390,1,"#263447",0),
           text(25,85,title,min(24, 620/max(len(title),1)),INK,700)]
    out.extend(text(25,116+i*22,line,14,MUTED) for i,line in enumerate(lines))
    out += [rect(25,168,max(74,len(lang)*8+22),25,"#142D2C",5),
            text(36,185,lang,12.5,GREEN),text(255,185,"PUBLIC PROJECT",11,MUTED)]
    return svg(440,215,title+". "+description,out), title, description

def overview(public, saved, fresh, today, mobile=False):
    width, height = (460,206) if mobile else (920,160)
    values = [(public,"PUBLIC REPOS",GREEN), (saved.get("private"),"PRIVATE REPOS",PURPLE),
              ((public + saved["private"]) if saved.get("private") is not None else None,"TOTAL REPOS",CYAN)]
    out = [text(26,31,"REPOSITORY OVERVIEW",12,MUTED,500)]
    for i,(number,label,color) in enumerate(values):
        x=28+i*(145 if mobile else 300)
        out += [text(x,86,"—" if number is None else f"{number:,}",27 if mobile else 34,color,700),
                text(x,112,label,10 if mobile else 12,MUTED)]
    out.append(text(26,height-35,"Public refreshed: "+today,11.5,MUTED))
    note = ("Private and total refreshed: "+today if fresh else
            "Private count snapshot: "+saved.get("as_of","unavailable")+" (total estimated)")
    out.append(text(26,height-17,note,11,MUTED))
    return svg(width,height,"Public, private and total repository counts. "+note,out)

def replace_block(readme, name, content, before):
    block = f"<!-- {name}:start -->\n{content}\n<!-- {name}:end -->\n\n"
    pattern = rf"<!-- {re.escape(name)}:start -->.*?<!-- {re.escape(name)}:end -->\s*"
    if re.search(pattern,readme,re.S):
        return re.sub(pattern,lambda _:block,readme,count=1,flags=re.S)
    if before not in readme:
        raise ValueError("README insertion point missing: "+name)
    return readme.replace(before,block+before,1)

def main():
    today=dt.datetime.now(dt.timezone.utc).date().isoformat()
    public_repos=owned(pages(f"/users/{OWNER}/repos?type=owner&sort=created&direction=desc",os.environ.get("GITHUB_TOKEN")))
    public_repos=[r for r in public_repos if not r["private"]]
    public_count=len(public_repos)
    saved=json.loads(CACHE.read_text()) if CACHE.exists() else {}
    fresh=False
    token=os.environ.get("PROFILE_REPO_TOKEN")
    if token:
        try:
            if api("/user",token)["login"].lower()!=OWNER.lower():
                raise ValueError("Wrong token owner")
            repos=owned(pages("/user/repos?affiliation=owner&visibility=all",token))
            if {r["id"] for r in repos if not r["private"]}!={r["id"] for r in public_repos}:
                raise ValueError("Token does not see all public repositories")
            private_count=sum(r["private"] for r in repos)
            saved={"public":public_count,"private":private_count,"total":len(repos),"as_of":today,"source":"authenticated metadata"}
            atomic_write(CACHE,json.dumps(saved,indent=2)+"\n")
            fresh=True
        except (OSError,ValueError,KeyError):
            print("::warning::Private repository refresh failed; retaining last snapshot. Verify token permissions.")
    else:
        print("::warning::PROFILE_REPO_TOKEN missing; public counts refresh; private count remains a dated snapshot and total is estimated.")
    for mobile in (False,True):
        atomic_write(ROOT/"assets"/("repository-overview-mobile.svg" if mobile else "repository-overview.svg"),overview(public_count,saved,fresh,today,mobile))
    candidates=sorted((r for r in public_repos if r["name"] not in PINNED and not r.get("fork") and not r.get("archived")),key=lambda r:r["created_at"],reverse=True)
    links=[]
    keep=set()
    for repo in candidates:
        name=repo["name"]
        if not re.fullmatch(r"[A-Za-z0-9_.-]+",name):
            continue
        filename="repo-"+name+".svg"
        artwork,title,description=project_card(repo)
        atomic_write(ROOT/"assets"/filename,artwork)
        keep.add(filename)
        links.append(f'<a href="https://github.com/{OWNER}/{urllib.parse.quote(name,safe="")}"><img src="./assets/{filename}" width="410" alt="{esc(title+". "+description)}"></a>')
    for path in (ROOT/"assets").glob("repo-*.svg"):
        if path.name not in keep:
            path.unlink()
    latest="### Latest public projects\n\n"+"\n".join(links)+f"\n\n[View all public repositories](https://github.com/{OWNER}?tab=repositories&type=public)"
    counts='<picture>\n  <source media="(max-width: 600px)" srcset="./assets/repository-overview-mobile.svg">\n  <img src="./assets/repository-overview.svg" width="920" alt="Public, private and total repository counts; only aggregate private counts are published.">\n</picture>'
    readme=(ROOT/"README.md").read_text()
    readme=replace_block(readme,"latest-public",latest,"## Tools I work with")
    readme=replace_block(readme,"repo-overview",counts,'<picture>\n  <source media="(max-width: 600px)" srcset="./assets/calendar-mobile.svg">')
    readme=readme.replace("GitHub Actions refreshes the public contribution data each day.","GitHub Actions refreshes contributions and repository data. The latest public projects are selected by creation date; only aggregate private repository counts are published.")
    atomic_write(ROOT/"README.md",readme)

if __name__=="__main__":
    main()
