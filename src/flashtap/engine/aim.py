"""Which kinds a night's set is made from, and in what order (the plan, phase 2, "The night job" steps 2 and 3).

1. **A band for each area** (`reached`): how far a learner has come is worked out for reading, for number and for each
   other area on its own, so one may be well ahead of another. The engine has one band for them all, and a kind it
   sets aside only for that (`later_on_path`) is made when its own area has got there. Its prerequisites have still
   been shown: the engine asks that first.
2. **A soft edge** (`near`): a kind in its area's band is taken, one a band away half the nights, one two bands below
   one night in ten, and one further below hardly ever. More than one band above is not made at all, so an area with
   few rounds passes its share on rather than reach up. A kind due for review or for its transfer check is taken
   wherever it sits, since what is known is mostly in the bands behind.
3. **An order inside an area** (`rank`): the waves, then new before unsteady before known, then the engine's weight.

What this module decides is only what is made. The engine's own choice is not touched, so old decisions still replay.
"""

import random
from collections import defaultdict
from collections.abc import Callable, Collection, Mapping, Sequence

from strata_python.templates.runtime import split_candidate_key

from flashtap.engine.model import Knowledge
from flashtap.engine.policy import MASTERED, Candidate, Config, SetAside, Why
from flashtap.engine.template_policy import band_of_template, bands, unvoiced
from flashtap.templates.runtime import RuntimeTemplate

SHARE = 2 / 3  # of a band's skills shown, for the next one to open: the engine's own rule, asked of one area
FIT = {0: 1.0, 1: 0.5, 2: 0.1}  # bands away from the area's own -> the chance a kind is taken tonight
FAR = 0.02  # and further than that
ABOVE = 1  # bands above the area's own a kind may still be made from
STAYS = frozenset({Why.REVIEW, Why.TRANSFER})  # due now, whatever band it sits in
NEW = frozenset({Why.INTRODUCE, Why.PLACEMENT})

# The plan's waves ("Round priorities", 1): the order new rounds are met in, by template id. A kind in none comes after
# them all, and so does one the learner knows, or a wave long since learned would stay in front of what is new. The
# sixth wave is "the rest", which is what being in none means.
WAVES: tuple[tuple[str, ...], ...] = (
    # the two spines
    (
        "read_word",
        "onset_rime",
        "sounds_picture",
        "count_forwards_backwards",
        "find_number",
        "part_whole",
        "bonds_10",
        "pairs_10",
        "mirror_letters_b_d_p_q",
        "match_number",
        "spell_word",
    ),
    # a change of subject
    (
        "which_floats",
        "science_living_or_not",
        "science_group_by_features",
        "science_animal_needs",
        "places_and_melting",
        "notice_senses",
        "tool_for_job",
        "geography_places_around_us",
        "psed_healthy_me",
        "psed_feelings_face",
        "which_steady",
        "hear_higher",
        "mix_colours",
        "re_celebrations",
    ),
    # the rest of the early programme
    (
        "diphthong_sounds",
        "which_word",
        "same_different",
        "count_cluster_sounds",
        "cluster_sounds_picture",
        "word_with_letters",
        "three_letter_start",
        "read_er",
        "same_oo",
        "capital_sound",
        "story_count",
        "frames_and_numbers",
        "frame_for_number",
        "count_last_number",
        "empty_frame",
        "five_frame",
        "how_many_more",
        "frame_needs",
        "hear_number",
        "bonds_20",
        "odd_even",
        "sort_in_two",
        "pictogram_most",
        "fuller",
        "how_full",
        "order_sizes",
        "pay_exactly",
        "path_count",
    ),
    # the next programme's first maths
    (
        "add",
        "take_away",
        "calculate",
        "missing_plus_minus",
        "equation_from_picture",
        "word_problem_story",
        "number_grid",
        "count_groups",
        "ten_apart",
        "sign",
        "comparison_signs",
        "word_to_number",
        "tomorrow",
        "today",
        "day_order",
        "shapes_made_of",
        "hop_back",
        "shade_a_share",
        "set_hours",
    ),
    # its first reading, spelling, science and world
    (
        "gpc_alt_ai",
        "gpc_alt_igh",
        "gpc_alt_oa",
        "gpc_alt_oo",
        "gpc_alt_er",
        "gpc_alt_or",
        "gpc_wh_ph",
        "read_tch_dge_ge",
        "sound_alternative_pronunciations",
        "compound_words",
        "word_classes_ks1",
        "spell_final_v",
        "spell_ing_ed_er_est_no_change",
        "science_what_animals_eat",
        "season_after",
        "science_identify_classify",
        "science_magnet_pulls",
        "science_sun_across_sky",
        "science_electricity",
        "science_habitats",
        "science_food_chain_roles",
        "science_healthy_body",
        "science_change_shape",
        "science_material_for_job",
        "stage_after",
        "robot_where",
        "robot_ends",
        "robot_plan_predict",
        "robot_plan_make",
        "private_or_share",
        "which_country",
        "which_continent",
        "oceans",
        "uk_seas",
        "history_changes_living_memory",
        "food_from_where",
        "how_it_moves",
        "psed_stay_safe",
        "psed_needs_wants",
    ),
)
WAVE_OF: dict[str, int] = {tid: i for i, wave in enumerate(WAVES) for tid in wave}


def reached(skills: Mapping[int, Collection[str]], shown: Callable[[str], bool], top: int, past: int = 0) -> int:
    """The furthest band open, given the skills each band has a round for: a band opens once `SHARE` of the one before
    is shown. A band with no skills shows nothing either way, so it is passed over only as far as `past`, the band the
    learner has reached over every area: an area whose first round sits high up does not open from the start."""
    band = 0
    while band < top:
        here = skills.get(band)
        if here:
            if sum(shown(s) for s in here) < SHARE * len(here):
                break
        elif band >= past:
            break
        band += 1
    return band


def area_bands(
    templates: Mapping[str, RuntimeTemplate], k: Knowledge, area_of: Callable[[str], str]
) -> Mapping[str, int]:
    """The band a learner has reached in each area that has a round to practise."""

    def shown(skill: str) -> bool:
        return k.state(skill).seen and k.p(skill) >= MASTERED

    every: defaultdict[int, set[str]] = defaultdict(set)
    by_area: defaultdict[str, defaultdict[int, set[str]]] = defaultdict(lambda: defaultdict(set))
    for t in templates.values():
        if t.role == "transfer" or t.status != "live":
            continue
        skill, band = t.pack_primary_skill, band_of_template(t)
        every[band].add(skill)
        by_area[area_of(skill)][band].add(skill)
    top = bands() - 1
    overall = reached(every, shown, top, top)
    return {a: reached(s, shown, top, overall) for a, s in by_area.items()}


def placed(
    cands: Sequence[Candidate],
    templates: Mapping[str, RuntimeTemplate],
    reach: Mapping[str, int],
    config: Config,
    area_of: Callable[[str], str],
) -> tuple[list[Candidate], dict[str, int]]:
    """The candidates as their own area's band sees them, and how many bands each sits from it (above is positive).
    One the engine set aside only for its band opens when its area has got near; one that is open but too far above
    its area closes."""
    out: list[Candidate] = []
    away: dict[str, int] = {}
    for c in cands:
        tpl = templates.get(c.mode)
        if tpl is None or tpl.role == "transfer" or c.action in STAYS:
            out.append(c)
            continue
        d = away[c.mode] = band_of_template(tpl) - reach.get(area_of(c.skill), 0)
        aside = c.set_aside
        # The engine looks at the band before the sounds, so a kind it stopped there may still be missing them.
        if aside is SetAside.LATER and unvoiced(tpl, config.unvoiced):
            aside = SetAside.UNVOICED
        elif aside is SetAside.LATER and d <= ABOVE:
            aside = None
        elif aside is None and d > ABOVE:
            aside = SetAside.LATER
        out.append(c if aside is c.set_aside else c.model_copy(update={"set_aside": aside}))
    return out, away


def near(
    cands: Sequence[Candidate], away: Mapping[str, int], rng: random.Random, enough: Callable[[int], bool]
) -> list[Candidate]:
    """The candidates taken tonight, by the soft edge: each is drawn with its band's chance. When those drawn are not
    `enough` (asked with how many there are), the rest join nearest first, since a set of a few kinds over and over is
    worse than one with some easy ones in it."""
    drawn: list[Candidate] = []
    rest: list[Candidate] = []
    for c in sorted(cands, key=lambda c: c.mode):  # by name, so the draw does not turn on the order they came in
        fit = FIT.get(abs(away.get(c.mode, 0)), FAR)
        (drawn if rng.random() < fit else rest).append(c)
    for c in sorted(rest, key=lambda c: (abs(away.get(c.mode, 0)), -c.utility, c.mode)):
        if enough(len(drawn)):
            break
        drawn.append(c)
    return drawn


def rank(c: Candidate) -> tuple[int, int]:
    """Where a kind comes inside its area, lowest first: its wave, then what the learner is due."""
    due = 0 if c.action in NEW else 2 if c.action in STAYS or c.action is Why.CONSOLIDATE else 1
    last = len(WAVES)
    return (last if due == 2 else WAVE_OF.get(c.template_id or split_candidate_key(c.mode)[0], last)), due
