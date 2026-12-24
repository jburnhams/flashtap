"""A template can name artwork that is not made yet: it drafts, and cannot go live until the artwork is there."""

from typing import Any

from sqlalchemy import Engine

from flashtap.templates import api, wanted
from tests._synthetic import synthetic_templates_for_all_generators


def _spec(extensions: dict[str, Any]) -> dict[str, Any]:
    (ruler,) = [t for t in synthetic_templates_for_all_generators() if t.generator.ref == "strata.maths.ruler"]
    spec = ruler.model_dump(mode="json")
    spec["icon"] = {"picture": "picture:tadpole"}
    spec["extensions"] = extensions
    return spec


def test_a_draft_saves_with_artwork_still_to_make_and_cannot_publish(db_engine: Engine) -> None:
    spec = _spec({})
    draft = api.verify_spec(db_engine, spec, mode="draft")
    assert [i.message for i in draft.issues if i.code == "REF_UNKNOWN_PICTURE"] == []
    live = api.verify_spec(db_engine, spec, mode="publish")
    assert not live.ok
    assert any("picture:tadpole" in i.message for i in live.issues), live.issues
    assert draft.ok, draft.issues


def test_a_diagram_says_what_it_must_show() -> None:
    bare = _spec({"assets": {}})
    bare["icon"] = {"picture": "diagram:water-cycle"}
    assert [i.code for i in wanted.underspecified(bare)] == ["ASSET_UNDESCRIBED"]
    bare["extensions"]["assets"] = {
        "diagram:water-cycle": {"description": "The water cycle.", "requirements": ["an arrow for each change"]}
    }
    assert wanted.underspecified(bare) == []
    (item,) = wanted.missing(bare, {})
    assert (item.name, item.requirements) == ("water cycle", ("an arrow for each change",))
    assert "assets" not in wanted.for_verifier(bare)["extensions"]
