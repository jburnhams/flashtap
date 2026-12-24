"""Bring the word lists in `src/flashtap/snapshots/` up to date with the repositories that own them.

Flashtap reads pinned copies, so that it builds and tests with nothing else running and its rounds never change on
their own. A copy moves only when a person runs this, reads the diff and commits it. The files are read from local
checkouts, at the commit `origin/main` was last fetched at, because one of the repositories is private; fetch there
first. `manifest.json` then records the commit that last touched each file, and its SHA-256.

`etch-maps.json` is not refreshed here: each map also needs the hash of the SVG Etch draws from it, and the rounds and
screenshots that use its shapes need looking at.

Usage: python3 tools/refresh_snapshots.py <folder of checkouts> [file ...] [--check]

With no file named it takes every word list. `--check` writes nothing, and exits 1 when a copy is behind.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import subprocess
from pathlib import Path
from typing import Any

SNAPSHOTS = Path(__file__).resolve().parent.parent / "src" / "flashtap" / "snapshots"
BY_HAND = {"etch-maps.json"}
REF = "origin/main"


def git(repo: Path, *args: str) -> bytes:
    done = subprocess.run(["git", "-C", str(repo), *args], capture_output=True, check=False)
    if done.returncode:
        raise SystemExit(f"{repo}: {done.stderr.decode(errors='replace').strip()}")
    return done.stdout


def refresh(folder: Path, names: list[str], check: bool, snapshots: Path = SNAPSHOTS) -> list[str]:
    """Copy the files that differ from their repository's main branch, and answer their names."""
    manifest_path = snapshots / "manifest.json"
    manifest: dict[str, Any] = json.loads(manifest_path.read_text(encoding="utf-8"))
    known = [n for n in manifest["files"] if n not in BY_HAND]
    unknown = [n for n in names if n not in known]
    if unknown:
        raise SystemExit(f"{unknown[0]} is not a word list this can refresh; they are {', '.join(known)}.")
    behind: list[str] = []
    for name in names or known:
        source = manifest["files"][name]
        repo = folder / source["repo"].split("/")[-1]
        now = git(repo, "show", f"{REF}:{source['path']}")
        digest = hashlib.sha256(now).hexdigest()
        if digest == source["sha256"]:
            continue
        behind.append(name)
        if not check:
            source["commit"] = git(repo, "log", "-1", "--format=%H", REF, "--", source["path"]).decode().strip()
            source["sha256"] = digest
            (snapshots / name).write_bytes(now)
    if behind and not check:
        manifest_path.write_bytes((json.dumps(manifest, indent=2, ensure_ascii=False) + "\n").encode())
    return behind


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description="Bring the pinned word lists up to date.")
    p.add_argument("folder", type=Path, help="the folder holding the checkouts (taxonomies, learning-research)")
    p.add_argument("files", nargs="*", help="only these files, such as picture-words.csv")
    p.add_argument("--check", action="store_true", help="write nothing; exit 1 when a copy is behind")
    a = p.parse_args(argv)
    behind = refresh(a.folder, a.files, a.check)
    for name in behind:
        print(f"{name}: {'behind' if a.check else 'updated'}")
    if not behind:
        print("up to date")
    return 1 if behind and a.check else 0


if __name__ == "__main__":
    raise SystemExit(main())
