#!/usr/bin/env python3
"""Verify bundled upstream binaries/hashes and check GitHub for upstream drift.

Single source of truth: `jb-host/UPSTREAM_MANIFEST.json`.

Subcommands:
  verify         Offline integrity & binary-capability check (used in CI).
  check [--json] Query GitHub API for newer releases/commits across all tracked upstreams.
"""

from __future__ import annotations

import argparse
from datetime import datetime, timezone
import hashlib
import json
import os
import subprocess
import sys
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parent.parent
MANIFEST_PATH = REPO_ROOT / "jb-host" / "UPSTREAM_MANIFEST.json"
# Commit-tracked exploit repos move fast; >60d silence usually means the community moved to a successor.
DEFAULT_COMMIT_STALE_DAYS = 60
DEFAULT_RELEASE_STALE_DAYS = 180


def parse_iso_utc(raw_timestamp: str) -> datetime | None:
    cleaned = raw_timestamp.strip()
    if not cleaned:
        return None
    if cleaned.endswith("Z"):
        cleaned = cleaned[:-1] + "+00:00"
    try:
        parsed = datetime.fromisoformat(cleaned)
    except ValueError:
        return None
    if parsed.tzinfo is None:
        return parsed.replace(tzinfo=timezone.utc)
    return parsed.astimezone(timezone.utc)


def resolve_stale_threshold_days(
    comp: dict[str, Any], override_days: int | None = None
) -> int:
    manifest_override = comp.get("stale_after_days")
    if isinstance(manifest_override, int) and not isinstance(manifest_override, bool):
        return max(manifest_override, 0)
    track = comp.get("track", "")
    if override_days is not None and track in ("commit", "release", "release_and_commit"):
        return max(override_days, 0)
    if track in ("commit", "release_and_commit"):
        return DEFAULT_COMMIT_STALE_DAYS
    if track == "release":
        return DEFAULT_RELEASE_STALE_DAYS
    return 0


def sha256_path(file_path: Path) -> str:
    digest = hashlib.sha256()
    with file_path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(65536), b""):
            digest.update(chunk)
    return digest.hexdigest()


def load_manifest(manifest_path: Path = MANIFEST_PATH) -> dict[str, Any]:
    parsed = json.loads(manifest_path.read_text(encoding="utf-8"))
    if not isinstance(parsed, dict) or not isinstance(parsed.get("components"), list):
        raise ValueError(f"Malformed upstream manifest: {manifest_path}")
    return parsed


def verify_local_bundle(manifest_path: Path = MANIFEST_PATH) -> list[str]:
    manifest = load_manifest(manifest_path)
    failures: list[str] = []

    for comp in manifest["components"]:
        comp_id = comp["id"]
        for entry in comp.get("bundled_files", []):
            rel_path = entry["path"]
            target = REPO_ROOT / rel_path
            if not target.is_file():
                failures.append(f"[{comp_id}] missing file: {rel_path}")
                continue
            actual_sha = sha256_path(target)
            expected_sha = entry["sha256"].lower()
            if actual_sha != expected_sha:
                failures.append(
                    f"[{comp_id}] sha256 mismatch on {rel_path}: "
                    f"expected {expected_sha[:12]}, got {actual_sha[:12]}"
                )
            required_tokens = entry.get("require_ascii", [])
            if required_tokens:
                # Guard against silently regressing elfldr back to pre-v0.25 builds
                # that lack HTTP GET /?uri= and CORS support.
                payload_bytes = target.read_bytes()
                for token in required_tokens:
                    if token.encode("ascii") not in payload_bytes:
                        failures.append(
                            f"[{comp_id}] required capability token missing in {rel_path}: {token!r}"
                        )
    return failures


def resolve_github_token() -> str:
    env_token = os.environ.get("GITHUB_TOKEN") or os.environ.get("GH_TOKEN") or ""
    if env_token:
        return env_token.strip()
    try:
        out = subprocess.check_output(
            ["gh", "auth", "token"], text=True, stderr=subprocess.DEVNULL, timeout=5
        )
        return out.strip()
    except Exception:  # noqa: BLE001
        return ""


def fetch_github_api(url: str, token: str) -> Any:
    headers = {
        "User-Agent": "qwrt-ps5-jailbreak-upstream-checker",
        "Accept": "application/vnd.github+json",
    }
    if token:
        headers["Authorization"] = f"Bearer {token}"
    request = urllib.request.Request(url, headers=headers)
    with urllib.request.urlopen(request, timeout=20) as response:
        return json.loads(response.read().decode("utf-8"))


def fetch_text_url(url: str) -> str:
    headers = {"User-Agent": "qwrt-ps5-jailbreak-upstream-checker"}
    request = urllib.request.Request(url, headers=headers)
    with urllib.request.urlopen(request, timeout=25) as response:
        return response.read().decode("utf-8", errors="replace")


def parse_local_oui_set(oui_path: Path) -> set[str]:
    found: set[str] = set()
    for raw_line in oui_path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip().lower()
        if not line or line.startswith("#"):
            continue
        found.add(line)
    return found


def parse_wireshark_manuf_ouis(manuf_text: str, vendor_match: str) -> set[str]:
    needle = vendor_match.lower()
    found: set[str] = set()
    for line in manuf_text.splitlines():
        if not line or line.startswith("#") or needle not in line.lower():
            continue
        prefix = line.split()[0].strip().lower()
        if len(prefix) == 8 and prefix.count(":") == 2:
            found.add(prefix)
    return found


def inspect_upstream_component(
    comp: dict[str, Any],
    token: str,
    *,
    reference_time: datetime | None = None,
    stale_days_override: int | None = None,
) -> dict[str, Any]:
    repo = comp["repo"]
    track = comp["track"]
    stale_threshold = resolve_stale_threshold_days(comp, override_days=stale_days_override)
    now_utc = reference_time or datetime.now(timezone.utc)
    entry: dict[str, Any] = {
        "id": comp["id"],
        "label": comp["label"],
        "repo": repo,
        "track": track,
        "pinned_tag": comp.get("pinned_tag", ""),
        "pinned_commit": comp.get("pinned_commit", ""),
        "latest_tag": "",
        "latest_commit": "",
        "latest_commit_message": "",
        "latest_published_at": "",
        "drifted": False,
        "stale_after_days": stale_threshold,
        "age_days": None,
        "stale": False,
        "error": None,
    }

    if track == "wireshark_oui":
        oui_file = REPO_ROOT / comp["oui_file"]
        vendor_match = comp.get("vendor_match") or "Sony Interactive Entertainment"
        local_ouis = parse_local_oui_set(oui_file)
        entry["pinned_tag"] = f"{len(local_ouis)} OUIs"
        try:
            manuf_text = fetch_text_url(comp["url"])
            remote_ouis = parse_wireshark_manuf_ouis(manuf_text, vendor_match)
            missing = sorted(remote_ouis - local_ouis)
            entry["latest_tag"] = f"{len(remote_ouis)} OUIs"
            if missing:
                entry["drifted"] = True
                entry["latest_commit_message"] = "new IEEE OUIs: " + ", ".join(missing)
            else:
                entry["latest_commit_message"] = "in sync with IEEE MA-L"
        except Exception as exc:  # noqa: BLE001
            entry["error"] = f"oui fetch error: {exc}"
        return entry

    if track in ("release", "release_and_commit"):
        try:
            rel = fetch_github_api(f"https://api.github.com/repos/{repo}/releases/latest", token)
            entry["latest_tag"] = rel.get("tag_name") or ""
            entry["latest_published_at"] = rel.get("published_at") or ""
            if entry["pinned_tag"] and entry["latest_tag"] and entry["latest_tag"] != entry["pinned_tag"]:
                entry["drifted"] = True
        except urllib.error.HTTPError as exc:
            entry["error"] = f"release HTTP {exc.code}"
        except Exception as exc:  # noqa: BLE001
            entry["error"] = f"release error: {exc}"

    if track in ("commit", "release_and_commit"):
        branch = comp.get("branch") or "main"
        try:
            commits = fetch_github_api(
                f"https://api.github.com/repos/{repo}/commits?sha={urllib.parse.quote(branch)}&per_page=1",
                token,
            )
            if isinstance(commits, list) and commits:
                head = commits[0]
                entry["latest_commit"] = head.get("sha") or ""
                entry["latest_commit_message"] = (
                    ((head.get("commit") or {}).get("message") or "").splitlines()[0]
                )
                entry["latest_published_at"] = (
                    ((head.get("commit") or {}).get("committer") or {}).get("date")
                    or entry["latest_published_at"]
                )
                if entry["pinned_commit"] and entry["latest_commit"] and entry["latest_commit"] != entry["pinned_commit"]:
                    entry["drifted"] = True
        except urllib.error.HTTPError as exc:
            entry["error"] = f"commit HTTP {exc.code}"
        except Exception as exc:  # noqa: BLE001
            entry["error"] = f"commit error: {exc}"

    published_dt = parse_iso_utc(entry["latest_published_at"])
    if published_dt is not None:
        age_days = max(0, int((now_utc - published_dt).total_seconds() // 86400))
        entry["age_days"] = age_days
        if stale_threshold > 0 and age_days >= stale_threshold:
            entry["stale"] = True

    return entry


def cmd_verify() -> int:
    failures = verify_local_bundle()
    if failures:
        for line in failures:
            print(f"FAIL: {line}", file=sys.stderr)
        return 1
    manifest = load_manifest()
    checked_files = sum(len(c.get("bundled_files", [])) for c in manifest["components"])
    print(
        f"OK: {len(manifest['components'])} upstream components / {checked_files} bundled files verified."
    )
    return 0


def cmd_check(
    as_json: bool,
    *,
    manifest_path: Path = MANIFEST_PATH,
    stale_days_override: int | None = None,
    reference_time: datetime | None = None,
) -> int:
    failures = verify_local_bundle(manifest_path)
    manifest = load_manifest(manifest_path)
    token = resolve_github_token()
    now_utc = reference_time or datetime.now(timezone.utc)
    snapshots = [
        inspect_upstream_component(
            comp,
            token,
            reference_time=now_utc,
            stale_days_override=stale_days_override,
        )
        for comp in manifest["components"]
    ]
    drifted = [s for s in snapshots if s["drifted"]]
    stale = [s for s in snapshots if s["stale"]]
    errors = [s for s in snapshots if s["error"]]

    if as_json:
        print(
            json.dumps(
                {
                    "local_failures": failures,
                    "has_drift": bool(drifted),
                    "has_stale": bool(stale),
                    "has_errors": bool(errors),
                    "drifted_components": drifted,
                    "stale_components": stale,
                    "components": snapshots,
                },
                ensure_ascii=False,
                indent=2,
            )
        )
    else:
        for snap in snapshots:
            if snap["error"]:
                state = "ERR"
            elif snap["drifted"]:
                state = "DRIFT"
            elif snap["stale"]:
                state = "STALE"
            else:
                state = "OK"
            pinned = snap["pinned_tag"] or snap["pinned_commit"][:10]
            latest = snap["latest_tag"] or snap["latest_commit"][:10]
            detail = snap["error"] or snap["latest_commit_message"] or snap["latest_published_at"]
            if snap["stale"] and snap["age_days"] is not None:
                stale_note = f"[STALE {snap['age_days']}d>={snap['stale_after_days']}d]"
                detail = f"{stale_note} {detail}".strip()
            print(f"[{state:5s}] {snap['id']:18s} {snap['repo']:32s} pinned={pinned:12s} latest={latest:12s} {detail}")
        if failures:
            for line in failures:
                print(f"[FAIL ] {line}", file=sys.stderr)

    if failures or errors:
        return 1
    return 2 if (drifted or stale) else 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Upstream provenance verifier and drift checker")
    sub = parser.add_subparsers(dest="subcommand", required=True)
    sub.add_parser("verify", help="Verify local bundled SHA-256 hashes and required elfldr capabilities")
    check_parser = sub.add_parser("check", help="Check GitHub upstreams against jb-host/UPSTREAM_MANIFEST.json")
    check_parser.add_argument("--json", action="store_true", help="Print structured JSON output")
    check_parser.add_argument(
        "--stale-days",
        type=int,
        default=None,
        help="Override default upstream staleness threshold in days (commit=60, release=180)",
    )
    return parser


def main() -> int:
    args = build_parser().parse_args()
    if args.subcommand == "verify":
        return cmd_verify()
    if args.subcommand == "check":
        return cmd_check(args.json, stale_days_override=args.stale_days)
    raise SystemExit(f"Unsupported subcommand: {args.subcommand}")


if __name__ == "__main__":
    raise SystemExit(main())
