"""Try it and see (0.101.0, kinds/robot.py, mirror.py, paints.py, floating.py): a robot on a grid, a picture to mirror, paints
to mix and a thing to predict in a tank, each with a held-out form."""

import itertools
import random

import pytest

from flashtap import distractors as dx
from flashtap import pictures, rounds
from flashtap.engine import model, pathway, policy
from flashtap.kinds import floating, mirror, paints, robot
from flashtap.mechanics import InvalidRound, Mechanic, Mode, check

SKILLS = {
    Mode.STEER_ROBOT: ("computing.robot.commands", Mode.ROBOT_COMMANDS),
    Mode.ROBOT_ENDS: ("computing.robot.predict", Mode.ROBOT_WHERE),
    Mode.MAKE_MIRROR: ("maths.geometry.symmetry", Mode.MIRROR_SIDE),
    Mode.MIX_COLOURS: ("art.colour.mixing", Mode.MIX_MAKES),
    Mode.PREDICT_FLOAT: ("science.materials.properties", Mode.WHICH_FLOATS),
}


def test_each_practice_kind_has_a_held_out_form_of_its_skill_and_the_policy_knows_them():
    for mode, (skill, held) in SKILLS.items():
        assert rounds.TEMPLATES[mode].skills == ((skill, "primary"),)
        assert rounds.TEMPLATES[held].skills == ((skill, "primary"),)
        assert rounds.TEMPLATES[held].held_out
        assert not rounds.TEMPLATES[mode].held_out
        assert {mode, held} <= policy.EXPLORE_KINDS
    assert set(SKILLS) == pathway.EXPLORE_MODES  # only the practice kinds are in the bands
    assert not policy.EXPLORE_KINDS & policy.OFFERS["utility@51"]
    assert policy.OFFERS["utility@52"] >= policy.EXPLORE_KINDS
    assert not pathway.EXPLORE_MODES & {m for _, ms in pathway.bands_for(51) for m in ms}
    assert {m for _, ms in pathway.bands_for(52) for m in ms} >= pathway.EXPLORE_MODES
    assert policy.SKILLS_SINCE[52] == {s for s, _ in SKILLS.values()}  # a replay before 52 remakes without them


def test_a_move_goes_one_cell_and_a_wall_or_the_edge_leaves_the_robot_where_it_is():
    shape = robot.Shape(3, 3, 2, 0)
    walls = frozenset({(2, 1)})
    assert robot.step(shape, walls, (1, 1), "right") == (1, 1)  # a wall
    assert robot.step(shape, walls, (0, 0), "left") == (0, 0)  # the edge
    assert robot.step(shape, walls, (1, 1), "up") == (1, 0)
    assert robot.run(shape, walls, (0, 0), ("down", "down", "right")) == (1, 2)
    assert robot.square((0, 1)) == "column 1, row 2"


@pytest.mark.parametrize("mode", [Mode.STEER_ROBOT, Mode.ROBOT_COMMANDS])
def test_only_the_right_run_reaches_the_star_and_every_wrong_run_ends_elsewhere(mode):
    drawn = mode is Mode.STEER_ROBOT
    why: set[str] = set()
    for level in range(3):
        shape = robot.SHAPES[level]
        for seed in range(120):
            r = rounds.at_level(mode, level, seed)
            assert (r.grid is not None) == drawn  # the held-out form is told in words, not drawn
            assert r.read_aloud is False  # a run of commands is a different line for every seed: not voiced
            right = next(o for o in r.options if o.correct)
            assert len(right.id.split(",")) == shape.moves
            if r.grid:
                g = r.grid
                walls = frozenset(map(tuple, g.walls))
                goal = robot.run(shape, walls, tuple(g.position), tuple(right.id.split(",")))
                assert goal == tuple(g.goal)  # the star is where the right run ends
                assert len(walls) == shape.walls
                assert (g.width, g.height) == (shape.width, shape.height)
                for o in r.options:
                    end = robot.run(shape, walls, tuple(g.position), tuple(o.id.split(",")))
                    assert (end == tuple(g.goal)) == o.correct
            else:
                assert "star is at column" in r.prompt
            why |= {o.distractor for o in r.options if not o.correct}
    assert {dx.STOPS_SHORT, dx.GOES_PAST, dx.LEFT_FOR_RIGHT, dx.RANDOM} <= why


@pytest.mark.parametrize("mode", [Mode.ROBOT_ENDS, Mode.ROBOT_WHERE])
def test_the_square_the_robot_stops_on_is_where_the_run_ends(mode):
    named: set[str] = set()
    for level in range(3):
        shape = robot.SHAPES[level]
        for seed in range(120):
            r = rounds.at_level(mode, level, seed)
            assert (r.grid is not None) == (mode is Mode.ROBOT_ENDS)
            assert r.say == "Follow the commands. Which square does the robot stop on?"  # the run is printed, not said
            named |= {o.distractor for o in r.options if not o.correct}
            if r.grid:
                g = r.grid
                arrows = r.prompt.split("follows ")[1].split(".")[0].split()
                program = tuple(next(w for w, a in robot.ARROWS.items() if a == c) for c in arrows)
                end = robot.run(shape, frozenset(map(tuple, g.walls)), tuple(g.position), program)
                assert r.answer == f"{end[0] + 1},{end[1] + 1}"
                assert tuple(g.goal) != end  # the star is not the answer, so the picture does not give it away
    assert {dx.NEXT_SQUARE, dx.STOPS_SHORT} <= named


def test_a_mirror_round_has_every_grid_the_board_can_reach_and_the_answer_is_the_same_each_side():
    sizes: dict[int, set[int]] = {}
    slips: set[str] = set()
    for level in range(3):
        for seed in range(60):
            r = rounds.at_level(Mode.MAKE_MIRROR, level, seed)
            s = r.stamps
            assert s is not None
            assert r.mechanic is Mechanic.STAMP_GRID
            sizes.setdefault(level, set()).add(len(r.options))
            assert len(r.options) == mirror.answer_set(level)
            if level == mirror.MIRROR_HELPS:
                assert s.mirror == "vertical"
                assert s.target
                assert "/".join(s.target) == r.answer
                assert set("".join(s.start)) == {"."}  # nothing stamped yet: the mirror does half
                assert all(
                    o.id.split("/") == [x[::-1] for x in o.id.split("/")] for o in r.options
                )  # every state is mirrored
            else:
                assert s.mirror is None
                assert not s.target
                # the half given stays in every option
                given = list(s.start)
                for o in r.options:
                    assert all(a == "." or a == b for a, b in zip("".join(given), o.id.replace("/", ""), strict=True))
                slips |= {o.distractor for o in r.options if not o.correct}
    assert sizes == {0: {16}, 1: {16}, 2: {64}}
    assert {dx.MIRROR_COPIED, dx.ONE_CELL_OFF} <= slips  # the half copied across, and one square out


def test_a_stamp_grid_or_a_mixer_is_refused_when_its_options_are_not_every_state():
    r = rounds.at_level(Mode.MAKE_MIRROR, 0, 1)
    with pytest.raises(InvalidRound, match="only a stamp grid"):
        check(r.model_copy(update={"stamps": None}))
    split = {
        "options": [o.model_copy(update={"id": o.id.replace("/", "", 1)}) for o in r.options],
        "answer": r.answer.replace("/", "", 1),
    }
    with pytest.raises(InvalidRound, match="whole grid"):
        check(r.model_copy(update=split))
    bad = r.stamps.model_copy(update={"rows": 3}) if r.stamps else None
    with pytest.raises(InvalidRound, match="rows must be"):
        check(r.model_copy(update={"stamps": bad}))
    wrong = next(o for o in r.options if not o.correct)
    elsewhere = r.stamps.model_copy(update={"target": wrong.id.split("/")}) if r.stamps else None
    with pytest.raises(InvalidRound, match="grid to copy is the answer"):
        check(r.model_copy(update={"stamps": elsewhere}))
    m = rounds.at_level(Mode.MIX_COLOURS, 1, 1)
    with pytest.raises(InvalidRound, match="have a mixer"):
        check(m.model_copy(update={"mixer": None}))
    with pytest.raises(InvalidRound, match="every pair of paints"):
        check(m.model_copy(update={"options": m.options[:-1]}))
    e = rounds.at_level(Mode.PREDICT_FLOAT, 0, 1)
    three = rounds.at_level(Mode.WHICH_FLOATS, 1, 1)  # three to pick from: not the two things a tank can do
    with pytest.raises(InvalidRound, match="two things it can do"):
        check(three.model_copy(update={"experiment": e.experiment}))


def test_the_mirror_side_is_as_far_from_the_middle_on_the_other_side():
    seen: set[str] = set()
    for level in range(3):
        n = mirror.WIDTHS[level]
        for seed in range(80):
            r = rounds.at_level(Mode.MIRROR_SIDE, level, seed)
            c = int(r.prompt.split("in column ")[1].split(".")[0])
            assert f"{n} squares across" in r.prompt
            assert int(r.answer) == n + 1 - c
            seen |= {o.distractor for o in r.options if not o.correct}
    assert {dx.MIRROR_COPIED, dx.NEXT_SQUARE, dx.RANDOM} <= seen


def test_every_pair_of_paints_makes_a_colour_and_the_right_pair_makes_the_one_asked_for():
    for ids in paints.SETS.values():
        for a, b in itertools.combinations(ids, 2):
            assert paints.result(a, b) is paints.result(b, a)  # no order
    named: set[str] = set()
    for level in (paints.PRIMARIES, paints.WITH_WHITE):
        for seed in range(60):
            r = rounds.at_level(Mode.MIX_COLOURS, level, seed)
            assert r.mixer is not None
            assert r.mechanic is Mechanic.MIX_PAINTS
            assert len(r.options) == paints.answer_set(level) == len(r.mixer.mixes)
            made = {m.result.label.lower() for m in r.mixer.mixes if "+".join(sorted((m.a, m.b))) == r.answer}
            assert r.prompt == f"Mix two paints to make {made.pop()}."
            named |= {o.distractor for o in r.options if not o.correct}
    assert named == {dx.ONE_PAINT_RIGHT, dx.OTHER_MIX}
    for seed in range(60):
        r = rounds.at_level(Mode.MIX_MAKES, 2, seed)
        a, b = r.prompt.removeprefix("What do ").removesuffix(" make?").split(" and ")
        assert r.answer == paints.result(a, b).id
        assert r.mixer is None


def test_the_engine_counts_the_options_of_a_stamp_grid_and_a_mixer_as_the_board_offers_them():
    for mode in (Mode.MAKE_MIRROR, Mode.MIX_COLOURS):
        shape = model.SHAPE[mode]
        for level in range(len(rounds.TEMPLATES[mode].levels)):
            assert {len(rounds.at_level(mode, level, s).options) for s in range(20)} == {shape.options(2, level)}
        assert shape.options(2) == (16 if mode is Mode.MAKE_MIRROR else 3)  # by hand: the smallest, the likeliest guess


def test_the_things_in_the_tank_are_in_the_picture_catalogue_and_float_or_sink_as_the_round_says():
    ids = {p.id for p in pictures.catalogue()}
    assert {t[0] for t in floating.EVERY} <= ids
    assert len({t[0] for t in floating.EVERY}) == len(floating.EVERY)
    for level in (floating.PLAIN, floating.TRICKY):
        for seed in range(80):
            r = rounds.at_level(Mode.PREDICT_FLOAT, level, seed)
            assert r.experiment is not None
            assert r.say == r.prompt
            assert {o.id for o in r.options} == {"floats", "sinks"}
            thing = next(t for t in floating.EVERY if t[0] == r.experiment.thing)
            assert r.answer == ("floats" if thing[2] else "sinks")
            assert thing in floating.things_to(level)
            w = rounds.at_level(Mode.WHICH_FLOATS, level + 1, seed)
            assert [t[2] for t in floating.EVERY if t[0] == w.answer] == [True]
            assert not any(t[2] for t in floating.EVERY if t[0] in {o.id for o in w.options if not o.correct})
    assert {t[0] for t in floating.THINGS[floating.TRICKY]} <= {t[0] for t in floating.things_to(None)}
    # a round by hand draws from every thing, the tricky ones as well
    assert {floating.will_it_float(random.Random(s), 2).experiment.thing for s in range(200)} >= {
        t[0] for t in floating.EVERY
    }  # type: ignore[union-attr]
