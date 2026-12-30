# Progress log

## 2026-12-01: The voice made as needed, and in two clips where a sentence ends in a noun (0.45.0)

- A voice build makes only the kinds some learner can reach, one band of the pathway ahead (`policy.within_reach`, `jobs.reachable`); a session start and a player sync with answers queue one. A learner at the start needs about 2,400 lines, against 33,400 for every kind.
- Half of those 33,400 were "X or Y?" for every pair of kinds, and most of the rest end in a picture's word, a number or a time. The owner asked for templating with only nouns swapped in, to avoid choppiness, and the gaps tuned: a sentence is cut once, before the noun phrase that ends it, and both clips are made with 0.02 s of silence at their ends. All lines are now 12,654 clips. Whether the joins sound right is the owner's ear to judge once the server has made them; whole-sentence clips made before stay in use where they exist.
- Left: the talk lines with a learner's nickname could be cut the same way ("Brilliant," + "Fox!"); a head said before a noun may fall in pitch as if the sentence ended.

## 2026-11-30: A pathway, known topics mixed in, questions in stages (0.44.0, `utility@23`)

- Each kind already waited on the skills it builds on (`policy.needs`), but those chains are one or two steps deep, so a learner quick at the first steps had nearly every later kind open at once: a simulated strong learner on `utility@22` met coins at its 40th round and no letters in 120. The pathway (`engine/pathway.py`) puts every kind in one of seven bands in the programmes' order; a band opens once two thirds of the band before is shown, judged from that band alone, so a skill forgotten far back closes nothing later.
- Mixing known topics in costs learning on simulated learners, which gain nothing from review beyond what BKT's forgetting gives them. Skills learnt in six sessions, 60 learners: `utility@22` 3.27; bands alone 2.28; bands with one round in three on a shown topic 1.93; one in two 1.30. One in three was taken as the owner asked for old topics mixed in; it is a number to turn (`FAMILIAR_AFTER`, `FAMILIAR_WINDOW`).
- At most three topics being learnt at once (`LEARNING_MOST`): new kinds wait until one of them is shown.
- Sound talk's "first sound in bus, main sound in sun" came from a sound with no clip on the server: the web app falls back to an example word when a `/sound/` has no clip, and Sound talk's example words can be the very pictures on the tiles. The rounds that say sounds now wait until every sound is voiced; the deployed server's missing clips are to be checked.
- The voice sweep (two million rounds, about four minutes of one core) is kept in `lines.json` beside the clips under a hash of the package's Python and packs: a server restart no longer sweeps, and the integration suite sweeps once for all three voice builds instead of three times at once, which had passed Windows CI's 300 s limit.
- A staged question (`Round.lead`) is said before its choices appear, the tiles kept in the layout (`invisible`) so nothing moves when they come. Only Same first sound uses it so far; any round with a premise to explain can.

## 2026-11-30: Measures, money, 3-D shapes and turns (0.44.0)

- A picture that is a measure is sent as data (`Round.drawing`, `Option.drawing`) and drawn by strata-react, not as an emoji or a picture name: a length, a balance's tilt, a water level or a coin's size is what the learner reads, so it has to be drawn to scale, and the same data draws it on the Flashtap player.
- Coins are drawn to their real sizes relative to each other (`to_scale`) when they are compared, so Worth more can set the 2p beside the smaller 10p; Name the coin draws the coin alone, filling the picture.
- Each trap waits for its step: the bigger thing on a balance from Heavier's third step, the bigger coin from Worth more's third, the other way round from Turns' third, so the first steps teach the reading before the trap tests it.
- The big balance and the row of cubes are drawn wider than a coin or a shape (`Board.tsx` `SHOWN_WIDTH`): at the width of a coin, a row of four cubes on a frame of ten was too small to count.
- Left for later: measuring in units other than cubes, adding coins, position words (above, behind, left of).

## 2026-11-30: The Flashtap player's sync (0.43.0)

- The server runs the sync itself, as a job on the queue it already has (an hourly ticker queues it), rather than a systemd timer beside it: one place to see each run (`GET /api/jobs`), retries for free, and nothing more to set up on the owner's server than two environment variables.
- A full sync is due once a night by a stamp file, not at the nightly restart: a restart is a deploy, not a clock, and a server off all night still syncs in full within 36 hours.
- A journey with an unvoiced line is held back alone, and the job tries again every 15 minutes: the voice build that makes the line runs at the same start, so the first try often comes before it.
- Requests are batched in hundreds: each id, file or learner is a D1 statement or an R2 lookup on the Worker, and a free plan limits the work in one request.
- Played end to end against `wrangler dev`: push, two rounds on the Worker, pull; the Worker was left empty, a clip was served from its R2, and a cleared password let the name be claimed again.

## 2026-11-30: Hearing and reading words (0.42.0)

- The words pack already had about forty decodable pictures split into their sounds, enough for every kind here; adding words would have changed the draws of every kind that picks from the same categories, and bumping the words pack moves every kind's content versions, so none were added. The lexicon now carries each word's sounds (`Thing.sounds`).
- Sound talk's first step lays out pictures whose first sounds all differ, so the first sound alone is enough: the easy lead-in. From the next step a picture starting the same is always there, so the rest of the word has to be heard; Read the word does the same with the first letter, and that one is the trap for `first_letter_guess` (a picture starting with the same letter, cap or chips for cat).
- Nothing yet plays saying a letter's sound (`literacy.gpc.sound_from_grapheme` needs speech input), so a kind that waited on it would wait on its prerequisites only; Read the word and Tricky words wait on Sounds instead (`grapheme_from_sound`), with the reason in the edge.
- Rhyme opens on the first words alone, as Letters and Sounds Phase 1 does rhyme before any letter. It is the one new kind a learner meets before the letters.
- Robot talk is the one kind with two tiles at every step (yes or no). It was chosen as Sound talk's transfer because it turns the task round (the word is known from its picture; the sounds are to be judged), which a third picture-finding round would not.
- A sentence at a picture's size filled a phone in three lines; Missing word shows it at title size.
- The voice sweep builds about 32,000 rounds a kind; Rhyme first took 3 ms a round (its word lists rebuilt each time), which pushed the sweep tests past their 300 s limit when four ran at once. The lists are cached per word now (0.4 ms), and the ten kinds add about 32 s of one core to the sweep.
- Numbered 0.42.0: the player's PRs took 0.38.0, 0.39.0 and 0.40.0, and #87 0.41.0. The policy stays `utility@21`, as neither of those changes the engine.

## 2026-11-30: The Flashtap player's Worker and page (0.41.0)

- A round's answers reach the page. The plan had kept them on the Worker, but the shared board says at once whether a tap was right and shows the answer after the last try, as on Flashtap, whose page has always had them; asking the Worker on every tap would put a round trip between a child's tap and its answer. The Worker judges each first answer again from its own copy, and Flashtap judges a third time on import, its verdict standing.
- The Worker keeps a journey's rounds one to a row and the rest as one row: a journey with a few hundred rounds is a few hundred kilobytes of JSON, and parsing it on every request would spend much of the free plan's 10 ms of CPU.
- The rule's state is plain JSON in the learner's row with the round on screen, keyed by the visit and the round's number, so a reload or a lost reply gets the same round back, not a new one the rule counted.
- The page waits for every answer before asking for the next round, since the rule moves on the answers; the first version of its queue never sent anything after its first empty drain (a `??=` whose promise finished before it was assigned), which playing it in a browser against `wrangler dev` found and a test now covers.
- The Worker's types are Flashtap's: two routes (a learner's journey now, and an activity import over HTTP) put `Journey` and `Activity` in the OpenAPI schema, and both apps' TypeScript comes from the one generated file.
- Played end to end in Chromium against `wrangler dev` with a local D1: a name claimed, three rounds of Same number (right, right, wrong), the rule stepping up twice and down once, and the Worker's activity read by Flashtap's `Activity` model.
- Miniflare 5 (the beta wrangler 4.169 runs) takes a new configuration shape; the tests use Miniflare 4, whose workerd supports compatibility dates to 2026-07-30, so `wrangler.toml` says 2026-07-01.

## 2026-11-30: The shared play UI (0.40.0)

- The play UI is `web/play/`, inside `web/`, not a root npm workspace beside it: the server's deploy rebuilds `web/` only when it changes, with `npm ci` there, and a workspace would have needed that changed on the server for no gain. The player's page will be a second Vite build in `web/` over the same folder.
- `web/play/` imports nothing from `web/src/` except the generated API types, so the player can build it without Flashtap's client, its query keys or its screens. What each app owns is passed in: the rounds through a `RoundSource` (next, answer, rate), the clips through `ProvideVoice`, the talk pools through `ProvideTalk`. The round loop's cache key is the caller's (`visit`), so the board no longer clears Flashtap's query cache itself.
- The round source has no `pick`. A choice of two kinds is a decision of Flashtap's engine session, logged with its candidates; a journey is fixed ahead of time, so the player has nothing to offer a choice between. Picks stay in `PlayScreen.tsx`.
- The move changed no pixel: 310 of 310 visual baselines match, and the web tests ran unchanged but for their imports.

## 2026-11-30: Journeys for the Flashtap player (0.39.0)

- A journey is the engine's scoring run once, not a second planner: `decide` with a fresh session gives every kind's candidate with its step and its set aside, so the journey opens exactly what the engine would and starts each kind where the engine would play it. The cost is that a new learner's journey holds only the four first steps; the next plan opens more.
- The voice build voices only the seeds its sweep goes through, so a journey's rounds are drawn from those seeds (`voice.swept_seeds`); otherwise a round with a seed past the sweep could say a line nobody voiced. The clip check is then a check on the manifest, not on the seeds.
- The rule's shuffle uses mulberry32, not Python's `random`, so the Worker can copy it exactly in TypeScript; checked against the reference JavaScript under Node 26.
- `flashtap player rehearse` (30 simulated learners, 2 sessions on Flashtap first, then 60 rounds of their journey, seed 1, each with their own numbers): 70% of first answers right in the lowest ability band, 76% in the middle and 83% in the highest; the lowest band skipped about 3 topics in 60 rounds, the highest about 1. A journey with 6 rounds a step showed rounds again about 7 times in 60 rounds for the lowest band, which climbs and falls through the same steps most.

## 2026-11-30: The Flashtap player, one log for two players (0.38.0)

- The engine decides every round from the learner's whole log, so it cannot run in a player that syncs nightly; the player gets a fixed step rule whose numbers the nightly job sets per learner, and the engine stays where the log is (docs/player.md).
- A player answer is an ordinary attempt (`asked = "player"`) rather than a table of its own, so estimates, replays, exports and reports needed no change; only the path moves are new. Flashtap judges each again from its rebuilt round, as it does a browser's, so a player with a wrong key cannot write a wrong first answer into the log.
- Spike: PBKDF2-SHA-256 under wrangler 4's local workerd took about 2 ms at 10,000 iterations, 15 ms at 100,000, and Node 26's WebCrypto 8.5 ms at 50,000 and 18 ms at 100,000. The free plan's CPU limit (about 10 ms a request) fits 50,000. Local workerd did not refuse 600,000 (88 ms); the deployed runtime's limit of 100,000 is prior knowledge, not checked here.

## 2026-11-30: Counting on to 100, in 2s, 5s and 10s, and number words (0.37.0)

- Counting across a decade had a strong edge only from saying the number names, which no kind plays, so `needs` would have opened Count on for a brand-new learner; it now waits on one more and one less (Missing number) too. Number words wait on Letters as well: a word to read is no use before letters' sounds are.
- Teen reversal (21 for 12) finally has a kind that offers it, Count on across 10 and 20, but it is not a probe: a probe must offer its trap at every step from its own, and Count on's last step always leaves a ten missing.
- A group of ten drawn as one row read as ten things to count in ones; drawn as two rows of five in a box (a ten frame), it reads as a ten (`GroupsView`).
- Number words are not read aloud on their tiles: hearing "eighteen" on hover would make the round matching sounds, not reading.

## 2026-11-30: More and fewer, bonds, doubles, adding and taking away (0.36.0)

- Bonds to 5 opened for a brand-new learner and took over the first runs: seeing a number as two parts had no strong prerequisite, so its bonds were ready from the start. It now waits on giving a number (`maths.cardinality.give_n`), which is how a part is counted out.
- More or fewer's trap only shows when a group can be spread: one picture cannot, so the trap step draws groups of 2 or more. On a tile at its own picture size each picture wrapped onto its own line and the spread group was a column like any other; the tile draws the group at title size (`GroupView`), packed tight or spread, so the group with fewer runs as long or longer.
- Take away drew crosses in place of the pictures taken away, which hid how many there had been; every picture is drawn, those taken away faded under a cross.
- The voice sweep has to reach every line, so each kind's feedback names one number ("Yes! 5 is more.") rather than the whole sum.
- With counting known, More or fewer and Doubles now share the chance a transfer probe had; the engine test that waits for one runs 1,000 seeds, not 400.

## 2026-11-29: Halves and quarters (0.35.0)

- The Year 1 audit (docs/curriculum-year1.md) found about twenty goals with no round: most of number beyond 10, addition and subtraction, fractions, measures, money, 3-D shapes, blending and the rest of phonics past initial sounds. Fractions came first, as asked.
- Sharing between two plates cannot be a place round: a piece that either plate may take would make two arrangements right, which `mechanics.check` refuses. Share fairly is a tap among shares drawn side by side instead, and Half of is a give round with a plate (any half of the pile is right).
- A shape cut in two that is not cut in halves is the trap every shape round offers first, so `unequal_parts` is probed at every step.
- The quarter clock kinds wait on a quarter of a shape through a strong edge, not a special rule: `needs` already reads strong prerequisites, and a utility@17 decision is remade on the graph without the fraction skills, which takes the edge away with them.

## 2026-11-29: Telling the time in full, and a balance of areas (0.34.0)

- Setting a clock is judged by the server like a tap: every time on the minute hand's grid is an option (144 at five minutes), so nothing new is needed to judge it, and the traps and misconceptions carry over. The payload is larger (about 30 KB for five minutes); judged worth it against a second judging path.
- React Aria's slider hooks clamp and work along a straight track (`useSliderState`, `useSliderThumb`, read in node_modules), so SetClock takes its keys from `useMove` and reads the pointer itself; recorded in strata-react's file comment.
- The owner found play "only or mostly only" time and date questions on `utility@16`. The cause: 16 time kinds opened at once, each a new skill scoring high on learning and the ahead bonus, and time is 40 of 76 kinds, so even the uniform share went mostly to time; a simulated strong learner had a run of 32 time rounds. `utility@17` caps an area at two of the last six rounds while another is open, spaces new skills three rounds apart while the last is still new, and spreads the uniform share by area: time 51% to 29% after it opened, longest run 32 to 4. A third (two of six) was chosen over a half (three of six: time 43%). It costs simulated learners about one skill in six sessions (16.9 to 16.0); they never tire of an area, so the gain from a mixed run is not in the simulation.
- The voice sweep grew from 105 s to over 200 s with the new kinds; Set the clock's kinds are swept at one number of choices with 1,500 seeds and the other new kinds at their most choices, for the same 16,180 lines in 143 s. Keeping their steps at fewer seeds lost 318 lines, so they keep every seed. Under coverage the sweep still took 271 s of the 300 s test limit, so the kinds are swept in parallel processes (29 s on four cores; the server's voice build gains the same).

## 2026-11-29: Telling the time (0.33.0)

- The clock is drawn by strata-react, not here, so any app gets it: `ClockFace`, an SVG with the hands told apart by length, width and colour, and the hour hand between numbers as on a real clock (a clock with it stuck on the hour teaches quarter to four as "quarter to three"). The first screenshots showed the minute hand over the 12 and "two o’clock" running out of its tile; both were fixed there (numbers near the rim, a word with ’ sized as a word).
- The order (hour and half, quarters, five minutes) and the numbers coming off last follow key stage 1's order; the steps within each are judgements, like the days'.
- Reading the hands the other way round is the slip named first, since it is the commonest with an analogue clock and makes another real time at almost every step; it is probed at step 0 of each practice kind.
- The transfer kinds ask the other direction (a clock to read, times in words to pick), read aloud so that reading words is not what is tested.
- The voice sweep keeps every seed for the clock kinds: with 300, "Find twenty to four." was never swept. It takes about 105 s here, under CI's 300 s.

## 2026-11-29: Days and months (0.32.0)

- Asked: are there questions on days of the week, months, yesterday and tomorrow, and time and clocks? None existed. The owner chose days and months first, then clocks once strata-react has a clock face.
- The order of the time skills, and keeping them until the first words and Missing number, are judgements, like the first steps' order: no source puts the week before anything. The scheduler rule (`TIME_WAITS`) keeps them off a new learner's first rounds without an edge that would move the estimates of number skills.
- A round never reads the clock: "today" is named by the round, so a seed gives the same round on any day and a learner is never told what day it really is.
- The Tomorrow kind always offers the day on the other side of today, so swapping yesterday and tomorrow is a named, probed misconception from the first step. In Day after and Month after the other side is not read as it, since before for after is the skill itself.
- The week has seven days, so a day round cannot lay out the grown-up's eight choices; `Template.most` caps it, rather than padding with a month or a word that is not a day.

## 2026-11-29: Slow answers ease the step; runs mix in easier rounds (0.30.0)

- Asked for: answer time as the main clue that a step is too hard, read against the learner's own earlier times on similar rounds (quick before means a slow one is more likely attention than difficulty), and a mix of difficulties in every run.
- "Similar" is the same kind of round, at the same step when there are three of their times there, else the easier steps: the comparison then holds the kind's own prompt, the device and the learner's hands fixed, the §10 confounds. Times move only the stair (how hard the next round is), never a skill's estimate.
- A slow answer where they have been quick at that step or harder is held once, not eased: one slow answer then reads as a wandering mind. A second in a row eases, as two is more likely the round itself. Thresholds (1.75× hold, 2.5× ease) are first guesses, logged with every decision.
- The stairs climb on every right answer, so the stair always stands just above where they last got right: a run at the stairs is all stretches. One round in three (and the first) is laid a step below, where they last succeeded; it moves no stair unless missed, so it costs the climb nothing. Simulated learners learnt as much (13.71 skills against 13.76, each policy scored with its own staircase).
- The owner asked that "why this round" name the balance; a breather's sentence replaces "Not the top pick", since the step is the reason whatever drew its kind.
- The owner also asked for a model that picks each question from many features and predicts what is best for overall progress; asked whether that is its own piece of work. The candidate log (every kind's features and its chance of being picked) is what such a model would be trained on.

## 2026-11-28: Longer runs when going well (0.27.0)

- Asked for: variable-length rounds, up to 2× when a learner gets most right and quickly, self-adjusting from their median time per answer and average correctness. Flashtap's "round" is one question, so the run is what stretches: the rounds to the next offered break and the session to its end.
- Both sides of the comparison are the learner's own (their usual from earlier sessions against this run), so a slow device or slow hands move both alike; this is why speed may be read here when fluency stays out of mastery. The two ratios are multiplied, and only when neither is worse: more right but slower, or quicker but missing, is not "most right and quickly".
- The extension is decided once a run reaches its set length and again before every round after, rather than fixed at the start, so a run that starts to go wrong stops at the next round instead of carrying on to a length chosen earlier. Version 0.27.0, as 0.26.0 is taken by the open unsolved-pile PR.

## 2026-11-28: Placing rounds never start in the answer's order (0.26.0)

- Asked for: with N pieces and N places ("put X on its twin", "put in order"), the pile must not already read as the answer; roll again when a shuffle lands there.
- Measured over every step of every placing kind before the change: two pairs started solved half the time (one order in two), which is most of the twins kinds' first step; Order's three numbers one time in six; sort rounds when every picture of one group came first.
- Done once in `rounds.generate`, not in each kind, with the round's own generator: a pile that was fine is left alone and nothing is drawn, so only the seeds that gave the answer away change. Those changed, so nine templates' versions went up (CHANGELOG). Not in strata-react: the order is part of the round the server makes and replays, and the board draws the pile as it is sent.
- "Not the same order" is the rule, not "no piece under its own place" (a derangement): with three pieces a derangement leaves two orders of six, and a learner could learn that the first piece never goes first.

## 2026-11-28: The board stays still (0.25.0)

- How every kind's board moves, measured tap by tap by the rectangles of its tiles, pile and places: only the round's end ("That’s right." and Next above the board, about 86 px), the held word (9 px) and the Check moved anything. All three now hold their room (strata-react #419, `PageHeader` `finding.hidden`).

## 2026-11-28: Placing rounds: a tap lands at once (0.24.0)

- The "couple of seconds" after a tap into the basket was layout, not animation, audio or the network: the tap's state changed at once, then Chromium took 1-4 s laying out the place board (measured with Playwright against `flashtap serve`, long tasks and a trace: `Layout` of about 140 objects took 550-850 ms). A piece is a size container (`@container`, for its picture's `cqi` cap) and `aspect-square`, in grids that stretched it; each stretch laid it out again and re-ran its container query, once more for every grid around it. Fixed in strata-react #418 (2.1.5, with a Chromium test there); a tap now lands in 20-40 ms at 4× CPU slowdown. One-tap rounds (ChoiceGrid) lay out in under 5 ms.
- Next (strata-react #419): the board holds still for the whole round, as asked; measured tap by tap, the end-of-round "That’s right." and Next dropped the board about 86 px in every kind.

## 2026-11-28: Sounds says its sound in words, and again on the speaker (0.23.0)

- Asked for: the big speaker on "match the sound to letters" should replay the sound; use the sound in a word ("find the sound ooo as in smooth"). Then: a consonant alone is too quick from text to speech and recording them all is too much, so repeat it, use it in words, and play just the sound on demand; "a few examples for each".
- The prompt says the sound three times, then three words it is heard in, then once more. The words are spoken, never shown, so their letters give nothing away; each is checked to be spelt with the GPC's letters. They were chosen as short, familiar words with the sound clearly in them, first position for consonants where one fits; like the rest of the pack they wait for a teacher's review (`status = "draft"`).
- The speaker plays only the sound (`Round.hear`), once per tap, so a learner hears it as often as they like. Every heard round's big picture is now the button (strata-react `SayPicture`, #416); Listen and Hear and find say their prompt again.
- Not done: slowing or lengthening the sound itself. A clip is made once by strata-models' `speak`; a longer held sound (a continuous /sss/, /mmm/) would need its own setting there.

## 2026-11-28: Same letter says the letter's name and sound (0.22.0)

- Asked for: in "pick the matching letter" the voice should say the letter, "both name and sound", in the question and in the answer.
- Checked: Kokoro (strata-models' `speak`, through kokoro-onnx) spells words to sounds with espeak-ng, which reads a letter written alone as its name, "a" too ("eɪ", not the article) and "z" as "zed" in en-gb, before a comma or a full stop (phonemized with espeakng-loader and phonemizer-fork). So the line writes the letter itself ("Find the same letter: b,") and the sound as `/b/`, no table of spelled names.
- A missed round said "The right one was the b."; the right option now carries `reveal`, the sentence that says where the answer was, so the miss says "The right one was b, /b/." Other kinds leave it empty and keep the old line.
- Version 0.22.0, since 0.20.0 (the place board) and 0.21.0 (Quick look) came first.

## 2026-11-28: quick look's countdown and timer, and a calmer climb (0.21.0)

- Asked for: a 3-2-1 before a quick look's pictures, a timer until they go, the pictures again after every wrong answer, a one-tap free retry that goes once used, and time shown and retries as difficulty set from success. Then: "it might be ramping up slightly too fast - perhaps have a global failure rate taken into account ... if they are struggling in one area currently then slow rate of increase in others so they not overwhelmed".
- The reusable parts went to strata-react (`Glimpse`, `useCountdown`, #411); Flashtap passes the round's time and looks again and bumps `again` after a wrong tap.
- Difficulty: the quick look's ladder now has six steps; the first gives 3 s and two looks again, the last 1 s and none. Each step moves one or two levers, so with the stair moving on every answer a learner who can is at the top in five rounds.
- The calmer climb counts the last eight first answers at a step over every kind, not per kind or per skill, as the owner asked for one rate across areas. A quarter missed means two right to step up, half means three; misses still step down at once, and the existing guard (an easier step after two misses in a row, a break after three) is unchanged. Half a window (four answers) is needed first, so a new learner's first miss does not slow anything. Simulated: 13.63 skills known after 6 sessions against 13.86 under `utility@9`.

## 2026-11-27: ramping up on every right answer (0.19.0)

- Asked for: after a learner answered a few right, "should ramp far more aggressively - ie always increase a slightly hard question and so keep increasing all the time they are got right. That way can quickly adjust to current level".
- Before: a kind stepped up after three right first answers in a row and down after two misses, and a known first step kept being played while the engine spread rounds over every open kind, so an all-right learner took about 250 rounds to open every practice kind, Capitals being the bottleneck (played rarely: a match-pairs round's low chance of a lucky answer makes its predicted success low, which the frustration term counts against).
- Now (`utility@9`): up on every right first answer, down on every miss, and a bonus (0.6) for an open kind whose skill is not yet known. Quick stair alone: letters after about 30 rounds instead of about 50, sounds still about 250. With the bonus: every practice kind open in about 60. Simulated learners (100, 6 sessions, seed 1): 13.86 skills known after, against 13.46 under `utility@8` and 13.39 at random.
- The stair's numbers live in `model.Params` so a fold can be made with either; replay folds decisions before `utility@9` with three up and two down.

## 2026-11-27: on by itself, and a running score (0.18.0)

- Asked for: after a round, go to the next one after a short pause, counting down on Next from 3; a running score per learner, shown at all times, green right and red wrong.
- The score counts first answers (`first_correct`), not how a round ended: with the default of no limit on tries every round ends found, so "found in the end" would never be red. All time, as the owner asked "running score per user", so it lives on the server, counted from the attempt log on each read like every other figure here (struck rounds left out).
- Offline: Play reads the total once per visit and adds each answer as it is kept, sent or waiting, so an answer given with the server away counts at once and is not counted twice when it lands. One the server refuses (the outbox's refused list, at once or on a later try) comes off and stays off once dismissed.
- The faces, when asked, replace the finished round on a screen of their own, counting 5 seconds longer (until 2026-12-30 they sat under the board, out of sight, and the count waited for one, which left a Tubes break waiting for Next); a grown-up can set it to 0 to keep Next a tap. The test and story fixtures keep 0, so a finished round stays on screen for a test or screenshot; the countdown's own tests set it.
- Against the spec: §11 and §17 ask for no streak pressure and no punishment for mistakes. There is still no streak; the red count is the owner's ask and is noted for the field study.
- The screen (asked for next): Play fills the window and centres; a tile's picture is sized to its tile (strata-react caps it at 75% of the tile's width, so a stretched row of four does not grow pictures past their tiles); the pulse picks a tile at random each beat and never the same one twice running, and stops once the round is answered or something is held, so it shows where to press without moving under a finger.
## 2026-11-27: a more engaging voice (0.17.0)

- Asked for: the voice was repetitive ("Yes!" before every right answer, "Try again." after every miss); write better lines with a language model, using the player's name, ahead of time; and use strata-models' new pure consonants.
- strata-models has a `write` role (a cloud model, JSON through a schema), reached with `clients.models.ask(..., role="write")`; no strata-python change was needed.
- The name never goes to the model: it writes `{name}` and the server fills in the nickname, so a learner's nickname only reaches the local speech model. A nickname a line would not say well (an emoji, a digit) gets the lines without a name.
- Lines are per moment and per kind, not per round. The engine decides each round from the answer before it, so what comes is not known a session ahead; but every kind it can choose has its lines and clips ready, which is what "ready when needed" asks.
- Written text for children is checked by rules before it is kept: short, no digits (it could state a wrong answer), no word that judges, compares, promises or guesses a gender, a question only where the moment asks one. The owner can strike any line.

## 2026-11-27: the very first rounds are numbers to five, colours, shapes and animals (0.15.0)

- Asked for: a new learner still met rounds like "What starts with the letter H?"; the first rounds should be numbers 1-5, colours, shapes and animals.
- Found: the deployed server was still on 0.13.0, before the first steps, and that learner had no answers on the server. Play's default kind is the saved setting, Mixed unless changed, and Mixed draws from every practice kind, letters and sounds included, so a grown-up who picks a learner and plays straight away got them whatever the engine would say.
- Under 0.14.0 the letter kinds waited only on their graph prerequisites: Sounds on Same letter alone, a first step. No source orders colour words before letters, so the new order lives in the scheduler (`policy.FIRST_WORDS`, `LETTERS_KNOWN`), not in a pack edge, which would also move BKT's estimates.
- With the longer road the all-right learner stalled on Capitals: a known Same letter kept the reach of every closed letter kind behind it (information times unseen neighbours) and was played 62 times in 400 rounds while Capitals, which opens the sounds, was played twice. From `utility@8` a known skill's reach is 0: a right answer on it lifts nothing the graph has not lifted already. Then letters open after about 50 all-right rounds and sounds after about 250.
- Simulated learners still learn more under the engine than at random (13.46 against 13.39 skills, 100 learners, 6 sessions, seed 1), a narrower lead than 0.14.0's: more of each session goes to first steps and first words, which the simulated learners mostly know already.

## 2026-11-26: first steps, and kinds opened by success (0.14.0)

- Asked for: the owner wants to start using Flashtap, but even the easiest rounds were too hard to begin on; it should start as easy as possible and move on only gradually, on success.
- Before this, a new learner's first rounds were placement probes over every practice kind (Order, Missing number and Sounds among them), because the prerequisite filter set a kind aside only on evidence of a gap, and the graph had almost no edges between the skills the rounds assess (only Letters after Sort by sound and Give after Counting).
- Four first-steps kinds (matching by look: picture, colour, letter, number) at two tiles. Matching asks nothing of words, so a right answer is possible for a learner with none, and a run of them is evidence the next rounds can stand on.
- The engine (`utility@7`) opens a kind only once every taught skill it waits on is shown: rated known (0.85) on the learner's own evidence or a grown-up's override, never inferred from the graph, so moving up needs success. "Waits on" covers the strong prerequisites of every skill a kind names and its secondary and confound skills that another kind teaches, which orders Shapes after Colours without a new edge. Only skills a practice kind teaches count, since a skill no kind is written for could never be shown.
- At two tiles a guess is right half the time, so BKT needs four or five right answers to rate a first-steps skill known: gradual by itself. A learner answering everything right opens the first new kinds after about ten rounds and every practice kind within a hundred; the simulated learners still learn more under the engine than at random (13.5 against 12.8 skills, 100 learners, 6 sessions, seed 1).
- Dropped on the way: keeping a kind open when its skill already had answers of its own. Sounds and Listen share a skill, so answering Sounds opened Listen before Sort by sound; and the point is that moving up is by what the kind waits on.

## 2026-11-24: transfer rounds (0.13.0)

- Asked for: the next spec gap, transfer probes (§13 "progress when ... transfer probes pass"; §9 "holdout families for transfer evaluation"; §11 "strong skill in one mechanic only").
- Before this, Generalised meant "right in two mechanics, any role". No skill was primary in two mechanics, so it was met only through rounds that merely needed the skill (Shapes for colours), and never for Listen and Sounds (one mechanic). It said little.
- A family per skill, not per item: each of the 12 skills a practice kind assesses got one transfer kind, a second form of it (another mechanic or representation), held out of practice. Held out means Mixed, Play's list and the engine's practice never offer it, so a right answer there cannot be that game remembered. Item-level holdout (words kept back) would have needed new pack versions, which refuse every older round's rebuild; a second kind needs none.
- Pass rule: the latest two transfer answers right (1 in 16 by luck among four tiles), plus a right answer in the practice kind, so both forms are in the evidence. It follows the latest evidence: a later miss takes Generalised back to Independent.
- Engine (`utility@6`): a transfer kind is a candidate only once its skill is rated known with 3 right in practice and not yet passed (`transfer_probe`); otherwise set aside (`held_out`, never opened by the never-stuck fallback). Weight 0.3: on 200 simulated learners 0.8 cost 0.3 skills learnt and 1.5 cost 0.6 (12.79 before, 12.48 and 12.18), since checks take rounds from practice and the simulated learners know a skill in every form alike, so a check can only cost there. 0.3 gave 12.64 against a uniform pick's 12.44. Held-out log loss: engine 0.570, rule 0.619 (the log has more kinds now, so not comparable with 0.12's numbers).
- Older policies (`utility@5` and before) weigh only the practice kinds and still replay.

## 2026-11-24: fluency and misconceptions (0.12.0)

- Asked for: the next spec gap, answer speed (fluency) and misconceptions read from wrong answers.
- Fluency feeds nothing: §10 says never to treat speed as mastery without controlling for modality, motor ability, device and fatigue. It is reported per skill with those controls (same kind and step, the learner against themself, early in a session, pauses left out), and no state, estimate or engine choice reads it. Speed was already used beside accuracy in the engagement patterns (0.8.0), which is where the spec's §11 table puts it.
- Misconceptions are stored, not recomputed: the round is rebuilt to judge an attempt anyway, so its traps are recorded then. A later change to a pack (which makes the round unrebuildable) or to the rules cannot rewrite what a tap showed, and the engine's replay reads exactly what the decision saw.
- Chance, not counts: a wrong tap has to land somewhere, and in a two-tile round it always lands on the one wrong option. So a misconception is suspected only when its taps beat what a random wrong tap would give (a Poisson binomial tail under 0.05), which a two-tile round can never do alone.
- Mastery: a suspected misconception caps its skills at Emerging (a reporting state, derived), and moves no BKT estimate, since its answers were already counted wrong. It lifts when cleared.
- Engine: `utility@5` adds a probe bonus and searches seeds from a generator of its own for a round offering the trap, so the main draw (which kind, the second offer's seed) is the same as without it and a replay finds the same seed.

## 2026-11-24: steps of difficulty (0.11.0)

- Asked for: the next spec gap after P4, the engine setting difficulty within a kind of round (number of choices, number range) instead of the grown-up's settings. Fluency and misconceptions were considered for the same change and left for the next: they are reporting (what a learner's times and wrong taps suggest), while this changes what is played, and each is easier to review alone.
- Shape: a step is part of how a round is built, so it joined (kind, version, choices, seed, packs) as the rebuild key. `level` None builds exactly as before (the builders keep their constants when no `top` is given), which is why no template version moved and no old attempt needed touching.
- Why a staircase per kind and not BKT per step: the estimate stays one per skill (§4: "core capability + parameters", not every combination a skill), and the step is a control on the round, moved by the learner's run of first answers at it. 3-up/2-down drops faster than it climbs, which puts frustration first as §12 asks; the frustration guard eases a further step after two misses.
- The policy version moved to `utility@4` because candidates' chances change with the step; `utility@3` decisions replay unchanged (the step is only chosen from version 4).
- The simulation's learners now slip 6% more per step, so harder steps cost something there too; the exit criterion still holds.

## 2026-11-24: latest strata libraries (0.10.1)

- strata-react 1.3.7 released the answer queue (#308); the copy in `web/src/outbox.tsx` went. strata-python 0.2.12 added nothing Flashtap was hand-writing. Not adopted yet: ChoiceGrid's neutral `picked` mark (#306) for the pick between two offers, which changes how they look (the faces moved to FaceScale).

## 2026-11-23: voice clips and the Sounds round (0.10.0)

- Asked for: replace browser speech with pre-made UK English clips from strata-models, browser speech kept as the fallback, with sounds on their own (/m/, /sh/) for a "hear /sh/, tap sh" round.
- Measured: Kokoro (strata-models' `speak`) given IPA says every vowel and diphthong cleanly, and every lone consonant with a vowel round it: /ʃ/ is about 20 ms of hiss, then a vowel holding 87% of the energy under 1 kHz. Text spellings ("sh", "shh") are worse. A phoneme recogniser to score it could not be fetched here (its hosts are blocked), so the check is spectral. The consonants are therefore recorded by a person, once each, on the Sounds screen; strata-models#111 asks for a model that can say them.
- Lines: every template swept over 1,200 seeds gives 1,384 sentences once a list of numbers is cut into its numbers (Order rounds made the sweep grow without end before that), plus 45 sounds. The cutting is written twice (Python builds, the browser looks up) and both are tested against one fixture.
- One voice per prompt: if any line of a sentence has no clip, the browser says the whole sentence, so a prompt never switches voice mid-way; the first prompt waits for the clips list for the same reason.
- A sound with no clip is described by where it is heard, never by its letters, which would give the answer away. The Sounds screen names sounds the same way, as the bundled face has no Greek for /θ/.
- Raised: strata-react#310 (`speak` from clips; PR #311), strata-models#111. strata-models#110 adds IPA input to `speak` and fixes its best-of-N seeds, which all used the first seed.

## 2026-11-23: offline answers (0.9.0)

- Asked for: the owner approved offline answer saving (spec §14): an answer the server did not receive was lost. It had to keep the append-only log, first-answer-only evidence, pack versions on each attempt and exact engine replay.
- What made it small on the server: attempts were already idempotent by `event_id`, judged by rebuilding the round from (kind, version, choices, seed, packs), ordered by when they were shown, and decisions replay from what had been received by their time. So an answer that lands late is judged exactly as one that lands at once, a resend is acknowledged as a duplicate, and a decision made while it waited is remade without it. The test plays an engine session through an offline stretch (one decision made while answers waited, one after), sends one answer twice, and replays all three decisions exactly.
- Rounds while offline: the server must still own the truth, so the browser never makes or judges a round; it keeps rounds the server made (`GET /api/rounds`, a batch so it is one request every few rounds) and shows the answer key the round already carries, as it does online. A kept round is played once. A fresh round whose template or pack versions differ shows the server moved on, and the kept rounds of that kind are dropped.
- The engine cannot decide offline: each decision follows from the answer before it, and making several ahead would decide without those answers. So "Chosen for them" falls back on kept rounds of the kinds the engine chose that visit, recorded as the device's choice (`asked: "offline"`, a new value) in a sitting of their own, never against a decision, and asks the engine for the decision it was waiting for after each round. A round the device chose offline that names a decision is refused.
- Refused or waiting: a 4xx is the server's answer for good (a pack changed, a conflicting resend) and is listed with its reason; anything else, including a login in front of the app answering 401/403, waits. A sign-in that expired must never drop answers.
- Common code: the queue and its status line are what any app writing in the field needs, so they went to strata-react (PR #308, `createOutbox`, `OutboxStatus`); `web/src/outbox.tsx` is that code, copied until it is released. TanStack Query's paused mutations were considered: they keep no order between writes and have no refused/waiting split. Background Sync needs a secure context. strata-python needed nothing.
- Not done: loading the page itself offline (a service worker; needs https); keeping old packs so a round from them can still be judged after a deploy.

## 2026-11-23: P4 light engagement (0.8.0)

- Asked for: the plan's PR 6: a choice of two activities, the 3-face rating, session caps and breaks as the grown-up's settings, and (from a spec review) a grown-up's overrides of a skill's state (§13, §15). The hesitation and retry patterns the plan lists for P4 (§11) came with it, as an Engagement tab.
- Engagement is kept apart from mastery (§11): ratings and picks never reach the estimates (a unit test rates rounds and gets the same estimates as with no ratings at all). They become one preference per kind, (sum of faces plus half a point per pick, minus half per pass) over (count + 3), so one face moves it a quarter of the way and forty nearly all; it adds 0.3 times that to the enjoyment term. The frustration guard is a filter, not a weight, so no preference can buy a round past it.
- An override is evidence with its source, not an answer: BKT's estimate is set to 0.95 or 0.05 when it is said and moves on with the rounds after it; the rule estimator ignores it, so the two can disagree and the screen shows both. A told skill counts as seen, so the graph does not spread estimates over it, and a "not yet" is a prerequisite gap for what builds on it. Withdrawing keeps the row and its time, so a replay sees what each decision saw.
- Replay: ratings, picks and overrides are stamped under the learner lock and folded as of each decision. The policy is now `utility@2`; with choice and rating off (the defaults in `Config`) it decides exactly as `utility@1`, so every logged decision still replays (a test remakes v1 decisions with v2 code).
- Choices: the second activity is the best candidate of another mechanic (or another kind), so a pick says something about the learner's taste, not about two Counting rounds. Its seed is drawn after the first's, so a replay remakes both. A choice counts as a played round only once picked.
- Patterns are named as hypotheses with what else could explain each (spec §11): quick and right, stuck (many tries or long pauses with few right), fewer right in the second half of longer sessions, mostly sad faces, passed over in picks. Slowness alone is not one: a slow right answer is a learner thinking.
- Web: Play asks "Which one next?" with two pictures, and "How was that one?" with three faces after the answer when it is due (it can be left). The Learner screen has a "A grown-up says" column with Say and Withdraw (Undo), and an Engagement tab. Settings has a Sessions tab.
- Found on the way: `web/tests/utils/setup.ts` reset MSW to the handlers of the last `server.resetHandlers(...)` a test called, so a failure handler leaked into the tests after it; it now resets to the app's handlers.
- Issues raised: strata-react#305 (`createTypedApi` asks for a body on a POST with none; `api.withdraw` passes `json: undefined` until it is fixed) and #306 (ChoiceGrid has no neutral picked state for a choice with no right answer). strata-python had all this needed.

## 2026-11-23: pack versions on every answer (0.7.0)

- Asked for: an attempt recorded the round's template version but not the versions of the content packs it drew from, though `docs/content.md` promised it and the spec asks for "generator seed, source versions" (§14) and versioned taught-set snapshots (§19). After a pack's version was raised, an old attempt would rebuild into a different round and be described, or judged, against it.
- Which packs a round draws from: the words and phonics packs (the lexicon every kind reads) and the packs of the skills it names. Missing number and Order use no words, but are counted as drawing from them anyway: claiming one pack too many only refuses a rebuild that would have matched, while claiming one too few would rebuild the wrong round.
- Only the current packs are kept, as only the current template is: a round from other versions is refused when answered (400), its answer is shown by id on the Learner screen, and a replay reports its decision rather than remaking it. Keeping old packs to rebuild old rounds can come later if it is ever needed; the log now says which ones they would be.
- Existing rows were filled in by the migration, not left empty: every pack has been at version 1 since the packs were written, so the packs each kind drew from are known exactly. A retry of a logged attempt is now matched against the log before the round is rebuilt, so it is still a duplicate after the packs move on.

## 2026-11-23: P3 adaptive engine (0.6.0)

- Asked for: the plan's PR 5. The engine is `src/flashtap/engine/`; Play's "Chosen for them" uses it.
- Model: the P2 BKT alone ignores the skill graph, so a new learner would be probed skill by skill. A right answer to a round's primary skill now lifts strong prerequisites with no evidence of their own (to 0.9 of its estimate), and a wrong one caps unseen dependents, which is placement by probes from evidence. A skill's own answers always win over the inference. Prediction multiplies the estimates of every skill a round names, because a Counting round is lost by a learner who cannot read the numeral.
- Simulated learners (`flashtap engine simulate`, 200 learners, 6 sessions, seed 1; fitted by grid search on 140, scored on 60 held out): engine log loss 0.522 (Brier 0.173), BKT without the graph 0.528 (0.175), the rule 0.556 (0.187). The fit lands at prior 0.4 (the top of the grid), learn 0.05, slip 0.12; the rule's best window is 3 or 5. The exit criterion holds on every seed tried (1 to 4: engine 0.490 to 0.522, rule 0.526 to 0.556) and in the unit suite at 40 learners. Most of the gain over the rule is BKT itself; the graph adds a little (0.001 to 0.005), as expected once each skill has answers of its own: it matters most at placement.
- Policy weights: with the learning weight at 1.0 the engine's learners learnt slightly less than under a uniform pick (12.28 against 12.46 skills on 80 learners): enjoyment and frustration pulled it towards easy rounds. At 2.0 they learnt more (12.93 against 12.46, and 12.95 against 12.24 on another seed) at a similar first-answer success rate (0.58). Kept at 2.0; logged with every decision, so a later fit can change it openly.
- Replay: a decision depends on the attempts the server had received and the strikes made by then, so the log now carries each attempt's receipt time and each strike's time (`Event.received_at`, `struck_at`), and a replay folds the log as of the decision's time. Without them a strike made after a session would change every later replay.
- Concurrency (from the first review): receipt times alone do not say what a decision saw, since an attempt stamped before a decision could commit after the decision read the log. Recording an attempt, striking one and making a decision now each take the learner's row lock (`store.hold`, a no-op UPDATE: a row lock on Postgres, the write lock on SQLite) before reading the clock, so time order is commit order per learner; two requests for one decision number queue on the same lock, and a unique (session, seq) backs it up. Play also waits for an answer to be saved before asking for the next decision. A unit test sends answers and next requests at once from threads and replays every decision exactly.
- What the simulation cannot say: its learners follow the model's own assumptions (prerequisites gate learning; one rate per learner), so it shows that the code does what it was designed to, not that a child learns more. That needs real sessions (P4's pilot, P5).

## 2026-11-23: strata-react 1.3.3 adopted

- Asked for: check for a newer strata-react. 1.3.3 closes all seven Flashtap issues (#293-#299), so every web stand-in from the audit went.
- `api.ts` calls the server through `createTypedApi<paths>()` over the generated `paths`: each path, `{learner_id}` parameter, JSON body and answer is now checked against the schema, where before each call named its answer type by hand. The hand-written `BASE`/`withBase`, the `send` body helper and `roundUrl` are gone; `main.tsx` takes `appBase()` as the router's basename.
- Play's two selects hold their choice in the URL with `NativeSelect param=`, read back with `useSearchParam` (validated, so an unknown `?mode=` reads as the saved kind); the hand-written `URLSearchParams` update is gone.
- Links are `ButtonLink` (Play as, Export) and `TextLink`. The text links now use the theme's readable ink step, which moves seven dark baselines slightly (only the link colour).
- Speech is `speak` and `SayAgain` (the button is now named "Say again: <the prompt>" and is hidden where the browser has no speech); `speech.ts`, the test's speech stand-in and the localStorage shim are gone.

## 2026-11-23: strata-python 0.2.6 adopted

- Asked for: use the new versions. strata-python 0.2.6 closes #36-#41; strata-react 1.3.2 fixes none of Flashtap's seven issues (still open), so it is only a lockfile bump.
- Each stand-in from the audit went: `flashtap openapi` is `cli.add_openapi`, its test `assert_openapi_current`; `Round` is a `contracts.ApiModel`; the `mode` setting has `choices`, so the schema names the kinds and `api.ts` no longer narrows it; `Settings(numbers=True)`, so choices and tries reach the web app as numbers; the database declaration moved into the package (`strata-db.toml`), so the hand-built `Project` and its drift check are gone; `add_database` and `DbSession` replace the lazy engine and session dependency; `local_url` gives the fallback file (kept as `learners.db`, so a checkout's records are still found); the privacy scan is `[tool.strata-public-check] deny`, applied by strata-public-check to web source too, and `test_privacy.py` keeps only that the patterns catch the usual shapes and the tree is clean.
- strata-python's main CI had failed only because no macOS runner picked the job up in 15 minutes, which held the release back; a re-run of that job passed and released it.

## 2026-11-23: audit against strata-python and strata-react

- Asked for: make full use of the common code in strata-python (0.2.5) and strata-react (1.3.1), and raise issues there for what would help. Standing rule from now on.
- The backend already used the library throughout (settings, `base_app`/`add_web`/`serve`, `add_error_handlers`, the shared CLI commands, `strata_python.db` with its fixtures, the pytest plugin, `strata-check`). Nothing there was a copy to delete.
- The web app hand-wrote every API shape in `api.ts`. They are now generated from the server's schema by strata-react's `strata-api-types` (`web/src/api.generated.ts`), and the move found three drifts the hand copy hid: the server typed an evidence row's kind, role and outcome as any string (now `Mode`, `QRole` and a literal), and a round's defaulted fields were optional in the schema (`Round` now marks them required, so the types need no `?`). Narrowed by hand where the schema cannot say it: a played round is never Mixed, the `mode` setting is a `Mode` (strata-python#41), and a first answer is either a tap or a placement.
- strata-api-types needs openapi-typescript, which needs TypeScript's JS API; TypeScript 7 has none, and the README's `$typescript` override does not fix that on a TS 7 app. The web app now installs TypeScript as strata-react does: `typescript` is the TypeScript 6 package (for openapi-typescript and Storybook's docgen), `typescript7` runs the type check (strata-react#293).
- CI now runs strata-python's `strata-public-check` on the tree. It does not read `.ts`/`.tsx` (strata-python#37) and has no place for patterns kept in the repo (#38), so `tests/unit/test_privacy.py` stays for now.
- Raised, each with where Flashtap repeats the code: strata-python #36 (an `openapi` command), #37, #38, #39 (a SQLite fallback, a lazy engine and a session dependency for the server), #40 (`Project` for an installed wheel), #41 (a setting with fixed values as an enum); strata-react #293, #294 (a router link drawn as a button or text link), #295 (the base path behind a proxy), #296 (a JSON body for `fetchJson`), #297 (a choice held in the URL), #298 (Node 26 hides jsdom's localStorage), #299 (text to speech).

## 2026-11-23: the learner baseline (plan PR 4)

- Asked for: the next PR of the plan, P2: learner records on `strata_python.db`, rule and BKT estimators behind one interface, derived reporting states, an adult Learner screen with evidence provenance, export and delete. Exit: rebuilding from the event log reproduces identical estimates.
- Estimates are not stored at all. The spec's `LearnerEstimate` is a cache, and a cache is the one thing that can disagree with the log; computing the profile from the attempts on each read makes every read a rebuild, and keeps the exit criterion true by construction. It is cheap at this size (a learner's few hundred rounds); a cache can come with P3 if the scheduler needs one, checked against this.
- The server judges the answer. The browser sends the round's (kind, version, choices, seed) and the first answer, never whether it was right; the server rebuilds the round and decides. A version no longer kept is refused rather than guessed at.
- Which attempts count is decided in one place (`evidence.py`), not in each estimator: only the first answer (§10); a wrong answer held back while a confound of the round is unseen (a miscount or a numeral not yet read?), counted once that skill has been shown; secondary and confound skills credited only for a right answer. Every reason is shown beside the attempt on the Learner screen.
- A right answer where a skill was only secondary or a confound moves its estimates, but cannot make it independent: that needs three right answers in rounds written to assess it (§8: a correct multi-skill task is not proof of each prerequisite). Seen in the first run: Counting's numeral confound reached P(known) 0.997 from counting rounds alone and was reported independent; it now stays emerging.
- Independent needs BKT's P(known) of 0.85 and 4 of the last 5 counted answers right (the rule baseline): BKT alone climbed to 0.89 on 5 right of 7 with two misses in the last five.
- Ordering is (presented_at, event_id): attempts queued and sent late, or twice, land in the same place, and the replay test sends the same 60 attempts in shuffled order to a second learner and gets identical reports.
- Delete is a hard delete of every row, explicit child rows first rather than trusting `ON DELETE CASCADE` alone: a SQLite connection without foreign keys on would leave the attempts behind silently. Strike-out (a tombstone) is the correction for one round and keeps the log append-only.
- Session ids come from the browser (one per learner while Play is open), so the server needs no session endpoint until P3's scheduler asks for one. Ids are 32 hex digits from `crypto.getRandomValues`: `crypto.randomUUID` needs a secure context, and the app is often served over plain http on a home network.
- With no database configured the records go in `~/.flashtap/learners.db`, so a checkout or a deployment that has not been given a Postgres schema yet still records. Moving to Postgres does not carry them over.
- strata-react had every component needed (`DataTable` expansion, `useUndoable`, `AlertDialog`, `Status`, `MetricStrip`); nothing was added there. One finding: an `useUndoable` removal committed when its owner unmounts, with no `onError`, rethrows the failure as an unhandled rejection; the tests undo or flush before unmounting, as its docs say.

## 2026-11-23: the mechanics, new kinds of round (plan PR 3)

- Asked for: the next PR of the plan, the eight mechanics with templates that declare their Q-matrix roles and named distractor generators.
- One `Round` shape for both families rather than a type per mechanic: a one-tap round has `options`, a placing round `pieces` and `places`. A place says which pieces it `takes` and how many it `holds`, and the arrangement is right when every place holds exactly that many of them. That one rule is give-N (the basket takes every apple, holds 4), sequence and match (one each), and sort (a group holds all of its pictures); the browser checks with the same rule (`play.ts`), the server's `check` proves it can be met and is met only one way.
- Q-matrix roles are `primary`, `secondary` and `confound`; the spec's own words were not in front of this thread, so these are the plan's reading of §8, kept to three until the learner model (PR 4) needs more. A confound is a skill needed to answer that could explain an error by itself (reading the numeral in Counting, knowing the picture's word in Sort by sound).
- Every wrong option names its generator (`distractor`), so a 9 tapped for six can be read as a reversal later. Near numbers fill at most half of the wrong options, so a round is not always a run of neighbours with the answer in the middle.
- Listen never offers a second letter for the same sound (c and k for /k/), and Sort by sound only pairs sounds spelt by one letter among its pictures: either would make two answers right.
- Mixed now picks the kind and then the round's own seed from the seed it is given. In 0.2 and 0.3 a Mixed round reported its kind and seed, but rebuilding from them gave a different round, because the kind had been drawn from the same generator first.
- The placing board went into strata-react (`PlaceBoard`, PR #285) rather than this repo, following "add components to strata react as needed". It is two taps, pick up then put down, because React Aria's drag and drop starts only from a pointer drag, Enter or a screen reader, never from a tap, and dragging with a small finger (after a long press on iPad) is the harder gesture.

## 2026-11-23: content packs, the P0 ontology seed (plan PR 2)

- Asked for: the next PR of the plan, the content packs for the earliest skills, built to grow through every school year by ability, never by age.
- TOML, not the planned YAML: `tomllib` ships with Python, so the packs add no dependency, and TOML has no implicit typing (YAML reads `no` as false). Pydantic models refuse unknown keys, so a misspelt key fails instead of defaulting.
- Edges are written on either end (`from` or `to`) and turned to one direction in the registry, so a skill's prerequisites sit with the skill. `prerequisite_strong` and `part_of` must be acyclic; `facilitates` may loop (two skills can help each other).
- Confidence is a word (low, medium, high), not a number: these are judgements from guidance, and a probability would claim a precision nobody measured. Edges drafted here, not read from a source, cite `src.flashtap_judgement` so review can start with them.
- The EYFS framework now in force is the one effective 1 September 2026 (dated 13 July 2026). Its maths and literacy goals are 15 statements; 12 map to skills and 3 are set aside because tap rounds cannot observe them (retelling in their own words, forming letters, free writing). Statements that need speech (say a sound, read aloud, count aloud) are mapped, with a note that choosing is the evidence until speech input exists. The statement wording was checked against the PDF only in part (opening words of each bullet).
- `lexicon.py`'s word tables moved into `words.toml` with graphemes resolved to IPA through the phonics inventory. The Letters round now decides "plain first sound" from the first grapheme (one letter) rather than a hand-kept `initial=None`: chicken and cheese drop out for the same reason as before, and no new word can slip in. New decodable picture words (bat, fox, fish, chips...) joined their categories, so Matching, Counting and Letters draw from more pictures.
- Every pack is `draft`: IPA and segmentations were drafted here, and the spec (§9) says generated text must not supply unchecked transcriptions; the Content screen leads with the drafts count until a person reviews them.

## 2026-11-22: Flashtap rebuilt as a strata app (0.2.0)

- Asked for: change Flashtap (an npm React library, 0.1.9) into a Python web app on strata-python and strata-react; then, given the early years adaptive learning spec, a plan to grow it to match ([implementation-plan.md](implementation-plan.md)). This is PR 1 of that plan.
- Started from python-app-template (2026-11-09) and moved it onto the released libraries: strata-python 0.2.3 from PyPI (not a git pin, so `upgrade-strata-python.yml` is gone and Dependabot's uv group moves it) and strata-react 1.1.4 (no `Button asChild`; its UPGRADING notes applied).
- The five round generators were ported from `gameService.ts` to `rounds.py` as pure functions of a seed. Five bugs found on the way and fixed, each with a test: Colours could show two shapes of the named colour; Counting looped forever above ten choices (choices are now 2 to 8, the most every mode can fill); tiles printed their names, giving the answer away in Letters and Colours; Letters put Chicken and Cheese under C; "How many Sheeps".
- Pictures: the fontsource Noto Color Emoji is an SVG-in-OpenType font, which Chromium draws blank (seen in a screenshot, confirmed by its tables: `SVG `, no `COLR`). `twemoji-colr-font` (a COLR font, 476 kB, one file) draws in Chromium, Firefox and Safari, and gives the same pictures on every device.
- Face: Andika, drawn by SIL for children learning to read (single-storey a and g), so the letters on screen have the shapes a child is taught.
- The mode picker on Play is a select: a ToggleGroup of six names ran off a 390 px phone.
- Visual baselines could not be written here: the pinned Playwright 1.65 Chromium (158) cannot be downloaded in this environment. The workflow that writes them on the CI runner cannot be dispatched before it is on `main`, so the 52 baselines were written here in Chromium 157 and checked by eye; rewrite them with the "Update visual baselines" workflow if CI's 158 disagrees.


## 2026-11-09: web app rebuilt on strata-react

- Asked for: make the template use strata-react fully, as an example and starter for new apps, with Storybook and visual testing.
- The web app is now four screens built only from strata-react (`web/src/screens/`), each opening with its one question and the patterns it shows: Greetings (`useLoad` → `DataView` → `DataTable` with sort in the URL, `RowAction` + `useUndoable` + `UndoBar`, `useSelection` + `BulkBar`, `Field` + `AsyncButton`, `MetricStrip`), Log (`useInfiniteLoad` over a cursor API → `InfiniteList`), System (polled read with `StaleNotice`, `Meter` with thresholds, `CompositionBar`, `Status`, `LinkCard`) and Settings (`Tabs` in the URL, a form started from the server's values, `ColorSchemeChoice`). The hand-written `ui.tsx`, hash router and `useLoad` are gone.
- Routing moved from `#/` hashes to real paths with React Router. To keep one build working behind a reverse proxy at a prefix, the server now answers every non-API path with the app and adds a relative `<base href>` that leads back to its root (`with_base` in `server/app.py`); `api.ts` `BASE` reads it and React Router takes it as `basename`. Checked by hand through a proxy at `/pre/`: deep links, a nested unknown path, sending and removing all worked with no failed request.
- API: `GET /api/system` (`system.py`), `GET /api/messages/page?after=&limit=` (a cursor, not an offset) and `DELETE /api/messages/{id}`. Ids were `len(items) + 1`, which reuses an id once a greeting is removed; they now come from `messages.seq` and are never reused (the web app hides a removed row by id until the removal commits, so a reused id would hide a new greeting).
- Theme: generated by ux-research `palette.mjs` from the subject (postmark ink and stamp red; 42 checks pass); status roles reuse strata-react's fixture values after measuring them on this palette's grounds (every ink at least 6.0:1). Faces are bundled (`@fontsource-variable`), which the visual suite requires.
- Tests: the jsdom suite renders the app's own route tree with `renderRoutes` from `strata-react/testing`, against MSW handlers that now live in `web/src/mocks/` and also serve Storybook and the visual suite. 40 web tests, 100% coverage (floors raised to 100); Python unit coverage 100%.
- Visual: `strata-visual` screenshots every story and the production build's routes (wide and phone) light and dark: 76 baselines, written here in the pinned Chromium (Playwright 1.63.0) and re-run clean. A long, auto-paging log is not screenshotted: which rows are in view depends on when pages land (CI and this machine disagreed on the first run); its paging is covered in jsdom. New CI job `visual` in `unit.yml`.
- Gaps in strata-react, raised as issues rather than worked around: `HttpError` drops the response body, so the server's 400 reason (`detail`) cannot be shown and `api.ts` repeats the server's limits client-side (jburnhams/strata-react#42); `CompositionBar` prints 0% for a part that is small but not zero (jburnhams/strata-react#43).
- One filled button at a time: a review saw the bulk "Remove 2" and "Send greeting" both filled once rows were chosen. The ux-research docs said "one filled per view" and "BulkBar: one filled" without saying which wins; the decision (recorded in ux-research `ui-library/patterns.md` §2 and strata-react's `CLAUDE.md`) is that while rows are chosen the bulk action is the filled one and the screen's primary steps down to outline. `GreetingForm` takes `primary`; the bulk-bar test checks exactly one filled button before, during and after a selection; the four `greetings--selected` baselines changed for it.
- Left out on purpose, as this sample has no use for them: keyboard queues (`useActiveItem`, `useHotkeys`), `SelectableGrid`/`Thumbnail`, `LineChart`, `Disclosure`/row expansion, `Done`.

## 2026-10-29: template extraction

- Extracted the shared Python + React full-stack structure from `strata-360` and `strata-stills` into `python-app-template`.
- Included cross-platform `oslib.py`, atomic JSON `settings.py`, FastAPI server with `landing.html` fallback and static asset mounting from `src/app/server/static/`, React 19 + Vite 7 + Tailwind v4 web app with `withBase()` reverse-proxy path resolution, hermetic pytest and Vitest suites with MSW v3, ratcheting coverage floors, and multi-OS GitHub Actions workflows (`unit.yml` and `integration.yml`).
