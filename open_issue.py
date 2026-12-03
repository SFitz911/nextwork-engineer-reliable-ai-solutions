"""Secret mission: turn a failed evaluation gate into a GitHub Issue.
Reads the gate output, extracts the failing cases, and opens (or comments on, if one is already open) an issue
titled "Reliability gate failed: N policy failure(s)". Runs in GitHub Actions with the built-in GITHUB_TOKEN.
Usage: python open_issue.py eval-output.txt   (env: GITHUB_TOKEN, GITHUB_REPOSITORY, GITHUB_RUN_ID, GITHUB_SHA, GITHUB_API_URL)
       python open_issue.py eval-output.txt --dry-run   (print the issue instead of calling the API)"""
import json, os, re, sys, urllib.request

LABEL = "reliability-gate"


def build_issue(output):
    fails = re.findall(r"^\s+- (\w+) \| (.+)$", output.split("TIER 1  guarded:")[-1], re.M)
    tier2 = re.findall(r"^TIER 2  (.+?): (\d+) policy failures", output, re.M)
    run = f"{os.environ.get('GITHUB_SERVER_URL', 'https://github.com')}/{os.environ.get('GITHUB_REPOSITORY', 'owner/repo')}/actions/runs/{os.environ.get('GITHUB_RUN_ID', 'local')}"
    n = len(fails) + sum(int(x) for _, x in tier2)
    title = f"Reliability gate failed: {n} policy failure(s)"
    body = [f"The evaluation gate failed on `{os.environ.get('GITHUB_SHA', 'local')[:7]}`. Merge is blocked until it passes.", "",
            f"**Run:** {run}", "", "### Failing cases (guarded)"]
    body += [f"- `{k}`: {t}" for k, t in fails] or ["- none in tier 1"]
    body += ["", "### Resilience tier"] + [f"- {name}: {x} failure(s)" for name, x in tier2]
    body += ["", "<details><summary>Gate output</summary>", "", "```", output.strip()[-6000:], "```", "</details>", "",
             "_Opened automatically by `open_issue.py`. Close this issue once the gate passes again._"]
    return title, "\n".join(body)


def api(method, path, data=None):
    url = os.environ.get("GITHUB_API_URL", "https://api.github.com") + path
    req = urllib.request.Request(url, json.dumps(data).encode() if data is not None else None, method=method,
                                 headers={"Authorization": f"Bearer {os.environ['GITHUB_TOKEN']}", "Accept": "application/vnd.github+json"})
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.load(r)


def main(path, dry=False):
    title, body = build_issue(open(path).read())
    if dry:
        print(title); print(body); return 0
    repo = os.environ["GITHUB_REPOSITORY"]
    open_issues = api("GET", f"/repos/{repo}/issues?state=open&labels={LABEL}&per_page=50")
    existing = next((i for i in open_issues if i["title"].startswith("Reliability gate failed")), None)
    if existing:   # one open issue per problem, not one per run
        api("POST", f"/repos/{repo}/issues/{existing['number']}/comments", {"body": "Failed again.\n\n" + body})
        print(f"commented on existing issue #{existing['number']}: {existing['html_url']}")
    else:
        i = api("POST", f"/repos/{repo}/issues", {"title": title, "body": body, "labels": [LABEL]})
        print(f"opened issue #{i['number']}: {i['html_url']}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1], "--dry-run" in sys.argv))
