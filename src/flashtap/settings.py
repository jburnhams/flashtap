"""User settings: one JSON file, `~/.flashtap/settings.json` (the folder can be moved with the FLASHTAP_HOME environment variable).

  mode      which kind of round to play by default: matching, colours, shapes, letters, counting or mixed (default: mixed).
  choices   how many pictures or numbers a round offers, 2 to 8 (default: 4). For rounds the grown-up picks: the engine
            ("Chosen for them") sets each round's step of difficulty from the learner's answers (rounds.Level).
  tries     taps allowed before a round counts as missed, 0 for no limit (default: 2). Kept below the number of
            choices, so the default gives no second try at two tiles and one at three or more: with two tiles a second
            try is free, the only tile left being the answer (learning-research design/flashtap-way-forward.md, phase 1).
  settle_ms   milliseconds after a wrong tap in which taps on the tiles are ignored, 0 to 3000 (default: 700), so a
            burst of taps cannot run through the tiles.
  next_after  seconds Next counts down once a round is over before the next round comes by itself, 0 to wait for a
            tap on Next (default: 3). The three faces' own screen counts 5 longer.

Sessions the adaptive engine plans ("Chosen for them" on Play; snapshotted into each session when it starts, so a
change applies from the next session and a replay uses what the session ran with):

  session_rounds   rounds in a session, 1 to 100 (default: 20).
  session_minutes  minutes in a session at most, 1 to 120 (default: 15).
  break_every      rounds between offered breaks, 0 for none (default: 10). A break after three misses running is
                   offered whatever this says: frustration is constrained, never traded (spec §12).
                   session_rounds and break_every are set lengths: a run going better than the learner's usual
                   plays on, up to twice as long (engine/pace.py).
  choice_every     every this many rounds the learner picks between two activities, 0 for never (default: 5).
  games_every      sessions between offers of a stand-alone game such as Post Island, 0 for never (default: 1, once in every
                   session). Only where a games server is set (`games.py`).
  rate_every       every this many rounds the learner is asked how it was (three faces, optional), 0 for never
                   (default: 4). Also used when the grown-up picks the kind of round.

The rounds made overnight for the next day (`engine/made.py`, `docs/night-job.md`):

  made_floor   the fewest rounds a learner's set may hold, 1 to 500 (default: 40). A night that makes fewer has failed,
               and the set before stays.
  made_factor  how many times the busiest day of the last 30 a set holds, 1 to 10 (default: 2).
  made_shares  each area's share of a set, as area=number pairs (default: reading=35,number=30,measures=10,stories=10,
               world=10,other=5). An area short of rounds passes the rest of its share to the others.
  made_hold    the hold list: templates, kinds and groups the night job never makes, whatever their review says, with
               commas between (default: stories,lessons). A name may use * for any run of letters; the groups are
               stories and lessons; none holds nothing. A made round of something put on the list is not played.

The picker that plays from those rounds (`engine/picker.py`):

  picker          on or off (default: on). Off, the engine chooses and builds every round as it did before.
  picker_weights  how much each factor of a round's score counts, as factor=number pairs (default: learning=1,rate=1,
                  area=0.5,variety=2,miss=1). A factor not named keeps its default.

FLASHTAP_<KEY> (FLASHTAP_MODE, FLASHTAP_SESSION_ROUNDS ...) overrides the file. The file handling, precedence and validation are
[strata_python.settings](https://github.com/jburnhams/strata-python); this module only declares the app's settings."""

from strata_python.settings import Setting, Settings, whole_between

from flashtap.rounds import DISABLED, MAX_CHOICES, MIN_CHOICES, Mode


def _shares(text: str) -> str:
    """`area=number` pairs with commas between; `engine/made.py` `parse_shares` reads them and names the areas."""
    from flashtap.engine.made import AREA_NAMES as _AREAS  # here: the engine imports this module

    parts = [p.strip() for p in text.split(",") if p.strip()]
    seen: dict[str, float] = {}
    for part in parts:
        name, sep, value = (x.strip() for x in part.partition("="))
        if not sep or name not in _AREAS:
            raise ValueError(f"write each share as area=number, with an area from {', '.join(_AREAS)}")
        try:
            seen[name] = float(value)
        except ValueError:
            raise ValueError(f"the share of {name} must be a number") from None
        if not 0 <= seen[name] <= 1000:
            raise ValueError(f"the share of {name} must be between 0 and 1000")
    if not any(seen.values()):
        raise ValueError("at least one area needs a share above 0")
    return ",".join(f"{k}={v:g}" for k, v in seen.items())


# What each of the picker's factors counts for unless set: the one list, which `engine/picker.py` also fills a part
# setting from. Here because the engine imports this module.
PICKER_WEIGHTS = "learning=1,rate=1,area=0.5,variety=2,miss=1"


def _weights(text: str) -> str:
    """`factor=number` pairs with commas between; `engine/picker.py` `parse_weights` reads them and names the factors."""
    from flashtap.engine.picker import _pairs  # pyright: ignore[reportPrivateUsage]  # here: the engine imports this

    try:
        return ",".join(f"{k}={v:g}" for k, v in _pairs(text).items())
    except ValueError as e:
        raise ValueError(str(e)[0].lower() + str(e)[1:].rstrip(".")) from None


def _hold(text: str) -> str:
    """Names of templates, kinds and groups with commas between; `engine/marks.py` `parse_hold` reads them."""
    from flashtap.engine.marks import parse_hold  # here: the engine imports this module

    try:
        return ",".join(parse_hold(text)) or "none"
    except ValueError as e:
        raise ValueError(str(e)[0].lower() + str(e)[1:].rstrip(".")) from None


SETTINGS = Settings(
    "flashtap",
    [
        # choices: matched without regard to case, refused with the list, and an enum in /api/openapi.json, so the web
        # app's generated type names the kinds. numbers: choices and tries are sent as JSON numbers with their limits.
        Setting("mode", default=Mode.MIXED.value, choices=[m.value for m in Mode]),
        Setting("choices", default="4", normalise=whole_between(MIN_CHOICES, MAX_CHOICES)),
        Setting("tries", default="2", normalise=whole_between(0, MAX_CHOICES - 1)),
        Setting("settle_ms", default="700", normalise=whole_between(0, 3000)),
        Setting("next_after", default="3", normalise=whole_between(0, 10)),
        Setting("session_rounds", default="20", normalise=whole_between(1, 100)),
        Setting("session_minutes", default="15", normalise=whole_between(1, 120)),
        Setting("break_every", default="10", normalise=whole_between(0, 100)),
        Setting("choice_every", default="5", normalise=whole_between(0, 20)),
        Setting("games_every", default="1", normalise=whole_between(0, 20)),
        Setting("rate_every", default="4", normalise=whole_between(0, 20)),
        Setting("trial_max_active", default="4", normalise=whole_between(0, 20)),
        Setting("trial_max_per_band", default="2", normalise=whole_between(0, 20)),
        Setting("made_floor", default="40", normalise=whole_between(1, 500)),
        Setting("made_factor", default="2", normalise=whole_between(1, 10)),
        Setting(
            "made_shares", default="reading=35,number=30,measures=10,stories=10,world=10,other=5", normalise=_shares
        ),
        Setting("made_hold", default="stories,lessons", normalise=_hold),
        Setting("picker", default="on", choices=["on", "off"]),
        Setting("picker_weights", default=PICKER_WEIGHTS, normalise=_weights),
    ],
    numbers=True,
)


def mode() -> Mode:
    """The kind played when none is asked for. A saved default that has since been retired plays the mix instead."""
    saved = Mode(SETTINGS.get("mode"))
    return Mode.MIXED if saved in DISABLED else saved


def choices() -> int:
    return SETTINGS.get_int("choices")


def tries() -> int:
    return SETTINGS.get_int("tries")


def settle_ms() -> int:
    return SETTINGS.get_int("settle_ms")


def next_after() -> int:
    return SETTINGS.get_int("next_after")


def session_rounds() -> int:
    return SETTINGS.get_int("session_rounds")


def session_minutes() -> int:
    return SETTINGS.get_int("session_minutes")


def break_every() -> int:
    return SETTINGS.get_int("break_every")


def choice_every() -> int:
    return SETTINGS.get_int("choice_every")


def games_every() -> int:
    return SETTINGS.get_int("games_every")


def rate_every() -> int:
    return SETTINGS.get_int("rate_every")


def trial_max_active() -> int:
    return SETTINGS.get_int("trial_max_active")


def trial_max_per_band() -> int:
    return SETTINGS.get_int("trial_max_per_band")


def made_floor() -> int:
    return SETTINGS.get_int("made_floor")


def made_factor() -> int:
    return SETTINGS.get_int("made_factor")


def made_hold() -> str:
    return SETTINGS.get("made_hold")


def picker() -> bool:
    return SETTINGS.get("picker") == "on"


def picker_weights() -> str:
    return SETTINGS.get("picker_weights")


def made_shares() -> str:
    return SETTINGS.get("made_shares")
