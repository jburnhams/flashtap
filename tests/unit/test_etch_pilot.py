"""Exact inventory and real-loopback checks for the first Etch byte/metadata pilot.

The scripted server is used only for small error branches and an inexpensive all-192 protocol pass. The separate
integration suite imports the actual public Noto assets and Flashtap/Etch seed names into the real Etch service.
"""

import hashlib
from dataclasses import replace
from typing import Any
from urllib.parse import quote

import pytest
from resvg_py import svg_to_bytes
from strata_python.clients.etch import EtchClient
from strata_python.http_server import ScriptedServer

from flashtap import lexicon, pictures
from flashtap.etch_pilot import (
    CATALOGUE_SOURCE,
    EXPECTED_TOTAL,
    MISSING_CONCEPT_NAMES,
    SEED_SOURCE,
    InventoryError,
    PilotReference,
    PilotValidationError,
    _remote,
    build_inventory,
    pilot_inventory,
    validate_assets,
    validate_pilot_url,
)
from flashtap.lexicon import Lexicon

SVG = b'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 10 10"><rect width="10" height="10" fill="red"/></svg>'
PNG_32 = svg_to_bytes(svg_string=SVG.decode(), width=32, height=32, skip_system_fonts=True)
REFERENCE = PilotReference(
    word="apple",
    name="red apple",
    raw_ref="noto:red-apple",
    source_file=CATALOGUE_SOURCE,
    sounds=("a", "p", "l"),
)


def metadata(reference: PilotReference = REFERENCE, svg: bytes = SVG, **overrides: Any) -> dict[str, Any]:
    data: dict[str, Any] = {
        "picture_id": 1,
        "name": reference.name,
        "heading": "",
        "kind": reference.kind,
        "look": "noto",
        "svg_sha256": hashlib.sha256(svg).hexdigest(),
        "spec_version": reference.spec_version,
        "regions": None,
        "alt": "",
        "licence": "Apache-2.0",
        "attribution": "Noto Color Emoji, Google, via @iconify-json/noto",
    }
    data.update(overrides)
    return data


def serve(
    server: ScriptedServer,
    reference: PilotReference = REFERENCE,
    *,
    svg: bytes = SVG,
    png: bytes = PNG_32,
    meta_values: dict[str, Any] | None = None,
    meta_status: int = 200,
    svg_status: int = 200,
    png_status: int = 200,
) -> EtchClient:
    meta = metadata(reference, svg, **(meta_values or {}))
    base = "/api/v1/pictures/" + quote(reference.name, safe=":")
    server.route("GET", base + "/meta", meta, status=meta_status)
    # The plugin intentionally ignores query strings. The pilot is sequential, so one-shot SVG then persistent PNG
    # routes exercise the two real content requests on their shared path without implementing another resolver.
    server.route("GET", base, svg, status=svg_status, once=True)
    server.route("GET", base, png, status=png_status)
    return EtchClient(base_url=server.url, retries=0)


def failure(server: ScriptedServer, reference: PilotReference = REFERENCE, size: int = 32) -> PilotValidationError:
    with pytest.raises(PilotValidationError) as caught:
        validate_assets(EtchClient(base_url=server.url, retries=0), [reference], png_size=size)
    return caught.value


def test_real_inventory_preserves_every_word_exact_public_name_and_provenance() -> None:
    references = pilot_inventory()
    assert len(references) == EXPECTED_TOTAL == 192
    assert sum(reference.level == 0 for reference in references) == 71
    assert sum(reference.level > 0 for reference in references) == 121
    assert len({reference.raw_ref for reference in references}) == 192
    assert len({reference.name for reference in references}) == 192
    assert sum(reference.source_file == CATALOGUE_SOURCE for reference in references) == 175
    seeded = [reference for reference in references if reference.source_file == SEED_SOURCE]
    assert len(seeded) == 17
    assert {reference.raw_ref: reference.name for reference in seeded} == dict(MISSING_CONCEPT_NAMES)
    by_word = {reference.word: reference for reference in references}
    assert (by_word["apple"].name, by_word["apple"].raw_ref) == ("red apple", "noto:red-apple")
    assert (by_word["sheep"].name, by_word["sheep"].sounds) == ("ewe", ("ʃ", "iː", "p"))
    assert (by_word["mother"].name, by_word["mother"].raw_ref) == ("woman", "noto:woman")
    assert (by_word["thumb"].name, by_word["thumb"].raw_ref) == ("thumbs up", "noto:thumbs-up")
    assert (by_word["ten"].name, by_word["ten"].raw_ref) == ("keycap 10", "noto:keycap-10")
    assert all("noto:" not in reference.name and "lucide:" not in reference.name for reference in references)


def test_inventory_refuses_a_changed_level_count() -> None:
    words = lexicon.words()
    changed = Lexicon(everything=words.everything[:-1], later=words.later)
    with pytest.raises(InventoryError, match="Expected exactly 71 level-0 and 121 later"):
        build_inventory(changed, pictures.catalogue())


def test_inventory_refuses_a_duplicate_raw_reference() -> None:
    words = lexicon.words()
    changed_things = (replace(words.everything[0], picture=words.everything[1].picture), *words.everything[1:])
    changed = Lexicon(everything=changed_things, later=words.later)
    with pytest.raises(InventoryError, match="unique raw picture reference"):
        build_inventory(changed, pictures.catalogue())


def test_inventory_never_drops_a_reference_missing_from_both_sources() -> None:
    with pytest.raises(InventoryError) as caught:
        build_inventory(lexicon.words(), pictures.catalogue(), {})
    assert "17" not in str(caught.value)  # all 17 ids are listed, not reduced to a count or silently skipped
    assert "noto:red-circle" in str(caught.value)
    assert "noto:woman" in str(caught.value)


def test_inventory_refuses_stale_seed_entries() -> None:
    with pytest.raises(InventoryError, match=r"no longer used.*noto:unused"):
        build_inventory(lexicon.words(), pictures.catalogue(), {**MISSING_CONCEPT_NAMES, "noto:unused": "unused"})


def test_inventory_refuses_two_raw_ids_resolving_to_one_public_name() -> None:
    seeds = {**MISSING_CONCEPT_NAMES, "noto:red-circle": "red apple"}
    with pytest.raises(InventoryError, match="unique descriptive Etch name"):
        build_inventory(lexicon.words(), pictures.catalogue(), seeds)


@pytest.mark.parametrize("name", ["", "noto:red-apple", "a raw lucide:apple reference"])
def test_public_names_must_be_nonempty_descriptive_names(name: str) -> None:
    with pytest.raises(InventoryError, match="descriptive"):
        replace(REFERENCE, name=name)


def test_success_proof_requires_a_metadata_result_not_just_zero_errors(
    http_server: ScriptedServer,
) -> None:
    serve(http_server, meta_status=404)
    error = failure(http_server)
    result = error.report.assets[0]
    assert result.meta is None
    assert result.svg_sha256 is not None
    assert result.png_sha256 is not None
    assert len(result.errors) == 1


def test_an_svg_proof_failure_does_not_claim_svg_success(http_server: ScriptedServer) -> None:
    serve(http_server, svg=b"not SVG")
    error = failure(http_server)
    assert error.report.svg_results == 1
    assert (error.report.total, error.report.failed) == (1, 1)
    assert error.report.assets[0].errors == ("SVG bytes do not start with <svg",)


@pytest.mark.parametrize("raw_ref", ["red-apple", "svg:red-apple", "noto:"])
def test_raw_ids_are_provenance_in_the_two_known_source_sets(raw_ref: str) -> None:
    with pytest.raises(InventoryError, match="provenance"):
        replace(REFERENCE, raw_ref=raw_ref)


@pytest.mark.parametrize(("word", "source"), [("", CATALOGUE_SOURCE), ("apple", "")])
def test_word_and_source_provenance_are_required(word: str, source: str) -> None:
    with pytest.raises(InventoryError, match="learner word and a source file"):
        replace(REFERENCE, word=word, source_file=source)


def test_empty_shared_client_result_is_a_protocol_error_not_green_provenance() -> None:
    assert _remote("metadata request failed", lambda: None) == (
        None,
        "metadata request failed: an empty response is not a verified picture",
    )


def test_one_asset_has_verified_metadata_svg_digest_and_independent_png_result(
    http_server: ScriptedServer,
) -> None:
    client = serve(http_server, meta_values={"sounds": ["a", "p", "l"]})
    report = validate_assets(client, [REFERENCE], png_size=32)
    assert (report.total, report.passed, report.failed, report.failed_words) == (1, 1, 0, ())
    assert (report.svg_results, report.png_results) == (1, 1)
    result = report.assets[0]
    assert result.ok
    assert result.meta is not None
    assert (result.meta.name, result.meta.look, result.meta.raw["sounds"]) == ("red apple", "noto", ["a", "p", "l"])
    assert result.svg_sha256 == hashlib.sha256(SVG).hexdigest()
    assert result.png_sha256 == hashlib.sha256(PNG_32).hexdigest()
    assert result.png_sha256 != result.svg_sha256
    assert (result.svg_length, result.png_length, result.png_dimensions) == (len(SVG), len(PNG_32), (32, 32))
    assert "Etch pilot: 1/1 assets passed; 0 failed" in report.summary
    picture_requests = [request for request in http_server.requests if request.query.get("format")]
    assert [request.query["format"] for request in picture_requests] == [["svg"], ["png"]]
    assert picture_requests[1].query["size"] == ["32"]


def test_matching_declared_spec_and_sound_extensions_are_accepted(http_server: ScriptedServer) -> None:
    reference = replace(REFERENCE, name="example map", kind="map", spec_version=2)
    client = serve(http_server, reference, meta_values={"regions": [], "sounds": ["a", "p", "l"]})
    report = validate_assets(client, [reference], png_size=32)
    assert report.assets[0].meta is not None
    assert report.assets[0].meta.spec_version == 2
    assert report.assets[0].meta.regions == ()


@pytest.mark.parametrize(
    ("override", "message"),
    [
        ({"picture_id": 0}, "picture_id is 0"),
        ({"name": "apple"}, "metadata name is 'apple', expected 'red apple'"),
        ({"look": "early"}, "metadata look is 'early', expected 'noto'"),
        ({"kind": "map"}, "metadata kind is 'map', expected 'illustration'"),
        ({"spec_version": 1}, "spec_version is 1, expected None"),
        ({"regions": []}, "spec regions"),
        ({"sounds": ["wrong"]}, "metadata sounds"),
    ],
)
def test_every_incorrect_metadata_field_fails(
    http_server: ScriptedServer, override: dict[str, Any], message: str
) -> None:
    serve(http_server, meta_values=override)
    error = failure(http_server)
    assert error.report.failed_words == ("apple",)
    assert any(message in problem for problem in error.report.assets[0].errors)
    assert error.report.svg_results == error.report.png_results == 1


def test_malformed_metadata_is_a_failed_word_not_a_crash(http_server: ScriptedServer) -> None:
    serve(http_server, meta_values={"spec_version": "not-an-integer"})
    error = failure(http_server)
    assert error.report.failed_words == ("apple",)
    assert "metadata request failed" in error.report.assets[0].errors[0]
    assert error.report.assets[0].svg_sha256 == hashlib.sha256(SVG).hexdigest()


def test_svg_digest_mismatch_names_both_digests_and_never_compares_png_to_it(
    http_server: ScriptedServer,
) -> None:
    declared = "0" * 64
    serve(http_server, meta_values={"svg_sha256": declared})
    error = failure(http_server)
    result = error.report.assets[0]
    assert f"metadata declares {declared}" in result.errors[-1]
    assert result.png_sha256 == hashlib.sha256(PNG_32).hexdigest()
    assert result.png_dimensions == (32, 32)


def test_non_svg_bytes_fail_even_when_their_declared_digest_matches(http_server: ScriptedServer) -> None:
    not_svg = b"definitely not SVG"
    serve(http_server, svg=not_svg)
    error = failure(http_server)
    assert error.report.assets[0].errors == ("SVG bytes do not start with <svg",)


def test_svg_failure_is_kept_alongside_valid_metadata_and_png_failure(http_server: ScriptedServer) -> None:
    serve(http_server, svg_status=404, png_status=404)
    error = failure(http_server)
    result = error.report.assets[0]
    assert result.meta is not None
    assert result.meta.svg_sha256 == hashlib.sha256(SVG).hexdigest()
    assert result.svg_sha256 is result.svg_length is result.png_sha256 is result.png_length is None
    assert result.png_dimensions is None
    assert len(result.errors) == 2


def test_svg_is_still_verified_when_metadata_was_missing(http_server: ScriptedServer) -> None:
    serve(http_server, meta_status=404)
    error = failure(http_server)
    result = error.report.assets[0]
    assert result.svg_sha256 == hashlib.sha256(SVG).hexdigest()
    assert result.png_dimensions == (32, 32)
    assert len(result.errors) == 1
    assert "metadata request failed" in result.errors[0]


@pytest.mark.parametrize(
    ("png", "message"),
    [
        (b"not a png", "signature/IHDR is missing or truncated"),
        (b"not a PNG at all, so the signature is wrong", "signature/IHDR is missing or truncated"),
        (b"\x89PNG\r\n\x1a\n" + b"0" * 16, "does not start with a 13-byte IHDR"),
        (svg_to_bytes(svg_string=SVG.decode(), width=16, height=16), "PNG dimensions are (16, 16), expected (32, 32)"),
    ],
)
def test_bad_png_signature_chunk_or_declared_size_fails(http_server: ScriptedServer, png: bytes, message: str) -> None:
    serve(http_server, png=png)
    error = failure(http_server)
    assert any(message in problem for problem in error.report.assets[0].errors)
    assert error.report.assets[0].png_sha256 == hashlib.sha256(png).hexdigest()


def test_missing_asset_is_named_and_does_not_stop_the_next_word(http_server: ScriptedServer) -> None:
    missing = replace(REFERENCE, word="missing", name="missing concept", raw_ref="noto:missing-concept")
    serve(http_server, missing, meta_status=404, svg_status=404, png_status=404)
    serve(http_server)
    with pytest.raises(PilotValidationError) as caught:
        validate_assets(EtchClient(base_url=http_server.url, retries=0), [missing, REFERENCE], png_size=32)
    report = caught.value.report
    assert (report.total, report.passed, report.failed_words) == (2, 1, ("missing",))
    assert len(report.assets[0].errors) == 3
    assert report.assets[1].ok
    assert "missing [noto:missing-concept]" in report.summary


@pytest.mark.parametrize(
    ("references", "message"),
    [([], "At least one"), ([REFERENCE, REFERENCE], "unique raw ids")],
)
def test_validation_requires_nonempty_unique_references(references: list[PilotReference], message: str) -> None:
    with pytest.raises((ValueError, InventoryError), match=message):
        validate_assets(EtchClient(base_url="http://127.0.0.1:1", retries=0), references)


def test_validation_rejects_duplicate_public_names_even_with_different_raw_ids() -> None:
    with pytest.raises(InventoryError, match="unique raw ids"):
        validate_assets(
            EtchClient(base_url="http://127.0.0.1:1", retries=0),
            [REFERENCE, replace(REFERENCE, raw_ref="noto:another-apple")],
        )


@pytest.mark.parametrize(
    ("look", "size", "message"),
    [("", 32, "explicit Etch look"), ("noto", 0, "between 1 and 4096"), ("noto", 4097, "between 1 and 4096")],
)
def test_validation_bounds_are_checked_before_http(look: str, size: int, message: str) -> None:
    with pytest.raises(ValueError, match=message):
        validate_assets(EtchClient(base_url="http://127.0.0.1:1", retries=0), [REFERENCE], look=look, png_size=size)


def test_explicit_url_must_not_be_empty() -> None:
    with pytest.raises(ValueError, match="explicit Etch base URL"):
        validate_pilot_url("")


def test_all_192_pass_through_the_explicit_url_entry_point(http_server: ScriptedServer) -> None:
    references = pilot_inventory()
    for reference in references:
        serve(http_server, reference)
    report = validate_pilot_url(http_server.url, png_size=32)
    assert (report.total, report.passed, report.failed) == (192, 192, 0)
    assert (report.svg_results, report.png_results) == (192, 192)
    assert {asset.reference.word for asset in report.assets} == {reference.word for reference in references}
    assert len(http_server.requests) == 192 * 3
