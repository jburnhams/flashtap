"""Record which strata-taxonomy concept (and tags) each catalogue picture id shows, from strata-etch, which knows where
each of its pictures was imported from: `python3 tools/build_picture_concepts.py <etch url>`.

It checks that asking for the concept answers with the same drawing as the id did, and lists those that do not."""

import json
import sys
import urllib.parse
import urllib.request
from pathlib import Path

PICTURES = Path(__file__).parents[1] / "src" / "flashtap" / "pictures"


def get(url: str) -> bytes:
    with urllib.request.urlopen(url, timeout=120) as resp:  # noqa: S310 - the owner names the server
        return resp.read()


def main(etch: str) -> None:
    base = etch.rstrip("/") + "/api/v1"
    out: dict[str, list[object]] = {}
    differ: list[str] = []
    for p in json.loads((PICTURES / "catalogue.json").read_text(encoding="utf-8"))["pictures"]:
        ref = p["id"]
        meta = json.loads(get(f"{base}/sources/{urllib.parse.quote(ref)}/meta"))
        if meta["look"] != ref.partition(":")[0]:  # the web app asks in the look the id names
            differ.append(ref)
            continue
        query = urllib.parse.urlencode([("look", meta["look"]), *[("tag", t) for t in meta["tags"]]])
        answered = json.loads(get(f"{base}/concepts/{meta['concept_id']}/meta?{query}"))
        if answered["svg_sha256"] != meta["svg_sha256"]:
            differ.append(ref)
            continue  # left out: Flashtap keeps its bundled drawing until the two can be told apart
        out[ref] = [meta["concept_id"], *meta["tags"]]
    lines = ",\n".join(f"{json.dumps(k)}: {json.dumps(v)}" for k, v in sorted(out.items()))
    (PICTURES / "concepts.json").write_text(f"{{\n{lines}\n}}\n", encoding="utf-8")
    print(f"{len(out)} recorded; {len(differ)} answered with another drawing: {', '.join(differ)}")


if __name__ == "__main__":
    main(sys.argv[1])
