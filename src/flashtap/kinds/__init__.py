"""The round templates' bodies: one function per kind of round, from a seeded `random.Random` and the number of
choices to what the round shows and its answer. What a template is (its kind, version, mechanic and skills) is
declared once in `flashtap.rounds.TEMPLATES`, which builds the `Round` around a body and checks it.

`choose.py` holds the one-tap kinds, `place.py` the ones answered by an arrangement.
"""

from dataclasses import dataclass, field, replace

from flashtap.mechanics import (
    BeatPicture,
    ChartPicture,
    Clock,
    Drawing,
    ExperimentPicture,
    Fraction,
    GridPicture,
    LadderPicture,
    MapPicture,
    MixerPicture,
    Option,
    Piece,
    Place,
    RingPicture,
    RoundDisplay,
    SequencerPicture,
    StampPicture,
)


@dataclass(frozen=True)
class Body:
    prompt: str
    say: str = ""  # empty: say the prompt
    lead: list[str] = field(default_factory=list[str])  # the question's premise, set out first (`Round.lead`)
    hear: str = ""  # said when the big picture is tapped; empty: `say` again
    show: str = ""
    clock: Clock | None = None  # a clock as the big picture (kinds/clocks.py), or the clock to set
    until: Clock | None = None  # a second clock, the end of a stretch of time (How long, kinds/timekeeping.py)
    fraction: Fraction | None = None  # a shape cut into parts as the big picture (kinds/fractions.py)
    drawing: Drawing | None = (
        None  # a coin, shape, glass, balance, length or arrow as the big picture (kinds/measures.py)
    )
    map: MapPicture | None = None  # a map to tap in place of the tiles (kinds/maps.py)
    ring: RingPicture | None = None  # a ring the places are drawn round (kinds/cycles.py)
    chart: ChartPicture | None = None  # a chart to build in place of the tiles (kinds/builds.py)
    grid: GridPicture | None = None  # a robot's grid above the tiles (kinds/robot.py)
    stamps: StampPicture | None = None  # a picture to stamp in place of the tiles (kinds/mirror.py)
    mixer: MixerPicture | None = None  # paints to mix in place of the tiles (kinds/paints.py)
    experiment: ExperimentPicture | None = None  # a tank to predict in place of the tiles (kinds/floating.py)
    beat: BeatPicture | None = None  # a pulse to tap along to (kinds/beats.py)
    ladder: LadderPicture | None = None  # sounds to compare (kinds/tones.py)
    sequencer: SequencerPicture | None = None  # a row of beats to switch on (kinds/rhythm.py)
    run: list[str] = field(default_factory=list[str])  # `show`'s parts, read one at a time ("?" the gap)
    display: RoundDisplay | None = None  # typed display payload (Phase 4A-2)
    exposure_ms: int | None = None
    peeks: int = 0  # brief exposure: looks again the learner may ask for once it hides
    options: list[Option] = field(default_factory=list[Option])
    listen: str = "picture"  # what a heard round says to tap: "Listen, then tap the picture." (`heard`)
    answer: str = ""
    pieces: list[Piece] = field(default_factory=list[Piece])
    places: list[Place] = field(default_factory=list[Place])
    done_feedback: str = ""
    read_aloud: bool = False  # the tiles are read once in turn after the prompt (`Round.read_aloud`)
    say_on_hover: bool = False  # a tile says its word when a mouse comes over it (`Round.say_on_hover`)


# Word cues for a picture round whose skill is the sound of the picture's name (Same first sound, Sort by sound; the
# owner, 2026-11-29: "initially put the word under each picture and also sound them out once and on mouse over, this
# then removes with harder difficulty"): the word under each picture and the words said, then the word alone, then the
# pictures read out, then said only when a mouse comes over one (rounds.Level `cue`). The printed word goes first,
# since its first letter can stand in for hearing the sound; the speech stays longest, as hearing the word is what the
# round is about (the owner chose both). A picture said on hover is there at every step, as a picture named wrongly
# ("cap" for a hat) is not the slip the round is testing.
WORDS_ON_HOVER, WORDS_SAID, WORDS_SHOWN = 0, 1, 2


SPEAKER = "noto:speaker-high-volume"  # drawn as a picture, not a glyph a font draws differently on each machine


def heard(body: Body) -> Body:
    """The round with its target only heard (`rounds.Level.heard`): the picture above the tiles becomes a speaker and the
    printed prompt stops naming it, as a printed name could be matched by its letters; what is said stays."""
    return replace(body, prompt=f"Listen, then tap the {body.listen}.", say=body.say or body.prompt, show=SPEAKER)


def words(body: Body, level: int | None) -> Body:
    """The round's tiles with their word cues at `level` (None, a round played by hand: every cue)."""
    cue = WORDS_SHOWN if level is None else level
    shown = cue >= WORDS_SHOWN
    return replace(
        body,
        options=[o.model_copy(update={"caption": o.word if shown else ""}) for o in body.options],
        pieces=[p.model_copy(update={"caption": p.word if shown else ""}) for p in body.pieces],
        read_aloud=cue >= WORDS_SAID,
        say_on_hover=True,
    )
