"""DB-backed adaptive scheduling policy (`utility@62+`) via `strata_python.recommend`.

Reads canonical skills, `transfer_for`, `area`, `scheduling` (`band_override`, `wait_on_skills`, `requires_audio_clips`),
and `steps` exclusively from DB `RuntimeTemplate` metadata rather than hardcoded `Mode` enum or `policy.py` lists.
Keys candidates and difficulty stairs by `(template_id, target_skill)` (collapsing to `template_id` when
`dynamic_skills` is False).

`utility@1..61` remain strictly frozen in `policy.py` so every historical decision replays identically.
"""

from __future__ import annotations

import math
import random
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import datetime
from functools import cache
from typing import TYPE_CHECKING

from strata_python import recommend
from strata_python.templates.trial import (
    DEFAULT_T1_EXPOSURE,
    DEFAULT_T1_MASTERY_THRESHOLD,
    DEFAULT_T2_EXPOSURE,
    TrialCandidate,
    select_trial_slots,
)

from flashtap.content import bundle
from flashtap.engine import pathway
from flashtap.engine.features import Learned
from flashtap.engine.features import score as learned_score
from flashtap.engine.model import Graph, Knowledge
from flashtap.learners.misconceptions import MisconceptionStatus as Status
from flashtap.mechanics import SEED_LIMIT

if TYPE_CHECKING:
    from flashtap.engine.policy import Candidate, Choice, Config, Offer, Past, Policy, SetAside, Why
    from flashtap.templates.runtime import RuntimeTemplate

TEMPLATES_FROM = 62
TRIALS_FROM = 63
HOLDS_FROM = 65
# A kind held until another has been steady at its top step once (utility@65): the quarters opened as soon as the hours'
# skill was rated known, which its easiest steps alone could do, so they came before half past was steady. The
# scheduler's own order, not an edge of the skill graph.
HOLDS = {"clock_quarters": "clock_hours"}


@dataclass(slots=True)
class _Draft:
    mode: str
    skill: str
    action: Why
    contrast: bool
    p_right: float
    learning: float
    information: float
    retention: float
    enjoyment: float
    frustration: float
    repetition: float
    diagnostic: float
    liked: float
    level: int | None
    stepped: int
    probe: str | None
    misconception: float
    breather: bool
    slowed: bool
    utility: float
    template_id: str
    target_skill: str | None
    group: str
    set_aside: SetAside | None


@cache
def _bundle_band_index() -> tuple[dict[str, int], dict[str, int], int]:
    """Return `(band_id_to_index, canonical_skill_to_band_index, num_bands)` from `bundle.json`."""
    b = bundle.load()
    every = sorted(b.bands, key=lambda x: x.order)
    # As `pathway`: the utility is scaled by the number of bands, so the graph's later ones count as the last.
    num = max(1, sum(x.id in pathway.TITLES for x in every))
    band_idx = {band.id: min(idx, num - 1) for idx, band in enumerate(every)}
    skill_idx = {s.id: band_idx[s.band] for s in b.skills if s.band in band_idx}
    return band_idx, skill_idx, num


def band_of_template(tpl: RuntimeTemplate) -> int:
    """Resolve a template's pathway band from `scheduling.band_override` or its primary skill in `bundle.json`."""
    band_idx, skill_idx, _ = _bundle_band_index()
    if tpl.band_override is not None and tpl.band_override in band_idx:
        return band_idx[tpl.band_override]
    return skill_idx.get(tpl.primary_skill, 0)


def step_counts_of(templates: Sequence[RuntimeTemplate]) -> dict[str, int]:
    """Map each `(template_id, target_skill)` candidate key to its step ladder length."""
    return {tpl.key: tpl.steps_count for tpl in templates}


def _shown(k: Knowledge, skill: str, mastered: float) -> bool:
    return k.state(skill).seen and k.p(skill) >= mastered


def _needs(
    tpl: RuntimeTemplate,
    g: Graph,
    taught: frozenset[str],
    skill_band: Mapping[str, int],
    my_band: int,
) -> frozenset[str]:
    """Skills a template waits on: strong prerequisites, secondary/confound skills, and `scheduling.wait_on_skills`."""
    need: set[str] = set()
    for s in tpl.pack_skills:
        if s != tpl.pack_primary_skill:
            need.add(s)
        need |= g.before.get(s, frozenset())
    for s in tpl.pack_wait_on_skills:
        if skill_band.get(s, 0) <= my_band:
            need.add(s)
    return frozenset(need & taught) - {tpl.pack_primary_skill}


def _on_hold(tpl: RuntimeTemplate, k: Knowledge, playable: frozenset[str], version: int, mastered: float) -> bool:
    """Whether `tpl` waits for the kind it follows to be steady (`HOLDS`). Nothing is held behind a kind that cannot be
    played, nor once a grown-up has said its skill is known."""
    first = HOLDS.get(tpl.id) if version >= HOLDS_FROM else None
    if first is None or first not in playable:
        return False
    stair = k.stairs.get(first)
    if stair is not None and stair.topped:
        return False
    return not any(k.state(s).told and k.p(s) >= mastered for s in tpl.pack_skills if s != tpl.pack_primary_skill)


def _transfer_due(tpl: RuntimeTemplate, k: Knowledge, mastered: float, check_after: int) -> bool:
    """True when any skill in `curriculum.transfer_for` is mastered, practised enough, and not yet transferred."""
    if tpl.role != "transfer":
        return False
    targets = tpl.pack_transfer_for or (tpl.pack_primary_skill,)
    return any(k.p(s) >= mastered and k.practised.get(s, 0) >= check_after and not k.transferred(s) for s in targets)


def _probe(k: Knowledge, key: str, level: int | None) -> tuple[str | None, float]:
    """Return a misconception probe bonus when the template has a matching legacy probe rule."""
    if level is None or not k.mistakes:
        return None, 0.0
    from flashtap import mistakes
    from flashtap.mechanics import Mode

    try:
        mode = Mode(key)
    except ValueError:
        return None, 0.0
    able = [
        (m, t)
        for m, t in k.mistakes.items()
        if t.open and mode in mistakes.PROBES.get(m, {}) and level >= mistakes.PROBES[m][mode]
    ]
    if not able:
        return None, 0.0
    m, t = min(able, key=lambda x: (x[1].status is not Status.SUSPECTED, x[0]))
    return m, 1.0 if t.status is Status.SUSPECTED else 0.5


def _step_for(
    k: Knowledge, tpl: RuntimeTemplate, misses: int, breather: bool, mastered: float, guarded: int
) -> tuple[int, int, bool]:
    steps = max(1, tpl.steps_count)
    stair = k.stairs.get(tpl.key)
    start = steps // 2 if k.p(tpl.pack_primary_skill) >= mastered else 0
    level = stair.level if stair is not None else start
    eased = False
    if misses >= guarded:
        level = max(0, level - 1)
    elif breather and level > 0:
        level, eased = level - 1, True
    if stair is None:
        return level, 0, eased
    return level, (level > stair.last) - (level < stair.last), eased


def _offer_for(
    c: Candidate,
    tpl: RuntimeTemplate,
    config: Config,
    seed: int,
    misses: int,
    top: float,
    key: str,
    first: bool,
    mark: Why | None,
) -> Offer:
    from flashtap import mistakes, rounds
    from flashtap.engine.policy import Offer, _why  # pyright: ignore[reportPrivateUsage]
    from flashtap.mechanics import Mode

    found: int | None = None
    if c.probe is not None and c.level is not None:
        try:
            mode = Mode(tpl.id)
        except ValueError:
            mode = None
        if mode is not None and mode in rounds.TEMPLATES:
            from flashtap.engine.policy import PROBE_TRIES

            rng_p = random.Random(f"{key}:probe:{tpl.id}")
            for _ in range(PROBE_TRIES):
                cand_seed = rng_p.randrange(SEED_LIMIT)
                if c.probe in mistakes.traps(rounds.at_level(mode, c.level, cand_seed)):
                    found = cand_seed
                    break
    content_versions: dict[str, int] = {}
    served_version = tpl.version
    try:
        m_enum = Mode(tpl.id)
        if m_enum in rounds.TEMPLATES:
            content_versions = rounds.content_of(m_enum)
            served_version = rounds.TEMPLATES[m_enum].version
    except ValueError:
        pass
    return Offer(
        mode=c.mode,
        version=served_version,
        content=content_versions,
        choices=tpl.step_choices(c.level, config.choices),
        seed=seed if found is None else found,
        level=c.level,
        probe=None if found is None else c.probe,
        skill=c.skill,
        rationale=[*_why(c, misses, top, found is not None, first), *([mark] if mark else [])],
        template_id=tpl.id,
        target_skill=tpl.target_skill,
        snapshots=dict(tpl.snapshots),
    )


def decide_from_templates(
    k: Knowledge,
    past: Past,
    config: Config,
    key: str,
    now: datetime,
    policy: Policy,
    templates: Mapping[str, RuntimeTemplate],
    *,
    likes: Mapping[str, float] | None = None,
    seen: dict[str, dict[str, float]] | None = None,
) -> Choice:
    """Compute a `utility@62+` decision purely from DB `RuntimeTemplate` metadata and `strata_python.recommend`."""
    from flashtap.engine.pace import length
    from flashtap.engine.policy import (
        AREA_MOST,
        AREA_WINDOW,
        CHECK_AFTER,
        CLOSED,
        COVER_EVERY,
        DUE,
        FAMILIAR_AFTER,
        FAMILIAR_WINDOW,
        FRUSTRATED,
        GUARDED,
        HARD_MISSES,
        KIND_MOST,
        KIND_WINDOW,
        LEARNING,
        MASTERED,
        MISS_CAP,
        MISS_WINDOW,
        NEW_GAP,
        NEW_UNTIL,
        PACING,
        PLACING,
        SOFT,
        STRETCH_MAX,
        STRETCH_MIN,
        Action,
        Candidate,
        Choice,
        SetAside,
        Why,
        entropy,
    )
    from flashtap.templates.runtime import expand_candidates

    played = past.rounds()
    since = past.since_break()
    filled = len(played) + config.game_rounds(len(past.decisions))  # a game takes the place of some rounds
    rounds_cap = config.max_rounds
    if filled >= rounds_cap:
        rounds_cap = length(rounds_cap, past.stretch())
    break_at = config.break_every
    if break_at and since >= break_at:
        break_at = length(break_at, past.stretch(since))
    longer_now = filled >= config.max_rounds or bool(config.break_every and since >= config.break_every)
    if filled >= rounds_cap:
        why = [Why.CAP_ROUNDS, *([Why.LONGER] if rounds_cap > config.max_rounds else [])]
        return Choice(policy=policy.id, action=Action.END, rationale=why, probability=1.0)
    if (now - past.started).total_seconds() >= config.max_minutes * 60:
        return Choice(policy=policy.id, action=Action.END, rationale=[Why.CAP_MINUTES], probability=1.0)
    misses = past.misses()
    just_broke = bool(past.decisions) and past.decisions[-1][0] is Action.BREAK
    if not just_broke and misses >= FRUSTRATED and since >= FRUSTRATED:
        return Choice(policy=policy.id, action=Action.BREAK, rationale=[Why.FRUSTRATION], probability=1.0)
    if not just_broke and break_at and since >= break_at:
        why = [Why.BREAK_DUE, *([Why.LONGER] if break_at > config.break_every else [])]
        return Choice(policy=policy.id, action=Action.BREAK, rationale=why, probability=1.0)
    extra = [Why.LONGER] if longer_now else []

    active = [t for t in expand_candidates(templates) if t.status != "retired"]
    by_key = {t.key: t for t in active}
    from flashtap.engine.policy import NOT_WAITED_ON

    active = [t for t in expand_candidates(templates) if t.status != "retired"]
    by_key = {t.key: t for t in active}
    # Wait skills migrated from DB `scheduling.wait_on_skills` are only enforced when taught.
    # `NOT_WAITED_ON` preserves the owner's first-steps order (`maths.numerals.recognise` is shown, never a wait).
    taught = (
        frozenset(
            t.pack_primary_skill
            for t in active
            if t.role != "transfer" and t.status == "live" and not t.id.startswith("lesson_")
        )
        - NOT_WAITED_ON
    )
    band_idx, skill_idx, num_bands = _bundle_band_index()
    tpl_bands: dict[str, int] = {}
    skill_band: dict[str, int] = {}
    by_band: dict[int, set[str]] = {}
    for t in active:
        bo = t.band_override
        b = band_idx[bo] if bo is not None and bo in band_idx else skill_idx.get(t.primary_skill, 0)
        tpl_bands[t.key] = b
        ps = t.pack_primary_skill
        prev_b = skill_band.get(ps)
        if prev_b is None or b < prev_b:
            skill_band[ps] = b
        if t.role != "transfer" and t.status == "live":
            by_band.setdefault(b, set()).add(ps)
    band = 0
    for idx in range(num_bands):
        skills_in_band = by_band.get(idx)
        if not skills_in_band:
            if idx == band:
                band = idx + 1
            continue
        if sum(1 for s in skills_in_band if _shown(k, s, MASTERED)) / len(skills_in_band) >= 2 / 3:
            band = idx + 1
        else:
            break
    failed_key = past.answers[-1][0] if past.answers and not past.answers[-1][1] else None
    liked = likes or {}
    breather = past.breather()
    fit: Learned | None = config.fit
    w = policy.weights
    g = k.graph
    placing = k.counted < PLACING
    last_tpl = by_key.get(played[-1]) if played else None
    failed_tpl = by_key.get(failed_key) if failed_key else None
    failed_skills: set[str] = set(failed_tpl.pack_skills) if failed_tpl is not None else set()
    recent_keys = played[-4:]
    recent_pair = played[-2:]
    unvoiced_lines = config.unvoiced
    from flashtap.engine.policy import BLENDS

    blend_ids = frozenset(m.value for m in BLENDS)
    has_unvoiced_sound = any("@" not in line for line in unvoiced_lines)
    has_unvoiced_any = bool(unvoiced_lines)

    def _template_unvoiced(t: RuntimeTemplate) -> bool:
        if not t.requires_audio_clips or not has_unvoiced_any:
            return False
        needs_blends = bool(t.spec.generator.params.get("requires_blends")) or t.id in blend_ids
        return has_unvoiced_any if needs_blends else has_unvoiced_sound

    live_cfg = config.live
    broken_cfg = config.broken

    # Store raw candidate fields in lightweight slotted dataclasses until final Candidate construction to avoid
    # repeated Pydantic validations/copies during pacing passes.
    playable = frozenset(
        t.id for t in active if t.status == "live" and (live_cfg is None or t.id in live_cfg or t.key in live_cfg)
    ) - frozenset(broken_cfg)
    drafts: list[_Draft] = []
    for tpl in active:
        tkey = tpl.key
        tid = tpl.id
        primary = tpl.pack_primary_skill
        me = k.state(primary)
        held = tpl.role == "transfer"
        due = _transfer_due(tpl, k, MASTERED, CHECK_AFTER)
        if due:
            action = Why.TRANSFER
        elif not me.seen:
            action = Why.PLACEMENT if placing else Why.INTRODUCE
        elif me.p < MASTERED:
            action = Why.PRACTISE
        elif me.own and me.recall(now) < DUE:
            action = Why.REVIEW
        else:
            action = Why.CONSOLIDATE

        level, stepped, eased = _step_for(k, tpl, misses, breather, MASTERED, GUARDED)
        stair = k.stairs.get(tkey)
        slowed = stair is not None and stair.slowed and stepped < 0
        laid = tpl.step_choices(level, config.choices)
        p_right = k.p_right(tpl.pack_skills, tpl.options_for_guess(laid, level))
        before = g.before.get(primary, frozenset())
        ready = min((k.p(q) for q in before), default=1.0)
        learning = (1 - me.p) * ready
        reach = (
            0
            if me.seen and me.p >= MASTERED
            else sum(1 for s in before | g.after.get(primary, frozenset()) if not k.state(s).seen)
        )
        information = entropy(p_right) * (1 + w.reach * reach) * (w.placing if placing else 1.0)
        retention = 1 - me.recall(now) if me.own and me.p >= MASTERED else 0.0
        switch = 1.0 if last_tpl is not None and last_tpl.interaction != tpl.interaction else 0.0
        like_score = liked.get(tkey, liked.get(tid, 0.0))
        enjoyment = 0.7 * max(0.0, 1 - abs(p_right - 0.75) / 0.75) + 0.3 * switch + w.liked * like_score
        frustration = (1 - p_right) * (1 + misses)
        repetition = sum(m == tkey for m in recent_keys) / 4

        contrast, diagnostic = False, 0.0
        if failed_tpl is not None and failed_tpl.key != tkey:
            shared_skills = failed_skills.intersection(tpl.pack_skills)
            if shared_skills and failed_skills.difference(tpl.pack_skills):
                contrast = True
                diagnostic = sum(entropy(k.p(s)) for s in shared_skills) / len(shared_skills)

        probe, misconception = _probe(k, tid, level)
        tpl_band = 0 if held else tpl_bands[tkey]
        is_live = tpl.status == "live" and (live_cfg is None or tid in live_cfg or tkey in live_cfg)

        set_aside: SetAside | None = None
        if tkey in broken_cfg or tid in broken_cfg:
            set_aside = SetAside.DISABLED
        elif not is_live:
            set_aside = SetAside.DRAFT
        elif held and not due:
            set_aside = SetAside.HELD_OUT
        elif any((k.state(q).own >= 2 or k.state(q).told) and k.p(q) < 0.3 for q in before):
            set_aside = SetAside.PREREQUISITE
        elif not all(_shown(k, q, MASTERED) for q in _needs(tpl, g, taught, skill_band, tpl_band)) or _on_hold(
            tpl, k, playable, policy.version, MASTERED
        ):
            set_aside = SetAside.NOT_YET
        elif tpl_band > band:
            set_aside = SetAside.LATER
        elif _template_unvoiced(tpl):
            set_aside = SetAside.UNVOICED
        elif misses >= HARD_MISSES and p_right < 0.6:
            set_aside = SetAside.FRUSTRATION
        elif recent_pair == [tkey, tkey]:
            set_aside = SetAside.REPEAT

        ahead = not due and me.p < MASTERED and not breather
        utility = (
            w.learning * learning
            + w.information * information
            + w.retention * retention
            + w.enjoyment * enjoyment
            - w.frustration * frustration
            - w.repetition * repetition
            + w.diagnostic * diagnostic
            + w.misconception * misconception
            + w.transfer * due
            + (w.ahead if ahead else 0.0)
        )
        novel = tkey not in k.stairs and not held
        if novel:
            utility += w.novelty
        kind_missed = min(
            MISS_CAP,
            sum(1 for r in [r for m, r in past.answers if m == tkey][-MISS_WINDOW:] if not r),
        )
        utility -= w.kind_misses * kind_missed

        if fit is not None or seen is not None:
            steps = max(1, tpl.steps_count)
            x = {
                "learning": learning,
                "information": information,
                "retention": retention,
                "diagnostic": diagnostic,
                "misconception": misconception,
                "transfer": float(due),
                "ahead": float(ahead),
                "bias": 1.0,
                "p_right": p_right,
                "sweet": max(0.0, 1 - abs(p_right - 0.75) / 0.75),
                "level_share": (level / (steps - 1)) if steps > 1 else 0.0,
                "step_up": float(stepped > 0),
                "step_down": float(stepped < 0),
                "breather": float(eased),
                "slowed": float(slowed),
                "contrast": float(contrast),
                "new": float(action in (Why.PLACEMENT, Why.INTRODUCE)),
                "review": float(action is Why.REVIEW),
                "consolidate": float(action is Why.CONSOLIDATE),
                "known": me.p,
                "evidence": min(1.0, math.log1p(me.own) / math.log1p(20)),
                "repetition": repetition,
                "switch": switch,
                "liked": like_score,
                "misses": float(min(misses, FRUSTRATED)),
                "position": len(played) / config.max_rounds,
                "struggling": (1 - sum(k.recent) / len(k.recent)) if k.recent else 0.0,
                "stage": sum(k.p(s) for s in g.skills) / len(g.skills) if g.skills else 0.0,
            }
            if seen is not None:
                seen[tkey] = {f: round(v, 6) for f, v in x.items()}
            if fit is not None:
                rest = w.enjoyment * enjoyment - w.frustration * frustration - w.repetition * repetition
                utility = (
                    learned_score(fit.weights, x) + rest + (w.novelty if novel else 0.0) - w.kind_misses * kind_missed
                )

        drafts.append(
            _Draft(
                mode=tkey,
                skill=primary,
                action=action,
                contrast=contrast,
                p_right=round(p_right, 6),
                learning=round(learning, 6),
                information=round(information, 6),
                retention=round(retention, 6),
                enjoyment=round(enjoyment, 6),
                frustration=round(frustration, 6),
                repetition=round(repetition, 6),
                diagnostic=round(diagnostic, 6),
                liked=round(like_score, 6),
                level=level,
                stepped=stepped,
                probe=probe,
                misconception=misconception,
                breather=eased,
                slowed=slowed,
                utility=round(utility, 6),
                template_id=tid,
                target_skill=tpl.target_skill,
                group=tpl.area,
                set_aside=set_aside,
            )
        )

    # Area balance and new-skill spacing using template.area.
    recent_areas = [by_key[m].area for m in played[-AREA_WINDOW:] if m in by_key]
    full_areas = {a for a in set(recent_areas) if recent_areas.count(a) >= AREA_MOST}
    if full_areas and any(dr.set_aside is None and dr.group not in full_areas for dr in drafts):
        for dr in drafts:
            if dr.set_aside is None and dr.group in full_areas:
                dr.set_aside = SetAside.AREA_FULL
    new_actions = (Why.INTRODUCE, Why.PLACEMENT)
    still_new = any(k.state(by_key[m].pack_primary_skill).own < NEW_UNTIL for m in played[-NEW_GAP:] if m in by_key)
    if (
        still_new
        and k.counted >= PLACING
        and any(dr.set_aside is None and dr.action not in new_actions for dr in drafts)
    ):
        for dr in drafts:
            if dr.set_aside is None and dr.action in new_actions:
                dr.set_aside = SetAside.NEW_LATELY

    # Familiar mix.
    if k.counted >= PLACING:
        stretching = sum(
            not _shown(k, by_key[m].pack_primary_skill, MASTERED) for m in played[-FAMILIAR_WINDOW:] if m in by_key
        )
        if stretching >= FAMILIAR_AFTER and any(
            dr.set_aside is None and _shown(k, dr.skill, MASTERED) for dr in drafts
        ):
            for dr in drafts:
                if dr.set_aside is None and not _shown(k, dr.skill, MASTERED):
                    dr.set_aside = SetAside.FAMILIAR_DUE

    # Variety override.
    freed: frozenset[str] = frozenset()
    if not any(dr.action in LEARNING and dr.set_aside not in CLOSED | PACING for dr in drafts):
        freed_list = [
            dr
            for i, dr in enumerate(drafts)
            if dr.set_aside in PACING
            and dr.action in LEARNING
            and (
                dr.set_aside is not SetAside.LATER
                or (
                    tpl_bands[dr.mode] <= band + 1
                    and not _template_unvoiced(active[i])
                    and not (misses >= GUARDED and dr.p_right < 0.6)
                )
            )
        ]
        if freed_list:
            for dr in freed_list:
                dr.set_aside = None
            freed = frozenset(dr.mode for dr in freed_list)

    # Per-kind cap, coverage turn, and taste of harder.
    if k.counted >= PLACING:
        recent_k = played[-KIND_WINDOW:]
        full_k = {m for m in set(recent_k) if recent_k.count(m) >= KIND_MOST}
        if full_k and any(dr.set_aside is None and dr.mode not in full_k for dr in drafts):
            for dr in drafts:
                if dr.set_aside is None and dr.mode in full_k:
                    dr.set_aside = SetAside.KIND_FULL
        if len(played) % COVER_EVERY == COVER_EVERY - 1:
            coverable = SOFT | {None}
            unseen_ids = {i for i, dr in enumerate(drafts) if dr.mode not in k.stairs and dr.set_aside in coverable}
            if unseen_ids:
                for i, dr in enumerate(drafts):
                    if i in unseen_ids and dr.set_aside is not None:
                        dr.set_aside = None
                    elif dr.set_aside is None and i not in unseen_ids:
                        dr.set_aside = SetAside.COVERAGE

    tasted: frozenset[str] = frozenset()
    if k.counted >= PLACING and misses < GUARDED:
        above = {t.pack_primary_skill for t in active if t.role != "transfer" and tpl_bands[t.key] > band}
        own = sum(k.state(s).own for s in above)
        right = sum(k.state(s).right for s in above)
        chance_taste = STRETCH_MIN + (STRETCH_MAX - STRETCH_MIN) * ((right + 1) / (own + 2))
        if random.Random(f"{key}:taste").random() < chance_taste:
            later_ids = [
                i
                for i, dr in enumerate(drafts)
                if dr.set_aside is SetAside.LATER and dr.mode not in k.stairs and not _template_unvoiced(active[i])
            ]
            if later_ids:
                low = min(tpl_bands[drafts[i].mode] for i in later_ids)
                lift = {i for i in later_ids if tpl_bands[drafts[i].mode] == low}
                for i, dr in enumerate(drafts):
                    if i in lift:
                        dr.set_aside = None
                    elif dr.set_aside is None:
                        dr.set_aside = SetAside.STRETCH_OTHER
                tasted = frozenset(drafts[i].mode for i in lift)

    open_ids = [i for i, dr in enumerate(drafts) if dr.set_aside is None]
    if not open_ids:
        playable = [
            i
            for i, dr in enumerate(drafts)
            if dr.set_aside not in (SetAside.HELD_OUT, SetAside.DISABLED, SetAside.DRAFT)
        ]
        opened = [
            i for i in playable if drafts[i].set_aside not in (SetAside.NOT_YET, SetAside.LATER, SetAside.UNVOICED)
        ]
        open_ids = [i for i in opened if drafts[i].set_aside is not SetAside.PREREQUISITE] or opened or playable
    if not open_ids:
        return Choice(policy=policy.id, action=Action.END, rationale=[Why.CAP_ROUNDS], probability=1.0)

    # Delegate final draw and exact propensities to strata_python.recommend using template.area.
    d = recommend.decide(
        [recommend.Activity(drafts[i].mode, utility=drafts[i].utility, group=drafts[i].group) for i in open_ids],
        preset=recommend.Preset(policy.id, temperature=policy.tau, slice_share=policy.epsilon, shortlist=None),
        id=key,
        person="",
        surface="flashtap",
        at=now.timestamp(),
    )
    chance = {c.id: c.chance or 0.0 for c in d.candidates}
    picked_key = d.offered[0].activity
    open_set = set(open_ids)
    logged: list[Candidate] = [
        Candidate.model_construct(
            mode=dr.mode,
            skill=dr.skill,
            action=dr.action,
            contrast=dr.contrast,
            p_right=dr.p_right,
            learning=dr.learning,
            information=dr.information,
            retention=dr.retention,
            enjoyment=dr.enjoyment,
            frustration=dr.frustration,
            repetition=dr.repetition,
            diagnostic=dr.diagnostic,
            liked=dr.liked,
            level=dr.level,
            stepped=dr.stepped,
            probe=dr.probe,
            misconception=dr.misconception,
            breather=dr.breather,
            slowed=dr.slowed,
            utility=dr.utility,
            probability=chance[dr.mode] if i in open_set else 0.0,
            set_aside=dr.set_aside,
            template_id=dr.template_id,
            target_skill=dr.target_skill,
            group=dr.group,
        )
        for i, dr in enumerate(drafts)
    ]

    # utility@63+: WIP-capped, easiest-first canary trial draw (utility@1..62 stay strictly frozen).
    p_normal = 1.0
    if (
        policy.version >= TRIALS_FROM
        and config.trial_max_active > 0
        and len(played) >= 1
        and past.trials == 0
        and misses == 0
        and not just_broke
        and k.struggling() == 0
    ):
        from flashtap.engine.policy import TrialSlotSnapshot

        slots: list[TrialSlotSnapshot]
        if config.trial_candidates is not None:
            slots = list(config.trial_candidates)
        else:
            raw_cands: list[TrialCandidate] = []
            tpl_by_id: dict[str, RuntimeTemplate] = {}
            for tpl in templates.values():
                if tpl.status == "retired" or tpl.trial_version is None:
                    continue
                b = (
                    band_idx[tpl.band_override]
                    if tpl.band_override is not None and tpl.band_override in band_idx
                    else skill_idx.get(tpl.primary_skill, 0)
                )
                raw_cands.append(
                    TrialCandidate(
                        template_id=tpl.id,
                        version=tpl.trial_version,
                        band=f"B{b}",
                        is_live_refinement=tpl.status == "live",
                    )
                )
                tpl_by_id[tpl.id] = tpl
            picked_slots = select_trial_slots(
                raw_cands,
                (),
                max_active=config.trial_max_active,
                max_per_band=config.trial_max_per_band or None,
            )
            slots = []
            for cand_s in picked_slots:
                tpl = tpl_by_id[cand_s.template_id]
                meta = tpl.trial_meta or {}
                b = (
                    band_idx[tpl.band_override]
                    if tpl.band_override is not None and tpl.band_override in band_idx
                    else skill_idx.get(tpl.primary_skill, 0)
                )
                raw_run = meta.get("run_id")
                slots.append(
                    TrialSlotSnapshot(
                        template_id=tpl.id,
                        version=cand_s.version,
                        stage="ramp" if meta.get("stage") == "ramp" else "calibration",
                        band=b,
                        primary_skill=tpl.pack_primary_skill,
                        steps_count=max(1, tpl.steps_count),
                        step_choices=[s.choices for s in tpl.spec.steps],
                        ahead_of_band=bool(meta.get("ahead_of_band", False)),
                        is_live_refinement=tpl.status == "live",
                        snapshots=dict(tpl.snapshots),
                        run_id=raw_run if isinstance(raw_run, str) else None,
                    )
                )

        seq_idx = len(past.decisions)
        eligible: list[tuple[TrialSlotSnapshot, Why, float]] = []
        for slot in slots:
            if slot.template_id in broken_cfg:
                continue
            if slot.revoked_at_seq is not None and seq_idx >= slot.revoked_at_seq:
                continue
            tpl_opt = templates.get(slot.template_id)
            if tpl_opt is not None and (tpl_opt.status == "retired" or _template_unvoiced(tpl_opt)):
                continue
            if slot.stage == "calibration" and not slot.ahead_of_band:
                if (slot.primary_skill and k.p(slot.primary_skill) >= DEFAULT_T1_MASTERY_THRESHOLD) or band > slot.band:
                    eligible.append((slot, Why.TRIAL_CALIBRATION, DEFAULT_T1_EXPOSURE))
            else:
                if slot.band <= band or slot.ahead_of_band:
                    exp = DEFAULT_T1_EXPOSURE if slot.ahead_of_band else DEFAULT_T2_EXPOSURE
                    eligible.append((slot, Why.TRIAL_RAMP, exp))

        if eligible:
            p_trial = sum(exp for _, _, exp in eligible) / len(eligible)
            p_normal = round(max(0.0, 1.0 - p_trial), 6)
            rng_t = random.Random(f"{key}:trial")
            chosen_slot, trial_why, exposure = rng_t.choice(eligible)
            if rng_t.random() < exposure:
                if trial_why is Why.TRIAL_CALIBRATION or chosen_slot.steps_count <= 1:
                    trial_level = 0
                else:
                    trial_level = random.Random(f"{key}:trial_step").randrange(chosen_slot.steps_count)
                tpl_opt = templates.get(chosen_slot.template_id)
                if chosen_slot.step_choices is not None and 0 <= trial_level < len(chosen_slot.step_choices):
                    trial_choices = chosen_slot.step_choices[trial_level] or config.choices
                elif tpl_opt is not None and 0 <= trial_level < tpl_opt.steps_count:
                    trial_choices = tpl_opt.step_choices(trial_level, config.choices)
                else:
                    trial_choices = config.choices
                snaps = (
                    dict(chosen_slot.snapshots)
                    if chosen_slot.snapshots is not None
                    else (dict(tpl_opt.snapshots) if tpl_opt is not None else None)
                )
                return Choice(
                    policy=policy.id,
                    action=Action.ROUND,
                    mode=chosen_slot.template_id,
                    version=chosen_slot.version,
                    content={},
                    choices=trial_choices,
                    seed=random.Random(f"{key}:trial_seed").randrange(SEED_LIMIT),
                    level=trial_level,
                    skill=chosen_slot.primary_skill,
                    rationale=[trial_why, *extra],
                    probability=round(exposure / len(eligible), 6),
                    candidates=logged,
                    rate=bool(config.rate_every),
                    template_id=chosen_slot.template_id,
                    target_skill=None,
                    snapshots=snaps,
                )

    if p_normal < 1.0:
        logged = [c.model_copy(update={"probability": round(c.probability * p_normal, 6)}) for c in logged]
    pool = [c for c in logged if c.probability > 0]
    pick = next(c for c in pool if c.mode == picked_key)
    rng = random.Random(f"{key}:seed")
    seed = rng.randrange(SEED_LIMIT)
    top = max(c.utility for c in pool)
    rate = bool(config.rate_every) and (len(played) + 1) % config.rate_every == 0

    def mark_of(m: str) -> Why | None:
        return Why.TASTE if m in tasted else Why.VARIETY if m in freed else None

    def pick_second(
        first_c: Candidate, cand_pool: Sequence[Candidate], *, unlike_only: bool = False
    ) -> Candidate | None:
        others = [c for c in cand_pool if c.mode != first_c.mode]
        unlike = [c for c in others if by_key[c.mode].interaction != by_key[first_c.mode].interaction]
        best = unlike if unlike_only else unlike or others
        return max(best, key=lambda c: (c.utility, c.mode)) if best else None

    second: Candidate | None = None
    if config.choice_every and past.since_choice() >= config.choice_every - 1:
        soft = [c for c in logged if c.set_aside in SOFT]
        second = pick_second(pick, pool, unlike_only=True) or pick_second(pick, soft, unlike_only=True)
        second = second or pick_second(pick, pool) or pick_second(pick, soft)
    if second is not None:
        offers = [
            _offer_for(pick, by_key[pick.mode], config, seed, misses, top, key, not played, mark_of(pick.mode)),
            _offer_for(
                second,
                by_key[second.mode],
                config,
                rng.randrange(SEED_LIMIT),
                misses,
                second.utility,
                key,
                not played,
                mark_of(second.mode),
            ),
        ]
        return Choice(
            policy=policy.id,
            action=Action.CHOICE,
            rationale=[Why.OFFER, *extra],
            probability=pick.probability,
            candidates=logged,
            offers=offers,
            rate=rate,
        )
    o = _offer_for(pick, by_key[pick.mode], config, seed, misses, top, key, not played, mark_of(pick.mode))
    return Choice(
        policy=policy.id,
        action=Action.ROUND,
        mode=o.mode,
        version=o.version,
        content=o.content,
        choices=o.choices,
        seed=o.seed,
        level=o.level,
        probe=o.probe,
        skill=o.skill,
        rationale=[*o.rationale, *extra],
        probability=pick.probability,
        candidates=logged,
        rate=rate,
        template_id=o.template_id,
        target_skill=o.target_skill,
        snapshots=o.snapshots,
    )


__all__ = [
    "TEMPLATES_FROM",
    "TRIALS_FROM",
    "band_of_template",
    "decide_from_templates",
    "step_counts_of",
]
