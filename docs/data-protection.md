# Data protection note

What Flashtap holds about a learner, why it profiles, and what a grown-up controls. It is written against the ICO
Children's code, which counts choosing what comes next by ability as profiling
([learning-research: learning-safety-privacy](https://github.com/jburnhams/learning-research/blob/main/learning-safety-privacy.md)).
It is a developer's note for a private, family-run install, not legal advice. Anyone offering Flashtap to others owes
their own assessment.

## What is stored

In the learner database (`src/flashtap/learners/models.py` is the whole list):

- A learner: a random id, a nickname a grown-up chose, and when it was made. No age, birth date, year group, school,
  photo or contact details.
- Sessions, and each answer: the round, the first answer, the number of tries and the times.
- With an answer on a board of tiles, how it was tapped (`learners/taps.py`): presses while the board took none, when
  it opened, each tap's time and tile, and whether a mouse, a finger or a pen pressed. It is a small summary: where
  the pointer went is never taken. It is kept to tell hurry from not knowing, is in the learner's export, is deleted
  with the learner, and is not sent to the player's copy.
- The engine's choices with their reasons, and for a round the picker chose from the made set, what it weighed: the
  round, its chance of a right first answer, the day's share right so far and the other rounds it could have chosen
  (`docs/night-job.md`). Stand-alone games played, and a grown-up's "can do it" or "not yet" with
  any note written with it.
- Face ratings and picks between two activities, from before 0.169.0: Play no longer asks for either.
- The rounds made ahead for the next day (`docs/night-job.md`): the rounds themselves, each one's
  step beside the learner's own and the engine's chance of a right first answer on the night it was made, and whether
  each was played.
- The player's journey moves (a step up, a skip, a missing clip), and the reason given when a round is struck out.
- For a pen recording, its description; the strokes are a file (below).

Estimates of what a learner knows are worked out from that log each time they are shown, and are not stored. Two
things keep a figure the engine worked out at one moment, as a record of why it chose as it did and never as the
learner's standing: a choice's reasons (the picker's log among them), and a made round's chance of a right first
answer.

Outside the database:

- `captures/` in the data folder holds pen recordings, a learner's handwriting (`learners/ink.py`). They are never
  scored or exported, and are deleted with the learner.
- A spoken round sends each take to strata-models to be transcribed. Flashtap does not keep the audio.
- Some rounds made ahead are reviewed by strata-agent before play (`engine/madereview.py`): it is told a template, a
  step and a seed, with nothing of the learner the round was made for. What it found is kept on the round.
- The voice folder holds clips that say each nickname, and any sound a grown-up recorded (`docs/deploying.md`).
- The browser keeps answers until the server has taken them, and a few rounds made ahead.
- The optional player (`docs/player.md`) is a copy on the owner's Cloudflare account: nicknames, a salted hash of each
  learner's password, journeys, answers and clips.
- The web app reports faults to the collector of the site that serves it, where there is one.
- The models that write the talk around a round and stories are never sent a nickname or a learner's answers.

## Why profiling is on

Choosing practice by what the learner can already do is what the app is for, so it is intrinsic to the service and not
an extra such as advertising or recommendation. It feeds nothing else: no advertising, no comparison between learners,
no streaks, and no label of a child in any report (reports name skills). A sitting tapped in a hurry is shown as a
count of rushed sittings by day, a fact about the sitting and not a description of the learner.

## What a grown-up controls

- Play with nobody chosen records nothing.
- Pick the kind of round by hand on Play, in place of the engine's choice.
- Set how long a session is and how often a break is offered (Settings, Sessions).
- Strike out a round, export a learner's records (pen recordings and voice clips are not in the export), or delete the learner and every round.

Not built: a setting that plays a fixed order for a learner. Choosing kinds by hand is the nearest thing.

## Keeping it safe

The records are about children: run the server behind a login and off public hosts, and keep the database, the voice
folder and exports out of any repository.
