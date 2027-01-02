"""Native template generators and builders for Charts, Dates, and Timekeeping rounds.

Migrates 15 modes across three generators:
- `flashtap.charts@1` (`select_one`, `option_match`): `tally_count`, `pictogram_most`, `pictogram_read`,
  `pictogram_count`.
- `flashtap.dates@1` (`sequence` / `arrangement_match`, `fill_missing` / `option_match`, `select_one` /
  `option_match`): `days`, `missing_day`, `tomorrow`, `months`, `missing_month`.
- `flashtap.timekeeping@1` (`select_one`, `option_match`): `clock_digits`, `later`, `how_long`, `time_facts`,
  `twenty_four`, `roman_clock`.
"""

from __future__ import annotations

import random
from collections.abc import Callable, Mapping, Sequence
from typing import Any, Literal, cast

from pydantic import BaseModel, ConfigDict, model_validator
from strata_python.exercises import Verdict, check_order
from strata_python.templates import (
    BuiltOption,
    BuiltPiece,
    BuiltPlace,
    BuiltRound,
    EmptyModel,
    Generator,
    SampleResponses,
    Step,
    TrapResponse,
    VerificationContext,
    Wording,
)

from flashtap import distractors as dx
from flashtap import rounds
from flashtap.kinds import Body
from flashtap.mechanics import (
    Clock,
    ClockFace,
    ClockNumbers,
    Mode,
    Option,
    PictogramDrawing,
    PictogramRow,
    Piece,
    Place,
    TallyDrawing,
    unsolved,
)
from flashtap.templates import helpers
from flashtap.templates.domains import charts, clocks, dates
from flashtap.templates.domains import timekeeping as tk
from flashtap.templates.domains.counting import word as number_word
from flashtap.templates.domains.structured import numeral_tiles
from flashtap.templates.registry import normalize_show, picture_or_none, strip_icon_prefix
from flashtap.templates.worded import PLACEHOLDERS, worded

ChartMode = Literal["tally_count", "pictogram_most", "pictogram_read", "pictogram_count"]
DateMode = Literal[
    "days",
    "missing_day",
    "tomorrow",
    "months",
    "missing_month",
    "first_day",
    "day_after",
    "today",
    "first_month",
    "month_after",
]
TimekeepingMode = Literal[
    "clock_digits",
    "later",
    "how_long",
    "time_facts",
    "twenty_four",
    "roman_clock",
    "clock_minutes",
    "day_parts",
    "day_order",
    "digits_for_clock",
    "read_minutes",
    "earlier",
    "how_long_digits",
    "facts_back",
    "day_doing",
    "day_first",
    "twenty_four_words",
    "roman_number",
]

_DATE_TRANSFER_BUILDERS: Mapping[str, Callable[[random.Random, int], Body]] = {
    "first_day": dates.first_day,
    "day_after": dates.day_after,
    "today": dates.today,
    "first_month": dates.first_month,
    "month_after": dates.month_after,
}
_TIMEKEEPING_EXTRA_BUILDERS: Mapping[str, Callable[[random.Random, int], Body]] = {
    "clock_minutes": tk.clock_minutes,
    "day_parts": tk.day_parts,
    "read_minutes": tk.read_minutes,
    "day_doing": tk.day_doing,
    "day_first": tk.day_first,
    "twenty_four_words": tk.twenty_four_words,
    "roman_number": tk.roman_number,
}
# The modes whose `top` narrows what is asked, for a ladder's lower steps.
_TIMEKEEPING_LADDERS: Mapping[str, Callable[[random.Random, int, int | None], Body]] = {
    "digits_for_clock": tk.digits_for_clock,
    "earlier": tk.earlier,
    "facts_back": tk.facts_back,
    "how_long_digits": tk.how_long_digits,
}
_CLOCK_NUMBERS: Mapping[int, ClockNumbers] = {
    clocks.CUE_NO_NUMBERS: "none",
    clocks.CUE_QUARTERS: "quarters",
    clocks.CUE_ALL_NUMBERS: "all",
}
_LATER_STARTS: tuple[tuple[int, ...], ...] = (
    clocks.HOUR_MINUTES[0],
    clocks.HOUR_MINUTES[1],
    clocks.QUARTER_MINUTES[1],
    clocks.FIVE_MINUTES[1],
)
_HOW_LONG_SPANS: tuple[tuple[int, ...], ...] = (
    (60, 120, 180),
    (30, 60, 90),
    (15, 30, 45),
    (5, 10, 20, 25, 35, 40, 50, 55),
)
_DECIMAL_TRAPS: Mapping[str, int] = {
    "an hour": 100,
    "a minute": 100,
    "half an hour": 50,
    "a day": 10,
}
_ROMAN_MIRROR: Mapping[int, int] = {6: 4, 9: 11, 11: 9}


def _response_option(response: Mapping[str, Any]) -> str | None:
    """Accept both `strata_python.templates.verify` (`option_id`) and Flashtap attempt (`option`) payloads."""
    raw = response.get("option_id")
    if raw is None:
        raw = response.get("option")
    return None if raw is None else str(raw)


def _option_verdict(key: Mapping[str, Any], response: Mapping[str, Any]) -> Verdict:
    chosen = _response_option(response)
    if chosen is not None and chosen == key.get("option"):
        return Verdict(True, 1.0)
    distractors = cast("Mapping[str, str]", key.get("distractors", {}))
    return Verdict(False, 0.0, reason=distractors.get(chosen or "") or None)


def _numeral_built_options(options: Sequence[Option]) -> tuple[tuple[BuiltOption, ...], dict[str, str]]:
    built = tuple(
        BuiltOption(
            id=opt.id,
            label=opt.word,
            word=opt.word,
            picture=None,
            correct=opt.correct,
            feedback=opt.feedback,
            distractor=opt.distractor or None,
            reveal=opt.reveal or None,
        )
        for opt in options
    )
    distractors = {opt.id: opt.distractor for opt in options if opt.distractor}
    return built, distractors


def _time_step(top: int | None) -> int:
    return 2 if top is None else min(top, 2)


def _time_sets(top: int | None) -> Sequence[int]:
    if top == 0:
        return clocks.HOUR_MINUTES[1]
    if top == 1:
        return clocks.QUARTER_MINUTES[1]
    return clocks.FIVE_MINUTES[1]


def _clock_built_options(
    shown: Sequence[tuple[clocks.Time, str]],
    answer: clocks.Time,
    said: str,
    *,
    face: ClockFace,
    numbers: ClockNumbers,
) -> tuple[tuple[BuiltOption, ...], dict[str, str], dict[str, dict[str, Any]]]:
    built: list[BuiltOption] = []
    distractors: dict[str, str] = {}
    option_clocks: dict[str, dict[str, Any]] = {}
    for t, why in shown:
        tid = tk.time_id(t)
        opt_said = clocks.words(tk.wrap(t[0]), t[1])
        is_right = t == answer
        if not is_right and why:
            distractors[tid] = why
        option_clocks[tid] = Clock(hours=t[0], minutes=t[1], face=face, numbers=numbers).model_dump(mode="json")
        built.append(
            BuiltOption(
                id=tid,
                label=opt_said,
                word=opt_said,
                picture=None,
                correct=is_right,
                feedback=f"Yes! That’s {said}." if is_right else f"No, that’s {opt_said}.",
                distractor=why or None,
                reveal=f"The right one was {said}." if is_right else None,
            )
        )
    return tuple(built), distractors, option_clocks


def _date_start(rng: random.Random, names: Sequence[str], top: int | None) -> int:
    return rng.randint(0, len(names) - 1 if top is None else min(top, len(names) - 1))


def _date_with(
    rng: random.Random,
    names: Sequence[str],
    answer: int,
    choices: int,
    preferred: Sequence[tuple[int, str]],
    asked: int | None = None,
) -> list[tuple[int, str]]:
    n = len(names)
    near = sorted(range(n), key=lambda i: (min((i - answer) % n, (answer - i) % n), rng.random()))
    wrong = dx.fill(
        rng,
        choices - 1,
        [*preferred, *((i, dx.NEAR_IN_ORDER) for i in near)],
        [],
        {answer} if asked is None else {answer, asked},
    )
    shown = [(answer, ""), *wrong]
    rng.shuffle(shown)
    return shown


def _date_cue_for(
    names: Sequence[str], tile_id: str, level: int | None, *, numbered: bool = True
) -> tuple[str | None, str]:
    """What a tile shows besides its name. Without `numbered` a month keeps its picture and nothing is numbered: with the
    numbers up, the gap in a run was found by counting and not by the order of the names (the owner, 2027-01-01)."""
    shown = dates.CUE_PICTURE if level is None else level
    idx = next(j for j, name in enumerate(names) if name.lower() == tile_id[2:])
    if names is dates.MONTHS and shown >= dates.CUE_PICTURE:
        return strip_icon_prefix(dates.MONTH_PICTURES[idx]), f"{idx + 1} {names[idx]}" if numbered else names[idx]
    return None, str(idx + 1) if numbered and shown >= dates.CUE_NUMBER else ""


def _body_to_option_round(mode_value: str, body: Body) -> BuiltRound:
    """Convert a `kinds.Body` with options into a `BuiltRound` matching `legacy_stimulus`."""
    show_pic = picture_or_none(body.show)
    stimulus: dict[str, Any] = {"mode": mode_value, "mechanic": "select_one"}
    if body.show:
        stimulus["show"] = normalize_show(body.show)
    if body.clock is not None:
        stimulus["clock"] = body.clock.model_dump(mode="json")
    if body.until is not None:
        stimulus["until"] = body.until.model_dump(mode="json")
    option_clocks = {o.id: o.clock.model_dump(mode="json") for o in body.options if o.clock is not None}
    if option_clocks:
        stimulus["option_clocks"] = option_clocks
    captions = {o.id: o.caption for o in body.options if o.caption}
    if captions:
        stimulus["captions"] = captions
    if body.display is not None:
        stimulus["display"] = helpers.strip_display_prefixes(body.display.model_dump(mode="json"))
    helpers.populate_option_media(
        stimulus,
        body.options,
        picture_or_none,
        exclude_id=False,
        exclude_clock=True,
    )
    options = tuple(
        BuiltOption(
            id=o.id,
            label=o.word,
            word=o.word,
            picture=picture_or_none(o.picture),
            correct=o.correct,
            feedback=o.feedback,
            distractor=o.distractor or None,
            reveal=o.reveal or None,
        )
        for o in body.options
    )
    distractors = {o.id: o.distractor for o in body.options if o.distractor}
    return BuiltRound(
        prompt=body.prompt,
        say=body.say or body.prompt,
        lead=tuple(body.lead),
        hear=body.hear,
        pictures=(show_pic,) if show_pic is not None else (),
        options=options,
        answer=body.answer,
        key={"kind": "option", "option": body.answer, "distractors": distractors},
        stimulus=stimulus,
    )


def _check_sequence(key: Mapping[str, Any], response: Mapping[str, Any]) -> Verdict:
    expected = [str(item) for item in cast("list[Any]", key["expected_order"])]
    raw_order = response.get("order")
    if isinstance(raw_order, (list, tuple)):
        placed = [str(item) for item in cast("list[Any] | tuple[Any, ...]", raw_order)]
        return check_order(placed, expected)
    raw_placement = response.get("placement")
    if not isinstance(raw_placement, Mapping):
        return Verdict(False, 0.0, reason="missing_placement")
    placement = {str(k): str(v) for k, v in cast("Mapping[Any, Any]", raw_placement).items()}
    places_raw = cast("list[dict[str, Any]]", key["places"])
    place_ids = [str(plc["id"]) for plc in places_raw]
    piece_ids = set(cast("list[str]", key["piece_ids"]))
    if not set(placement) <= piece_ids or not set(placement.values()) <= set(place_ids):
        return Verdict(False, 0.0, reason="unknown_piece_or_place")
    by_place: dict[str, list[str]] = {pid: [] for pid in place_ids}
    for pc_id, plc_id in placement.items():
        by_place[plc_id].append(pc_id)
    if any(len(by_place[str(plc["id"])]) != int(plc["holds"]) for plc in places_raw):
        reason = "missing" if len(placement) < len(places_raw) else "wrong_place"
        return Verdict(False, 0.0, reason=reason)
    placed = [by_place[pid][0] for pid in place_ids]
    return check_order(placed, expected)


def _sample_responses_for_key(key: Mapping[str, Any]) -> SampleResponses:
    if key.get("kind") != "sequence":
        answer = str(key["option"])
        return SampleResponses(valid=({"option_id": answer},), invalid=({"option_id": "__invalid__"},))
    places_raw = cast("list[dict[str, Any]]", key["places"])
    placement = {str(plc["takes"][0]): str(plc["id"]) for plc in places_raw}
    expected = [str(item) for item in cast("list[Any]", key["expected_order"])]
    reversed_order = list(reversed(expected))
    traps = [TrapResponse(response={"order": reversed_order}, misconception="reversed")]
    if len(expected) > 2:  # two swapped are two reversed
        swapped_order = [expected[1], expected[0], *expected[2:]]
        traps.append(TrapResponse(response={"order": swapped_order}, misconception="adjacent_swap"))
    return SampleResponses(
        valid=({"placement": placement}, {"order": expected}),
        invalid=({"placement": {}}, {"order": reversed_order}),
        traps=tuple(traps),
    )


# ---------------------------------------------------------------------------- Charts


class ChartsParams(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    mode: ChartMode
    top: int | None = None


class ChartsGenerator:
    """Native generator for tally counting and pictogram reading rounds."""

    ref = "flashtap.charts"
    version = 1

    @property
    def ParamsModel(self) -> type[BaseModel]:
        return ChartsParams

    @property
    def DataModel(self) -> type[BaseModel]:
        return EmptyModel

    @property
    def ExtensionsModel(self) -> type[BaseModel]:
        return EmptyModel

    @property
    def allowed_mechanics(self) -> frozenset[str]:
        return frozenset({"select_one"})

    @property
    def allowed_scoring(self) -> frozenset[str]:
        return frozenset({"option_match"})

    def placeholders(self, params: BaseModel, data: BaseModel) -> frozenset[str]:
        del params, data
        return frozenset()

    def generate(
        self,
        ctx: VerificationContext,
        params: BaseModel,
        data: BaseModel,
        wording: Wording,
        step: Step,
        rng: random.Random,
    ) -> BuiltRound:
        del ctx, data, wording
        p = cast("ChartsParams", params)
        choices = step.choices or rounds.MIN_CHOICES

        if p.mode == "tally_count":
            high = charts.TALLY_TO_30 if p.top is None else p.top
            n = rng.randint(1, high)
            gates = n // 5 + n % 5
            raw_opts = numeral_tiles(
                n,
                1,
                high + 1,
                choices,
                rng,
                f"The tally shows {number_word(n)}.",
                [(gates, dx.GATES_COUNTED)],
                wrong="No, count again.",
            )
            opts, distractors = _numeral_built_options(raw_opts)
            drawing = TallyDrawing(count=n)
            prompt = "How many does the tally show?"
            return BuiltRound(
                prompt=prompt,
                say="How many does the tally show? Count the fives, then the rest.",
                options=opts,
                answer=str(n),
                key={"kind": "option", "option": str(n), "distractors": distractors},
                stimulus={
                    "mode": p.mode,
                    "mechanic": "select_one",
                    "drawing": drawing.model_dump(mode="json"),
                },
            )

        if p.mode == "pictogram_most":
            rows = max(2, min(choices, charts.MOST))
            ask = rng.choice((charts.ASK_MOST, charts.ASK_EITHER)) if p.top is None else p.top
            fewest = ask == charts.ASK_EITHER and rng.random() < 0.5
            picked = charts.things(rng, rows)
            values = rng.sample(range(1, charts.PICTURES_AT_MOST + 1), rows)
            ranked = sorted(zip(values, picked, strict=True), key=lambda vt: vt[0], reverse=not fewest)
            answer_item = ranked[0][1]
            opposite_item = ranked[-1][1]
            asked = "fewest" if fewest else "most"
            raw_items: list[tuple[BuiltOption, str]] = []
            for _, item in ranked:
                item_id = strip_icon_prefix(item.id)
                label = item.title_plural.capitalize()
                subj = f"The {item.title_plural.lower()} row"
                is_right = item.id == answer_item.id
                why = "" if is_right else (dx.OTHER_END if item.id == opposite_item.id else dx.OTHER_ROW)
                raw_items.append(
                    (
                        BuiltOption(
                            id=item_id,
                            label=label,
                            word=label,
                            picture=item_id,
                            correct=is_right,
                            feedback=f"Yes! {subj} has the {asked}." if is_right else f"No, {subj} does not.",
                            distractor=why or None,
                            reveal=f"{subj} had the {asked}." if is_right else None,
                        ),
                        why,
                    )
                )
            rng.shuffle(raw_items)
            opts = tuple(bo for bo, _ in raw_items)
            distractors = {bo.id: why for bo, why in raw_items if why}
            drawing = PictogramDrawing(
                rows=[
                    PictogramRow(label=item.title_plural.capitalize(), value=v)
                    for v, item in zip(values, picked, strict=True)
                ]
            )
            answer_id = strip_icon_prefix(answer_item.id)
            return BuiltRound(
                prompt=f"Which has the {asked}?",
                say=f"Look at the pictures in each row. Which has the {asked}?",
                options=opts,
                answer=answer_id,
                key={"kind": "option", "option": answer_id, "distractors": distractors},
                stimulus={
                    "mode": p.mode,
                    "mechanic": "select_one",
                    "drawing": drawing.model_dump(mode="json"),
                },
            )

        if p.mode == "pictogram_read":
            each = rng.choice((1, 2, 5, 10)) if p.top is None else p.top // charts.PICTURES_AT_MOST
            rows = rng.randint(2, 4)
            picked = charts.things(rng, rows)
            pics = rng.sample(range(1, charts.PICTURES_AT_MOST + 1), rows)
            asked_idx = rng.randrange(rows)
            n = pics[asked_idx] * each
            key_text = f" Each picture stands for {number_word(each)}." if each > 1 else ""
            many = picked[asked_idx].title_plural
            slips = [(pics[asked_idx], dx.PICTURES_COUNTED)] if each > 1 else []
            raw_opts = numeral_tiles(
                n,
                each,
                charts.PICTURES_AT_MOST * each,
                choices,
                rng,
                f"There are {number_word(n)}.",
                [],
                step=each,
                anywhere=slips,
                wrong="No, count the pictures again.",
            )
            opts, distractors = _numeral_built_options(raw_opts)
            drawing = PictogramDrawing(
                rows=[
                    PictogramRow(label=item.title_plural.capitalize(), value=k * each)
                    for item, k in zip(picked, pics, strict=True)
                ],
                each=each,
            )
            prompt = f"How many {many}?{key_text}"
            return BuiltRound(
                prompt=prompt,
                say=prompt,
                options=opts,
                answer=str(n),
                key={"kind": "option", "option": str(n), "distractors": distractors},
                stimulus={
                    "mode": p.mode,
                    "mechanic": "select_one",
                    "drawing": drawing.model_dump(mode="json"),
                },
            )

        # pictogram_count
        rows = rng.randint(2, 4)
        picked = charts.things(rng, rows)
        values = rng.sample(range(1, charts.PICTURES_AT_MOST + 1), rows)
        asked_idx = rng.randrange(rows)
        n = values[asked_idx]
        many = picked[asked_idx].title_plural
        raw_opts = numeral_tiles(
            n,
            1,
            charts.PICTURES_AT_MOST,
            choices,
            rng,
            f"There are {number_word(n)} {many}.",
            wrong="No, count the pictures again.",
        )
        opts, distractors = _numeral_built_options(raw_opts)
        drawing = PictogramDrawing(
            rows=[
                PictogramRow(label=item.title_plural.capitalize(), value=v)
                for item, v in zip(picked, values, strict=True)
            ]
        )
        prompt = f"How many {many} are there?"
        return BuiltRound(
            prompt=prompt,
            say=prompt,
            options=opts,
            answer=str(n),
            key={"kind": "option", "option": str(n), "distractors": distractors},
            stimulus={
                "mode": p.mode,
                "mechanic": "select_one",
                "drawing": drawing.model_dump(mode="json"),
            },
        )

    def check(self, key: Mapping[str, Any], response: Mapping[str, Any]) -> Verdict:
        return _option_verdict(key, response)


# ---------------------------------------------------------------------------- Dates


class DatesParams(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    mode: DateMode
    top: int | None = None
    cue: int | None = None
    outside: bool = False
    """Missing day or month: every wrong tile is a name not already printed in the run."""

    @model_validator(mode="after")
    def _outside_fits(self) -> DatesParams:
        if self.outside and self.mode not in ("missing_day", "missing_month"):
            raise ValueError("outside needs mode 'missing_day' or 'missing_month'")
        return self


class DatesGenerator:
    """Native generator for days of the week and months of the year rounds."""

    ref = "flashtap.dates"
    version = 1

    @property
    def ParamsModel(self) -> type[BaseModel]:
        return DatesParams

    @property
    def DataModel(self) -> type[BaseModel]:
        return EmptyModel

    @property
    def ExtensionsModel(self) -> type[BaseModel]:
        return EmptyModel

    @property
    def allowed_mechanics(self) -> frozenset[str]:
        return frozenset({"sequence", "fill_missing", "select_one"})

    @property
    def allowed_scoring(self) -> frozenset[str]:
        return frozenset({"arrangement_match", "option_match"})

    def placeholders(self, params: BaseModel, data: BaseModel) -> frozenset[str]:
        del params, data
        return frozenset()

    def generate(
        self,
        ctx: VerificationContext,
        params: BaseModel,
        data: BaseModel,
        wording: Wording,
        step: Step,
        rng: random.Random,
    ) -> BuiltRound:
        del ctx, data, wording
        p = cast("DatesParams", params)
        choices = step.choices or rounds.MIN_CHOICES

        if p.mode in _DATE_TRANSFER_BUILDERS:
            return _body_to_option_round(p.mode, _DATE_TRANSFER_BUILDERS[p.mode](rng, choices))

        if p.mode in ("days", "months"):
            names = dates.DAYS if p.mode == "days" else dates.MONTHS
            prefix = "d" if names is dates.DAYS else "m"
            most = dates.ORDER_MOST_DAYS if names is dates.DAYS else dates.ORDER_MOST_MONTHS
            k = max(2, min(most, choices))
            start = _date_start(rng, names, p.top)
            run = [(start + i) % len(names) for i in range(k)]
            raw_pieces = [Piece(id=f"{prefix}_{names[i].lower()}", picture=names[i], word=names[i]) for i in run]
            rng.shuffle(raw_pieces)
            raw_places = [
                Place(id=ordinal, picture="", word=ordinal, takes=[f"{prefix}_{names[i].lower()}"], holds=1)
                for ordinal, i in zip(dates.ORDINALS, run, strict=False)
            ]
            # Two cards too, though they are then always the other way round: no pile starts in its answer's order (the
            # owner, `mechanics.looks_solved`), and two are only a first look at what ordering is.
            ordered_pieces = unsolved(rng, raw_pieces, raw_places)
            level = dates.CUE_NONE if start + k > len(names) else p.cue
            built_pieces: list[BuiltPiece] = []
            captions: dict[str, str] = {}
            for pc in ordered_pieces:
                pic, caption = _date_cue_for(names, pc.id, level)
                if caption:
                    captions[pc.id] = caption
                built_pieces.append(BuiltPiece(id=pc.id, label=pc.word, word=pc.word, picture=pic))
            built_places = tuple(
                BuiltPlace(
                    id=plc.id,
                    label=plc.word,
                    word=plc.word,
                    picture=None,
                    takes=tuple(plc.takes),
                    holds=plc.holds,
                )
                for plc in raw_places
            )
            what = "days" if names is dates.DAYS else "months"
            listed = f"{', '.join(names[i] for i in run[:-1])} and {names[run[-1]]}"
            prompt = f"Put the {what} in order, starting with {names[start]}."
            stimulus: dict[str, Any] = {
                "mode": p.mode,
                "mechanic": "sequence",
                "place_pictures": {plc.id: plc.picture for plc in raw_places},
            }
            if captions:
                stimulus["captions"] = captions
            expected_order = [plc.takes[0] for plc in raw_places]
            return BuiltRound(
                prompt=prompt,
                say=prompt,
                pieces=tuple(built_pieces),
                places=built_places,
                done_feedback=f"Yes! {listed}.",
                key={
                    "kind": "sequence",
                    "expected_order": expected_order,
                    "places": [{"id": plc.id, "takes": list(plc.takes), "holds": plc.holds} for plc in raw_places],
                    "piece_ids": [pc.id for pc in ordered_pieces],
                },
                stimulus=stimulus,
            )

        if p.mode in ("missing_day", "missing_month"):
            names = dates.DAYS if p.mode == "missing_day" else dates.MONTHS
            prefix = "d" if names is dates.DAYS else "m"
            n = len(names)
            start = _date_start(rng, names, p.top)
            run = [(start + i) % n for i in range(dates.RUN)]
            gap = rng.randrange(dates.RUN)
            answer = run[gap]
            sides = [(i, dx.NEAR_IN_ORDER) for i in ((answer - 1) % n, (answer + 1) % n)]
            rng.shuffle(sides)
            parts = ["?" if j == gap else names[i] for j, i in enumerate(run)]
            if p.outside:
                # A name printed in the run can be ruled out without knowing the order, so none of them is offered.
                sides = [side for side in sides if side[0] not in run]
                others = [i for i in range(n) if i not in run and i not in {s[0] for s in sides}]
                wrong = [*sides, *((i, dx.RANDOM) for i in rng.sample(others, len(others)))][: choices - 1]
                if len(wrong) < choices - 1:  # a week has only three days outside a run of four
                    raise ValueError(
                        f"dates: {p.mode} with outside has {len(wrong)} wrong names; use {len(wrong) + 1} choices or fewer"
                    )
                shown = [(answer, ""), *wrong]
                rng.shuffle(shown)
            else:
                shown = _date_with(rng, names, answer, choices, sides)
            word_noun = "day" if names is dates.DAYS else "month"
            success = f"Yes! {names[answer]} is missing."
            level = dates.CUE_NONE if start + dates.RUN > n else p.cue
            prompt = f"Which {word_noun} is missing?"
            built_opts, distractors, captions = self._build_options(
                names, prefix, shown, answer, success, level, prompt, numbered=False
            )
            stimulus = {
                "mode": p.mode,
                "mechanic": "fill_missing",
                "show": ", ".join(parts),
                "run": parts,
            }
            if captions:
                stimulus["captions"] = captions
            answer_id = f"{prefix}_{names[answer].lower()}"
            return BuiltRound(
                prompt=prompt,
                say=prompt,
                options=built_opts,
                answer=answer_id,
                key={"kind": "option", "option": answer_id, "distractors": distractors},
                stimulus=stimulus,
            )

        # tomorrow
        n = len(dates.DAYS)
        today = rng.randrange(n)
        after = p.top == dates.TOMORROW_ONLY or rng.random() < 0.5
        answer = (today + (1 if after else -1)) % n
        other = (today + (-1 if after else 1)) % n
        shown = _date_with(rng, dates.DAYS, answer, choices, [(other, dx.OTHER_SIDE)], today)
        if after:
            prompt = f"Pretend today is {dates.DAYS[today]}. What day is tomorrow?"
            success = f"Yes! Tomorrow would be {dates.DAYS[answer]}."
        else:
            prompt = f"Pretend today is {dates.DAYS[today]}. What day was yesterday?"
            success = f"Yes! Yesterday would be {dates.DAYS[answer]}."
        # Sunday to Monday goes 7 to 1, so a number under the tile would point the other way from "tomorrow".
        wraps = today == (n - 1 if after else 0)
        level = dates.CUE_NONE if wraps else p.cue
        built_opts, distractors, captions = self._build_options(dates.DAYS, "d", shown, answer, success, level, prompt)
        stimulus = {
            "mode": p.mode,
            "mechanic": "select_one",
            "show": dates.DAYS[today],
        }
        if captions:
            stimulus["captions"] = captions
        answer_id = f"d_{dates.DAYS[answer].lower()}"
        return BuiltRound(
            prompt=prompt,
            say=prompt,
            options=built_opts,
            answer=answer_id,
            key={"kind": "option", "option": answer_id, "distractors": distractors},
            stimulus=stimulus,
        )

    def _build_options(
        self,
        names: Sequence[str],
        prefix: str,
        shown: Sequence[tuple[int, str]],
        answer: int,
        success: str,
        cue_level: int | None,
        question: str,
        *,
        numbered: bool = True,
    ) -> tuple[tuple[BuiltOption, ...], dict[str, str], dict[str, str]]:
        built_opts: list[BuiltOption] = []
        distractors: dict[str, str] = {}
        captions: dict[str, str] = {}
        for idx, why in shown:
            opt_id = f"{prefix}_{names[idx].lower()}"
            pic, caption = _date_cue_for(names, opt_id, cue_level, numbered=numbered)
            if caption:
                captions[opt_id] = caption
            is_right = idx == answer
            if not is_right and why:
                distractors[opt_id] = why
            built_opts.append(
                BuiltOption(
                    id=opt_id,
                    label=names[idx],
                    word=names[idx],
                    picture=pic,
                    correct=is_right,
                    feedback=success if is_right else dates.wrong_line(names, idx, answer, question),
                    distractor=why or None,
                    reveal=f"The right one was {names[idx]}." if is_right else None,
                )
            )
        return tuple(built_opts), distractors, captions

    def check(self, key: Mapping[str, Any], response: Mapping[str, Any]) -> Verdict:
        if key.get("kind") != "sequence":
            return _option_verdict(key, response)
        return _check_sequence(key, response)

    def sample_responses(self, built: BuiltRound, key: Mapping[str, Any]) -> SampleResponses:
        del built
        return _sample_responses_for_key(key)


# ---------------------------------------------------------------------------- Timekeeping


def _back_from_twenty_four(
    rng: random.Random, p: TimekeepingParams, answer: tuple[int, int], choices: int
) -> BuiltRound:
    """A 24-hour time shown, and which a.m. or p.m. time it is. The wrong ones are the other half of the day, the hour
    read with its ten dropped (20:00 as 10 pm), then an hour either side."""
    h, m = answer
    dropped = [((h - 10) % 12 + 12, m)] if h >= 13 else []
    preferred: list[tuple[tuple[int, int], str]] = [
        (((h + 12) % 24, m), dx.KEPT_TWELVE),
        *((t, dx.NEAR_HOUR) for t in dropped),
        (((h + 1) % 24, m), dx.NEAR_HOUR),
        (((h - 1) % 24, m), dx.NEAR_HOUR),
    ]
    if choices == 2:
        rng.shuffle(preferred)
    pool = [(hh, mm) for hh in range(24) for mm in clocks.FIVE_MINUTES[1]]
    shown = [(answer, ""), *dx.fill(rng, choices - 1, preferred, pool, {answer})]
    rng.shuffle(shown)
    given = tk.digits(*answer, hour12=False)
    right = tk.digits(*answer, period=True)
    options: list[BuiltOption] = []
    for t, why in shown:
        written = tk.digits(*t, period=True)
        is_right = t == answer
        options.append(
            BuiltOption(
                id=f"h_{t[0]:02d}{t[1]:02d}",
                label=written,
                word=written,
                picture=None,
                correct=is_right,
                feedback=f"Yes! {given} is {right}."
                if is_right
                else f"No, {written} is {tk.digits(*t, hour12=False)}.",
                distractor=why or None,
                reveal=f"{given} is {right}." if is_right else None,
            )
        )
    answer_id = f"h_{h:02d}{m:02d}"
    prompt = f"Which time is {given}?"
    return BuiltRound(
        prompt=prompt,
        say=prompt,
        options=tuple(options),
        answer=answer_id,
        key={
            "kind": "option",
            "option": answer_id,
            "distractors": {o.id: o.distractor for o in options if o.distractor},
        },
        stimulus={
            "mode": p.mode,
            "mechanic": "select_one",
            "clock": Clock(hours=h, minutes=m, face="segments", hour12=False).model_dump(mode="json"),
        },
    )


class TimekeepingParams(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    mode: TimekeepingMode
    top: int | None = None
    cue: int | None = None
    back: bool = False  # `twenty_four` the other way: a 24-hour time shown, its a.m. or p.m. time picked
    am_pm: bool = False  # `twenty_four_words`: tiles say a.m., p.m., noon and midnight, not the part of the day

    @model_validator(mode="after")
    def _am_pm_fits(self) -> TimekeepingParams:
        if self.am_pm and self.mode != "twenty_four_words":
            raise ValueError("am_pm needs mode 'twenty_four_words'")
        return self


class TimekeepingGenerator:
    """Native generator for digital clocks, elapsed time, time facts, 24-hour clocks, and Roman dials."""

    words_itself = True  # `generate` applies the template's wording; `OwnWording` must not again

    ref = "flashtap.timekeeping"
    version = 1

    @property
    def ParamsModel(self) -> type[BaseModel]:
        return TimekeepingParams

    @property
    def DataModel(self) -> type[BaseModel]:
        return EmptyModel

    @property
    def ExtensionsModel(self) -> type[BaseModel]:
        return EmptyModel

    @property
    def allowed_mechanics(self) -> frozenset[str]:
        return frozenset({"select_one", "sequence"})

    @property
    def allowed_scoring(self) -> frozenset[str]:
        return frozenset({"option_match", "arrangement_match"})

    def expected_cardinality(self, params: BaseModel, data: BaseModel, step: Step) -> int | None:
        del data
        p = cast("TimekeepingParams", params)
        if p.mode == "day_parts":
            return 3 if (step.choices or rounds.MIN_CHOICES) >= 4 else 2
        return None

    def placeholders(self, params: BaseModel, data: BaseModel) -> frozenset[str]:
        del params, data
        return PLACEHOLDERS

    def generate(
        self,
        ctx: VerificationContext,
        params: BaseModel,
        data: BaseModel,
        wording: Wording,
        step: Step,
        rng: random.Random,
    ) -> BuiltRound:
        del ctx, data
        return worded(self._round(params, step, rng), wording)

    def _round(self, params: BaseModel, step: Step, rng: random.Random) -> BuiltRound:
        p = cast("TimekeepingParams", params)
        choices = step.choices or rounds.MIN_CHOICES

        if p.mode in _TIMEKEEPING_EXTRA_BUILDERS or p.mode in _TIMEKEEPING_LADDERS:
            if p.mode == "twenty_four_words":
                body = tk.twenty_four_words(rng, choices, p.am_pm)
            elif p.mode in _TIMEKEEPING_LADDERS:
                body = _TIMEKEEPING_LADDERS[p.mode](rng, choices, p.top)
            else:
                body = _TIMEKEEPING_EXTRA_BUILDERS[p.mode](rng, choices)
            if p.mode == "clock_minutes":
                body = clocks.cue(body, p.cue)
            return _body_to_option_round(p.mode, body)

        if p.mode == "day_order":
            body = tk.day_order(rng, choices)
            ordered_pieces = unsolved(rng, body.pieces, body.places)
            captions = {pc.id: pc.caption for pc in ordered_pieces if pc.caption}
            # Preserve Unicode event glyphs (e.g. breakfast/lunch/sleep) that are not Etch asset IDs,
            # while keeping prefixed asset IDs (`noto:alarm-clock`, `map:...`) in `BuiltPiece.picture`.
            piece_pictures = {
                pc.id: normalize_show(pc.picture)
                for pc in ordered_pieces
                if pc.picture and picture_or_none(pc.picture) is None
            }
            stimulus: dict[str, Any] = {
                "mode": p.mode,
                "mechanic": "sequence",
                "captions": captions,
                "place_pictures": {plc.id: plc.picture for plc in body.places},
            }
            if piece_pictures:
                stimulus["piece_pictures"] = piece_pictures
            expected_order = [plc.takes[0] for plc in body.places]
            return BuiltRound(
                prompt=body.prompt,
                say=body.say or body.prompt,
                pieces=tuple(
                    BuiltPiece(id=pc.id, label=pc.word, word=pc.word, picture=picture_or_none(pc.picture))
                    for pc in ordered_pieces
                ),
                places=tuple(
                    BuiltPlace(
                        id=plc.id,
                        label=plc.word,
                        word=plc.word,
                        picture=None,
                        takes=tuple(plc.takes),
                        holds=plc.holds,
                    )
                    for plc in body.places
                ),
                done_feedback=body.done_feedback,
                key={
                    "kind": "sequence",
                    "expected_order": expected_order,
                    "places": [{"id": plc.id, "takes": list(plc.takes), "holds": plc.holds} for plc in body.places],
                    "piece_ids": [pc.id for pc in ordered_pieces],
                },
                stimulus=stimulus,
            )

        if p.mode == "clock_digits":
            minutes = _time_sets(p.top)
            answer: clocks.Time = (rng.choice(clocks.HOURS), rng.choice(clocks.new_minutes(_time_step(p.top))))
            shown = [(answer, ""), *clocks.wrong_times(rng, answer, choices, minutes, own_minutes=True)]
            rng.shuffle(shown)
            numbers = _CLOCK_NUMBERS[clocks.CUE_ALL_NUMBERS if p.cue is None else p.cue]
            stim_clock = Clock(hours=answer[0], minutes=answer[1], face="segments", numbers=numbers)
            opts, distractors, option_clocks = _clock_built_options(
                shown, answer, clocks.words(*answer), face="teaching", numbers=numbers
            )
            prompt = "Which clock shows the same time?"
            answer_id = tk.time_id(answer)
            return BuiltRound(
                prompt=prompt,
                say=prompt,
                options=opts,
                answer=answer_id,
                key={"kind": "option", "option": answer_id, "distractors": distractors},
                stimulus={
                    "mode": p.mode,
                    "mechanic": "select_one",
                    "clock": stim_clock.model_dump(mode="json"),
                    "option_clocks": option_clocks,
                },
            )

        if p.mode == "later":
            level = len(tk.SPANS) - 1 if p.top is None else p.top
            span = rng.choice(tk.SPANS[level])
            start: clocks.Time = (rng.choice(clocks.HOURS), rng.choice(_LATER_STARTS[level]))
            answer = tk.add(start, span.minutes)
            other = tk.add(start, -span.minutes)
            h, m = answer
            preferred: list[tuple[clocks.Time, str]] = [
                (other, dx.OTHER_SIDE),
                (start, dx.GIVEN),
                ((tk.wrap(h + 1), m), dx.NEAR_HOUR),
                ((tk.wrap(h - 1), m), dx.NEAR_HOUR),
                (tk.add(answer, 5), dx.NEAR_MINUTES),
                (tk.add(answer, -5), dx.NEAR_MINUTES),
            ]
            pool = [(hh, mm) for hh in clocks.HOURS for mm in clocks.FIVE_MINUTES[1]]
            shown = [(answer, ""), *dx.fill(rng, choices - 1, preferred, pool, {answer})]
            rng.shuffle(shown)
            stim_clock = Clock(hours=start[0], minutes=start[1])
            opts, distractors, option_clocks = _clock_built_options(
                shown, answer, clocks.words(*answer), face="teaching", numbers="all"
            )
            prompt = f"It is {clocks.words(*start)}. What time will it be in {span.said}?"
            answer_id = tk.time_id(answer)
            return BuiltRound(
                prompt=prompt,
                say=prompt,
                options=opts,
                answer=answer_id,
                key={"kind": "option", "option": answer_id, "distractors": distractors},
                stimulus={
                    "mode": p.mode,
                    "mechanic": "select_one",
                    "clock": stim_clock.model_dump(mode="json"),
                    "option_clocks": option_clocks,
                },
            )

        if p.mode == "how_long":
            level = len(_HOW_LONG_SPANS) - 1 if p.top is None else p.top
            span_mins = rng.choice(_HOW_LONG_SPANS[level])
            start_mins = _LATER_STARTS[min(level, 2)] if level < 3 else (0, 15, 30, 45)
            start = (rng.choice(clocks.HOURS), rng.choice(start_mins))
            end = tk.add(start, span_mins)
            read_end = end[1] if end[1] else end[0] * 60
            ordered = sorted(tk.DURATIONS)
            idx = ordered.index(span_mins)
            near = [ordered[j] for j in (idx - 1, idx + 1) if 0 <= j < len(ordered)]
            rng.shuffle(near)
            dur_preferred: list[tuple[int, str]] = [
                *([(read_end, dx.END_TIME)] if read_end in tk.DURATIONS and read_end != span_mins else []),
                *((n, dx.NEAR_NUMBER) for n in near),
            ]
            shown_mins = [(span_mins, ""), *dx.fill(rng, choices - 1, dur_preferred, ordered, {span_mins})]
            rng.shuffle(shown_mins)
            said = tk.duration_said(span_mins)
            built_opts: list[BuiltOption] = []
            distractors = {}
            for n, why in shown_mins:
                opt_id = f"d_{n}"
                opt_word = tk.duration_said(n)
                is_right = n == span_mins
                if not is_right and why:
                    distractors[opt_id] = why
                built_opts.append(
                    BuiltOption(
                        id=opt_id,
                        label=opt_word,
                        word=opt_word,
                        picture=None,
                        correct=is_right,
                        feedback=f"Yes! It’s {said}." if is_right else f"No, that’s {opt_word}.",
                        distractor=why or None,
                        reveal=f"It was {said}." if is_right else None,
                    )
                )
            stim_clock = Clock(hours=start[0], minutes=start[1], face="teaching")
            stim_until = Clock(hours=end[0], minutes=end[1], face="teaching")
            prompt = f"How long is it from {clocks.words(*start)} to {clocks.words(*end)}?"
            answer_id = f"d_{span_mins}"
            return BuiltRound(
                prompt=prompt,
                say=prompt,
                options=tuple(built_opts),
                answer=answer_id,
                key={"kind": "option", "option": answer_id, "distractors": distractors},
                stimulus={
                    "mode": p.mode,
                    "mechanic": "select_one",
                    "clock": stim_clock.model_dump(mode="json"),
                    "until": stim_until.model_dump(mode="json"),
                },
            )

        if p.mode == "time_facts":
            level = 3 if p.top is None else p.top
            fact = rng.choice([f for f in tk.FACTS if f.level <= level])
            others = sorted({f.many for f in tk.FACTS if f.many != fact.many})
            fact_preferred: list[tuple[int, str]] = [
                *([(_DECIMAL_TRAPS[fact.whole], dx.DECIMAL)] if fact.whole in _DECIMAL_TRAPS else []),
                *((n, dx.SAME_CATEGORY) for n in rng.sample(others, len(others))),
            ]
            fact_pool = [n for n in range(2, 101) if n != fact.many]
            shown_nums = [(fact.many, ""), *dx.fill(rng, choices - 1, fact_preferred, fact_pool, {fact.many})]
            rng.shuffle(shown_nums)
            said = f"There are {fact.many} {fact.of} in {fact.whole}."
            built_opts = []
            distractors = {}
            for n, why in shown_nums:
                opt_id = f"n_{n}"
                is_right = n == fact.many
                if not is_right and why:
                    distractors[opt_id] = why
                built_opts.append(
                    BuiltOption(
                        id=opt_id,
                        label=str(n),
                        word=str(n),
                        picture=None,
                        correct=is_right,
                        feedback=f"Yes! {said}" if is_right else f"No, not {n}.",
                        distractor=why or None,
                        reveal=said if is_right else None,
                    )
                )
            prompt = f"How many {fact.of} are there in {fact.whole}?"
            answer_id = f"n_{fact.many}"
            return BuiltRound(
                prompt=prompt,
                say=prompt,
                options=tuple(built_opts),
                answer=answer_id,
                key={"kind": "option", "option": answer_id, "distractors": distractors},
                stimulus={"mode": p.mode, "mechanic": "select_one"},
            )

        if p.mode == "twenty_four":
            level = 2 if p.top is None else p.top
            if level == 0:
                answer = (rng.randrange(13, 24), 0)
            elif level == 1:
                answer = (rng.randrange(13, 24), rng.choice(clocks.FIVE_MINUTES[1]))
            else:
                answer = (rng.randrange(24), rng.choice(clocks.FIVE_MINUTES[1]))
            h, m = answer
            if p.back:
                return _back_from_twenty_four(rng, p, answer, choices)
            tf_preferred: list[tuple[tuple[int, int], str]] = [
                (((h + 12) % 24, m), dx.KEPT_TWELVE),
                (((h + 1) % 24, m), dx.NEAR_HOUR),
                (((h - 1) % 24, m), dx.NEAR_HOUR),
            ]
            if choices == 2:  # one wrong tile: always the kept twelve is spotted as the one repeating the digits shown
                rng.shuffle(tf_preferred)
            pool = [(hh, mm) for hh in range(24) for mm in clocks.FIVE_MINUTES[1]]
            shown = [(answer, ""), *dx.fill(rng, choices - 1, tf_preferred, pool, {answer})]
            rng.shuffle(shown)
            twelve = tk.digits(*answer, period=True)
            said_day = tk.words_of_day(*answer)
            ans_digits = tk.digits(*answer, hour12=False)
            built_opts = []
            distractors = {}
            option_clocks = {}
            for t, why in shown:
                opt_id = f"h_{t[0]:02d}{t[1]:02d}"
                opt_digits = tk.digits(*t, hour12=False)
                is_right = t == answer
                if not is_right and why:
                    distractors[opt_id] = why
                option_clocks[opt_id] = Clock(hours=t[0], minutes=t[1], face="segments", hour12=False).model_dump(
                    mode="json"
                )
                built_opts.append(
                    BuiltOption(
                        id=opt_id,
                        label=opt_digits,
                        word=opt_digits,
                        picture=None,
                        correct=is_right,
                        feedback=f"Yes! {twelve} is {opt_digits}."
                        if is_right
                        else f"No, that’s {tk.words_of_day(*t)}.",
                        distractor=why or None,
                        reveal=f"{twelve} is {ans_digits}." if is_right else None,
                    )
                )
            stim_clock = Clock(hours=answer[0], minutes=answer[1], face="plain", period=True)
            answer_id = f"h_{answer[0]:02d}{answer[1]:02d}"
            return BuiltRound(
                prompt=f"Which 24-hour clock shows {twelve}?",
                say=f"Which 24-hour clock shows {said_day}?",
                options=tuple(built_opts),
                answer=answer_id,
                key={"kind": "option", "option": answer_id, "distractors": distractors},
                stimulus={
                    "mode": p.mode,
                    "mechanic": "select_one",
                    "clock": stim_clock.model_dump(mode="json"),
                    "option_clocks": option_clocks,
                },
            )

        # roman_clock
        minutes = _time_sets(p.top)
        answer = (rng.choice(clocks.HOURS), rng.choice(clocks.new_minutes(_time_step(p.top))))
        h, m = answer
        roman_preferred: list[tuple[clocks.Time, str]] = [
            *([((_ROMAN_MIRROR[h], m), dx.ROMAN_MIRROR)] if h in _ROMAN_MIRROR else []),
            *clocks.wrong_times(rng, answer, choices, minutes, own_minutes=True),
        ]
        roman_pool = [(hh, mm) for hh in clocks.HOURS for mm in minutes]
        shown = [(answer, ""), *dx.fill(rng, choices - 1, roman_preferred, roman_pool, {answer})]
        rng.shuffle(shown)
        said = clocks.words(*answer)
        numbers = _CLOCK_NUMBERS[clocks.CUE_ALL_NUMBERS if p.cue is None else p.cue]
        opts, distractors, option_clocks = _clock_built_options(shown, answer, said, face="classic", numbers=numbers)
        prompt = f"Find {said}."
        answer_id = tk.time_id(answer)
        return BuiltRound(
            prompt=prompt,
            say=prompt,
            options=opts,
            answer=answer_id,
            key={"kind": "option", "option": answer_id, "distractors": distractors},
            stimulus={
                "mode": p.mode,
                "mechanic": "select_one",
                "option_clocks": option_clocks,
            },
        )

    def check(self, key: Mapping[str, Any], response: Mapping[str, Any]) -> Verdict:
        if key.get("kind") == "sequence":
            return _check_sequence(key, response)
        return _option_verdict(key, response)

    def sample_responses(self, built: BuiltRound, key: Mapping[str, Any]) -> SampleResponses:
        del built
        return _sample_responses_for_key(key)


# ---------------------------------------------------------------------------- Template Builders

_CHART_MODES: tuple[Mode, ...] = (
    Mode.TALLY_COUNT,
    Mode.PICTOGRAM_MOST,
    Mode.PICTOGRAM_READ,
    Mode.PICTOGRAM_COUNT,
)
_DATE_MODES: tuple[Mode, ...] = (
    Mode.DAYS,
    Mode.MISSING_DAY,
    Mode.TOMORROW,
    Mode.MONTHS,
    Mode.MISSING_MONTH,
)
_TIMEKEEPING_MODES: tuple[Mode, ...] = (
    Mode.CLOCK_DIGITS,
    Mode.LATER,
    Mode.HOW_LONG,
    Mode.TIME_FACTS,
    Mode.TWENTY_FOUR,
    Mode.ROMAN_CLOCK,
)


GENERATORS: tuple[Generator, ...] = (
    ChartsGenerator(),
    DatesGenerator(),
    TimekeepingGenerator(),
)
