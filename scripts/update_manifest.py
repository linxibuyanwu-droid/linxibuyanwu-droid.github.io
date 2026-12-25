#!/usr/bin/env python3
"""Fetch latest status and release metadata for linxibuyanwu-droid repositories."""

from __future__ import annotations

import datetime as dt
import json
import os
import urllib.error
import urllib.request
from pathlib import Path

OWNER = os.environ.get("MANIFEST_OWNER", "linxibuyanwu-droid")
REPOS = [
    {
        "name": "nikon-flow-android",
        "title": "Nikon Flow 安卓版（闭源发布）",
        "category": "Android 客户端",
    },
    {
        "name": "nikon-flow-linux-arm64",
        "title": "Nikon Flow 灵活色彩 Linux ARM64 服务端",
        "category": "ARM64 服务端",
    },
    {
        "name": "nikon-flow-flexible-color",
        "title": "Nikon Flow 灵活色彩（Windows V5）",
        "category": "桌面显影与桥接",
    },
    {
        "name": "nikon-flow-z30-lvp-bridge",
        "title": "Nikon Flow Z30 WL.PATCH 叠加补丁",
        "category": "Z30 相机端扩展",
    },
    {
        "name": "nikon-flow-feature-packs",
        "title": "Nikon Flow 功能包合集（合规公开版）",
        "category": "Android 功能包",
    },
]

OUT_FILE = Path(__file__).resolve().parents[1] / "latest.json"


def api_get(path: str):
    url = f"https://api.github.com/{path.lstrip('/')}"
    headers = {
        "Accept": "application/vnd.github+json",
        "User-Agent": "nikonflow-download-hub/1.0",
        "X-GitHub-Api-Version": "2022-11-28",
    }
    token = os.environ.get("GITHUB_TOKEN")
    if token:
        headers["Authorization"] = f"Bearer {token}"
    req = urllib.request.Request(url, headers=headers)
    with urllib.request.urlopen(req, timeout=20) as resp:
        return json.loads(resp.read().decode("utf-8"))


def fetch_repo_entry(spec: dict) -> dict:
    name = spec["name"]
    repo = api_get(f"repos/{OWNER}/{name}")
    release = None
    try:
        rel = api_get(f"repos/{OWNER}/{name}/releases/latest")
        assets = [
            {
                "name": a.get("name"),
                "size": a.get("size"),
                "download_count": a.get("download_count"),
                "browser_download_url": a.get("browser_download_url"),
                "updated_at": a.get("updated_at"),
                "digest": a.get("digest"),
            }
            for a in (rel.get("assets") or [])
        ]
        release = {
            "tag_name": rel.get("tag_name"),
            "name": rel.get("name"),
            "body": rel.get("body") or "",
            "html_url": rel.get("html_url"),
            "published_at": rel.get("published_at"),
            "assets": assets,
        }
    except urllib.error.HTTPError as exc:
        if exc.code != 404:
            raise

    branch = repo.get("default_branch") or "main"
    return {
        "name": repo["name"],
        "full_name": repo["full_name"],
        "title": spec["title"],
        "category": spec["category"],
        "description": repo.get("description") or "",
        "html_url": repo["html_url"],
        "pushed_at": repo.get("pushed_at"),
        "stargazers_count": repo.get("stargazers_count", 0),
        "default_branch": branch,
        "source_zip_url": f"https://github.com/{OWNER}/{name}/archive/refs/heads/{branch}.zip",
        "latest_release": release,
    }


def main() -> None:
    repos = [fetch_repo_entry(spec) for spec in REPOS]

    old_repos = None
    if OUT_FILE.is_file():
        try:
            old_repos = json.loads(OUT_FILE.read_text(encoding="utf-8")).get("repos")
        except Exception:
            old_repos = None

    if old_repos == repos:
        print("latest.json is already up to date; skipping write.")
        return

    payload = {
        "owner": OWNER,
        "generated_at": dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "repos": repos,
    }
    OUT_FILE.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"Updated {OUT_FILE} ({len(repos)} repositories).")


if __name__ == "__main__":
    main()
