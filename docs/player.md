# The Flashtap player

A thin player for people outside the owner's network: a Cloudflare Worker (with D1 for records and R2 for clips) that plays **journeys** Flashtap makes for each learner, varies them with a fixed step rule, and records everything. Flashtap stays the brain (rounds, judging, estimates, the engine, the voice) and stays a player too. Both write the same attempt log, so a learner can use either. Status: proposal adopted by the owner on 2026-11-30; milestone 1 is in (0.36.0), the rest is to build.

## One repo, three parts

The owner chose one repository (2026-11-30): the server (`src/`), the shared play UI (`play/`, to come) and the player (`player/`, to come). A new kind of round then changes its Python, its screen, the journey types and the step rule's Python twin in one PR, with nothing published in between. The player's hostname and Cloudflare account are deployment details and live in the owner's private docs and the Worker's settings, never here (AGENTS.md rule 4).

| Part | Runs on | Owns |
|---|---|---|
| Flashtap (`src/`, `web/`) | the owner's server | learners, the attempt log (the truth), the engine, round making, the voice, grown-up screens, and play as now |
| Play UI (`play/`) | both apps | drawing a round and taking its answer, behind a small round source (next, answer, rate, pick); built from strata-react |
| Player (`player/`) | a Cloudflare Worker, TypeScript | sign-in, today's journeys, rounds with their answer keys (never sent to the browser), the step rule, the activity until the sync collects it |
| Sync (`flashtap player sync`) | a job on the owner's server | pull activity in, plan, voice, push journeys, rounds, clips and learners out; the server calls out, so nothing on it is exposed |

## One log, two players (done, 0.36.0)

- `flashtap player import <activity.json>` (`src/flashtap/player/activity.py`) reads a `flashtap-player-activity@1` file: the player's **answers** and its **moves**.
- Answers land as ordinary attempts, `asked = "player"`, through `store.record`: every estimate, replay, export and report covers both players unchanged. Flashtap judges each one again from the rebuilt round; the player's own judgement (`player_correct`) only drove what the learner saw then. Where the two differ, Flashtap's stands: the round is logged as it would have gone (one try, "right" or "missed"; the tries that followed a wrong key are dropped) and the import names the attempt.
- Moves go in `player_events` (`learners/models.py` `PlayerEvent`): `step_up`, `step_down`, `skip`, `topic_done`, `restart`, `repeat`, `clip_missing`, each with the journey, the rule settings it ran under and the answer that led to it. Evidence about the path for planning the next journey, never about a skill. They are in a learner's export (`flashtap-learner@8`, `path`) and go when the learner is deleted.
- Every record carries the player's own id: a file imported twice lands once, a changed record under a used id is refused, and one bad record, a malformed one included, is refused alone and named. The report lists the ids taken (the player drops them) and the refused (it keeps them for a person). The command exits 1 when anything was refused or judged otherwise.
- The learned scheduler's fit (`engine/learned.py`) reads only the engine's own decisions, so rounds the player's rule chose count as evidence for the estimates but not as decisions to learn from.

## Journeys (to build)

Made per learner by `flashtap journey build`, replaced whole by each sync, a typed pydantic model whose JSON schema gives the player its TypeScript types (`strata-api-types`). It holds ordered topics (a skill and its kind, a starting step, rounds already made and checked at every step the rule could reach, restarts one step higher included), a few review topics, the learner's talk lines with their nickname filled in, the rule's settings, and a clip manifest.

## The step rule (to build)

Fixed code in the Worker, every number from the journey, so tuning happens overnight with no deploy; a Python twin in `engine/simulate.py` predicts what it will do.

1. Start each topic at its starting step.
2. Right `up_after` times running: step up. Wrong `down_after` times running: step down. The nightly job sets both per learner from the engine's confidence (the overall failure rate, as `engine/model.py` already eases the ramp): a brand-new learner steps up on every right answer to find their level, easing toward two right as evidence builds, and sooner if they fail often (the owner, 2026-11-30).
3. A topic is done after `topic_rounds` rounds, or `top_right` right at its top step.
4. Still failing at the lowest step (`skip_wrong` of the last `skip_window`): skip it, and move on.
5. Every `review_every` rounds, one review round.
6. Journey exhausted: start again (in order or shuffled), each topic one step higher than it last finished.
7. No fresh round at a step: show one again and log a `repeat`, since a second sight is weaker evidence.

## Clips

Shared by every learner, named by the hash of their sound as the voice store already names them; only the nickname talk lines are per learner. Every sound, consonants included, is generated by strata-models, and the player ships generated clips only: a grown-up's recording stays on the owner's server. The sync voices what a journey's manifest lacks, uploads only what R2 lacks, and refuses to publish a journey with a missing clip (yesterday's stays live). A clip that fails on a device falls back to the browser's voice and is logged as `clip_missing`.

## Sign-in

A learner is created on Flashtap and has no password until its first sign-in on the player sets one: first claim, the owner's choice for a trial among people they know (2026-11-30), with the risk that someone who guesses a nickname first could claim it. A grown-up can clear it on Flashtap and the next sync resets it. Then a signed cookie per device. The Worker keeps a salted PBKDF2-SHA-256 hash (WebCrypto).

**Spike, 2026-11-30** (wrangler 4's local workerd and Node 26 WebCrypto on a cloud container; nothing kept): PBKDF2-SHA-256 took about 2 ms at 10,000 iterations, 8 ms at 50,000 and 15 to 18 ms at 100,000. The free plan allows about 10 ms of CPU per request, so 50,000 fits and 100,000 does not; Cloudflare's own Workers also refuse more than 100,000 (prior knowledge, unchecked). With a guessable nickname the password is the only guard, so sign-in also needs a limit on tries per nickname.

## Sync

`flashtap player sync`, run by a job on the owner's server: the full sync nightly and the pull every hour (the owner, 2026-11-30), so the engine and Flashtap's own play see player answers within the hour.

1. Pull: read activity from the Worker's admin endpoints, `player import` it, tell the Worker the ids taken.
2. Plan: run the engine over the whole log and build each learner's next journey.
3. Voice: fill the clip manifest, upload missing clips.
4. Push: learners (id, nickname, a cleared password), journeys and rounds. A journey being played is swapped at the start of its next session.

The admin endpoints need a bearer token, held in the Worker's secrets and in the service's environment (`FLASHTAP_PLAYER_TOKEN`, to come), never in the repo.

## Milestones

0. Spike: done, above.
1. One log for two players: done (0.36.0).
2. Journeys: the model, `flashtap journey build`, the clip manifest and its check, the step rule's Python twin and simulated learners playing it.
3. Shared play UI: `web/src/screens/PlayScreen.tsx` and its helpers move behind the round source into `play/`; Flashtap's web app uses it with no visible change (visual baselines unchanged).
4. Player: the Worker, its D1 schema and the web shell over `play/`, its rule tested against the same fixtures as the Python twin.
5. Sync and trial: `flashtap player sync` and its job, then the trial.

Milestones 2 and 3 can run side by side; 4 needs both; 5 needs all.
