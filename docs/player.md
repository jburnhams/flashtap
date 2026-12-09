# The Flashtap player

A thin player for people outside the owner's network: a Cloudflare Worker (with D1 for records and R2 for clips) that plays **journeys** Flashtap makes for each learner, varies them with a fixed step rule, and records everything. Flashtap stays the brain (rounds, judging, estimates, the engine, the voice) and stays a player too. Both write the same attempt log, so a learner can use either. Status: proposal adopted by the owner on 2026-11-30; milestones 1 (0.38.0), 2 (0.39.0), 3 (0.40.0), 4 (0.41.0) and the sync (0.43.0) are in; the trial is next.

## One repo, three parts

The owner chose one repository (2026-11-30): the server (`src/`), the shared play UI (`web/play/`, done in 0.40.0) and the player (`player/`, done in 0.41.0). The play UI lives inside `web/` rather than beside it as an npm workspace, so the server's deploy (which rebuilds `web/` when it changes) needs no change; the player's page will be a second build of `web/` over `web/play/`. A new kind of round then changes its Python, its screen, the journey types and the step rule's Python twin in one PR, with nothing published in between. The player's hostname and Cloudflare account are deployment details and live in the owner's private docs and the Worker's settings, never here (AGENTS.md rule 4).

| Part | Runs on | Owns |
|---|---|---|
| Flashtap (`src/`, `web/`) | the owner's server | learners, the attempt log (the truth), the engine, round making, the voice, grown-up screens, and play as now |
| Play UI (`web/play/`) | both apps | drawing a round and taking its answer (`Board`), the run of rounds behind a small round source (`Rounds`, `RoundSource`: next, answer, rate), the talk and the voice providers; built from strata-react |
| Player (`player/`, its page `web/player/`) | a Cloudflare Worker, TypeScript | sign-in, today's journeys, rounds with their answer keys, the step rule, the activity until the sync collects it |
| Sync (`flashtap player sync`) | a job on the owner's server | pull activity in, plan, voice, push journeys, rounds, clips and learners out; the server calls out, so nothing on it is exposed |

## One log, two players (done, 0.38.0)

- `flashtap player import <activity.json>` (`src/flashtap/player/activity.py`) reads a `flashtap-player-activity@1` file: the player's **answers** and its **moves**.
- Answers land as ordinary attempts, `asked = "player"`, through `store.record`: every estimate, replay, export and report covers both players unchanged. Flashtap judges each one again from the rebuilt round; the player's own judgement (`player_correct`) only drove what the learner saw then. Where the two differ, Flashtap's stands: the round is logged as it would have gone (one try, "right" or "missed"; the tries that followed a wrong key are dropped) and the import names the attempt.
- Moves go in `player_events` (`learners/models.py` `PlayerEvent`): `step_up`, `step_down`, `skip`, `topic_done`, `restart`, `repeat`, `clip_missing`, each with the journey, the rule settings it ran under and the answer that led to it. Evidence about the path for planning the next journey, never about a skill. They are in a learner's export (`flashtap-learner@8`, `path`) and go when the learner is deleted.
- Every record carries the player's own id: a file imported twice lands once, a changed record under a used id is refused, and one bad record, a malformed one included, is refused alone and named. The report lists the ids taken (the player drops them) and the refused (it keeps them for a person). The command exits 1 when anything was refused or judged otherwise.
- The learned scheduler's fit (`engine/learned.py`) reads only the engine's own decisions, so rounds the player's rule chose count as evidence for the estimates but not as decisions to learn from.

## Journeys (done, 0.39.0)

`flashtap player journey <learner> [--out journey.json]` (`src/flashtap/player/journey.py`) makes a learner's next journey, a `flashtap-journey@1` pydantic model (its JSON schema gives the Worker its TypeScript types in milestone 4). The sync replaces the journey whole each night.

- **Planned by the engine.** `plan` runs the engine's own scoring (`policy.decide`) once over the learner's whole log, both players' answers and the grown-ups' overrides included, for a session starting now. Every kind the engine has open is a candidate, set asides and all, so a journey never opens a kind the engine would not.
- **Topics** are the kinds the engine would place, introduce, practise or check in a new form, best first: up to 8, no two of one area running where another area has one, and at most 2 new skills. Each starts at the step the engine would play it at, and carries rounds made ahead at every step it has (6 a step by default), since the rule may step anywhere and a restart goes a step higher.
- **Reviews** are up to 3 known skills the engine would bring back or keep going, each at its own step. With nothing left to teach, those are the topics.
- **The rule's numbers** (`rule_for`) follow the engine's confidence. A new learner steps up after 1 right; after 40 counted answers, after 2; plus one for each degree the learner is struggling over every kind (`Knowledge.struggling`), up to 3. A miss steps down at once, as on Flashtap.
- **Rounds** carry their answers, which the Worker judges with. The page gets them too, as Flashtap's own page does, to say at once whether a tap was right (correcting the plan's first version, which kept them from the browser: the shared board needs them, and the Worker judges again from its own copy). They are made only with seeds the voice build has already voiced (`voice.swept_seeds`), so every line they say has a clip.
- **Talk** is the learner's lines with the nickname filled in, for the moments the player has and the kinds in the journey.
- **Clips** list every line the journey may say with its generated clip (`<hash>.wav`, the voice store's name). A line with no clip, or only a grown-up's recording, is missing: the command then exits 1, and the sync keeps yesterday's journey live.

A new learner's journey holds only the four first steps (Same animal, colour, shape and number), because the engine opens every other kind only once the learner has shown the skills it stands on. A journey played through starts again a step higher, and the next plan opens what the answers earned.

## The step rule (done: the Python twin in 0.39.0, the Worker's in 0.41.0)

Fixed code in the Worker, every number from the journey (`Rule`), so tuning happens overnight with no deploy. `src/flashtap/player/rule.py` is its Python twin, step for step. `tests/fixtures/step-rule.json` walks the twin through fixed answers (and its shuffle through fixed seeds), and the Worker's tests (`player/tests/rule.test.ts`) walk its TypeScript copy (`player/src/rule.ts`) through the same file. `flashtap player rehearse` plays journeys with the engine's simulated learners through the twin and reports how the rule moved, by ability band.

1. Start each topic at its starting step.
2. Right `up_after` times running: step up. Wrong `down_after` times running: step down. Either move starts both runs again. The nightly job sets both per learner from the engine's confidence (above): a brand-new learner steps up on every right answer to find their level, easing toward two right as evidence builds, and more slowly while they fail often (the owner, 2026-11-30).
3. A topic is done after `topic_rounds` rounds (10), or `top_right` right at its top step (3).
4. Still failing at the lowest step (`skip_wrong` of the last `skip_window` answers there, 3 of 4): skip it, and move on.
5. Every `review_every` rounds (6), one review round, from the review topics in turn. It moves nothing.
6. Journey exhausted: start again, in order or shuffled (mulberry32 and Fisher-Yates, which the Worker copies exactly), each topic one step higher than it last finished, a skipped one where it was.
7. No fresh round at a step: show its rounds again from the first and log a `repeat`, since a second sight is weaker evidence.

## The Worker (done, 0.41.0)

`player/` is the Worker (`src/worker.ts`) with its D1 tables (`migrations/`), and `web/player/` is its page, built by `npm run build:player` in `web/` into `player/public/`, which the Worker serves at every path it does not answer itself. The page draws rounds with the same board as Flashtap (`web/play/`) behind a round source (`web/player/source.ts`).

| Route | Who | What |
|---|---|---|
| `POST /api/nickname` | the page | whether a name is known, and whether its first sign-in sets its password |
| `POST /api/sign-in`, `/api/sign-out` | the page | first claim or the password, then a signed cookie (60 days, undone by a cleared or changed password); 5 wrong tries per name in 15 minutes, then a wait. The page sends every answer it holds, a round left half done included, before it signs out, and stays signed in while it cannot |
| `GET /api/me` | the page | the name, and the talk and clips of the journey it will play (`ready: false` before Flashtap has made one) |
| `POST /api/next` | the page | round `n` of a visit, picked by the rule; asked again for the same `n`, the same round, also when both requests arrive at once (each writes the walk only if it is still the one it read). A new visit starts a journey pushed since |
| `POST /api/answer` | the page | the first answer, judged with the round's key, logged with the rule's moves; sent again, at once or later, answered as before and logged once. Both times need their offset, as Flashtap's import does |
| `GET /clips/<hash>.wav` | the page | a generated clip from R2, cached for good (its name is its sound's hash) |
| `PUT /admin/learners`, `PUT /admin/journeys/<learner>`, `POST /admin/clips/missing`, `PUT /admin/clips/<file>` | the sync | learners (with `clear_password`), a learner's next journey, the clips R2 lacks and each upload |
| `GET /admin/activity`, `POST /admin/activity/taken` | the sync | what was played, as `flashtap player import` reads it, a page at a time from a cursor (`attempts_after`, `events_after`, given back as `after`), and dropping what Flashtap logged (its `taken`) |

- **Shapes from Flashtap.** `GET /api/v1/learners/{id}/journey` (the journey the player would be sent now) and `POST /api/v1/player/activity` (an import over HTTP) put `Journey` and `Activity` in Flashtap's OpenAPI schema, so the Worker's types come from the same generated file as the web app's (`web/src/api.generated.ts`).
- **A journey is split on arrival**: its rounds one to a row, the rest as one row, so a request reads one round rather than a whole journey within its 10 ms of CPU.
- **The rule's state** is plain data in the learner's row (`walk`), with the round on screen, so a lost reply or a reload asks again and gets the same round.
- **The page sends answers in order**: the next round waits until every answer before it has arrived (the rule needs them), an answer that did not get through is sent again first, and one the Worker refuses is let go.
- **Faces** are not asked for yet: the activity format has answers and moves only.
- **Tests**: `player/tests/` (`npm test` there) walks the rule through `tests/fixtures/step-rule.json`, judges every mechanic as `tests/fixtures/player-journey.json` says Flashtap does, and runs the Worker in workerd through Miniflare with a local D1 and R2. `web/tests/integration/PlayerScreen.test.tsx` and the `Screens/Player` stories cover the page.
- **Deploying** (the owner, once): in `player/`, `npx wrangler deploy` provisions the D1 database and R2 bucket named in `wrangler.toml`; `npx wrangler d1 migrations apply DB --remote`; `npx wrangler secret put ADMIN_TOKEN` and `COOKIE_SECRET`; a custom domain in the dashboard. The account, ids and hostname stay out of the repository. Locally: `npm run db:migrate`, then `npx wrangler dev --var ADMIN_TOKEN:<token> --var COOKIE_SECRET:<secret>`.

## Clips

Shared by every learner, named by the hash of their sound as the voice store already names them; only the nickname talk lines are per learner. Every sound, consonants included, is generated by strata-models or fetched from the shared phoneme recordings (`flashtap voice sounds`, `soundclips.py`), and the player ships only those: a grown-up's own recording stays on the owner's server. The sync voices what a journey's manifest lacks, uploads only what R2 lacks, and refuses to publish a journey with a missing clip (yesterday's stays live). A clip that fails on a device falls back to the browser's voice and is logged as `clip_missing`.

## Sign-in

A learner is created on Flashtap and has no password until its first sign-in on the player sets one: first claim, the owner's choice for a trial among people they know (2026-11-30), with the risk that someone who guesses a nickname first could claim it. A grown-up can clear it on Flashtap and the next sync resets it. Then a signed cookie per device. The Worker keeps a salted PBKDF2-SHA-256 hash (WebCrypto).

**Spike, 2026-11-30** (wrangler 4's local workerd and Node 26 WebCrypto on a cloud container; nothing kept): PBKDF2-SHA-256 took about 2 ms at 10,000 iterations, 8 ms at 50,000 and 15 to 18 ms at 100,000. The free plan allows about 10 ms of CPU per request, so 50,000 fits and 100,000 does not; Cloudflare's own Workers also refuse more than 100,000 (prior knowledge, unchecked). With a guessable nickname the password is the only guard, so sign-in also needs a limit on tries per nickname.

## Sync

Done (0.43.0): `src/flashtap/player/sync.py`, `flashtap player sync [--full]` by hand, and the `player_sync` job the server queues itself. The full sync runs nightly and the pull every hour (the owner, 2026-11-30), so the engine and Flashtap's own play see player answers within the hour.

1. Pull: read the activity from `GET /admin/activity` a page at a time, each page starting where the last ended (`attempts_after`, `events_after`; the Worker says where in `after`), import it as `player import` does, and post the ids taken so the Worker drops them. A record Flashtap refused is not taken: it stays on the Worker, is tried again at each pull and is named in each report.
2. Plan: after the pull, so it sees the day's answers, build each learner's next journey from the whole log (`player journey`).
3. Voice: a journey with a line that has no generated clip is not sent, and that learner plays yesterday's journey. The server's voice build (queued at every start, and after a learner is added) makes what is missing; the full sync runs again every 15 minutes until every journey is sent, up to the queue's retries.
4. Push: every learner (id and nickname), then the clips the Worker lacks (`POST /admin/clips/missing`, then a `PUT` for each), then the journeys. The Worker swaps a journey in at the learner's next visit.

The server runs it once `FLASHTAP_PLAYER_URL` (the Worker's address) and `FLASHTAP_PLAYER_TOKEN` (its `ADMIN_TOKEN`) are in its environment. A ticker queues a `player_sync` job every hour: a pull, or a full sync when none has sent every journey for 20 hours and it is between 1 and 6 in the morning on the server's clock, or for 36 hours whatever the time. `player-sync.json` beside the settings keeps when the last full one finished, and `GET /api/jobs` shows each run's counts and anything refused. The token is in the server's environment and the Worker's secrets only.

A forgotten password: `flashtap player clear-password <nickname>` tells the Worker at once. The name can then be claimed with a new password, and every device signed in as that learner is signed out.

`flashtap player sync` exits 1 when something needs a person (a record refused or judged otherwise, a journey kept back) and 2 when the player is not configured or does not answer.

## Milestones

0. Spike: done, above.
1. One log for two players: done (0.38.0).
2. Journeys: done (0.39.0). The model, `flashtap player journey`, the clip manifest and its check, the step rule's Python twin with its fixture, and `flashtap player rehearse`.
3. Shared play UI: done (0.40.0). The board, the round loop, the turn logic, the talk and the voice moved from `web/src/` into `web/play/`, which imports nothing from the app but the generated API types; Flashtap's web app uses it with no visible change (310 of 310 visual baselines match). The round source has no `pick`: a choice of two kinds is Flashtap's engine session, which the player's journeys do not have.
4. Player: done (0.41.0). The Worker (`player/`), its D1 tables, its page (`web/player/`, a second build of `web/`), its rule tested against the Python twin's fixture, and the journey and activity shapes in Flashtap's API schema. See "The Worker" above.
5. Sync: done (0.43.0), above. Then the trial: deploy the Worker ("Deploying" above), put its address and token in the server's environment, and add the trial's learners on Flashtap.

Milestones 2 and 3 can run side by side; 4 needs both; 5 needs all.
