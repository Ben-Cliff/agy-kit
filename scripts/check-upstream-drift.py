#!/usr/bin/env python3
"""Check whether upstream skill sources in upstream-skills.json have drifted.

Read-only tool using the authenticated `gh` CLI.
Exit codes:
  0 = all tracked skills are up to date with upstream
  1 = error invoking `gh` or reading manifest
  2 = one or more tracked skills have drifted upstream
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path
from typing import Any
from urllib.parse import quote

DEFAULT_MANIFEST = Path(__file__).resolve().parents[1] / "upstream-skills.json"


def gh_api_json(endpoint: str) -> Any:
    proc = subprocess.run(
        ["gh", "api", endpoint],
        capture_output=True,
        text=True,
        check=False,
    )
    if proc.returncode != 0:
        raise RuntimeError(proc.stderr.strip() or f"gh api failed ({proc.returncode})")
    return json.loads(proc.stdout)


def check_entry(entry: dict[str, Any], include_diff: bool = False) -> dict[str, Any]:
    repo = entry["upstreamRepo"]
    path = entry["upstreamPath"]
    synced = entry["syncedCommit"]
    branch = entry.get("upstreamBranch", "main")

    commits = gh_api_json(
        f"repos/{repo}/commits?sha={quote(branch)}&path={quote(path)}&per_page=10"
    )
    if not commits:
        raise RuntimeError(f"No commits returned for {repo}:{path}")

    latest = commits[0]
    latest_sha = latest["sha"]
    latest_date = latest["commit"]["committer"]["date"]
    latest_msg = latest["commit"]["message"].splitlines()[0]

    if latest_sha == synced:
        return {
            "name": entry["name"],
            "status": "UP_TO_DATE",
            "upstreamRepo": repo,
            "upstreamPath": path,
            "syncedCommit": synced,
            "latestCommit": latest_sha,
            "latestDate": latest_date,
        }

    # Count how many commits in the fetched page are newer than syncedCommit
    new_commits: list[dict[str, str]] = []
    for c in commits:
        if c["sha"] == synced:
            break
        new_commits.append(
            {
                "sha": c["sha"][:7],
                "date": c["commit"]["committer"]["date"][:10],
                "message": c["commit"]["message"].splitlines()[0],
            }
        )

    result: dict[str, Any] = {
        "name": entry["name"],
        "status": "DRIFTED",
        "upstreamRepo": repo,
        "upstreamPath": path,
        "syncedCommit": synced,
        "latestCommit": latest_sha,
        "latestDate": latest_date,
        "latestMessage": latest_msg,
        "commitsAhead": len(new_commits),
        "recentCommits": new_commits,
        "compareUrl": f"https://github.com/{repo}/compare/{synced[:10]}...{latest_sha[:10]}",
    }

    if include_diff:
        cmp_data = gh_api_json(f"repos/{repo}/compare/{synced}...{latest_sha}")
        patches = [
            f"--- {f['filename']} ({f['status']})\n{f.get('patch', '(no text patch)')}"
            for f in cmp_data.get("files", [])
            if f["filename"] == path or f["filename"].startswith(path.rstrip("/") + "/")
        ]
        result["patch"] = "\n\n".join(patches)

    return result


def evaluate_manifest(manifest: dict[str, Any], include_diff: bool = False) -> tuple[int, list[dict[str, Any]]]:
    results = [check_entry(entry, include_diff=include_diff) for entry in manifest.get("skills", [])]
    drifted = any(r["status"] == "DRIFTED" for r in results)
    return (2 if drifted else 0), results


def format_human(results: list[dict[str, Any]], include_diff: bool) -> str:
    lines: list[str] = []
    for r in results:
        if r["status"] == "UP_TO_DATE":
            lines.append(
                f"[UP TO DATE] {r['name']} ({r['upstreamRepo']} @ {r['syncedCommit'][:7]})"
            )
        else:
            lines.append(
                f"[DRIFTED +{r['commitsAhead']}] {r['name']} ({r['upstreamRepo']}:{r['upstreamPath']})"
            )
            lines.append(f"  synced:  {r['syncedCommit'][:10]}")
            lines.append(f"  latest:  {r['latestCommit'][:10]} ({r['latestDate'][:10]}) — {r['latestMessage']}")
            lines.append(f"  compare: {r['compareUrl']}")
            if include_diff and r.get("patch"):
                lines.append("  patch:")
                for p_line in r["patch"].splitlines():
                    lines.append(f"    {p_line}")
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Check upstream skill drift against upstream-skills.json.")
    parser.add_argument("--manifest", type=Path, default=DEFAULT_MANIFEST, help="Path to upstream-skills.json")
    parser.add_argument("--json", action="store_true", dest="as_json", help="Emit JSON output")
    parser.add_argument("--diff", action="store_true", help="Include upstream file patches for drifted skills")
    args = parser.parse_args(argv)

    try:
        manifest = json.loads(args.manifest.read_text(encoding="utf-8"))
        exit_code, results = evaluate_manifest(manifest, include_diff=args.diff)
    except Exception as exc:  # noqa: BLE001
        print(f"Error: {exc}", file=sys.stderr)
        return 1

    if args.as_json:
        print(json.dumps({"drifted": exit_code == 2, "results": results}, indent=2))
    else:
        print(format_human(results, include_diff=args.diff))
    return exit_code


if __name__ == "__main__":
    sys.exit(main())
