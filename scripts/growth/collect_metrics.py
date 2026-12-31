#!/usr/bin/env python3
"""Collect CmdProof growth metrics using official, authorized APIs.

Writes private snapshots under .handoff/growth/analytics/ (gitignored):
  snapshot-YYYY-MM-DD.json   full metrics for the day
  history.csv                one row per day (appended/updated)
  DASHBOARD.md               latest human-readable dashboard

Uses the authenticated GitHub CLI (`gh api`) for repository/traffic data and
plain HTTPS checks for Marketplace, PyPI and npm. Never prints or stores tokens.
Missing metrics are recorded as null/UNKNOWN instead of being guessed.
"""

from __future__ import annotations

import argparse
import csv
import datetime as dt
import json
import subprocess
import sys
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DEFAULT_OUT = ROOT / ".handoff" / "growth" / "analytics"
REPO = "MajidAsghariTabrizi/cmdproof"
OWNER = REPO.split("/")[0]
REFERENCE_QUERIES = [
    '"MajidAsghariTabrizi/cmdproof@"',
    '"cmdproof[mcp]"',
    '"cmdproof scan"',
    '"cmdproof check"',
    '"io.github.MajidAsghariTabrizi/cmdproof"',
]
HISTORY_FIELDS = [
    "date",
    "stars",
    "forks",
    "watchers",
    "open_issues",
    "open_prs",
    "contributors",
    "release_downloads",
    "unique_visitors_14d",
    "unique_clones_14d",
    "pypi_published",
    "npm_published",
    "marketplace_ok",
    "external_repos_known",
    "external_prs_submitted",
    "external_prs_merged",
    "code_reference_hits",
    "external_reference_candidates",
]


def gh_api(endpoint: str):
    proc = subprocess.run(
        ["gh", "api", endpoint],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=60,
    )
    if proc.returncode != 0:
        return None, proc.stderr.strip()[:300]
    raw = proc.stdout.strip()
    if not raw:
        return None, None
    try:
        return json.loads(raw), None
    except json.JSONDecodeError:
        return raw, None


def http_status(url: str, timeout: int = 20) -> int | None:
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "cmdproof-growth-metrics"})
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return resp.status
    except urllib.error.HTTPError as exc:
        return exc.code
    except Exception:
        return None


def _search_code(query: str) -> tuple[list | None, str | None]:
    """Run one GitHub code-search query and return (items, error)."""
    try:
        proc = subprocess.run(
            [
                "gh",
                "api",
                "-X",
                "GET",
                "search/code",
                "-f",
                f"q={query}",
                "-f",
                "per_page=30",
                "-H",
                "Accept: application/vnd.github.text-match+json",
            ],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=60,
        )
    except Exception as exc:  # pragma: no cover - network/tool failure
        return None, str(exc)[:200]
    if proc.returncode != 0:
        return None, proc.stderr.strip()[:300]
    try:
        payload = json.loads(proc.stdout)
    except json.JSONDecodeError:
        return None, "invalid JSON from gh api"
    return payload.get("items", []), None


def search_code_references() -> dict:
    """Find public GitHub code references to CmdProof without claiming adoption.

    Results are classified only by what the search snippet proves:
    owner-controlled, name collision (e.g. an unrelated tool called `cmdproof`),
    or an external reference that needs manual review. A code hit is never
    counted as active usage.
    """
    refs: list[dict] = []
    errors: list[str] = []
    for query in REFERENCE_QUERIES:
        items, err = _search_code(query)
        if err:
            errors.append(f"{query}: {err}")
            continue
        for item in items or []:
            repo = (item.get("repository") or {}).get("full_name") or ""
            fragments = [m.get("fragment") or "" for m in item.get("text_matches") or []]
            joined = " ".join(fragments).lower()
            if repo.split("/")[0] == OWNER:
                classification = "owner_controlled"
            elif "zeroshot cmdproof" in joined:
                classification = "unrelated_name_collision"
            else:
                classification = "external_reference_needs_review"
            refs.append(
                {
                    "query": query,
                    "repository": repo,
                    "path": item.get("path"),
                    "url": item.get("html_url"),
                    "classification": classification,
                    "matched_fragments": [f[:400] for f in fragments[:2]],
                }
            )
    return {
        "queries": REFERENCE_QUERIES,
        "total_hits": len(refs),
        "owner_controlled": sum(1 for r in refs if r["classification"] == "owner_controlled"),
        "name_collisions": sum(1 for r in refs if r["classification"] == "unrelated_name_collision"),
        "external_reference_candidates": sum(
            1 for r in refs if r["classification"] == "external_reference_needs_review"
        ),
        "items": refs,
        "errors": errors,
    }


def collect() -> dict:
    now = dt.datetime.now(dt.timezone.utc).replace(microsecond=0)
    data: dict = {"collected_at": now.isoformat(), "date": now.date().isoformat(), "repository": REPO}
    repo, err = gh_api(f"repos/{REPO}")
    if isinstance(repo, dict):
        data["repo"] = {
            "stars": repo.get("stargazers_count"),
            "forks": repo.get("forks_count"),
            "watchers": repo.get("subscribers_count"),
            "open_issues_including_prs": repo.get("open_issues_count"),
            "topics": repo.get("topics", []),
            "pushed_at": repo.get("pushed_at"),
            "created_at": repo.get("created_at"),
        }
    else:
        data["repo"] = None
        data["repo_error"] = err

    contributors, _ = gh_api(f"repos/{REPO}/contributors?per_page=100")
    data["contributors"] = len(contributors) if isinstance(contributors, list) else None

    issues, _ = gh_api(f"repos/{REPO}/issues?state=all&per_page=100")
    if isinstance(issues, list):
        prs = [i for i in issues if "pull_request" in i]
        non_pr = [i for i in issues if "pull_request" not in i]
        data["issues"] = {
            "open_prs": sum(1 for i in prs if i.get("state") == "open"),
            "closed_prs": sum(1 for i in prs if i.get("state") == "closed"),
            "open_issues": sum(1 for i in non_pr if i.get("state") == "open"),
            "closed_issues": sum(1 for i in non_pr if i.get("state") == "closed"),
        }
    else:
        data["issues"] = None

    releases, _ = gh_api(f"repos/{REPO}/releases?per_page=100")
    if isinstance(releases, list):
        total = 0
        rel_out = []
        for rel in releases:
            assets = rel.get("assets", [])
            downloads = sum(int(a.get("download_count") or 0) for a in assets)
            total += downloads
            rel_out.append(
                {
                    "tag": rel.get("tag_name"),
                    "published_at": rel.get("published_at"),
                    "downloads": downloads,
                    "assets": [{"name": a.get("name"), "downloads": a.get("download_count")} for a in assets],
                }
            )
        data["releases"] = rel_out
        data["release_downloads_total"] = total
    else:
        data["release_downloads_total"] = None

    views, _ = gh_api(f"repos/{REPO}/traffic/views")
    clones, _ = gh_api(f"repos/{REPO}/traffic/clones")
    referrers, _ = gh_api(f"repos/{REPO}/traffic/popular/referrers")
    paths, _ = gh_api(f"repos/{REPO}/traffic/popular/paths")
    data["traffic"] = {
        "views_count": views.get("count") if isinstance(views, dict) else None,
        "views_uniques": views.get("uniques") if isinstance(views, dict) else None,
        "clones_count": clones.get("count") if isinstance(clones, dict) else None,
        "clones_uniques": clones.get("uniques") if isinstance(clones, dict) else None,
        "referrers": referrers if isinstance(referrers, list) else [],
        "popular_paths": paths if isinstance(paths, list) else [],
    }

    data["marketplace"] = {
        "url": "https://github.com/marketplace/actions/cmdproof",
        "http_status": http_status("https://github.com/marketplace/actions/cmdproof"),
    }
    pypi_status = http_status("https://pypi.org/pypi/cmdproof/json")
    npm_status = http_status("https://registry.npmjs.org/cmdproof")
    data["pypi"] = {"url": "https://pypi.org/project/cmdproof/", "http_status": pypi_status, "published": pypi_status == 200}
    data["npm"] = {
        "url": "https://www.npmjs.com/package/cmdproof",
        "http_status": npm_status,
        "published": npm_status == 200,
    }
    data["references"] = search_code_references()
    return data


def load_external_counts(out_dir: Path) -> dict:
    """Read external adoption data maintained in the handoff workspace."""
    counts = {"external_repos_known": None, "external_prs_submitted": None, "external_prs_merged": None}
    ext_csv = out_dir.parent / "EXTERNAL_CONTRIBUTIONS.csv"
    if ext_csv.exists():
        with ext_csv.open(encoding="utf-8", newline="") as fh:
            rows = list(csv.DictReader(fh))
        counts["external_prs_submitted"] = sum(1 for r in rows if (r.get("pr_url") or "").strip())
        counts["external_prs_merged"] = sum(1 for r in rows if (r.get("status") or "").upper() in ("MERGED", "PUBLICLY_VERIFIED"))
    return counts


def update_history(out_dir: Path, data: dict, ext: dict) -> None:
    path = out_dir / "history.csv"
    rows: list[dict] = []
    if path.exists():
        with path.open(encoding="utf-8", newline="") as fh:
            rows = list(csv.DictReader(fh))
    repo = data.get("repo") or {}
    issues = data.get("issues") or {}
    traffic = data.get("traffic") or {}
    row = {
        "date": data["date"],
        "stars": repo.get("stars"),
        "forks": repo.get("forks"),
        "watchers": repo.get("watchers"),
        "open_issues": issues.get("open_issues"),
        "open_prs": issues.get("open_prs"),
        "contributors": data.get("contributors"),
        "release_downloads": data.get("release_downloads_total"),
        "unique_visitors_14d": traffic.get("views_uniques"),
        "unique_clones_14d": traffic.get("clones_uniques"),
        "pypi_published": data["pypi"]["published"],
        "npm_published": data["npm"]["published"],
        "marketplace_ok": data["marketplace"]["http_status"] == 200,
        "external_repos_known": ext.get("external_repos_known"),
        "external_prs_submitted": ext.get("external_prs_submitted"),
        "external_prs_merged": ext.get("external_prs_merged"),
        "code_reference_hits": (data.get("references") or {}).get("total_hits"),
        "external_reference_candidates": (data.get("references") or {}).get("external_reference_candidates"),
    }
    rows = [r for r in rows if r.get("date") != row["date"]] + [row]
    rows.sort(key=lambda r: r.get("date", ""))
    with path.open("w", encoding="utf-8", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=HISTORY_FIELDS)
        writer.writeheader()
        for r in rows:
            writer.writerow({k: r.get(k, "") for k in HISTORY_FIELDS})


def render_dashboard(data: dict) -> str:
    repo = data.get("repo") or {}
    issues = data.get("issues") or {}
    traffic = data.get("traffic") or {}
    lines = [
        "# Growth analytics dashboard",
        "",
        f"Collected: {data.get('collected_at')} (UTC) · Repo: https://github.com/{REPO}",
        "",
        "| Metric | Value | Source |",
        "|---|---|---|",
        f"| Stars | {repo.get('stars', 'UNKNOWN')} | GitHub API |",
        f"| Forks | {repo.get('forks', 'UNKNOWN')} | GitHub API |",
        f"| Watchers (subscribers) | {repo.get('watchers', 'UNKNOWN')} | GitHub API |",
        f"| Contributors | {data.get('contributors', 'UNKNOWN')} | GitHub API |",
        f"| Open issues | {issues.get('open_issues', 'UNKNOWN')} | GitHub API |",
        f"| Open pull requests | {issues.get('open_prs', 'UNKNOWN')} | GitHub API |",
        f"| Release downloads (all assets) | {data.get('release_downloads_total', 'UNKNOWN')} | GitHub API |",
        f"| Unique visitors (14-day window) | {traffic.get('views_uniques', 'UNKNOWN')} | GitHub traffic API |",
        f"| Unique clones (14-day window) | {traffic.get('clones_uniques', 'UNKNOWN')} | GitHub traffic API |",
        f"| Marketplace listing | {'PUBLISHED (HTTP 200)' if data['marketplace']['http_status'] == 200 else data['marketplace']['http_status']} | HTTP check |",
        f"| PyPI `cmdproof` | {'PUBLISHED' if data['pypi']['published'] else 'NOT PUBLISHED (HTTP ' + str(data['pypi']['http_status']) + ')'} | PyPI JSON API |",
        f"| npm `cmdproof` | {'PUBLISHED' if data['npm']['published'] else 'NOT PUBLISHED (HTTP ' + str(data['npm']['http_status']) + ')'} | npm registry |",
        "",
        "## Releases",
        "",
    ]
    for rel in data.get("releases") or []:
        assets = ", ".join(f"{a['name']}: {a['downloads']}" for a in rel.get("assets", []))
        lines.append(f"- `{rel.get('tag')}` published {rel.get('published_at')} — {rel.get('downloads')} downloads ({assets})")
    if not data.get("releases"):
        lines.append("- none recorded")
    lines += ["", "## Referrers (last 14 days)", ""]
    for ref in traffic.get("referrers") or []:
        lines.append(f"- {ref.get('referrer')}: {ref.get('count')} views / {ref.get('uniques')} unique")
    if not traffic.get("referrers"):
        lines.append("- none reported")
    references = data.get("references") or {}
    lines += [
        "",
        "## Public code references (GitHub code search, not adoption)",
        "",
        f"- total hits: {references.get('total_hits', 'UNKNOWN')} · owner-controlled: {references.get('owner_controlled', 'UNKNOWN')} · name collisions: {references.get('name_collisions', 'UNKNOWN')} · external candidates needing manual review: {references.get('external_reference_candidates', 'UNKNOWN')}",
    ]
    for item in references.get("items") or []:
        lines.append(
            f"- [{item['classification']}] {item.get('repository')} `{item.get('path')}` ({item.get('query')}) {item.get('url') or ''}"
        )
    if not references.get("items"):
        lines.append("- no public code hits reported or search unavailable")
    if references.get("errors"):
        for err in references["errors"]:
            lines.append(f"- search error: {err}")
    lines += [
        "",
        "> Metrics are collected from official APIs only. Traffic windows cover the last 14 days.",
        "> Stars and downloads are awareness signals, not proof of active adoption.",
        "> Code-search hits are references, not proof of installation or active usage.",
        "",
    ]
    return "\n".join(lines)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out-dir", default=str(DEFAULT_OUT))
    args = parser.parse_args()
    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    data = collect()
    ext = load_external_counts(out_dir)
    data["external"] = ext
    (out_dir / f"snapshot-{data['date']}.json").write_text(json.dumps(data, indent=2), encoding="utf-8")
    update_history(out_dir, data, ext)
    (out_dir / "DASHBOARD.md").write_text(render_dashboard(data), encoding="utf-8")
    latest = out_dir / "latest.json"
    latest.write_text(json.dumps(data, indent=2), encoding="utf-8")
    print(render_dashboard(data))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
