# Flashtap

Learning games for every school year and ability, starting with the earliest skills: a spoken question, a big picture, and two to eight tiles to tap, exactly one of them right. Progression follows what a learner can show they can do, never their age. A personal app for private use; the repository is public, so it holds no detail that identifies anyone (see `AGENTS.md`, rule 8). A Python web app (FastAPI + CLI on [strata-python](https://github.com/jburnhams/strata-python)) with a React frontend on [strata-react](https://github.com/jburnhams/strata-react), shaped like [python-app-template](https://github.com/jburnhams/python-app-template).

Eighty-eight kinds of round to practise today, over nine ways of answering (the ninth, setting a clock's hands, below): tap one picture (Same animal, Same colour, Same shape and Same number to five, the first steps: a thing shown big and the same one tapped among two to four, with nothing to name; Same letter, which waits until the first words are shown; then Matching, Colours, Shapes, Letters, Counting), fill the missing number (Missing number), say how many after a quick look (Quick look), hear a word and tap its first letter (Listen), hear a sound on its own and tap the letters that make it (Sounds: /ʃ/, tap sh), and four answered by moving pictures with two taps: Give a number, Order, Capitals (match pairs) and Sort by sound; then the days of the week and the months of the year (0.32.0): Days in order and Months in order, Missing day and Missing month, and Tomorrow ("Today is Tuesday. What day is tomorrow?"), which open once the first words and Missing number are shown; then telling the time on an analogue clock (0.33.0): O’clock and half past, Quarter past and to, and Five minutes ("Find half past three." among clocks); then telling the time in full (0.34.0): setting a clock's hands (Set the clock, to the hour, the quarter and five minutes), Digital clock, To the minute, Later, How long, Time facts, Parts of the day, The day in order, 24-hour clock and Roman numerals, each clock in a face people know (a classroom clock, a railway clock, Roman numerals, seven-segment digits); then halves and quarters (0.35.0): Find the half and Find the quarter (shapes cut into parts, some not the same size), Half of and A quarter of (the part put on a plate), and Share fairly, with the clock's quarter past and to waiting on a quarter of a shape; then number (0.36.0): More or fewer (at its last step the group with fewer spread out wider), Bonds to 5 and Bonds to 10, Doubles, Odd or even, Add and Take away to 20, pictures first and then numerals; then counting (0.37.0): Count on (to 100 and back, across a ten), Count in steps (2s, 5s and 10s) and Number words (the word for a numeral, sixteen beside sixty); then hearing and reading words (0.42.0): Sound talk ("/k/ /æ/ /t/", tap the cat), Rhyme, Count the sounds, Read the word (a word written and never said, its picture found) and Tricky words (the, was, said); then counting pictures with structure (0.53.0): Ten frame (counters on one frame, or two to twenty), Rekenrek (beads to twenty) and Number bond (the whole and one part, the empty part to find), each with numerals to pick from; then measures, money, 3-D shapes and turns (0.44.0): Longer and taller (things drawn to size on one frame), Heavier (a balance read, a balloon against a stone), Full and empty, Find the coin (UK coins and notes drawn to scale), Worth more (the 5p beside the bigger 2p), 3-D shapes and Turns (where an arrow points after a quarter turn clockwise); the number sentence kinds (Which sign, Which is true, Missing in a sum, Ten more or less), the early number kinds (How many, even none; Two parts; Five and some more; Same number), What comes next, Pay exactly and Opposite of (a spoken word, pictures to pick from); plus Mixed. The engine keeps a balance of areas (time, number, shapes, letters and sounds, words), so no one area takes over a run. Eighty-three more are transfer rounds, each a second form of a skill one of those practises (the word only heard, every red shape boxed, the group found for a number), held out of practice: the engine plays one only to check that a skill a learner knows in its own kind carries over, and a skill is Generalised only once it does (see [docs/content.md](docs/content.md#transfer-kinds)). The server builds every round from a template, a version and a seed and checks that its answer is one and unmistakable before sending, so a round can be rebuilt exactly; each wrong option names the generator that chose it (a near number, a reversed 6 or 9, a look-alike letter, a sound one feature away). What it can teach is described in content packs (TOML in `src/flashtap/packs/`: skills with typed, sourced prerequisite edges, a phonics sequence in IPA, words with their sounds, and the EYFS Early Learning Goals and the key stage 1 statements on time and Year 1's fractions, counting, comparing, adding and taking away mapped onto skills), shown on the Content screen; see [docs/content.md](docs/content.md). A grown-up can add learners (a nickname, nothing else) and choose who is playing; each round they answer is recorded, judged by the server from the rebuilt round, and the Learner screen shows every skill's estimates (Bayesian knowledge tracing beside a simple recent-answers rule), a reporting state (not seen yet, introduced, emerging, independent, generalised, retained), how quickly right answers come, and the rounds behind each one, with export and delete; wrong answers that land on a common mix-up (a 9 for six, a d for b) more often than luck would are named as a suspected misconception, which holds the skill back and which the engine then checks with rounds that offer it. Or "Chosen for them" (what Play starts on for a learner unless the grown-up saved another kind) and the adaptive engine chooses each round: a new learner starts on the first steps (animals, colours, shapes and numbers to five), at two tiles, and every other kind opens only once the learner has shown, by right answers (or a grown-up's "can do it"), the skills it stands on, so the work gets harder one success at a time, letters only after the first words (animals and things named, colours, shapes, counting) and sounds only after the letters (see [docs/content.md](docs/content.md#first-steps)); among the kinds open it places the learner with a few probes through the skill graph (from their answers, never an age), practises what is ready, brings back what may be fading, follows a miss with a round that leaves part of it out, offers a break after a run of misses or every ten rounds and ends the session at twenty rounds or fifteen minutes, saying why each time; every decision is logged with what else it weighed and replays exactly. Every few rounds it lets the learner pick one of two activities, and after some rounds it asks how that one was with three faces (on a screen of their own, which can be left: it goes on by itself); both nudge what it offers, never what it thinks the learner knows. The grown-up sets the session's length, breaks and how often it offers a choice or asks for a face (Settings, Sessions), can say what they have seen a learner do ("can do it" or "not yet", as a parent or a teacher), which sets a skill's estimate until rounds move it on, and sees each kind of round's engagement with patterns named as things to look into, not verdicts. Number pictures from strata-react (0.57.0): Count the tally (bundles of five), Which has the most and Read the pictogram (one picture for each one, two, five or ten, the key said in the question), Tens and ones (blocks), Number line (a dot to name, every tick numbered, then every fifth, then every tenth) and Groups of (equal groups of dots, how many in all), each with a held-out form the other way round. Number sentences (0.58.0): Which sign (<, > or =), Which is true (the same on both sides), Missing in a sum (the gap anywhere in an adding or taking away sentence) and Ten more, ten less, in text and numerals only, each with a held-out form in another shape. Everything is said aloud in one UK English voice: each sentence and phonics sound is made once by [strata-models](https://github.com/jburnhams/strata-models)' `speak` role, by a build the server queues on its job queue every time it starts (or `flashtap voice build` by hand), each consonant sound said pure (with no vowel after it; a grown-up can record any sound over the made one on the Sounds screen), and the browser's own voice says whatever has no clip yet. What is said around a round varies and uses the learner's nickname: a cheer in place of "Yes!" ("Brilliant, Fox!"), another go in place of "Try again.", a hello at the start and a word whenever the kind of round changes, written ahead of time by strata-models' `write` role (the nickname is filled in on the server, never sent) and voiced by the same build for every learner. Another app can show a few rounds in a frame: `/break?learner=<id>&rounds=3` plays them with no nav and, when they are done, posts `{ type: 'tubes:done' }` to the page around it (a video player's break, for one). Where this is going, towards an adaptive learning engine with a skill ontology, a learner model and a scheduler, is in [docs/implementation-plan.md](docs/implementation-plan.md).

Until 0.1.9 Flashtap was an npm React component library; 0.2.0 replaces it with this app (see [CHANGELOG.md](CHANGELOG.md)).

## Quick start

```bash
uv sync                                   # creates .venv from uv.lock (install uv: https://docs.astral.sh/uv/)
cd web && npm ci && npm run build && cd ..   # builds the web app into src/flashtap/server/static/ (Node 26, .nvmrc)
uv run flashtap serve                     # http://127.0.0.1:8361/
uv run flashtap round --mode counting     # one round in the terminal; --seed N gives the same round again
uv run flashtap templates capabilities    # registered generators, schemas, and pinned snapshots (also verify, parity, seed, export, import)
uv run flashtap content check            # the content packs: no dangling edges, no prerequisite cycles, every skill in the research
uv run flashtap taxonomy missing          # key concepts with no picture (--level 1, --group body, --json; needs strata-taxonomy, STRATA_TAXONOMY_URL)
uv run flashtap rounds make               # make each learner's next day of rounds now (`rounds made` lists the sets, `rounds due` lists those waiting for a review; docs/night-job.md)
uv run flashtap learners list             # the learners; `learners rebuild export.json` checks an export's estimates and engine decisions against its events
uv run flashtap player import activity.json  # log the Flashtap player's answers and moves (docs/player.md); a file twice lands once
uv run flashtap player journey <learner-id> --out journey.json  # a learner's next journey for the player; exit 1 while a clip is missing
uv run flashtap player sync [--full]  # pull the player's answers in; --full also pushes learners, clips and journeys (needs FLASHTAP_PLAYER_URL and FLASHTAP_PLAYER_TOKEN)
uv run flashtap player clear-password <nickname>  # let a name be claimed again on the player
uv run flashtap player rehearse  # simulated learners playing their journeys through the step rule
cd web && npm run build:player && cd ../player && npm ci && npm run dev   # the Flashtap player: its page and Worker on :8787 (docs/player.md)
uv run flashtap engine simulate           # simulated learners: each model's held-out log loss, and skills learnt under the engine vs at random
uv run flashtap engine fit --write        # fit the scheduler's learned weights from the learner records, check them, save (docs/learned-policy.md)
uv run flashtap engine compare            # ways of choosing the next round, on simulated learners who can refuse one (docs/choosers.md)
uv run flashtap engine learn              # the same on simulated learners, and the fit played off against the hand-set weights
uv run flashtap voice status             # the recorded voice: sentences and sounds with a clip, what is not made yet
uv run flashtap talk write               # fill the pools of varied lines (serve also queues this at every start); talk list, talk strike "<line>"
uv run flashtap voice build              # make the missing clips now (serve also queues this at every start) (STRATA_MODELS_URL; --voice bf_emma, --limit N for a first listen)
uv run flashtap set choices 6             # settings: mode, choices (2-8), tries (0 = no limit), next_after (seconds Next counts down, 0 = wait for a tap), session_rounds, session_minutes, break_every, choice_every, rate_every, games_every (sessions between offers of a game, 0 = never)
uv run flashtap doctor                    # check the environment
```

Without the web build, `flashtap serve` answers with a plain stand-in page that still plays rounds. For hot-reload frontend work, run `uv run flashtap serve` in one terminal and `cd web && npm run dev` in another (Vite proxies `/api` to port 8361).

## API

| Endpoint | What it does |
| --- | --- |
| `GET /api/round?mode=&choices=&seed=&version=&level=` | One checked round; each parameter defaults to the settings, and a fresh seed is picked (and returned) when none is sent; a template version other than the current one is refused (400); `level` is a step of difficulty (as the engine makes rounds), sent instead of `choices` |
| `GET /api/rounds?mode=&count=&choices=` | `count` (1 to 20, default 8) fresh checked rounds at once, which the browser keeps for when it cannot reach the server; answered, each is judged like any other |
| `GET /api/modes` | The kinds of round, with a name, a sentence and the mechanic each |
| `GET /api/v1/templates/capabilities`; `POST /api/v1/templates/verify`; `POST /api/v1/templates/parity` | Registered template generators/schemas/snapshots, stateless 6-layer verification (`draft`/`publish`), and seed-for-seed parity verification against `rounds.at_level` |
| `GET /api/v1/templates`; `GET /api/v1/templates/{id}`; `POST .../{id}/versions`; `POST .../{id}/versions/{v}/verify`; `POST .../{id}/publish` | DB-backed round templates, immutable revisions (draft-verified on save), version verification, and publish-gated promotion |
| `GET /api/content` | The content packs as rows: skills (with stage labels, rounds and edges), curriculum goals, phonics sets |
| `GET`, `POST /api/learners`; `PATCH`, `DELETE /api/learners/{id}` | List and add learners (`{nickname}`), rename, delete with everything recorded |
| `GET /api/learners/{id}/score` | The running score Play shows: rounds whose first answer was right, and wrong, all time, struck ones left out (`{right, wrong}`) |
| `GET /api/learners/{id}/profile` | Every skill's estimates (`bkt@1`, `rule@1`), reporting state, counts, speed and last seen; each misconception offered and its status |
| `GET /api/learners/{id}/skills/{skill}/evidence` | The rounds that touched a skill, newest first: the first answer, whether it counted and why not |
| `GET /api/learners/{id}/export` | Everything held about a learner, as a JSON download |
| `POST /api/attempts` | One round answered (`event_id`, the round's kind, version, choices, seed, `level` (its step of difficulty, when the engine chose it) and `content` (the pack versions it drew from), the first answer, tries, outcome, and the engine's `decision_id` when it chose the round, and `asked`: who chose the kind, the grown-up, the engine (`next`) or the device while the server was away (`offline`)); idempotent by `event_id`, so the browser's queue can send it again |
| `POST /api/attempts/{event_id}/rating` | How that round was (`{value}`: 1, 0 or -1), once; never evidence of what they know |
| `POST /api/attempts/{event_id}/strike` | Strike a round out of every estimate (`{reason}`); the round stays in the log |
| `POST /api/v1/sessions` | Start a session the adaptive engine plans (`{learner_id}`), with a snapshot of its settings |
| `POST /api/v1/sessions/{id}/next` | Decision number `seq` (`{seq}`): a round, an offered break or the end, with rationale codes, the reason in words and every candidate weighed; asked again, the same decision |
| `POST /api/v1/sessions/{id}/decisions/{seq}/pick` | Pick one of a choice's two offers (`{offer}`: 0 or 1), once, while it is the latest decision |
| `POST /api/v1/learners/{id}/overrides` | What a grown-up has seen (`{skill, says: can or not_yet, observer: parent or teacher, note}`); `.../overrides/{override_id}/withdraw` takes it back |
| `POST /api/v1/evaluations/replay` | Remake a learner's logged decisions and score each model's predictions (`{learner_id}`), or run a simulation (`{simulated: {learners, sessions, seed}}`) |
| `GET /api/v1/voice` | Every line that has a clip (its URL) and every phonics sound with its letters, how the browser describes it and its clip |
| `GET /api/v1/voice/clips/{name}` | A clip (WAV, cached for good: named by its content) |
| `GET /api/v1/learners/{id}/journey` | The journey the Flashtap player would be sent now (docs/player.md): topics and reviews with rounds at every step, the step rule's numbers, the talk and the clips |
| `POST /api/v1/player/activity` | Log what the Flashtap player recorded (`flashtap-player-activity@1`), as `flashtap player import` does; `taken` lists the ids it may drop |
| `GET /api/v1/learners/{id}/talk` | What may be said at each moment around a round (a cheer, another go, a hello, each kind's intro), the learner's nickname filled in |
| `PUT`, `DELETE /api/v1/voice/recordings?line=/ʃ/` | Keep a person's recording of a sound (a WAV body, at most 10 s), over any made clip; or remove it |
| `GET`, `PUT /api/settings` | `mode`, `choices`, `tries` and the session settings (from strata-python) |
| `GET /api/health` | `ok`, `version`, `commit` |
| `GET /api/docs` | The OpenAPI page |

## Documentation

| Document | What it is |
| --- | --- |
| [docs/overview.md](docs/overview.md) | The design brief: goals, architecture, layout |
| [docs/implementation-plan.md](docs/implementation-plan.md) | The plan from here to an adaptive learning engine (from the adaptive learning spec), PR by PR |
| [docs/content.md](docs/content.md) | Content packs: what they hold, how to write one, what the check refuses |
| [docs/player.md](docs/player.md) | The Flashtap player: a Cloudflare Worker (`player/`) and its page (`web/player/`) playing journeys Flashtap makes, into the same log |
| [docs/progress.md](docs/progress.md) | The log of what was tried, measured and decided |
| [docs/deploying.md](docs/deploying.md) | Running it as a service |
| [docs/etch-pilot.md](docs/etch-pilot.md) | The initial exact Etch metadata/SVG/PNG checks; snapshots/export still to come |
| [AGENTS.md](AGENTS.md) | Repository conventions and commands (for people and coding agents) |

## Tests

```bash
scripts/check                                   # the gate (strata-check): lockfile, ruff, pyright strict, ty, unit tests + coverage
uv run pytest tests/integration                 # the CLI and HTTP API end-to-end
cd web && npm run typecheck && npm run test:coverage:gate   # web unit + jsdom tests against coverage-floor.json
uv run flashtap openapi && cd web && npm run api-types    # after a response model changes: the schema, then the web app's types from it
cd web && npm run storybook                     # every screen in every server state, on :6006
cd player && npm run typecheck && npm test      # the player's Worker: its step rule against the Python twin, sign-in, the Worker in workerd on a local D1 and R2
cd web && npm run test:visual                   # screenshots of the stories and routes, light and dark, against tests/visual/baselines/
```

Visual baselines must come from the Chromium of the pinned Playwright (`web/package.json`); write them on the CI runner with the "Update visual baselines" workflow. See [tests/README.md](tests/README.md) and [web/tests/README.md](web/tests/README.md).

## Licences

MIT ([LICENSE](LICENSE)). The pictures are [Twemoji](https://github.com/jdecked/twemoji) (graphics CC-BY 4.0) through `twemoji-colr-font` (OFL-1.1), and the face is [Andika](https://software.sil.org/andika/) (OFL-1.1); see [NOTICE](NOTICE). The [Etch pilot's test SVG fixture](tests/fixtures/README.md) is unmodified Noto icon data (Apache-2.0), with its source and attribution recorded there.
