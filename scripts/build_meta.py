#!/usr/bin/env python3
"""从 log.md 收集所有仓库，用 GitHub GraphQL 批量拉元数据，写入 repos.json。

需要环境变量 GITHUB_TOKEN（Actions 里自带；本地可用 `GITHUB_TOKEN=$(gh auth token)`）。
"""
import json, os, re, sys, urllib.request
from datetime import datetime, timezone

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
LOG = os.path.join(ROOT, "log.md")
OUT = os.path.join(ROOT, "repos.json")
BATCH = 50

FIELDS = """
  nameWithOwner description homepageUrl stargazerCount forkCount
  createdAt pushedAt isArchived isFork
  primaryLanguage { name color }
  licenseInfo { spdxId }
  repositoryTopics(first: 8) { nodes { topic { name } } }
  owner { avatarUrl }
"""


def repos_from_log():
    names = []
    for line in open(LOG, encoding="utf-8"):
        m = re.match(r"^-\s+\[([\w.-]+/[\w.-]+)\]", line) or re.match(r"^-\s+([\w.-]+/[\w.-]+)\s*[—–-]", line)
        if m and m.group(1) not in names:
            names.append(m.group(1))
    return names


def gql(query, token):
    req = urllib.request.Request(
        "https://api.github.com/graphql",
        data=json.dumps({"query": query}).encode(),
        headers={"Authorization": f"bearer {token}", "User-Agent": "gh-trending-meta"},
    )
    with urllib.request.urlopen(req, timeout=60) as r:
        return json.load(r)


def main():
    token = os.environ.get("GITHUB_TOKEN")
    if not token:
        sys.exit("GITHUB_TOKEN 未设置")
    names = repos_from_log()
    out = {}
    for i in range(0, len(names), BATCH):
        chunk = names[i:i + BATCH]
        parts = []
        for j, full in enumerate(chunk):
            owner, name = full.split("/", 1)
            parts.append(f'r{j}: repository(owner: {json.dumps(owner)}, name: {json.dumps(name)}) {{ {FIELDS} }}')
        res = gql("query {" + "\n".join(parts) + "}", token)
        data = res.get("data") or {}
        for j, full in enumerate(chunk):
            n = data.get(f"r{j}")
            if not n:
                out[full] = {"missing": True}  # 改名、删除或转私有
                continue
            out[full] = {
                "name": n["nameWithOwner"],
                "desc": n["description"] or "",
                "home": n["homepageUrl"] or "",
                "stars": n["stargazerCount"],
                "forks": n["forkCount"],
                "created": n["createdAt"][:10],
                "pushed": (n["pushedAt"] or "")[:10],
                "archived": n["isArchived"],
                "fork": n["isFork"],
                "lang": (n["primaryLanguage"] or {}).get("name", ""),
                "langColor": (n["primaryLanguage"] or {}).get("color", ""),
                "license": (n["licenseInfo"] or {}).get("spdxId", "") if n["licenseInfo"] else "",
                "topics": [t["topic"]["name"] for t in n["repositoryTopics"]["nodes"]],
                "avatar": n["owner"]["avatarUrl"],
            }
        print(f"{min(i + BATCH, len(names))}/{len(names)}", file=sys.stderr)
    doc = {"updated": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"), "repos": out}
    with open(OUT, "w", encoding="utf-8") as f:
        json.dump(doc, f, ensure_ascii=False, separators=(",", ":"))
    missing = sum(1 for v in out.values() if v.get("missing"))
    print(f"写入 {len(out)} 个仓库，其中 {missing} 个取不到", file=sys.stderr)


if __name__ == "__main__":
    main()
