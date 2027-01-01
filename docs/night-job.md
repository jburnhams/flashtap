# Tomorrow's rounds, made overnight

The plan is learning-research `design/flashtap-way-forward.md`, phase 2 (the owner, 2026-12-31): a night job makes
each learner's next day of rounds, complete and checked, and during play a picker of Flashtap's own only chooses among
them, so nothing is built while a child waits. This page says what of it is built, and how to run it.

## Built (0.127.0): the set and the job that makes it

Code: `src/flashtap/engine/made.py`; the tables `made_sets` and `made_rounds` (`learners/models.py`); the job
`rounds_make` (`jobs.py`); `flashtap rounds make` and `flashtap rounds made` (`cli.py`).

Play is served from a set by the picker, below. A learner with no good set is served by the present engine, which
builds each round in play, until their first good set exists.

For each learner who has played in the last 14 days, or who has no set yet:

| Step | What happens | Plan step |
| --- | --- | --- |
| How many | `made_factor` (2) times the most rounds answered in one day of the last 30, never under `made_floor` (40). A day runs 04:00 to 04:00 local time | 1 |
| Which rounds | The kinds and steps the present engine would weigh for the learner now (its candidates that are not set aside), less those far from the band of their own area: see "which rounds, in what order" (0.151.0) | 2 |
| Shares | `made_shares`: reading 35, number 30, measures 10, stories 10, world 10, other 5. An area short of rounds passes the rest of its share on; an area with no share is used only when the others run out. Areas are read from the skill id (`made.AREAS`) | 3 |
| Spread | Each kind at the learner's step, one below and one above, where it has them (until 0.150.0 the whole set was a step low: the engine's warm-up for a session's first round was read as the learner's step). Never one above for a kind the learner has not answered right yet (0.148.0), unless the set would otherwise be too short to play from; a draft on watch is first made at its first step, whatever step the engine weighed it at, and not at all where its chance there is under 0.4 (`made.first_met`); a negative kind is let off, as its own step may have too few tiles. A template whose `extensions.follows` names an easier kind of the same skill waits for three right answers on that one (`marks.follows`; `FOLLOWS` lists the ones known from the start; Verify refuses a value that is no other id, `FOLLOWS_INVALID`): tiles to choose from first, then one thing to fill in, several only later. Two rounds of a kind at a step, or more when few kinds are open | 4 |
| Fixed | Each round is built once and stored as it will be sent, with what rebuilds it | 5 |
| Checks | Tile ids differ; tiles look different; a choose round has one right tile; a prompt and a spoken line; every picture is there (`pictures/ready.py`; where strata-etch is set and does not answer, the round is dropped, not passed). A failed round is dropped, counted against its kind, and its place filled from the rest of the plan | 7, in part |
| Carry over | An unplayed round of the last good set stays when its kind and step are still wanted and it builds exactly as before | 10 |
| Failure | Fewer playable rounds than the floor: the set is kept as a failed record with its reason, and the last good set stays untouched | 11, in part |

The server asks every quarter of an hour whether the job is due: from 03:00 local time, once a night, and at once on
a server that has never run it or was off at 03:00. The job's result (`GET /api/jobs`) gives learners, rounds made,
carried and dropped, and the reason for any set that failed.

By hand:

```
uv run flashtap rounds make                 # every learner who is due a set
uv run flashtap rounds make --learner Fox   # one learner, by nickname or id; exit 1 if the set failed
uv run flashtap rounds made                 # each learner's set in play and what is left, by area
```

A set holds the rounds a learner may be shown, and for each one its kind, skill, area and step, how far that step is
from the learner's own (one easier, the same, one harder), the engine's chance of a right first answer when it was made,
and whether it was played. It is deleted with the learner
(`docs/data-protection.md`) and is not part of an export or of the player's sync.

## Built (0.129.0): the picker

Code: `src/flashtap/engine/picker.py`, called from `sessions.next_decision`; the column `decisions.picker`; the
settings `picker` (on or off) and `picker_weights`.

The engine still decides when a session breaks, ends or offers a choice of two, and still plays its own canary
trials. Where it would play a round and the learner has a good set, the picker's round is played in its place, with
the policy `picker@6` (`picker@5` in 0.145.0, `picker@4` in 0.141.0, `picker@3` in 0.133.0, `picker@2` in 0.130.0, `picker@1` before) and the reason `made_ahead`, with
`same_after_miss` beside it where the round follows a miss of its kind and step.

| Part | What happens | Plan |
| --- | --- | --- |
| Predicted chance | The learner's first answers on the kind, each one back counting 0.7 of the one after it and an answer at another step half, pulled towards a starting guess worth three answers. The guess is the engine's chance from the night the round was made (through the kept correction for recent form, `engine/correction.py`, where there is one), averaged with the kind's record at that step across all play once it has 20 answers, and never under a lucky tap. Then 0.1 down for each step above the one last played (up for a step below), and 0.01 down for each day since the kind was seen, 0.1 at most | "The predicted chance" |
| A rushed miss | Counts 0.3 of a considered answer in the chance and in the day's rate, and is not followed by an easier round as a considered miss is; from 0.136.0 it also moves the skill estimates 0.3 as far (`bkt@3`, the engine's `utility@64`) | "A rushed wrong answer" |
| The score | Five factors, each between -1 and 1, times its weight (`picker_weights`: learning 1, rate 1, area 0.5, variety 2, miss 1). Learning: new 1, unsteady 0.7, known and away a day 0.4, known and seen today 0.1. Rate: how near the chance is to the one that would bring the day's share of right first answers to 75%. Area: the area's share in `made_shares` less its share of the day so far. Variety: -1 for a kind played in the last three rounds, or over 8% of a day of twelve rounds or more. Miss: after a considered miss, the likelier round | "The choice" |
| The draw | Among the best three by score, by a draw seeded with the session and the decision's number | "draws among the best few" |
| The opener | Any round after two hours with no answer (one session a day: a sitting sooner than that carries on the day's session, so the gentle question comes once or twice a day, not at every sitting; 0.133.0). A set going round gives no gentle opener: its rounds come in their order, after time away too. A round made ahead for the next sitting that turns out to open a session is put back in the set and chosen again (`held.resume`): the highest chances among kinds the learner knows (five answers, 80% of them right, the latest counting most), and among all kinds when none is known | The first of the two rules |
| Stuck | A kind with 12 or more first answers at its lowest step in 14 days, no better than a lucky tap by two standard errors, is left out for a week from the answer that made it so: the 14 days are counted back from that answer, not from today, and a kind's lowest step is step 0 whatever rounds of it are left in the set | "A stuck rule", in part |
| Shown once | A round picked is marked played. A set played through goes round, least recently played first, leaving out the last five shown, with the reason `seen_again` | 11, in part |
| Back after a miss (0.133.0) | A round missed today on its first showing, with one try and no second go, is a candidate once more the same day after five other answers, scored beside the unplayed rounds, with the reason `missed_before`. It comes back once. When it may not be played (its kind is stuck) and nothing else is left for a first showing, the set goes round. Its answer counts half, so the rate factor aims it at the chance that brings the day to 75% with half an answer | "A made round is shown once. The exception" |
| Seen before (0.133.0) | A decision's log says `back` or `again` when its round had been shown before, and `unseen` when it was made ahead and put back before any page had it, which is no showing (the made round goes back to how it was, the log's `before`). An answer to one counts half in the picker's chance and the day's rate. `picker.shown` and `picker.first_showings` give the first showings to whoever counts answers towards making a template live or pulling it | The same paragraph |
| Still as made | A round is played only if it builds now exactly as it was stored, since an answer is judged by building it again. One that does not is withdrawn and another is picked; after five the engine's own round is played. A kind the engine could not play now (taken back since the night, or set aside as closed: draft, disabled, held out, waiting on a prerequisite or a voice) is not played; one the engine only spaced out may be, since the picker spaces rounds itself | 5 |
| Kept apart from the engine's records | A picked round is not remade by `flashtap learners rebuild` or the replay evaluation (the export does not carry the made set), and is not counted as a difference. Its answer is left out of the fit that corrects the engine's chances (`engine/correction.py`), since the engine's candidate for the kind may be at another step. If the picker fails, only what it did is undone (a savepoint) and the engine's round is played | "Every choice is logged" |
| The log | On the decision: the set and round, the predicted chance, the day's rate and answers so far, the weights, each factor, the score, and every candidate with its chance and score (factors for the best ten) | "Every choice is logged" |
| If it fails | Any error in the picker is logged and the engine's round is played. `flashtap set picker off` turns it off | |

## Built (0.132.0, 0.137.0): every line as one whole clip, checked

Code: `voice.py` (`made_lines`, `build`'s `whole`, `check_whole`, `MadeVoice`); `made.make`'s `voiced`.

The last check on a made round is its voice (plan steps 6 and 7). Every line the round can say (the question, what the
speaker replays, each tile's answer, the reveal after a miss, tile names where they are read out, a run as its replay
says it, a sentence's words as they are picked up, what a give-a-number round says of the count), read from the
round as it is stored, is made as one clip, with no head joined to a closing noun. The words said around every round
alike ("Not yet.", "Try again.", "Here is the answer.", the cheers and the rest of the talk) are not a round's: the
voice build makes them, and one missing is said by the browser's voice and drops no round. Clips are kept by their text, so a line said on an earlier night, or already
voiced whole by the voice build, is not made again, unless the voice, the speak model or its settings have changed
since, or the clip's file has gone from the store. Both players say a line's own clip before any join, so nothing in
play changes for this.

| Check | A round is dropped when |
| --- | --- |
| There | a line has no clip (strata-models refused it or failed) |
| Length | a made clip is under 0.1 s, or over 3 s plus 1 s for each word |
| Heard back | not yet: see below |

Each new clip of words is played back to strata-models' `transcribe` role once, and what it heard is kept on the clip
(`heard` in the voice manifest). A line heard as other words (capitals and punctuation aside) is counted and the first
ten are named in the job's result and by `flashtap rounds make`. It does **not** drop the round yet
(`voice.HEARD_DROPS`): a recogniser is weakest on one word out of any sentence, which is most of what a reading round
says, and how often it is the clip that is wrong has to be seen on real nights first. A lone sound, a blend and a
person's recording are not played back. A recording is never judged on its length either.

The job's result gains `voice`: `checked`, `lines` (said by the night's rounds), `made` (clips made tonight),
`misheard`, `misheard_first` and `unheard` (the recogniser did not answer: the clip is not asked about again that
night, and is tried the next time a night's round says its line). The recogniser is given two minutes a clip, and after
three clips in a row with no answer no more are played back that night, so a stuck recogniser cannot hold the job.

No database transaction is open while a round is voiced (0.142.0): the first night of new lines takes half an hour, and
Postgres ends a session idle in a transaction after two minutes. The set is still written in one commit at the end.

When strata-models does not answer as the job starts, `voice` is `{"checked": false}`: the rounds are still made and
are said as they are today (a head and a noun joined, or the browser's voice). A set is not failed for it, so one
night without the GPU does not leave a learner on yesterday's rounds.

The voice build's sweep of everything a template could say still runs: the present engine still builds rounds in play
for a learner with no set, and those need its clips.

## Built (0.130.0): ready drafts on watch, the hold list and negative rounds

Code: `src/flashtap/engine/marks.py`; the columns `made_rounds.watch` and `made_rounds.negative`; the setting
`made_hold`. The plan's phase 1 step 6 (the mark), phase 2 night job steps 2 and 9, "The choice", and phase 3 step 1.

| Part | What happens |
| --- | --- |
| Ready | A template that has never been live and whose latest version has a clean review: nothing found, or minor points only on a version revised since an earlier review (`templates/reviews.py` applies that rule when it keeps a review). No trial slot and no approval |
| On watch | The night job weighs a ready draft as it weighs a live kind (since 0.148.0, except that it counts as teaching nothing: below), so the pathway, its prerequisites and its voice decide whether this learner may meet it. Since 0.146.0 it also waits for every skill the curriculum puts before its own (`engine/waits.py`; since 0.153.0 in teaching order, so what usually comes first counts as well as what is needed), one that only another draft teaches included: the engine passes over a prerequisite no live kind teaches, which let a hard spelling round reach a learner on first letters. Its rounds are marked on watch: at most a fifth of the set, and three rounds of one template until it has six answers from anyone |
| The hold list | `made_hold` (default `stories,lessons`): templates, kinds and groups the night job never makes, live or draft, whatever their review says. A name may use `*`; the groups are `stories` (kinds named `story_...`, and templates of the story overlay generator) and `lessons` (`lesson_...`, the lesson overlay generator); `none` holds nothing. A held area's share passes to the others. Since 0.147.0 the engine leaves them out too (`marks.held_now`, read at each decision: its own rounds, the choice of two, a round kept for a reload) and so does Mixed; before, a held kind could still be played where the set had nothing to give. A kind asked for by name is still served, which is how a grown-up sees whether it is mended |
| The negative mark | A template carries `extensions.negative`: `true` for every step, or the list of steps, counted from 0, that ask for the one that is not, is different or is wrong. Verify refuses any other value (`NEGATIVE_MARK_INVALID`). The built-in kinds Odd start, Odd rhyme, Fix the story and Not in the story carry it in code (`marks.NATIVE_NEGATIVE`). Since 0.144.0 the steps a review named (`negative_steps`) count too, when the writer left the mark out |
| Negative rounds in a set | At most a tenth. One is made only with three tiles or more, and only once the learner is steady (five answers, 80% of them right, the latest counting most) on a kind that asks the same skill as a positive question, where there is one |
| In play | A round on watch is played while its template is still the version made, not retired, not made live, and not held; its decision carries the reason `on_watch`. Its answer is judged and counted like any other |
| The picker (since `picker@2`) | A negative round is not played within five rounds of another, nor straight after a miss. Neither a negative round nor one on watch opens a session or follows two hours away. Each rule gives way only when it would leave nothing in the set to play, since nothing is built during play. The log keeps both marks for the pick and for every candidate |

```
uv run flashtap set made_hold "stories,lessons,find_*"   # hold more; `none` holds nothing
uv run flashtap rounds made                              # each set, with how many rounds are on watch and negative
```

The two-stage trial is retired (0.143.0, the plan's phase 3 step 7): no session draws a trial round, and its
routes, queue, slots and settings are gone. A template it left in `trial` is taken back to draft by the night job
before it settles (`watch.release_trials`), so it is a ready draft like any other and goes on watch when first
made. A live template that had a later version on trial keeps playing its live version; the later version goes
live by a publish by hand. Kept, so that older sessions replay: the engine's trial draw (no session is
given slots any more, and one begun with some has them ended at its next decision), `Attempt.trial` and the `trial_*` columns.

## Built (0.131.0): some rounds are marked for a review

The reviewer is strata-agent's round review (its `docs/round-review.md`), the one that reviews drafts: it sees the
board as drawn, tries each round before it is shown the key, and puts rounds to a second model blind. Flashtap
builds no reader of its own (the owner, 2026-12-31); it says which rounds wait and acts on what comes back.

Code: `src/flashtap/engine/madereview.py`; the columns `made_rounds.review`, `review_notes` and `reviewed_at`;
`reviewkit.make_template(exact=)` and `flashtap kinds kit --template ID@V --rounds`; `GET /api/v1/made/reviews/due`
and `POST /api/v1/made/reviews`, with `flashtap rounds due` and `rounds reviewed` for the same by hand.

| Part | What happens | Plan step |
| --- | --- | --- |
| Which rounds | Every made round on watch or of a template nobody has answered yet, and one in ten of the rest, drawn at random when the set is made. A carried round keeps the review it had. Only a round of a stored template is drawn, and not one made for a single skill of a template that serves several (the story and lesson overlays), which a kit cannot rebuild yet | 8 |
| What is asked | The rounds waiting, by template and stored version, each as its step and seed. A built-in kind's round is built from its first stored version and carries the kind's own version in the code, so the stored one is looked up (`made.template_versions`, 0.153.0). The same round made for two learners is asked for once, and nothing of a learner is sent | 8 |
| The kit | `flashtap kinds kit --template ID@V --rounds 0:123,1:456` writes a review kit holding exactly those rounds in place of a sample, so the reviewer sees what a learner will | 8 |
| What comes back | For each round the kit held: `clean`, `minor` or `major`, with the findings, the reviewer's run and whether the blind solver disagreed. A blocker, a major or a doubt about the keyed answer withdraws the round for every learner it was made for; such a finding on the whole kind withdraws every waiting round of the template. Nits are kept and the round is clean | 8 |
| The next night | A template with a withdrawn round is not made the next night, one night only. A round put back (0.162.0, below) no longer counts | 8 |
| Until it comes back | The rounds stay `due`. From 0.141.0 the picker keeps a `due` round back (not one from a quick rebuild, which may be played before its review) while any other may be played, a round seen before included, once a reviewer has sent something back in the last 36 hours (`madereview.at_work`); with no reviewer at work they stay in play, so a night with none is not a failed night. A round played before it was reviewed keeps `due`, which is how the weekly report counts it | |

```
uv run flashtap rounds due [--json]        # the rounds waiting, by template
uv run flashtap rounds reviewed FILE       # take in a JSON list of reviews
uv run flashtap rounds made                # also says how each set's reviews stand
```

## Built (0.138.0): the stuck rule at night, a first set, and the rebuild by hand

Code: `engine/made.py` (`without_stuck`, `withdraw`, `quick`, `rebuild`); the column `made_rounds.quick`; the job
`rounds_make` with the options `size` and `templates`; `flashtap rounds rebuild`.

| Part | What happens | Plan |
| --- | --- | --- |
| Stuck at night | A kind the picker's rule calls stuck is not made. The kinds on the skills it rests on (the skill graph's prerequisites) are made in its place: one the engine had only spaced out joins the plan, and each is weighed at least as the stuck kind was. A kind the engine has closed, or one on the hold list, stays out. The set's counts keep how many kinds were stuck, and the job's result and the command name them | "A stuck rule" |
| Known at night | A kind the engine would play at its top step, with 19 of its last 20 first answers right, is made only when the engine says its review is due, or to open a sitting with (0.151.0) (`spaced_review`: the skill is mastered and its recall has faded). Fewer than 20 answers is not known. A known kind that a stuck kind rests on is still made, one named in a quick rebuild is made, and when the other kinds cannot fill the set the known ones do. The set's counts keep how many were left out, and the job's result and the command name them (`made.without_known`) | "Known rounds go to spaced review only" |
| A first set | Adding a learner queues the quick size for them, which for a learner with no set makes a whole one at the step their record starts at, so there is something checked to play before the first night. If it fails the engine serves them and the night tries again | 1 |
| Withdraw | The named kinds leave the set in play at once: unplayed rounds are removed; a played round keeps its row and is marked withdrawn, so it is never picked again, even when the set goes round. Nothing is made | 12 |
| Quick | Every unplayed round of the set in play (or only the named kinds') is built again from what it stores. One that builds the same and passes the checks stays. One that does not (its template, a picture or a line changed) is made again with a fresh seed, up to three, checked, and put in its place in the same set; with none that passes, it goes. A round of a kind no longer played, held or stuck goes. A round keeps its on-watch and negative marks. A named kind the set has no unplayed round of gets two at the learner's step. A round it makes is marked `quick`, and the next night makes it again and does not carry it | 12 |
| Full | The night job, for one learner or everyone who is due | 12 |

A rebuild never touches a played round; a quick rebuild lands in one commit in the set already in play, so play
carries on through it, and a rebuild that fails leaves the set as it was and says why.

```
uv run flashtap rounds rebuild withdraw --template oclock_only          # out of every learner's set, now
uv run flashtap rounds rebuild quick                                    # make again whatever changed, for everyone
uv run flashtap rounds rebuild quick --template oclock_only --learner Fox
uv run flashtap rounds rebuild full --learner Fox                       # as `rounds make --learner Fox`
```

`--template` takes a kind or a template id and may be given more than once. The same runs as a job: `rounds_make`
with `{"size": "quick", "templates": [...], "learners": [...]}`.

The button is on the Rounds page (0.152.0, below). Not in this part: the agent review a quick round waits for (no round is reviewed by an agent yet, so the mark only stops the round being carried).
Withdraw lasts for the set in play: the next night makes the kind again unless its template was fixed or taken back.

## Built (0.134.0): the weekly report

`uv run flashtap rounds report [--days 7] [--json]` (`src/flashtap/engine/weekly.py`) prints the report where
Flashtap runs. It names learners by nickname, so its output is never committed or pasted into a pull request. Nothing
is stored for it: every figure is counted from the sets, the made rounds, the picker's log and the answers, so any
week can be printed again. `--days` is from 1 to 3660 (0.138.0); anything else is refused in words.

| Figure | How it is counted |
| --- | --- |
| The night job | Sets made in the week, good and failed with the reason; rounds wanted, made, carried over and dropped by a check (each set's counts); rounds withdrawn by a review; rounds played, and of them how many were still `due` a review (shown unreviewed) |
| Predicted chance against the result | Each answer to a round the picker chose, in five bands of the chance it logged: how many, the mean prediction, the share right first time |
| The day's rate | For each learner, each play day of five answers or more against the 75% target, and how many came within 10 points |
| Stuck and known | The share of the week's answers on a kind that was stuck when asked, and on one already known, by the picker's own rules read from the answers before it |
| The next sitting | Of kinds met again in a later session than the last one they were met in, the share right first time at that meeting |
| New skills | Skills a learner first answered a round of in the week |
| On watch | Answers to made rounds on watch |

Since 0.139.0 it also gives the templates made live by play, those pulled with the reason, the uses of "Not this"
and the templates over three weeks on watch. Not in it, because nothing produces the figure yet: first-answer rates by
time to first tap.

## Built (0.139.0): play makes a template live or pulls it

`engine/watch.py`, run by the night job before it makes the sets (`watch.settle`), and the table `watch_events`,
which keeps each step with the counts it was decided on. It names templates, never a learner.

| Rule | What is built |
|---|---|
| Counted | The first answer to the first showing of a made round on watch, at the template's latest version, from any learner. Left out: a rushed answer, one struck by a grown-up, one to a round shown before, a round left unanswered |
| Made live | 15 counted answers and a share right clearly above chance: guessing at the rounds' mean one-in-N would do as well less than one time in twenty (9 of 15 at three tiles, 12 of 15 at two). It must pass the checks a grown-up's publish does, its clips included; one that fails them is pulled with that reason, but one short only of clips stays on watch until a voice build has made them (`waits_for_voice` in the job's result). Its rounds still waiting lose the watch mark, so they go on being played |
| Pulled | 6 counted answers and a share right no better than chance, or "Not this" on a template on watch. Back to draft, its unplayed rounds withdrawn from every set, its played ones not shown again, and not made again until a later version has a clean review |
| A version moved on | Answers to one version decide nothing about a later one: a version saved, or a publish by hand, while the night job is checking wins |
| Three weeks | From the night it first entered a set, whoever made the set (`made.make` records it). Past that with nothing decided, and only while it is still on watch, the limit of three rounds a night is lifted and the weekly report names it |
| "Not this" | `flashtap rounds not-this TEMPLATE [--note WHY]`: the template's unplayed rounds leave every set; one on watch is pulled, a live one stays live, a draft never made is left as it is. Each use is logged |
| To look | `flashtap rounds watch [--settle]` lists each template on watch with its answers so far; the job's result has `watch` |

The template store commits on its own connection, so a step and its row in `watch_events` are two commits: the row
is tried twice, and a pull whose row is lost is pulled again the next night. A publish by hand in the instant between
the night job's last read and its write is not caught (the store compares nothing on publish).

Own choices, not the plan's: "clearly above chance" as the one-in-twenty tail; a board with no tiles to tap held to a
chance of one in five; settling at night, not at the fifteenth answer.

## Built (0.139.0): "Not this round" in play, and the page of tomorrow's rounds

`engine/tomorrow.py` over `watch.not_this`, `GET /api/v1/made/rounds` and `POST /api/v1/made/not-this`; in the web
app `web/src/NotThis.tsx`, the Rounds page (`screens/RoundsScreen.tsx`, `/rounds`) and a corner of the Play screen.

| Rule | What is built |
|---|---|
| The page | Every round made and not yet played, across all learners' sets, one row for each distinct round (kind or template, version, step, seed) with how many sets hold it; templates newest on watch first. It names no learner. Each row opens the round as a learner meets it (`/review/round`), where nothing is recorded, and has "Not this" with a note |
| In play | Beside "Why this round" on a round from a made set only: a control that answers to a press held for a second and a half (a tap does nothing; a longer hold is as good, so no exact timing is asked), then a sum of two numbers from 6 to 9 to type, then the note. Play moves on with nothing answered |
| What it does | The unplayed rounds of that template, or of that built-in kind, leave every set at once. A template on watch is pulled as above; a live template and a built-in kind stay, and are made again the next night. Each use is logged in `watch_events` with the note and the counts, and a pull of a strata-agent draft goes back to its authoring run (`verdicts.tell`) |

Limits, as built: a round already on screen when its template is withdrawn is still answered or left by the
learner; the decision after an answered round is fetched while the learner looks at how they did, so a round of the
same kind fetched then is stepped past by Play unseen, not withdrawn (Play waits for that fetch; if its reply is
lost after the server kept the decision, the round is shown once, since a logged decision is never replaced); the preview of a lesson round draws the template
at that step and seed, not the skill the set's round was built for (stories and lessons are on the hold list by
default, so none is made); where Next counts down by itself, "Not this" on a round already answered has only that
long.

The hold is a stand-in for strata-react's `HoldToConfirmButton`, which is exported only from `strata-react/game`
(strata-react issue 763).

## Built (0.151.0): which rounds, in what order, and rounds to open with

Code: `engine/aim.py` (the bands, the soft edge, the waves and the order); `made._Night.openers` and the column
`made_rounds.opener`; `picker@6`.

| Part | What happens | Plan |
| --- | --- | --- |
| A band for each area | Reading, number and each other area has a band of its own: a band opens once two thirds of the skills practised in the one before are shown, counting that area's skills only. A kind the engine set aside only for its band (`later_on_path`) is made when its own area has got near, and is then played: its prerequisites have been shown, which the engine asks first. An area whose first round sits high up waits until the learner has got that far over every area | "The level is worked out for each area" |
| The soft edge | Each night a kind in its area's band is taken, one a band away has an even chance, one two bands below one in ten, and one further below one in fifty. Nothing more than one band above is made, so a short area passes its share on. When the kinds taken are too few to fill the set at two rounds each, the nearest of the rest join. A kind due for review or for its transfer check, and one made in a stuck kind's place, is taken whatever its band | "the edge is soft" |
| The order | Inside an area: the waves (`aim.WAVES`, by template id), then new before unsteady before known, then the engine's weight. A kind in no wave comes after the waves, and so does one the learner knows. What a stuck kind rests on comes before all | 3 |
| Rounds to open with | Ten of the set (a quarter of it, when a smaller set is asked for by hand) are on kinds the learner knows (`picker.known`), the likeliest right first, at the step last played or below, made even when no review is due. Never on watch, never negative, never a held or stuck kind. Fewer when no kind is known yet. They are made first and marked `opener`; the counts keep how many | "every set holds at least ten rounds fit to open with" |
| The picker keeps them | The first question after two hours away is one of them while any is left. At other times they are left alone while another unplayed round may be played, and are played before the set goes round. The log marks them `kept` | The same |

The chances of the soft edge (1, 0.5, 0.1, 0.02) and the quarter are first guesses, not from play.

## Built (0.152.0): the rebuild's button, and how the last run went

Code: `engine/tomorrow.py` (`rebuild`, `latest`); `GET` and `POST /api/v1/made/rebuild`; `web/src/Rebuild.tsx` on the
Rounds page.

| Part | Now | The plan |
|---|---|---|
| The sizes | "Make again" asks for quick or the whole night job; on a row it makes that one kind again (quick). Withdraw stays "Not this" | 12, "from a button on the grown-up's page" |
| Asked twice | The same rebuild asked for while one like it waits or runs is that one, not a second | |
| How it goes | The latest `rounds_make` job, the night's own included: waiting, making, made, or not all made with the reason each set was not. It names no learner, and a job that stopped says only that, since its error may hold a path (the job's record has it) | "a failure shown to the grown-up" |

## Built (0.162.0): putting back a round the review withdrew

Code: `engine/putback.py`; `GET /api/v1/made/withdrawn` and `POST /api/v1/made/put-back`; `web/src/Withdrawn.tsx`
under the list on the Rounds page. Asked by the owner, 2027-01-01: some withdrawals are judgement calls, so look at
them the next day and carry over the ones that are fine.

| Rule | What is built |
|---|---|
| What is listed | Made rounds a review withdrew in the last three days and nobody played, one row for each distinct round, with what the review found. Not the ones "Not this", a pull or a failed rebuild took out |
| Put back | For every learner it was made for: unplayed again and `clean`, so it is not reviewed twice and no longer counts towards its template sitting out (`madereview.held`). Once the night has run it is moved into the newer set, unless that set holds the same round already. The findings stay on it, with when it was put back |
| Kept the next night | For three days a round put back goes on to the next set, and through a quick rebuild, even where there is no place for it: its template may still sit out for another of its rounds. The set may be that much longer. A kind on the hold list does not |
| Refused, with why | Its kind is on the hold list; its template is retired, pulled or gone; its template or kind has changed since, so it would not build as it was |

The weekly report counts a round put back as reviewed `clean`, not as withdrawn.

```
uv run flashtap rounds withdrawn [--json]  # what a review withdrew, with its id and findings
uv run flashtap rounds restore ID...       # put those back
```

## Built (0.148.0): built-in kinds on watch, and what an unplayed draft may not do

`marks.WEIGHED`, `made._Night.stored`, `template_policy._needs`, `policy.from_template`.

| Rule | What is built |
|---|---|
| Built-in kinds | A never-live built-in kind with a clean review goes on watch like any other template, unless it was taken out of play (`rounds.DISABLED`). Its rounds are made from the stored version that was reviewed, and so are those of a live built-in kind published at a later version than its first. The built-in road always builds version 1, so no repair to such a kind was ever played. The decision carries the reason `as_stored`, which is how a reload and the judge build it from the store again (a replay skips made rounds, as it does all of the picker's) |
| A draft teaches nothing yet | While it is weighed a ready draft has the status `watch`, which is never stored. No live kind waits for a skill that only drafts teach, and drafts do not count towards the band a learner has reached. A draft still waits for the skills its own main skill rests on, those other drafts teach included, so new rounds come in order; it does not wait for a secondary skill only drafts teach, which could close two drafts on each other |
| No taste of a harder band at night | The one-in-six turn given to a harder band is meant for one round. Drawn for a whole set it cut the set to a few kinds |
| Made live | The kind's own status is set with its template's |

Limit: with no set to play from, the engine's own fallback still builds a live built-in kind's first version. Changing
that changes what old decisions replay to, so it needs a new `utility@N`.

## Not built yet

In the plan's order. Each is a later change.

- **The rest of the picker**: the engine's own choice is still worked out for every decision, so the time a choice
  takes has not fallen yet.
- **On watch**: a voice build for a draft when it first goes on watch (its lines are spoken by the browser's voice until one runs).
  The built-in negative kinds keep their two-tile steps in play by the engine; in a made set those steps are left out.
- **Voice**: a misheard clip dropping its round, once real nights say how to set that check; the voice build's
  sweep retired with the present engine.
- **Checks**: the three layers of instruction; wrong tiles that differ in meaning, not only in look.
- **The agent review, in full**: rounds of the kinds that
  are no stored template; rounds made for one skill of a story or lesson overlay (the kit takes no target skill).
  strata-agent runs the review (`strata-agent round-review --made`); its nightly run is set up where it is deployed.
  Rounds a quick rebuild makes are not drawn for a review until the next night carries them.
- **After the shared recommender** (0.153.0: the draw is `engine/draw.py`, no decision is copied to its log): dropping
  that log's three tables, which still hold the copies made before, when the owner says so.
- **The learned fit**, and the tap measures beyond the summary of 0.128.0.

## Phase 1 beside it: guessing pays less (0.135.0, 0.140.0, 0.145.0)

Built: a break that ends on right first answers (`/break?right=3`, six rounds at most), `tries` 2 by default (one tap
at two tiles), the board open after 4 seconds at most, `settle_ms` after a wrong tap, and the ready light on a choice
board (0.140.0: red "Wait" while a tap cannot count, green "Go" once it can, a pulse for each press it could not
take, the settle after a miss included; the arrangement boards have none yet).
Built in 0.145.0: the three layers of instruction (`src/flashtap/cues.py`: a sign beside every question, a short cue of
a few words where the board shows the rest, the whole sentence on a kind's first three rounds and after a miss) and
when a board opens: at once on a known kind (five rounds, the last two right), once the short cue is said on any other,
and once the whole sentence is said where the answer is in the words or a sound. Rounds from a player journey and
rounds played by hand carry no cue and play as before. Not built: review refusing a template with no cue (few have one
yet), and the pause for a burst of taps on red, which waits for two weeks of counts.
Also in 0.145.0: another round of the same kind and step straight after a miss, where the set has one (the night job
does not make one on purpose yet); two right in a row to leave a two-tile step (`utility@65`); Letters' names read and
its wrong pictures far from the answer until its third step; quarter past and to held until O'clock and half past has
been steady at its top step. The `negative` mark is built (0.130.0, above).
