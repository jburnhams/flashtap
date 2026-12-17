"""The golden rounds of the kinds described by spec files (src/flashtap/specs/), as hashes.

`uv run python scripts/spec_parity.py --write` records, for each kind named below, a hash of every round at every step
for a fixed list of seeds into tests/fixtures/spec-parity.json; tests/unit/test_specs.py checks the current code against
it. The hashes were first made from the hand-written builders the specs replaced, so a spec that passes makes the same
round for the same seed (and a changed round, on purpose, means a new template version and a re-recorded fixture).
"""

import hashlib
import json
import sys
from pathlib import Path

from flashtap import rounds
from flashtap.mechanics import Mode

FIXTURE = Path(__file__).resolve().parents[1] / "tests/fixtures/spec-parity.json"
SEEDS = (*range(120), 4096, 77777, 512311, 9999991)


def modes() -> list[Mode]:
    return [Mode(m) for m in json.loads(FIXTURE.read_text())["modes"]] if FIXTURE.exists() else []


def digest(mode: Mode) -> dict[str, str]:
    out: dict[str, str] = {}
    for level in range(len(rounds.TEMPLATES[mode].levels)):
        for seed in SEEDS:
            r = rounds.at_level(mode, level, seed)
            out[f"{level}:{seed}"] = hashlib.sha256(r.model_dump_json().encode()).hexdigest()[:16]
    return out


def main(names: list[str]) -> None:
    doc = json.loads(FIXTURE.read_text()) if FIXTURE.exists() else {"modes": [], "hashes": {}}
    for n in names:
        mode = Mode(n)
        if n not in doc["modes"]:
            doc["modes"].append(n)
        doc["hashes"][n] = digest(mode)
    FIXTURE.write_text(json.dumps(doc, indent=0, sort_keys=True) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main(sys.argv[1:])
