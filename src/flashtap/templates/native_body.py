"""Adapter routing `rounds.generate` / `rounds.at_level` through DB-backed `RoundTemplate`s and native `Generator`s.

Preserves byte-for-byte `Round` output (including `noto:`/`lucide:` prefixes, typed displays, and enumerated option
lists for the five `verifier_check` interactive mechanics) so historical `utility@1..61` replay and release bundles
match identically with zero template definitions checked into Git.
"""

from __future__ import annotations

import atexit
import itertools
import random
import re
from collections.abc import Callable, Iterator, Mapping
from collections.abc import Generator as PyGenerator
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import asdict
from functools import cache
from typing import Any, cast

from pydantic import BaseModel, TypeAdapter
from sqlalchemy.engine import Engine
from sqlalchemy.exc import OperationalError, ProgrammingError
from strata_python.templates import (
    BuiltRound,
    RoundTemplate,
    Step,
    StepAids,
    VerificationContext,
)
from strata_python.templates import (
    content_hash as template_hash,
)
from strata_python.templates.store import StoredVersion, TemplateStore

from flashtap import distractors as dx
from flashtap import storypictures
from flashtap.mechanics import (
    ChartPicture,
    Clock,
    Drawing,
    ExperimentPicture,
    Fraction,
    GridPicture,
    LadderPicture,
    MapPicture,
    Mechanic,
    MixerPicture,
    Mode,
    Option,
    PaintMixPicture,
    PaintSwatch,
    Piece,
    Place,
    RingPicture,
    Round,
    RoundDisplay,
    SequencerPicture,
    SkillRole,
    StampPicture,
    TileGroup,
    check,
)
from flashtap.templates import helpers, nudges
from flashtap.templates.domains import clocks
from flashtap.templates.domains import timekeeping as tk
from flashtap.templates.domains.counting import word as number_word
from flashtap.templates.helpers import restore_icon_prefix
from flashtap.templates.own_wording import as_filtered
from flashtap.templates.quiet import QUIET_TILES, READ_TILES, with_names

_DRAWING_ADAPTER = TypeAdapter(Drawing)
_DISPLAY_ADAPTER = TypeAdapter(RoundDisplay)
_READ_ALOUD_DEFAULT_MODES = frozenset(
    {
        Mode.BEATS_PICTURE,
        Mode.BOOK_PARTS,
        Mode.CLUSTER_SOUNDS_PICTURE,
        Mode.LONG_OR_SHORT,
        Mode.ODD_RHYME,
        Mode.ODD_START,
        Mode.RHYME,
        Mode.SAME_OO,
        Mode.SAME_SOUND,
        Mode.SAME_START,
        Mode.SAME_TH,
        Mode.SOUNDS_PICTURE,
    }
)


_ENGINE_VAR: ContextVar[Engine | None] = ContextVar("flashtap_template_engine", default=None)
_SPECS_VAR: ContextVar[Mapping[str, RoundTemplate] | None] = ContextVar("flashtap_template_specs", default=None)

# Lightweight 1-slot cache of the default learner DB engine + loaded v1 specs keyed by URL.
_default_db: tuple[str, Engine, dict[str, RoundTemplate]] | None = None


def _dispose_default_db() -> None:
    global _default_db
    if _default_db is not None:
        _default_db[1].dispose()
        _default_db = None


atexit.register(_dispose_default_db)


def clear_template_cache() -> None:
    """Dispose cached default DB engine/specs and overlay caches (used in tests and on URL changes)."""
    _dispose_default_db()
    _prepared_spec.cache_clear()
    _cached_context.cache_clear()
    from flashtap.templates.families.overlays import clear_overlay_caches

    clear_overlay_caches()


def _default_db_slot() -> tuple[Engine, dict[str, RoundTemplate]] | None:
    global _default_db
    from strata_python.db.config import url_for

    from flashtap.learners import db as learner_db

    try:
        url = url_for(learner_db.PROJECT.app, learner_db.PROJECT.schema, default=learner_db.default_url())
    except Exception:
        return None
    if _default_db is not None and _default_db[0] == url:
        return _default_db[1], _default_db[2]
    _dispose_default_db()
    try:
        eng = learner_db.open_engine()
    except Exception:
        return None
    cache_map: dict[str, RoundTemplate] = {}
    _default_db = (url, eng, cache_map)
    return eng, cache_map


def active_db_engine() -> Engine | None:
    """Return the scoped template DB engine or the 1-slot default learner DB engine (None if unavailable)."""
    scoped = _ENGINE_VAR.get()
    if scoped is not None:
        return scoped
    slot = _default_db_slot()
    return None if slot is None else slot[0]


def has_scoped_override() -> bool:
    """True when an in-memory template or overlay `ContextVar` override is active (sweeps stay in-process)."""
    from flashtap.templates.families import overlays as ov_fam

    return (
        _SPECS_VAR.get() is not None
        or _ENGINE_VAR.get() is not None
        or ov_fam._STORY_POOL_VAR.get() is not None  # pyright: ignore[reportPrivateUsage]
        or ov_fam._LESSON_POOL_VAR.get() is not None  # pyright: ignore[reportPrivateUsage]
    )


@contextmanager
def use_template_store(engine: Engine) -> PyGenerator[None]:
    """Scope a specific SQLAlchemy `Engine` for `rounds.generate` / `rounds.at_level` / `native_template`."""
    tok = _ENGINE_VAR.set(engine)
    try:
        yield
    finally:
        _ENGINE_VAR.reset(tok)


@contextmanager
def use_engine_if_unscoped(engine_factory: Callable[[], Engine]) -> PyGenerator[None]:
    """Scope `engine_factory()` only when no template/overlay override is already active."""
    if has_scoped_override():
        yield
        return
    with use_template_store(engine_factory()):
        yield


@contextmanager
def use_template_specs(specs: Mapping[str, RoundTemplate]) -> PyGenerator[None]:
    """Scope an in-memory `template_id -> RoundTemplate` mapping (for hermetic unit tests)."""
    tok = _SPECS_VAR.set(dict(specs))
    try:
        yield
    finally:
        _SPECS_VAR.reset(tok)


def stored_version(eng: Engine, template_id: str) -> StoredVersion | None:
    """The stored version a built-in kind's round is built from. It is not the version such a round carries: that is the
    kind's own in the code (`rounds.Template.version`), and the two are counted apart."""
    from flashtap.learners import models

    try:
        store = TemplateStore(eng, models.TEMPLATES)
        row = store.get_template(template_id)
        if row is None:
            return None
        # Prefer immutable v1 for historical `utility@1..61` replay, else live_version or latest_version.
        first = store.get_version(template_id, 1)
        if first is not None:
            return first
        return store.get_version(template_id, row.live_version if row.live_version is not None else row.latest_version)
    except (OperationalError, ProgrammingError):
        return None


def _lookup_in_store(eng: Engine, template_id: str) -> RoundTemplate | None:
    stored = stored_version(eng, template_id)
    return None if stored is None else stored.spec


def native_template(mode: Mode) -> RoundTemplate | None:
    """Resolve `mode`'s `RoundTemplate` from scoped specs, scoped engine, or the default DB `TemplateStore`."""
    scoped_specs = _SPECS_VAR.get()
    if scoped_specs is not None:
        return scoped_specs.get(mode.value)
    scoped_eng = _ENGINE_VAR.get()
    if scoped_eng is not None:
        return _lookup_in_store(scoped_eng, mode.value)
    slot = _default_db_slot()
    if slot is None:
        return None
    eng, cache_map = slot
    cached = cache_map.get(mode.value)
    if cached is not None:
        return cached
    found = _lookup_in_store(eng, mode.value)
    if found is not None:
        cache_map[mode.value] = found
    return found


_native_template = native_template


def available_template_ids(engine: Engine | None = None) -> frozenset[str]:
    """Return the set of template IDs currently available in scoped specs or `TemplateStore`."""
    if engine is None:
        scoped_specs = _SPECS_VAR.get()
        if scoped_specs is not None:
            return frozenset(scoped_specs)
        eng = active_db_engine()
    else:
        eng = engine
    if eng is None:
        return frozenset()
    from flashtap.learners import models

    try:
        rows = TemplateStore(eng, models.TEMPLATES).list_templates()
    except (OperationalError, ProgrammingError):
        return frozenset()
    return frozenset(r.id for r in rows if r.status != "retired")


def load_active_runtime_templates() -> dict[str, Any]:
    """Load `RuntimeTemplate` catalog from scoped specs or active DB engine (returns `{}` when empty)."""
    from flashtap.templates.runtime import load_runtime_templates, templates_from_specs

    scoped_specs = _SPECS_VAR.get()
    if scoped_specs is not None:
        return templates_from_specs(list(scoped_specs.values()), status="live", snapshots=_cached_context().snapshots)
    eng = active_db_engine()
    if eng is None:
        return {}
    try:
        return load_runtime_templates(eng)
    except (OperationalError, ProgrammingError):
        return {}


@cache
def _cached_context() -> VerificationContext:
    from flashtap.templates.seed import build_verification_context

    return build_verification_context()


def is_native_mode(mode: Mode) -> bool:
    """True when `mode` has a `RoundTemplate` loaded in scoped specs or the database."""
    return native_template(mode) is not None


def _restore_tokens(raw: str) -> str:
    """Restore `noto:`/`lucide:` prefixes on icon tokens while preserving exact whitespace separators."""
    if not raw:
        return ""
    if any(ch.isupper() or ch == "’" for ch in raw):
        return raw
    if not re.search(r"\s", raw):
        return restore_icon_prefix(raw)
    out: list[str] = []
    for part in re.split(r"(\s+)", raw):
        if not part or part.isspace():
            out.append(part)
        elif part.startswith("❌"):
            out.append("❌" + restore_icon_prefix(part[1:]))
        else:
            out.append(restore_icon_prefix(part))
    return "".join(out)


def _restore_show(mode: Mode, built: BuiltRound) -> str:
    stim = built.stimulus
    raw = str(stim.get("show_display") or stim.get("show") or "")
    if not raw or mode is Mode.MISSING_WORD:
        return raw
    if built.pictures and raw == built.pictures[0]:
        return restore_icon_prefix(raw)
    if re.search(r"\s", raw) or raw.startswith(("map:", "diagram:", "scene:")):
        return _restore_tokens(raw)
    return raw


def show_as_kind(built: BuiltRound) -> str | None:
    """What a new template's round shows, drawn as the built-in kind its generator names in `mode` draws it; None when
    it names none."""
    kind = built.stimulus.get("mode")
    return _restore_show(Mode(kind), built) if kind in Mode._value2member_map_ else None


def _restore_option_picture(
    opt_id: str,
    opt_pic: str | None,
    opt_word: str,
    mechanic: Mechanic,
    stim: Mapping[str, Any],
    *,
    opt_clock: Clock | None,
    opt_fraction: Fraction | None,
    opt_drawing: Any = None,
) -> str:
    if opt_pic is not None:
        return restore_icon_prefix(opt_pic)
    opt_shows = cast("Mapping[str, str]", stim.get("option_shows") or {})
    if opt_id in opt_shows:
        return _restore_tokens(opt_shows[opt_id])
    opt_pics = cast("Mapping[str, str]", stim.get("option_pictures") or {})
    if opt_id in opt_pics:
        return _restore_tokens(opt_pics[opt_id])
    if opt_drawing is not None:
        return opt_word if opt_drawing.kind == "coins" else opt_id
    if opt_clock is not None:
        if opt_clock.face == "segments" and not opt_clock.hour12:
            return f"{opt_clock.hours:02d}:{opt_clock.minutes:02d}"
        return f"{opt_clock.hours}:{opt_clock.minutes:02d}"
    if opt_fraction is not None and mechanic is Mechanic.SELECT_ONE:
        fid = f"{opt_fraction.shape}_{opt_fraction.parts}_{opt_fraction.cut}_{'.'.join(map(str, opt_fraction.shaded))}"
        if opt_id == fid or opt_id == f"flat_{opt_fraction.shape}":
            return opt_id
        return opt_word
    return opt_word


def _enumerate_interactive_options(
    mode: Mode,
    mechanic: Mechanic,
    built: BuiltRound,
    data_model: BaseModel | None = None,
) -> list[Option]:
    """Reconstruct the legacy enumerated `Option` list for the five `verifier_check` mechanics."""
    stim = built.stimulus
    key = built.key
    distractors = cast("Mapping[str, str]", key.get("distractors") or {})
    answer = str(key.get("answer", built.answer or ""))
    if mechanic is Mechanic.SET_CLOCK:
        step_minutes = int(key["step"])
        th, tm = int(key["target_hours"]), int(key["target_minutes"])
        said = clocks.words(th, tm)
        out: list[Option] = []
        for hh in clocks.HOURS:
            for mm in range(0, 60, step_minutes):
                tid = f"t_{hh:02d}{mm:02d}"
                right = tid == answer
                t_words = clocks.words(hh, mm)
                out.append(
                    Option(
                        id=tid,
                        picture=f"{hh}:{mm:02d}",
                        word=t_words,
                        correct=right,
                        feedback=f"Yes! That’s {said}." if right else f"No, that’s {t_words}.",
                        distractor="" if right else str(distractors.get(tid, "")),
                        reveal=f"This is {said}." if right else "",
                    )
                )
        return out
    if mechanic is Mechanic.BUILD_CHART:
        chart = ChartPicture.model_validate(stim["chart"])
        target_counts = tuple(int(x) for x in cast("list[Any]", key["target_counts"]))
        if chart.look == "tally":
            n = target_counts[0]
            gates = n // 5 + n % 5
            named = {gates: dx.GATES_COUNTED} if gates != n else {}
            return [
                Option(
                    id=str(m),
                    picture=str(m),
                    word=f"{m} in the tally",
                    correct=m == n,
                    feedback=f"Yes! The tally shows {number_word(n)}."
                    if m == n
                    else f"No, that tally shows {number_word(m)}.",
                    distractor="" if m == n else named.get(m, dx.NEAR_NUMBER if abs(m - n) == 1 else dx.RANDOM),
                    reveal=f"The tally should show {number_word(n)}." if m == n else "",
                )
                for m in range(chart.max + 1)
            ]
        rows = len(chart.categories)
        most = chart.max
        # Chart category labels are pluralized capitalized names; singular/plural match `make_pictogram`.
        things = [
            (
                cat.label.lower().removesuffix("s") if cat.label.lower().endswith("s") else cat.label.lower(),
                cat.label.lower(),
            )
            for cat in chart.categories
        ]
        # Prefer exact singular/plural stored in `key["things"]` when present.
        if "things" in key:
            things = [(str(one), str(many)) for one, many in cast("list[list[Any]]", key["things"])]
        swaps = {c for c in itertools.permutations(target_counts) if c != target_counts}
        out = []
        for combo in itertools.product(range(most + 1), repeat=rows):
            right = combo == target_counts
            off = [abs(a - b) for a, b in zip(combo, target_counts, strict=True)]
            if right:
                why = ""
            elif combo in swaps:
                why = dx.ROWS_SWAPPED
            elif sorted(off) == [0] * (rows - 1) + [1]:
                why = dx.ONE_ROW_OFF
            else:
                why = dx.RANDOM
            oid = helpers.counts_id(combo)
            word_str = ", ".join(
                f"{cnt} {one if cnt == 1 else many}" for cnt, (one, many) in zip(combo, things, strict=True)
            )
            out.append(
                Option(
                    id=oid,
                    picture=oid,
                    word=word_str,
                    correct=right,
                    feedback="Yes! That is the pictogram." if right else "No, check each row against the numbers.",
                    distractor=why,
                    reveal="Here is the pictogram it asked for." if right else "",
                )
            )
        return out
    if mechanic is Mechanic.STAMP_GRID:
        stamps = StampPicture.model_validate(stim["stamps"])
        target_grid = cast("list[list[bool]]", key["target_grid"])
        rows, cols = stamps.rows, stamps.columns
        mirror_axis = stamps.mirror
        vertical = (
            mirror_axis == "vertical"
            if mirror_axis is not None
            else (rows == 2 and cols == 4) or (rows == 3 and cols == 4)
        )
        half_rows, half_cols = (rows, cols // 2) if vertical else (rows // 2, cols)
        free = half_rows * half_cols
        label = stamps.label
        target_rows = ["".join("#" if c else "." for c in row) for row in target_grid]
        keep_rows = [r[:half_cols] for r in stamps.start] if vertical else list(stamps.start[:half_rows])
        given_bits = [[ch == "#" for ch in r] for r in keep_rows]

        def _row_str(cells: tuple[bool, ...]) -> str:
            return "".join("#" if c else "." for c in cells)

        def _reflect_rows(half: list[tuple[bool, ...]]) -> list[str]:
            if vertical:
                return [_row_str(r + r[::-1]) for r in half]
            return [_row_str(r) for r in half] + [_row_str(r) for r in half[::-1]]

        copied = (
            [_row_str(tuple(r) + tuple(r)) for r in given_bits]
            if vertical
            else [_row_str(tuple(r)) for r in given_bits] + [_row_str(tuple(r)) for r in given_bits]
        )

        def _halves(bits: tuple[bool, ...]) -> list[tuple[bool, ...]]:
            return [bits[i * half_cols : (i + 1) * half_cols] for i in range(half_rows)]

        out = []
        for bits in itertools.product((False, True), repeat=free):
            if mirror_axis is not None:
                grid = _reflect_rows(_halves(bits))
            else:
                other = [_row_str(o) for o in _halves(bits)]
                grid = [a + b for a, b in zip(keep_rows, other, strict=True)] if vertical else [*keep_rows, *other]
            right = grid == target_rows
            off = sum(a != b for a, b in zip("".join(grid), "".join(target_rows), strict=True))
            why = (
                ""
                if right
                else dx.MIRROR_COPIED
                if grid == copied and mirror_axis is None
                else dx.ONE_CELL_OFF
                if off == (1 if mirror_axis is None else 2)
                else dx.RANDOM
            )
            count = sum(r.count("#") for r in grid)
            oid = helpers.grid_id(grid)
            out.append(
                Option(
                    id=oid,
                    picture=oid,
                    word=f"{count} {label}s" if count != 1 else f"1 {label}",
                    correct=right,
                    feedback="Yes! It is the same each side of the line."
                    if right
                    else "No, look at each side of the line.",
                    distractor=why,
                    reveal="Here is the picture that matches on both sides." if right else "",
                )
            )
        return out
    if mechanic is Mechanic.MIX_PAINTS:
        from flashtap.templates.families.experiments_paints import ColourMixData

        paint_ids = sorted(str(pid) for pid in cast("list[Any]", key["paints"]))
        pairs = list(itertools.combinations(paint_ids, 2))
        target_pair = tuple(sorted(str(x) for x in cast("list[Any]", key["target_pair"])))
        mixes = data_model.mixes if isinstance(data_model, ColourMixData) else ()
        mix_lookup = {(min(m.a, m.b), max(m.a, m.b)): m.result.label.lower() for m in mixes}
        colour = mix_lookup[(target_pair[0], target_pair[1])]
        out = []
        for a, b in pairs:
            oid = f"{a}+{b}"
            good = (a, b) == target_pair
            why = "" if good else str(distractors.get(oid, ""))
            out.append(
                Option(
                    id=oid,
                    picture=oid,
                    word=f"{a} and {b}",
                    correct=good,
                    feedback=f"Yes! Those two paints make {colour}."
                    if good
                    else "No, those two paints make another colour.",
                    distractor=why,
                    reveal=f"{a.capitalize()} and {b} make {colour}." if good else "",
                )
            )
        return out
    if mechanic is Mechanic.STEP_PATTERN:
        seq = SequencerPicture.model_validate(stim["sequencer"])
        rows, steps = len(seq.rows), seq.steps
        flat_ans = answer.replace("/", "")
        out = []
        for grid in itertools.product(map("".join, itertools.product("#.", repeat=steps)), repeat=rows):
            oid = "/".join(grid)
            right = oid == answer
            flat_oid = oid.replace("/", "")
            moved = (
                flat_oid.count("#") == flat_ans.count("#")
                and sum(x != y for x, y in zip(flat_oid, flat_ans, strict=True)) == 2
            )
            out.append(
                Option(
                    id=oid,
                    picture=oid,
                    word=oid,
                    correct=right,
                    feedback="Yes! That is the rhythm." if right else "Not yet. Listen and check each step.",
                    distractor="" if right else (dx.BEAT_MOVED if moved else dx.RANDOM),
                    reveal="Here is the rhythm to make." if right else "",
                )
            )
        return out
    del mode
    return []


def _parse_mixer(raw_mixer: Mapping[str, Any] | None, data_model: BaseModel | None = None) -> MixerPicture | None:
    if raw_mixer is None:
        return None
    if "mixes" in raw_mixer:
        return MixerPicture.model_validate(raw_mixer)
    from flashtap.templates.families.experiments_paints import ColourMixData

    paint_ids = {str(p["id"]) for p in cast("list[Mapping[str, Any]]", raw_mixer.get("paints") or [])}
    src_mixes = data_model.mixes if isinstance(data_model, ColourMixData) else ()
    mixes = [
        PaintMixPicture(a=m.a, b=m.b, result=PaintSwatch.model_validate(m.result.model_dump()))
        for m in sorted(src_mixes, key=lambda x: (x.a, x.b))
        if m.a in paint_ids and m.b in paint_ids
    ]
    return MixerPicture(
        title=str(raw_mixer.get("title", "Mix two paints")),
        paints=raw_mixer.get("paints", []),
        mixes=mixes,
    )


def _built_to_round(
    mode: Mode,
    version: int,
    content_versions: Mapping[str, int],
    choices: int,
    seed: int,
    level: int | None,
    mechanic: Mechanic,
    skills: list[SkillRole],
    built: BuiltRound,
    *,
    read_aloud: bool,
    say_on_hover: bool,
    tpl_words_shown: bool = False,
    data_model: BaseModel | None = None,
    checked: bool = True,
) -> Round:
    stim = built.stimulus
    opt_clocks = cast("Mapping[str, dict[str, Any]] | None", stim.get("option_clocks"))
    opt_drawings = cast("Mapping[str, dict[str, Any]] | None", stim.get("option_drawings"))
    opt_fractions = cast("Mapping[str, dict[str, Any]] | None", stim.get("option_fractions"))
    opt_groups = cast("Mapping[str, dict[str, Any]] | None", stim.get("option_groups"))
    opt_plates = cast("Mapping[str, list[list[str]]] | None", stim.get("option_plates"))
    captions = cast("Mapping[str, str] | None", stim.get("captions"))
    if built.options:
        options: list[Option] = []
        remap_id = mode in (Mode.PICTOGRAM_MOST, Mode.WHICH_FLOATS)
        for bo in built.options:
            oid = restore_icon_prefix(bo.id) if remap_id else bo.id
            oc = (
                Clock.model_validate(asdict(bo.clock))
                if bo.clock is not None
                else (Clock.model_validate(opt_clocks[bo.id]) if opt_clocks and bo.id in opt_clocks else None)
            )
            od = (
                _DRAWING_ADAPTER.validate_python(opt_drawings[bo.id])
                if opt_drawings and bo.id in opt_drawings
                else None
            )
            of = Fraction.model_validate(opt_fractions[bo.id]) if opt_fractions and bo.id in opt_fractions else None
            og = TileGroup.model_validate(opt_groups[bo.id]) if opt_groups and bo.id in opt_groups else None
            plates = (
                [[restore_icon_prefix(item) for item in plate] for plate in opt_plates[bo.id]]
                if opt_plates and bo.id in opt_plates
                else None
            )
            pic = _restore_option_picture(
                bo.id,
                bo.picture,
                bo.word,
                mechanic,
                stim,
                opt_clock=oc,
                opt_fraction=of,
                opt_drawing=od,
            )
            cap = captions.get(bo.id, "") if captions else ""
            if not cap and tpl_words_shown:
                cap = bo.word
            options.append(
                Option.model_construct(
                    id=oid,
                    picture=pic,
                    word=bo.word,
                    correct=bo.correct,
                    feedback=bo.feedback,
                    distractor=bo.distractor or "",
                    reveal=bo.reveal or "",
                    caption=cap,
                    clock=oc,
                    fraction=of,
                    drawing=od,
                    group=og,
                    plates=plates,
                )
            )
    elif mechanic in (
        Mechanic.SET_CLOCK,
        Mechanic.BUILD_CHART,
        Mechanic.STAMP_GRID,
        Mechanic.MIX_PAINTS,
        Mechanic.STEP_PATTERN,
    ):
        options = _enumerate_interactive_options(mode, mechanic, built, data_model)
    else:
        options = []

    piece_drawings = cast("Mapping[str, dict[str, Any]] | None", stim.get("piece_drawings"))
    piece_pictures = cast("Mapping[str, str] | None", stim.get("piece_pictures"))
    place_pictures = cast("Mapping[str, str] | None", stim.get("place_pictures"))
    pieces = [
        Piece.model_construct(
            id=pc.id,
            picture=restore_icon_prefix(pc.picture)
            if pc.picture is not None
            else (
                piece_pictures[pc.id]
                if piece_pictures and pc.id in piece_pictures
                else (pc.id if piece_drawings and pc.id in piece_drawings else pc.word)
            ),
            word=pc.word,
            caption=captions.get(pc.id, "") if captions else "",
            drawing=_DRAWING_ADAPTER.validate_python(piece_drawings[pc.id])
            if piece_drawings and pc.id in piece_drawings
            else None,
        )
        for pc in built.pieces
    ]
    places = [
        Place.model_construct(
            id=pl.id,
            picture=restore_icon_prefix(pl.picture)
            if pl.picture is not None
            else (place_pictures[pl.id] if place_pictures and pl.id in place_pictures else pl.word),
            word=pl.word,
            takes=list(pl.takes),
            holds=int(pl.holds or 0),
        )
        for pl in built.places
    ]
    raw_clock = stim.get("clock")
    raw_until = stim.get("until")
    raw_fraction = stim.get("fraction")
    raw_drawing = stim.get("drawing")
    raw_map = stim.get("map")
    raw_ring = stim.get("ring")
    raw_chart = stim.get("chart")
    raw_grid = stim.get("grid")
    raw_stamps = stim.get("stamps")
    raw_mixer = stim.get("mixer")
    raw_exp = stim.get("experiment")
    raw_ladder = stim.get("ladder")
    raw_seq = stim.get("sequencer")
    raw_display = stim.get("display")

    raw_answer = str(built.answer or "")
    if mode in (Mode.WHICH_FLOATS, Mode.PICTOGRAM_MOST):
        raw_answer = restore_icon_prefix(raw_answer)

    show = _restore_show(mode, built)
    r = Round(
        mode=mode,
        version=version,
        content=dict(content_versions),
        choices=choices,
        seed=seed,
        level=level,
        mechanic=mechanic,
        skills=[s.model_copy(update={"skill": storypictures.credited(s.skill, show)}) for s in skills],
        prompt=built.prompt,
        say=built.say or built.prompt,
        lead=list(built.lead),
        hear=built.hear,
        show=show,
        clock=Clock.model_validate(raw_clock) if raw_clock is not None else None,
        until=Clock.model_validate(raw_until) if raw_until is not None else None,
        fraction=Fraction.model_validate(raw_fraction) if raw_fraction is not None else None,
        drawing=_DRAWING_ADAPTER.validate_python(raw_drawing) if raw_drawing is not None else None,
        map=MapPicture.model_validate(raw_map) if raw_map is not None else None,
        ring=RingPicture.model_validate(raw_ring) if raw_ring is not None else None,
        chart=ChartPicture.model_validate(raw_chart) if raw_chart is not None else None,
        grid=GridPicture.model_validate(raw_grid) if raw_grid is not None else None,
        stamps=StampPicture.model_validate(raw_stamps) if raw_stamps is not None else None,
        mixer=_parse_mixer(cast("Mapping[str, Any] | None", raw_mixer), data_model),
        experiment=ExperimentPicture.model_validate(raw_exp) if raw_exp is not None else None,
        ladder=LadderPicture.model_validate(raw_ladder) if raw_ladder is not None else None,
        sequencer=SequencerPicture.model_validate(raw_seq) if raw_seq is not None else None,
        run=list(cast("list[str]", stim.get("run") or [])),
        display=(
            _DISPLAY_ADAPTER.validate_python(helpers.restore_display_prefixes(cast("dict[str, Any]", raw_display)))
            if raw_display is not None
            else None
        ),
        exposure_ms=cast("int | None", stim.get("exposure_ms")),
        peeks=int(stim.get("peeks") or 0),
        options=options,
        answer=raw_answer,
        pieces=pieces,
        places=places,
        done_feedback=built.done_feedback,
        miss=str(stim.get("miss") or ""),
        read_aloud=(read_aloud or bool(stim.get(READ_TILES))) and not stim.get(QUIET_TILES),
        say_on_hover=say_on_hover and not stim.get(QUIET_TILES),
    )
    r = with_names(r, quiet=bool(stim.get(QUIET_TILES)))
    return check(r) if checked else r


@cache
def _prepared_spec(
    mode: Mode,
    spec_hash: str,
    level: int | None,
    choices: int,
    tpl_read_aloud: bool,
    tpl_hover: bool,
    tpl_words_shown: bool,
) -> tuple[VerificationContext, Any, BaseModel, BaseModel, Any, Step, bool, bool]:
    """Cache registry lookup, validated generator data/params, and step aids keyed by `spec_hash`."""
    del spec_hash
    from flashtap.templates.registry import default_registry

    spec = native_template(mode)
    if spec is None:
        raise KeyError(
            f"Template {mode.value!r} is not loaded in the database. "
            "Run 'flashtap templates import <bundle.json>' first."
        )
    gen = default_registry().get(spec.generator.ref, spec.generator.version)
    data_model: BaseModel = gen.DataModel.model_validate(spec.generator.data)
    if level is not None:
        step = spec.steps[level]
        merged = {**spec.generator.params, **step.params}
        read_aloud = step.aids.read_aloud
        say_on_hover = step.aids.say_on_hover
    else:
        step = Step(
            label="hand",
            scaffolding="independent",
            choices=choices,
            aids=StepAids(
                read_aloud=tpl_read_aloud,
                say_on_hover=tpl_read_aloud or tpl_hover,
                hide_cue=False,
                worked_example=False,
            ),
            params={},
            traps=(),
        )
        merged = dict(spec.generator.params)
        if spec.generator.ref == "flashtap.arrangement_maths":
            merged["choices"] = choices
        elif mode in (Mode.SET_HOURS, Mode.SET_QUARTERS, Mode.SET_FIVES):
            merged["cue"] = tk.SET_DIGITS
        elif spec.generator.ref == "flashtap.clock_set":
            merged["cue"] = tk.SET_ALL
        read_aloud = tpl_read_aloud or mode in _READ_ALOUD_DEFAULT_MODES
        say_on_hover = tpl_read_aloud or tpl_hover or mode in _READ_ALOUD_DEFAULT_MODES
    params_model: BaseModel = gen.ParamsModel.model_validate(merged)
    # Preserve per-round `say_on_hover` / `read_aloud` when a generator applies `kinds.words` cues dynamically.
    if tpl_words_shown or (mode in _READ_ALOUD_DEFAULT_MODES and level is None):
        say_on_hover = True
        if level is None:
            read_aloud = True
    return _cached_context(), gen, params_model, data_model, spec.wording, step, read_aloud, say_on_hover


def build_native_round(
    mode: Mode,
    *,
    version: int,
    content_versions: Mapping[str, int],
    choices: int,
    seed: int,
    level: int | None,
    mechanic: Mechanic,
    skills: list[SkillRole],
    tpl_read_aloud: bool,
    tpl_hover: bool,
    tpl_words_shown: bool = False,
    rng: random.Random | None = None,
) -> Round:
    """Generate a `Round` straight through its DB-backed `RoundTemplate` + `Generator`."""
    spec = native_template(mode)
    if spec is None:
        raise KeyError(
            f"Template {mode.value!r} is not loaded in the database. "
            "Run 'flashtap templates import <bundle.json>' first."
        )
    ctx, gen, params_model, data_model, wording, step, read_aloud, say_on_hover = _prepared_spec(
        mode, template_hash(spec), level, choices, tpl_read_aloud, tpl_hover, tpl_words_shown
    )
    built = gen.generate(ctx, params_model, data_model, wording, step, random.Random(seed) if rng is None else rng)
    # After the round is made: a clock to set only gets its options here.
    made = _built_to_round(
        mode,
        version,
        content_versions,
        choices,
        seed,
        level,
        mechanic,
        skills,
        built,
        read_aloud=read_aloud,
        say_on_hover=say_on_hover,
        tpl_words_shown=tpl_words_shown,
        data_model=data_model,
    )
    return nudges.nudged(mode.value, made)


def every_native_round(mode: Mode) -> Iterator[Round] | None:
    """For a kind whose generator declares what fills it (`every`), one round for each filler at each step and by hand:
    everything the kind can say. None for a kind that does not declare, whose lines have to be swept."""
    from flashtap import kinds, rounds

    spec = native_template(mode)
    if spec is None:
        return None
    template = rounds.TEMPLATES[mode]
    hashed = template_hash(spec)
    words_shown = template.cue is kinds.words
    levels = (None, *range(len(spec.steps)))
    prepared = [
        _prepared_spec(mode, hashed, level, rounds.MIN_CHOICES, template.read_aloud, template.hover, words_shown)
        for level in levels
    ]
    # A template's controls (`own_wording`) work on a round after its generator, which `every` does not go through.
    # Its filters are applied below and `pictures` says nothing, but its rewordings have to be swept.
    if any(
        not hasattr(gen, "every")
        or getattr(params, "wrong_for", None)
        or (getattr(params, "use_wording", False) and not getattr(gen, "words_itself", False))
        for _, gen, params, *_ in prepared
    ):
        return None

    def made() -> Iterator[Round]:
        for level, (_, gen, params, data, wording, step, read_aloud, say_on_hover) in zip(
            levels, prepared, strict=True
        ):
            for declared in gen.every(params, wording, step):
                built = as_filtered(declared, params)
                if built is None:
                    continue
                r = _built_to_round(
                    mode,
                    template.version,
                    {},
                    rounds.MIN_CHOICES,
                    0,
                    level,
                    template.mechanic,
                    [],
                    built,
                    read_aloud=read_aloud,
                    say_on_hover=say_on_hover,
                    tpl_words_shown=words_shown,
                    data_model=data,
                    checked=False,  # all the wrong answers at once is more than a board holds
                )
                yield nudges.nudged(mode.value, r)

    return made()


def as_learners_see(
    template_id: str,
    *,
    choices: int,
    seed: int,
    level: int | None,
    skills: list[SkillRole],
    built: BuiltRound,
    mechanic: str,
) -> Round | None:
    """A template round of a built-in kind as `rounds.generate` draws it, or None for a kind with no built-in mode.

    A generator names pictures without their set (`cow`, not `noto:cow`), which a board prints as a word. The one
    conversion that puts the set back is the one learners' rounds already go through, so it is reused, not copied.
    """
    # The five widget mechanics are drawn from the stimulus by their own component, not from tiles.
    widgets = (
        Mechanic.SET_CLOCK,
        Mechanic.BUILD_CHART,
        Mechanic.STAMP_GRID,
        Mechanic.MIX_PAINTS,
        Mechanic.STEP_PATTERN,
    )
    # a mechanic only templates have (`hotspot_tap`) has no built-in drawing either
    if (
        template_id not in Mode._value2member_map_
        or mechanic not in Mechanic._value2member_map_
        or Mechanic(mechanic) in widgets
    ):
        return None
    return _built_to_round(
        Mode(template_id),
        1,
        {},
        choices,
        seed,
        level,
        Mechanic(mechanic),
        skills,
        built,
        read_aloud=False,
        say_on_hover=False,
        checked=False,  # the template was verified when it was saved; drawing it must not add a way to fail
    )
