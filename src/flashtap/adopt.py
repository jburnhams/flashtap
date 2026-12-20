"""Take a spec file that passed review into the repository: the one change a person (or the authoring agent) makes to adopt it.

`flashtap kinds adopt --spec FILE` (docs/specs.md "Adopting a spec") checks the file as `kinds check` does, copies it over
`specs/<mode>.toml`, raises the kind's template `version` in `rounds.py` by one (the wording changes rounds, so old rounds no
longer rebuild exactly) and re-records the kind's parity hashes in a fresh process (so they come from the new file and the new
version). It touches a checkout, not a running server: commit the result and open a pull request."""

from __future__ import annotations

import os
import re
import subprocess
import sys
from pathlib import Path

from flashtap import speccheck, specs


def bump_version(rounds_py: Path, mode: str) -> tuple[int, int]:
    """Raise the template version of `mode` by one in `rounds.py`; returns (old, new)."""
    text = rounds_py.read_text(encoding="utf-8")
    name = mode.upper()
    pattern = re.compile(rf"(Template\(\s*Mode\.{name},\s*)(\d+)(,)")
    m = pattern.search(text)
    if m is None:
        raise ValueError(f"no template for Mode.{name} found in {rounds_py.name}")
    old = int(m.group(2))
    rounds_py.write_text(pattern.sub(lambda x: f"{x.group(1)}{old + 1}{x.group(3)}", text, count=1), encoding="utf-8")
    return old, old + 1


def adopt(spec_file: Path, root: Path, *, seeds: int = 1000) -> str:
    """Adopt `spec_file` into the checkout at `root`; returns a line saying what changed. Raises ValueError on a problem,
    and then leaves the checkout as it was (the spec, `rounds.py` and the parity fixture are put back)."""
    mode = specs.use_file(spec_file)
    swept = speccheck.sweep(spec_file, seeds)
    if not swept["ok"]:
        raise ValueError(
            f"{spec_file.name} does not pass the sweep: " + "; ".join(str(p) for p in swept.get("problems", [])[:5])
        )
    target = root / "src/flashtap/specs" / f"{mode}.toml"
    if not target.is_file():
        raise ValueError(f"{target} is not in the checkout {root}: only a kind built from a spec can be adopted")
    kept = {
        p: p.read_bytes()
        for p in (target, root / "src/flashtap/rounds.py", root / "tests/fixtures/spec-parity.json")
        if p.is_file()
    }
    try:
        target.write_text(spec_file.read_text(encoding="utf-8"), encoding="utf-8")
        old, new = bump_version(root / "src/flashtap/rounds.py", mode)
        # The hashes come from the checkout's own code, not the environment's installed flashtap: put its src first.
        env = {**os.environ, "PYTHONPATH": os.pathsep.join([str(root / "src"), os.environ.get("PYTHONPATH", "")])}
        done = subprocess.run(  # noqa: S603 - our own interpreter and script
            [sys.executable, "scripts/spec_parity.py", mode],
            cwd=root,
            env=env,
            capture_output=True,
            text=True,
            check=False,
        )
        if done.returncode != 0:
            raise ValueError("the parity hashes could not be re-recorded: " + (done.stderr or done.stdout)[-300:])
    except BaseException:
        for p, data in kept.items():
            p.write_bytes(data)
        raise
    return f"{mode}: spec replaced, template version {old} -> {new}, parity re-recorded"
