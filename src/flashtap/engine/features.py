"""What the learned part of the scheduler sees of each candidate (from `utility@14`; `learned.py` fits it, `policy.py`
uses it).

A candidate's features are numbers the scheduler already works out, plus a few it did not weigh before: the hand-set
utility's learning terms (`HAND`: what `Weights` multiplies by learning, information, retention, a diagnostic
contrast, a misconception check, a transfer check and the `ahead` bonus), and others the hand-set sum leaves out or
folds into enjoyment (how likely a right answer is and how near three in four, the step and whether it moved, a
breather, what the candidate is for, a change of mechanic, how the session is going). The owner asked for a model
"taking loads of features into account and predicting what's best for overall learning progress": a fit
(`learned.fit`) weighs every one of them by how well it predicted the learner's progress after the rounds it chose.

The learned weights replace only the learning terms. Enjoyment, frustration and repetition stay hand-set, and the
limits, the guards and the set-asides stay rules (policy.py items 1 and 3), because what the fit measures is
learning, and a fit that found frustration helped would still not be allowed to use it. With weights equal to `prior()`
the learned score is the hand-set learning terms exactly, so a session with no fit, or a fit with no evidence,
decides as `utility@13` did.

Kept apart from policy.py so the session settings (`policy.Config.fit`) can carry a fit without an import cycle.
"""

from collections.abc import Mapping

from pydantic import BaseModel, Field

# The hand-set utility's learning terms: each feature and the `Weights` field that weighs it (policy.Weights).
HAND: dict[str, str] = {
    "learning": "learning",
    "information": "information",
    "retention": "retention",
    "diagnostic": "diagnostic",
    "misconception": "misconception",
    "transfer": "transfer",
    "ahead": "ahead",
}
# The rest, weighed 0 by the hand-set utility's learning terms: what a fit may find matters.
EXTRA: tuple[str, ...] = (
    "bias",  # 1 for every candidate: the mean progress, which moves every candidate alike and so never a choice
    "p_right",  # the chance of a right first answer
    "sweet",  # how near that chance is to three in four (1 there, 0 at certain or hopeless): enjoyment's own measure
    "level_share",  # how far up its kind's steps it would be played, 0 to 1
    "step_up",  # a step harder than their last round of the kind
    "step_down",  # a step easier
    "breather",  # laid a step below its stair to mix the run
    "slowed",  # its stair last eased after a slow answer
    "contrast",  # a diagnostic contrast after a miss
    "new",  # a placement probe or a first look at a skill
    "review",  # spaced review of a known skill
    "consolidate",  # more of a known skill
    "known",  # the estimate for its skill
    "evidence",  # how many of the learner's own answers that estimate rests on, log-scaled: 1 at about 20
    "repetition",  # its share of the last four rounds
    "switch",  # a change of mechanic from the last round
    "liked",  # the learner's preference for the kind, -1 to 1
    "misses",  # first answers missed in a row before it, up to 3
    "position",  # how far into the session, as a share of its set rounds
    "struggling",  # the share of the learner's latest first answers at a step, any kind, that were missed
    "stage",  # the mean estimate over every skill: how far along the learner is
)
# The features that are the same for every candidate of a decision (the learner's state, not the round's): they
# never change which round is picked, but a fit needs them, or it credits a round with what the learner brought to
# it (a learner far along learns differently from a new one, whatever they are given).
STATE: frozenset[str] = frozenset({"bias", "misses", "position", "struggling", "stage"})
FEATURES: tuple[str, ...] = (*HAND, *EXTRA)


class Learned(BaseModel):
    """A fit as a session runs with it: its id (where its report is, `learned.Fitted`) and a weight per feature, in
    the hand-set utility's units. Snapshotted in the session's settings, so a replay decides with the same weights."""

    id: str
    weights: dict[str, float] = Field(default_factory=dict[str, float])


def prior(weights: Mapping[str, float]) -> dict[str, float]:
    """The weights a fit starts from: the hand-set learning terms' (`weights`, a `policy.Weights` as a dict), 0 for
    the rest. Scoring with them gives the hand-set learning terms."""
    return {f: (float(weights[HAND[f]]) if f in HAND else 0.0) for f in FEATURES}


def score(weights: Mapping[str, float], x: Mapping[str, float]) -> float:
    """The learned learning terms of a candidate with features `x`; a feature a fit has no weight for counts 0."""
    return sum(weights.get(f, 0.0) * v for f, v in x.items())
