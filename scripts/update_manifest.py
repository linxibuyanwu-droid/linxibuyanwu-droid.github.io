#!/usr/bin/env python3
"""Fetch latest status and release metadata for linxibuyanwu-droid repositories."""

from __future__ import annotations

import base64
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
        "name": "nikon-flow-desktop",
        "title": "Nikon Flow 电脑端（Windows 伴侣版）",
        "category": "Windows 客户端",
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
        "title": "Nikon Flow 功能包合集",
        "category": "Android 功能包",
        "all_releases": True,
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


def fetch_readme(name: str) -> str:
    try:
        data = api_get(f"repos/{OWNER}/{name}/readme")
        raw = data.get("content") or ""
        if data.get("encoding") == "base64" and raw:
            return base64.b64decode(raw).decode("utf-8", errors="replace")
    except urllib.error.HTTPError as exc:
        if exc.code != 404:
            print(f"Warning: failed to fetch README for {name}: {exc}")
    except Exception as exc:
        print(f"Warning: failed to fetch README for {name}: {exc}")
    return ""


def pack_group_key(tag: str) -> str:
    """Group multi-pack release tags like wl-builder-v1.2.5 -> wl-builder."""
    raw = (tag or "").strip().lower()
    if "-v" in raw:
        return raw.rsplit("-v", 1)[0]
    parts = raw.split("-")
    return "-".join(parts[:-1]) if len(parts) > 1 else (raw or "other")


def parse_tag_version(tag: str):
    import re
    m = re.search(r"(\d+)\.(\d+)(?:\.(\d+))?", tag or "")
    if not m:
        return (0, 0, 0)
    return tuple(int(x or 0) for x in m.groups())


def fetch_repo_entry(spec: dict) -> dict:
    name = spec["name"]
    repo = api_get(f"repos/{OWNER}/{name}")
    release = None
    releases_list = []
    try:
        all_rels = api_get(f"repos/{OWNER}/{name}/releases?per_page=30")
        pub_rels = [r for r in (all_rels or []) if not r.get("draft")]
        for r in pub_rels:
            r_assets = [
                {
                    "name": a.get("name"),
                    "size": a.get("size"),
                    "download_count": a.get("download_count"),
                    "browser_download_url": a.get("browser_download_url"),
                    "updated_at": a.get("updated_at"),
                    "digest": a.get("digest"),
                }
                for a in (r.get("assets") or [])
            ]
            releases_list.append(
                {
                    "tag_name": r.get("tag_name"),
                    "name": r.get("name"),
                    "body": r.get("body") or "",
                    "html_url": r.get("html_url"),
                    "published_at": r.get("published_at"),
                    "prerelease": bool(r.get("prerelease")),
                    "assets": r_assets,
                }
            )

        if spec.get("all_releases") and releases_list:
            # Keep only the latest release per distinct feature-pack family on the main card;
            # all older versions remain inside releases_list ("历史版本").
            by_pack = {}
            for r in releases_list:
                key = pack_group_key(r["tag_name"])
                r["pack_group"] = key
                prev = by_pack.get(key)
                if prev is None:
                    by_pack[key] = r
                else:
                    cur_ver = parse_tag_version(r["tag_name"])
                    prev_ver = parse_tag_version(prev["tag_name"])
                    if (cur_ver, r.get("published_at") or "") > (prev_ver, prev.get("published_at") or ""):
                        by_pack[key] = r

            latest_per_pack = sorted(
                by_pack.values(),
                key=lambda x: x.get("published_at") or "",
                reverse=True,
            )
            agg_assets = []
            notes_parts = []
            for r in latest_per_pack:
                notes_parts.append(f"【{r['tag_name']}】{(r['name'] or '').strip()}")
                for a in r["assets"]:
                    a_copy = dict(a)
                    a_copy["published_at"] = r.get("published_at")
                    a_copy["tag_name"] = r.get("tag_name")
                    agg_assets.append(a_copy)
            top = latest_per_pack[0]
            release = {
                "tag_name": f"{len(latest_per_pack)} 个功能包" if latest_per_pack else top["tag_name"],
                "name": top["name"],
                "body": "\n".join(notes_parts),
                "html_url": f"https://github.com/{OWNER}/{name}/releases",
                "published_at": top["published_at"],
                "prerelease": False,
                "assets": agg_assets,
            }
        elif releases_list:
            # Prefer newest non-prerelease; fall back to newest pre-release.
            non_pre = [r for r in releases_list if not r["prerelease"]]
            release = non_pre[0] if non_pre else releases_list[0]
    except urllib.error.HTTPError as exc:
        if exc.code != 404:
            raise

    branch = repo.get("default_branch") or "main"
    readme_md = fetch_readme(name)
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
        "readme_md": readme_md,
        "latest_release": release,
        "releases": releases_list,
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
