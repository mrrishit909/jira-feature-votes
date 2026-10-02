"""Step 1: every customer suggestion on Atlassian's public Jira (jira.atlassian.com) for five cloud products.

    ./venv/bin/python download.py   -> data/raw/<PROJECT>.json.gz (not committed), results/pull.json

Anonymous REST API, 1,000 issues a page. A fixed creation cutoff keeps the set stable while it downloads, and right
after the download the server is asked to count each project x resolution with the same JQL, so check.py can compare.
Only product-feedback fields are kept: key, title, status, resolution, dates, votes, watchers, components. No names.
"""
import gzip
import json
import ssl
import time
import urllib.parse
import urllib.request
from pathlib import Path

import certifi

HERE = Path(__file__).parent
RAW = HERE / "data" / "raw"
CTX = ssl.create_default_context(cafile=certifi.where())
API = "https://jira.atlassian.com/rest/api/2/search"
PROJECTS = {"JRACLOUD": "Jira", "JSWCLOUD": "Jira Software", "JSDCLOUD": "Jira Service Management",
            "CONFCLOUD": "Confluence", "BCLOUD": "Bitbucket"}
CUTOFF = "2026-10-01"          # suggestions created before this day
FIELDS = "summary,status,resolution,created,resolutiondate,votes,watches,components"


def get(params):
    url = API + "?" + urllib.parse.urlencode(params)
    for attempt in range(5):
        try:
            return json.loads(urllib.request.urlopen(url, timeout=120, context=CTX).read())
        except Exception:
            time.sleep(5 * (attempt + 1))
    raise RuntimeError(url)


def jql(project, extra=""):
    return f'project = {project} AND issuetype = Suggestion AND created < "{CUTOFF}"{extra} ORDER BY key ASC'


def main():
    RAW.mkdir(parents=True, exist_ok=True)
    meta = {"cutoff": CUTOFF, "downloaded": time.strftime("%Y-%m-%d %H:%M %Z"), "projects": {}}
    for p in PROJECTS:
        rows, start = [], 0
        while True:
            d = get({"jql": jql(p), "startAt": start, "maxResults": 1000, "fields": FIELDS})
            for i in d["issues"]:
                f = i["fields"]
                rows.append({"key": i["key"], "summary": f["summary"], "status": f["status"]["name"],
                             "status_category": f["status"]["statusCategory"]["name"],
                             "resolution": (f["resolution"] or {}).get("name"), "created": f["created"],
                             "resolved": f["resolutiondate"], "votes": f["votes"]["votes"],
                             "watchers": f["watches"]["watchCount"], "components": [c["name"] for c in f["components"]]})
            start += len(d["issues"])
            if not d["issues"] or start >= d["total"]:
                break
        with gzip.open(RAW / f"{p}.json.gz", "wt") as fh:
            json.dump(rows, fh)
        # the server's own counts, asked right after, for check.py
        counts = {}
        for r in sorted({r["resolution"] for r in rows if r["resolution"]}):
            counts[r] = get({"jql": jql(p, f' AND resolution = "{r}"'), "maxResults": 0})["total"]
        counts["(unresolved)"] = get({"jql": jql(p, " AND resolution is EMPTY"), "maxResults": 0})["total"]
        top = get({"jql": f'project = {p} AND issuetype = Suggestion AND created < "{CUTOFF}" ORDER BY votes DESC, key ASC',
                   "maxResults": 20, "fields": "votes"})
        meta["projects"][p] = {"rows": len(rows), "server_counts": counts,
                               "server_top20_votes": [[i["key"], i["fields"]["votes"]["votes"]] for i in top["issues"]]}
        print(p, len(rows))
    (HERE / "results").mkdir(exist_ok=True)
    (HERE / "results" / "pull.json").write_text(json.dumps(meta, indent=2) + "\n")


if __name__ == "__main__":
    main()
