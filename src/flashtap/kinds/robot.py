"""A robot on a grid (0.101.0, docs/explore.md): giving it commands and saying where a program takes it, over strata-react's
`GridWorld`. The research graph's `computing.eyfs.programmable_toy_commands` ("give a programmable toy a short run of
commands") and `computing.cs.predict_program_behaviour` ("predict where a robot will end up before it runs").

- **Steer the robot** (`select_one`, `computing.robot.commands`): the grid is drawn, the robot and a star on it, and the
  tiles are runs of commands (arrows); the right run takes the robot to the star.
- **Where does the robot end up** (`select_one`, `computing.robot.predict`): the grid and a run of commands are given, and the
  tiles are squares; the right one is where the robot stops.
- Their held-out forms (**Commands to the star**, **Where does the robot stop**) ask the same in words, the grid told as
  a sentence and not drawn, so a learner who only read the picture is told from one who can follow the commands.

A move is up, down, left or right (up is towards the top of the grid, as on the screen); a move into a wall or off the grid
leaves the robot where it is. Every wrong run ends somewhere else (`run`), so two runs that reach the star by different
roads can never both be tiles: the right one is the only one. A wrong run is named for the slip it shows: one move
short, one move past, a move made the other way, or none of those (`flashtap.distractors`). A wrong square is the one
beside the end, the end of one move fewer, or another.

Said and printed text stays few: a tile's feedback is one line however many tiles, since a line is made once for every
sentence a round can say (docs/voice.md) and a run of commands is a different sentence for every seed.
"""

import random
from dataclasses import dataclass

from flashtap import distractors as dx
from flashtap.kinds import Body
from flashtap.mechanics import Cell, GridPicture, Option

MOVES = {"up": (0, -1), "down": (0, 1), "left": (-1, 0), "right": (1, 0)}
ARROWS = {"up": "↑", "down": "↓", "left": "←", "right": "→"}
OTHER_WAY = {"up": "down", "down": "up", "left": "right", "right": "left"}


@dataclass(frozen=True)
class Shape:
    width: int
    height: int
    moves: int  # the commands in the right run
    walls: int


# `top` for both kinds: how big the grid is and how long the run.
SMALL, MIDDLE, LARGE = 0, 1, 2
SHAPES = {SMALL: Shape(3, 3, 2, 0), MIDDLE: Shape(4, 4, 3, 0), LARGE: Shape(5, 5, 4, 3)}

Program = tuple[str, ...]


def step(shape: Shape, walls: frozenset[Cell], at: Cell, move: str) -> Cell:
    """One move: into the next cell, or nowhere when that is off the grid or a wall."""
    c, r = at[0] + MOVES[move][0], at[1] + MOVES[move][1]
    return (c, r) if 0 <= c < shape.width and 0 <= r < shape.height and (c, r) not in walls else at


def run(shape: Shape, walls: frozenset[Cell], start: Cell, program: Program) -> Cell:
    at = start
    for move in program:
        at = step(shape, walls, at, move)
    return at


def square(cell: Cell) -> str:
    """A cell as a person counts it, from 1: "column 3, row 2" (what `GridWorld` says too)."""
    return f"column {cell[0] + 1}, row {cell[1] + 1}"


def _plan(rng: random.Random, shape: Shape) -> tuple[Cell, frozenset[Cell], Program, Cell]:
    """A start, some walls, a run in which every move goes somewhere, and where it ends (the goal)."""
    while True:
        cells = [(c, r) for c in range(shape.width) for r in range(shape.height)]
        start = rng.choice(cells)
        walls = frozenset(rng.sample([c for c in cells if c != start], shape.walls))
        at = start
        program: list[str] = []
        for _ in range(shape.moves):
            open_moves = [m for m in MOVES if step(shape, walls, at, m) != at]
            if not open_moves:
                break
            program.append(rng.choice(open_moves))
            at = step(shape, walls, at, program[-1])
        # a run that comes back to where it began, or is cut short, is not a run to a place
        if len(program) == shape.moves and at != start:
            return start, walls, tuple(program), at


def _wrong_runs(
    rng: random.Random, shape: Shape, walls: frozenset[Cell], start: Cell, right: Program, want: int
) -> list[tuple[Program, str]]:
    """Runs that end somewhere else, the slips first: one move short, one past, one made the other way."""
    flip = rng.randrange(len(right))
    slips = [
        (right[:-1], dx.STOPS_SHORT),
        ((*right, right[-1]), dx.GOES_PAST),
        (tuple(OTHER_WAY[m] if i == flip else m for i, m in enumerate(right)), dx.LEFT_FOR_RIGHT),
    ]
    goal = run(shape, walls, start, right)
    kept: list[tuple[Program, str]] = []
    seen = {right}
    for program, why in slips:
        if program and program not in seen and run(shape, walls, start, program) != goal:
            seen.add(program)
            kept.append((program, why))
    for _ in range(200):  # fill with runs of the right length, until there are enough
        if len(kept) >= want:
            break
        program = tuple(rng.choice(list(MOVES)) for _ in range(len(right)))
        if program not in seen and run(shape, walls, start, program) != goal:
            seen.add(program)
            kept.append((program, dx.RANDOM))
    return kept[:want]


def _grid(shape: Shape, start: Cell, walls: frozenset[Cell], goal: Cell) -> GridPicture:
    return GridPicture(
        width=shape.width, height=shape.height, position=start, facing="east", goal=goal, walls=sorted(walls)
    )


def _told(shape: Shape, start: Cell, walls: frozenset[Cell], goal: Cell | None) -> str:
    """The grid as a sentence, for a held-out form (strata-react's `gridWorldWords`, with the walls named)."""
    s = f"A robot is at {square(start)} on a grid {shape.width} across and {shape.height} down."
    if goal is not None:
        s += f" The star is at {square(goal)}."
    if walls:
        s += (
            " There "
            + ("is a wall" if len(walls) == 1 else "are walls")
            + " at "
            + "; ".join(map(square, sorted(walls)))
            + "."
        )
    return s


def _commands(rng: random.Random, choices: int, top: int | None, drawn: bool) -> Body:
    shape = SHAPES[rng.choice(list(SHAPES)) if top is None else top]
    start, walls, right, goal = _plan(rng, shape)
    wrong = _wrong_runs(rng, shape, walls, start, right, max(1, choices - 1))
    shown = [(right, ""), *wrong]
    rng.shuffle(shown)
    ask = "Which commands take the robot to the star?"
    return Body(
        prompt=ask if drawn else f"{_told(shape, start, walls, goal)} {ask}",
        say=ask,  # the grid and the runs are printed: said, each seed would be a line of its own
        options=[
            Option(
                id=",".join(p),
                picture=" ".join(ARROWS[m] for m in p),
                word=", ".join(p),
                correct=not why,
                feedback="Yes! Those commands take the robot to the star."
                if not why
                else "No, those commands do not end at the star.",
                distractor=why,
                reveal="The robot ends on the star." if not why else "",
            )
            for p, why in shown
        ],
        answer=",".join(right),
        grid=_grid(shape, start, walls, goal) if drawn else None,
    )


def steer_robot(rng: random.Random, choices: int, top: int | None = None) -> Body:
    return _commands(rng, choices, top, True)


def robot_commands(rng: random.Random, choices: int, top: int | None = None) -> Body:
    return _commands(rng, choices, top, False)


def _ends(rng: random.Random, choices: int, top: int | None, drawn: bool) -> Body:
    shape = SHAPES[rng.choice(list(SHAPES)) if top is None else top]
    start, walls, program, end = _plan(rng, shape)
    cells = [(c, r) for c in range(shape.width) for r in range(shape.height)]
    # a star that is not the end, so the picture does not give the answer away; none when only told
    star = rng.choice([c for c in cells if c not in walls and c not in (start, end)])
    near = [c for c in cells if abs(c[0] - end[0]) + abs(c[1] - end[1]) == 1 and c not in walls]
    one_fewer = run(shape, walls, start, program[:-1])
    why: dict[Cell, str] = {}
    for c in near:
        why.setdefault(c, dx.NEXT_SQUARE)
    why[one_fewer] = dx.STOPS_SHORT  # the end of one move fewer is the likelier slip, so it keeps its name
    rest = [c for c in cells if c not in walls and c != end]
    rng.shuffle(rest)
    named = [c for c in why if c != end]
    pool = named + [c for c in rest if c not in why]
    wrong = pool[: max(1, choices - 1)]
    shown = [end, *wrong]
    rng.shuffle(shown)
    ask = f"The robot follows {' '.join(ARROWS[m] for m in program)}. Which square does it stop on?"
    told = f"{_told(shape, start, walls, None)} The commands are {', '.join(program)}. Which square does it stop on?"
    return Body(
        prompt=ask if drawn else told,
        say="Follow the commands. Which square does the robot stop on?",  # the run is printed: said, it is a new line for every seed
        options=[
            Option(
                id=f"{c[0] + 1},{c[1] + 1}",
                picture=square(c),
                word=square(c),
                correct=c == end,
                feedback="Yes! That is where the robot stops."
                if c == end
                else "No, follow each command from where the robot starts.",
                distractor="" if c == end else why.get(c, dx.RANDOM),
                reveal="Follow each command in turn." if c == end else "",
            )
            for c in shown
        ],
        answer=f"{end[0] + 1},{end[1] + 1}",
        grid=_grid(shape, start, walls, star) if drawn else None,
        read_aloud=True,
    )


def robot_ends(rng: random.Random, choices: int, top: int | None = None) -> Body:
    return _ends(rng, choices, top, True)


def robot_where(rng: random.Random, choices: int, top: int | None = None) -> Body:
    return _ends(rng, choices, top, False)
