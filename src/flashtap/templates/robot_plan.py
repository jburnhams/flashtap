"""`flashtap.robot_plan`: a robot, a flag and a plan of cards (forward, turn left, turn right).

Three rounds on one board. `make`: lay out a plan that reaches the flag. `mend`: one card of the plan shown is wrong,
so change it. `predict`: read the plan and tap the square where the robot stops. `robot_grid` asks the learner to pick
a run of compass moves; here the learner writes the plan, and the robot has a front, so a turn is a card of its own.

The server runs the plan (`strata_python.exercises.run`) and sends back `frames`, where the robot was after each card.
The board only draws them. Any plan that ends on the flag is right, not only the one the round was built from.
"""

from __future__ import annotations

import random
from collections import deque
from collections.abc import Mapping, Sequence
from typing import Any, Literal, Self, cast

from pydantic import BaseModel, ConfigDict, Field, model_validator
from strata_python.exercises import Heading, Verdict, World, check_prediction, run
from strata_python.templates import (
    BuiltRound,
    EmptyModel,
    SampleResponses,
    Step,
    TrapResponse,
    VerificationContext,
    Wording,
)

from flashtap import distractors as dx
from flashtap.mechanics import Mechanic
from flashtap.templates.worded import PLACEHOLDERS, worded

Cell = tuple[int, int]
Plan = tuple[str, ...]

CARDS = ("forward", "left", "right")
_OTHER_TURN = {"left": "right", "right": "left"}
_HEADINGS: tuple[Heading, ...] = ("north", "east", "south", "west")
_AHEAD: dict[Heading, Cell] = {"north": (0, -1), "east": (1, 0), "south": (0, 1), "west": (-1, 0)}
SPARE_CARDS = 3  # how many more cards the tray holds than the shortest plan needs, so a longer way round fits
_DRAWS = 5000  # worlds drawn before a step is refused as one that cannot be laid out

_PROMPTS = {
    "make": "Make a plan to get the robot to the flag.",
    "mend": "One card is wrong. Mend the plan so the robot gets to the flag.",
    "predict": "Read the plan. Which square will the robot stop on?",
}
NOT_A_PLAN = "not_a_plan"  # a response the board cannot send
_MESSAGES = {
    dx.TURN_MOVES: "A turn card only turns the robot. It stays on its square.",
    dx.LEFT_FOR_RIGHT: "Look at the turns. Which way does the robot need to face?",
    dx.GOES_PAST: "The robot went past the flag.",
    dx.STOPS_SHORT: "The robot stopped before the flag. It needs to go further.",
    dx.OFF_COURSE: "The robot stopped somewhere else. Watch where it goes the wrong way.",
    NOT_A_PLAN: "Try that again.",
}
_PREDICTED = {
    dx.TURN_MOVES: _MESSAGES[dx.TURN_MOVES],
    dx.LEFT_FOR_RIGHT: "Look at the turns. Which way does the robot face after each one?",
    dx.FLAG_TAKEN: "This plan does not reach the flag. Follow it one card at a time.",
    dx.STOPS_SHORT: "The robot goes there, but the plan has more cards.",
    dx.NEXT_SQUARE: "Very close. Follow the plan one card at a time.",
    NOT_A_PLAN: "Try that again.",
}
_FOLLOW = "Follow the plan one card at a time."


class RobotPlanParams(BaseModel):
    """The board and the plan. A step's own `params` make it harder: more cards, turns or walls."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    variant: Literal["make", "mend", "predict"] = Field(description="What the learner does with the plan.")
    width: int = Field(default=3, ge=2, le=6, description="Squares across.")
    height: int = Field(default=3, ge=2, le=6, description="Squares down.")
    cards: int = Field(default=2, ge=2, le=10, description="Cards in the shortest plan that reaches the end.")
    turns: int = Field(default=0, ge=0, le=4, description="How many of those cards are turns.")
    walls: int = Field(default=0, ge=0, le=8, description="Squares the robot cannot enter.")
    faces: Literal["up", "any"] = Field(
        default="any", description="`up` starts the robot facing up, so its left and right are the learner's own."
    )

    @model_validator(mode="after")
    def _fits(self) -> Self:
        if self.turns >= self.cards:
            raise ValueError("`turns` must leave at least one forward card.")
        if self.cards - self.turns + 1 + self.walls > self.width * self.height:
            raise ValueError("The plan and its walls need more squares than the grid has.")
        return self


def _world(key: Mapping[str, Any]) -> World:
    def cell(raw: Sequence[int]) -> Cell:
        return raw[0], raw[1]

    return World(
        width=key["width"],
        height=key["height"],
        start=cell(key["start"]),
        heading=key["heading"],
        goal=cell(key["goal"]),
        walls=frozenset(cell(w) for w in key["walls"]),
    )


def _shortest(world: World, end: Cell) -> int:
    """The fewest cards that take the robot to `end`."""
    first: tuple[Cell, Heading] = (world.start, world.heading)
    seen = {first}
    queue: deque[tuple[tuple[Cell, Heading], int]] = deque([(first, 0)])
    while queue:
        (at, heading), used = queue.popleft()
        if at == end:
            return used
        i = _HEADINGS.index(heading)
        ahead = (at[0] + _AHEAD[heading][0], at[1] + _AHEAD[heading][1])
        after: list[tuple[Cell, Heading]] = [(at, _HEADINGS[i - 1]), (at, _HEADINGS[(i + 1) % 4])]
        if world.contains(ahead) and ahead not in world.walls:
            after.append((ahead, heading))
        for state in after:
            if state not in seen:
                seen.add(state)
                queue.append((state, used + 1))
    raise ValueError(f"{end} cannot be reached")


def _swapped(plan: Plan) -> Plan:
    """The plan with every left a right and every right a left."""
    return tuple(_OTHER_TURN.get(card, card) for card in plan)


def _with_moving_turns(plan: Plan) -> Plan:
    """The plan as someone reads it who thinks a turn card also takes a step."""
    return tuple(c for card in plan for c in ((card,) if card == "forward" else (card, "forward")))


def _frames(world: World, plan: Plan) -> list[dict[str, Any]]:
    """Where the robot is, and which way it faces, at the start and after each card."""
    runs = [run(world, plan[:n]) for n in range(len(plan) + 1)]
    return [{"position": list(r.end), "facing": r.heading} for r in runs]


def _draw(p: RobotPlanParams, rng: random.Random) -> tuple[World, Plan]:
    """A world and a shortest plan across it that ends on the goal, never bumping."""
    cells = [(x, y) for x in range(p.width) for y in range(p.height)]
    for _ in range(_DRAWS):
        # The last card moves: a plan that ends in a turn has already arrived.
        cards = ["forward"] * (p.cards - p.turns - 1) + [rng.choice(("left", "right")) for _ in range(p.turns)]
        rng.shuffle(cards)
        plan = (*cards, "forward")
        start = rng.choice(cells)
        heading: Heading = "north" if p.faces == "up" else rng.choice(_HEADINGS)
        open_run = run(World(p.width, p.height, start, heading, start), plan)
        free = [c for c in cells if c not in open_run.path]
        if open_run.bumps or open_run.end == start or len(free) < p.walls:
            continue
        world = World(p.width, p.height, start, heading, open_run.end, frozenset(rng.sample(free, p.walls)))
        if _shortest(world, world.goal) == p.cards:
            return world, plan
    raise ValueError(f"No {p.cards}-card plan with {p.turns} turns fits a {p.width} by {p.height} grid.")


def _break(world: World, plan: Plan, rng: random.Random) -> Plan:
    """The plan with one card changed so it misses the goal. A turn made the other way comes first: it is the slip
    children make."""
    turned = [(i, _OTHER_TURN[card]) for i, card in enumerate(plan) if card in _OTHER_TURN]
    others = [(i, new) for i, card in enumerate(plan) for new in CARDS if new != card and (i, new) not in turned]
    rng.shuffle(turned)
    rng.shuffle(others)
    broken = ((*plan[:i], new, *plan[i + 1 :]) for i, new in (*turned, *others))
    return next(b for b in broken if not run(world, b).reached_goal)


def _judge_plan(world: World, plan: Plan) -> Verdict:
    made = run(world, plan)
    if made.reached_goal:
        return Verdict(True, 1.0)
    if run(world, _with_moving_turns(plan)).reached_goal and _with_moving_turns(plan) != plan:
        return Verdict(False, 0.0, dx.TURN_MOVES)
    if run(world, _swapped(plan)).reached_goal:
        return Verdict(False, 0.0, dx.LEFT_FOR_RIGHT)
    if world.goal in made.path:
        return Verdict(False, 0.0, dx.GOES_PAST)
    further = (*plan, *("forward",) * max(world.width, world.height))
    return Verdict(False, 0.0, dx.STOPS_SHORT if world.goal in run(world, further).path else dx.OFF_COURSE)


def _judge_prediction(world: World, plan: Plan, cell: Cell) -> Verdict:
    marked = check_prediction(world, plan, cell)
    if marked.correct:
        return marked
    if cell == run(world, _with_moving_turns(plan)).end:
        return Verdict(False, 0.0, dx.TURN_MOVES)
    if cell == run(world, _swapped(plan)).end:
        return Verdict(False, 0.0, dx.LEFT_FOR_RIGHT)
    if cell == world.goal:
        return Verdict(False, 0.0, dx.FLAG_TAKEN)
    if cell in run(world, plan).path:
        return Verdict(False, 0.0, dx.STOPS_SHORT)
    return Verdict(False, 0.0, dx.NEXT_SQUARE if marked.reason == "one_step_out" else dx.RANDOM)


def _plan_of(raw: object, limit: int) -> Plan | None:
    """The cards of a response, or None when the board could not have sent it."""
    if not isinstance(raw, (list, tuple)):
        return None
    cards = cast("Sequence[object]", raw)
    return cast("Plan", tuple(cards)) if 1 <= len(cards) <= limit and all(c in CARDS for c in cards) else None


def _cell_of(raw: object, world: World) -> Cell | None:
    if not isinstance(raw, (list, tuple)):
        return None
    pair = cast("Sequence[object]", raw)
    if len(pair) != 2 or not all(type(n) is int for n in pair):
        return None
    cell = cast("Cell", tuple(pair))
    return cell if world.contains(cell) else None


class RobotPlanGenerator:
    ref = "flashtap.robot_plan"
    version = 1
    words_itself = True

    @property
    def ParamsModel(self) -> type[BaseModel]:
        return RobotPlanParams

    @property
    def DataModel(self) -> type[BaseModel]:
        return EmptyModel

    @property
    def ExtensionsModel(self) -> type[BaseModel]:
        return EmptyModel

    @property
    def allowed_mechanics(self) -> frozenset[str]:
        return frozenset({Mechanic.SEQUENCE.value, Mechanic.SELECT_ONE.value})

    @property
    def allowed_scoring(self) -> frozenset[str]:
        return frozenset({"verifier_check"})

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
        del ctx, data, step
        p = cast("RobotPlanParams", params)
        world, plan = _draw(p, rng)
        shown: Plan = ()
        if p.variant == "mend":
            shown = _break(world, plan, rng)
        elif p.variant == "predict":
            shown = plan
            # The flag is where the plan ends in one round of three, so tapping it is not a way to be right.
            spots = [(x, y) for x in range(p.width) for y in range(p.height)]
            spots = [c for c in spots if c not in world.walls and c not in (world.start, world.goal)]
            if spots and rng.randrange(3):
                world = World(world.width, world.height, world.start, world.heading, rng.choice(spots), world.walls)
        grid = {"width": world.width, "height": world.height, "goal": list(world.goal)}
        walls = [list(w) for w in sorted(world.walls)]
        limit = len(plan) + SPARE_CARDS if p.variant == "make" else len(plan)
        board: dict[str, Any] = {
            "variant": p.variant,
            **grid,
            "walls": walls,
            "position": list(world.start),
            "facing": world.heading,
            "cards": list(shown),
            "limit": limit,
        }
        if p.variant == "mend":
            board["frames"] = _frames(world, shown)
        prompt = _PROMPTS[p.variant]
        built = BuiltRound(
            prompt=prompt,
            say=prompt,
            key={
                "variant": p.variant,
                **grid,
                "walls": walls,
                "start": list(world.start),
                "heading": world.heading,
                "plan": list(plan),
                "limit": limit,
            },
            stimulus={"plan": board},
        )
        return worded(built, wording)

    def check(self, key: Mapping[str, Any], response: Mapping[str, Any]) -> Verdict:
        world = _world(key)
        if key["variant"] == "predict":
            cell = _cell_of(response.get("cell"), world)
            return Verdict(False, 0.0, NOT_A_PLAN) if cell is None else _judge_prediction(world, key["plan"], cell)
        plan = _plan_of(response.get("program"), key["limit"])
        return Verdict(False, 0.0, NOT_A_PLAN) if plan is None else _judge_plan(world, plan)

    def board_feedback(
        self, key: Mapping[str, Any], response: Mapping[str, Any], verdict: Verdict, attempt: int
    ) -> dict[str, Any]:
        """The run to draw, and a line about the slip. A wrong prediction is not shown the run, which is the answer,
        until the second miss."""
        world = _world(key)
        if key["variant"] == "predict":
            out: dict[str, Any] = {"message": _PREDICTED.get(verdict.reason or "", _FOLLOW)}
            plan = tuple(key["plan"]) if verdict.correct or attempt > 1 else None
        else:
            out = {"message": _MESSAGES.get(verdict.reason or "")}
            plan = _plan_of(response.get("program"), key["limit"])
        if verdict.correct:
            out["message"] = None
        if plan is not None:
            out["frames"] = _frames(world, plan)
        return out

    def sample_responses(self, built: BuiltRound, key: Mapping[str, Any]) -> SampleResponses:
        world, plan = _world(key), tuple(key["plan"])
        if key["variant"] == "predict":
            end = run(world, plan).end
            swapped = run(world, _swapped(plan)).end
            traps = (swapped, run(world, _with_moving_turns(plan)).end)
            return SampleResponses(
                valid=({"cell": list(end)},),
                invalid=({"cell": list(world.start)}, {}),
                traps=tuple(
                    TrapResponse(
                        response={"cell": list(c)}, misconception=str(_judge_prediction(world, plan, c).reason)
                    )
                    for c in dict.fromkeys(traps)
                    if c != end
                ),
            )
        wrong: list[Plan] = [plan[:-1], _swapped(plan)]
        if key["variant"] == "mend":
            wrong.insert(0, tuple(built.stimulus["plan"]["cards"]))
        verdicts = {w: _judge_plan(world, w) for w in wrong}
        return SampleResponses(
            valid=({"program": list(plan)},),
            invalid=({"program": []}, {"program": ["jump"]}),
            traps=tuple(
                TrapResponse(response={"program": list(w)}, misconception=str(v.reason))
                for w, v in verdicts.items()
                if not v.correct
            ),
        )

    def expected_cardinality(self, params: BaseModel, data: BaseModel, step: Step) -> int | None:
        del params, data, step
        return None


__all__ = ["RobotPlanGenerator", "RobotPlanParams"]
