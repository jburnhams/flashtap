# Etch pilot fixture

`etch-noto-icons.json` is an offline subset of the real public `@iconify-json/noto@1.2.10` package's `icons.json`.
It contains the **actual SVG bodies** for the 192 raw Noto refs consumed by `flashtap.etch_pilot.pilot_inventory()`:
the 175 present in `src/flashtap/pictures/catalogue.json` and the 17 exact seed refs read from Etch
66bd57c1e3c734606c31655ec0bb1afba7503152. It contains no personal or learner data. No icon was generated, edited or
replaced with a placeholder, and no canonical name is inferred from the icon id.

The package metadata declares Apache-2.0; Etch records the source attribution `Noto Color Emoji, Google, via
@iconify-json/noto`. Check the npm package and upstream notices when updating. The fixture is used to populate real
Etch's embedded database in `tests/integration/test_etch_pilot_service.py`; the production module does not read it and never
builds a picture resolver around it.

## Regenerate the subset

Use a fresh temporary workdir outside the checkout; the placeholders below are paths, not host details:

```sh
npm pack @iconify-json/noto@1.2.10 --pack-destination <workdir>
tar -xzf <workdir>/iconify-json-noto-1.2.10.tgz -C <workdir>
```

Then run this from the repository root, with `<workdir>` replaced in both paths:

```sh
uv run --locked python - <<'PY'
import json
from pathlib import Path

from flashtap.etch_pilot import pilot_inventory

source = json.loads(Path("<workdir>/package/icons.json").read_text(encoding="utf8"))
refs = pilot_inventory()
assert all(reference.raw_ref.startswith("noto:") for reference in refs)
icons = {}
for reference in refs:
    icon_id = reference.raw_ref.split(":", 1)[1]
    assert icon_id in source["icons"], f"missing real source icon: {reference.raw_ref}"
    icons[icon_id] = source["icons"][icon_id].copy()
assert len(icons) == 192
subset = {key: value for key, value in source.items() if key != "icons"}
subset["icons"] = dict(sorted(icons.items()))
Path("tests/fixtures/etch-noto-icons.json").write_text(
    json.dumps(subset, ensure_ascii=False, indent=2) + "\n", encoding="utf8"
)
PY
```

Do not update the package or change icon bodies independently of reviewing Flashtap's catalogue, the pinned Etch revision
and the real-render integration result. The accepted public names come from the two actual source manifests, not this
SVG-body fixture.
