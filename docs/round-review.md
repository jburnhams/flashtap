# Reviewing a kind of round

A kind of round is only put live once someone has reviewed it ([draft and live](progress.md), `flashtap kinds`). Reviewing a hundred kinds by hand is slow, so a reviewer agent does a first pass the way a code review does a first pass over a diff: it is given everything about a kind, can see and hear a sample of its rounds, tries them, and returns findings for a person to act on. The agent is [strata-agent's `round-review`](https://github.com/jburnhams/strata-agent/blob/main/docs/round-review.md); this repo makes what it reads, the **review kit**, and nothing else. A person still decides; a finding changes no kind's status.

## The kit

```bash
uv run flashtap kinds kit counting order --out kits          # or `all`; --seeds 3 (1 to 8) rounds per step
uv run flashtap kinds kit --template counting@3 --rounds 0:123,1:456 --out kits   # these very rounds (step:seed), as made overnight (docs/night-job.md)
uv run flashtap serve --port <port> &                         # a throwaway server for the screenshots
node web/scripts/review-shots.mjs http://127.0.0.1:<port>/ kits/counting kits/order
```

A throwaway server with a home of its own holds no stories or lessons. `flashtap templates copy-overlays HOME` copies them into its empty database, each version under its own number, which a pinned round asks for; an export and import would number them again.

`kits/<kind>/` holds:

| File | What |
| --- | --- |
| `kit.json` | `guide` (how rounds work, aids, what a good round is), `kind` (name, description, mechanic, pathway band, the skills with their role, title, description, stage labels, what they need and lead to, misconceptions and the curriculum objectives that name them, every step with its `says`, choices, number range, exposure and aids, the kinds it waits on, the easier kind it `follows` (`engine/marks.py`), its transfer check), and `rounds` |
| `audio/<hash>.wav` | the voice clips of the sampled rounds' lines, copied from the voice store; only lines already built (a line with none is said by the browser) |
| `shots/<id>.png` | the board as drawn (`web/scripts/review-shots.mjs`, which opens `/review/round?mode=&seed=&level=` in the local Chromium; the page only draws a round and records nothing); a quick look's is taken once its 3, 2, 1 is over, while its pictures show (`QUICK_LOOK_OVER`, a warning, when they had gone) |
| `shots/<id>-played.png`, `render-report.json` | after the first picture the script plays the round with the mouse, answering anyhow: `played` is what it pressed and the board then, `board` the boxes to type in and whether there are keys for them, `issues` what broke. a round got right at the first go is opened again and begun with another answer, so a miss is seen (`NO_MISS_PLAYED`, a warning, when it never was); `STUCK_AFTER_ANSWER` (nothing left to press and no Next) is an error, so strata-agent reports it as major; `NOT_PLAYED` (the script found nothing to press) is a warning and says nothing against the board |

Each round has an `id` (`<kind>-L<step>-s<seed>`), a **`blind`** view (everything the learner meets, with nothing that gives the answer: no `correct`, no feedback, no `takes`), a **`key`** (the keyed answer, or for a place round where each piece goes; every tile's feedback, the generator that made each wrong tile, what a miss reveals), `said` (each line with its clip, its length and whether it is said before any answer), and its screenshot and page. Seeds are fixed (`reviewkit.SAMPLE_SEEDS`), so a kit is the same every time and a finding names a round that can be rebuilt (`flashtap round --mode <kind> --seed <n> --json`). Pictures in it are named as the board draws them (`noto:dog`); a bare `dog` is a word to read.

A round its generator marks (`verifier_check`) has no single keyed answer. Its `blind` view has `response_shape` (the answer's shape, no values) and its `key` has the generator and an `example` right answer; `flashtap kinds mark <kit> <round> '<json>'` marks an answer with the generator's own `check`.

Each line a round says has `line`, `before_answer`, `clips`, `seconds` and `source` (`recorded`: a person's recording of the sound, known correct; `generated`; `null`: no clip). strata-agent's reviewer also reads instructions to itself at every level when a `kit.json` holds them (`notes`: a list for the whole kit; `kind.levels[n].notes` for a step; `notes` on a round) and takes `--note` on its command line. Flashtap writes none of these itself yet: add them by hand or with a script when a kind needs one. The audio is not reviewed unless asked (`--audio`): what matters is what a round is told to say.

The kit is the whole contract: the reviewer never imports Flashtap, and the kit holds no learner data. Clips are the voice's own, kept in the voice store and never in git; the kits are not committed either.

## What the reviewer finds

Findings name a round (or the kind) and are one of: a wrong keyed answer, an ambiguous round, one that gives its answer away, a level mismatch (too hard, too easy, steps that do not climb), a skill mismatch, aids that do not match the skill credited, bad speech (the transcript of a clip differs from its line), a visual fault, odd content, feedback that is wrong or unkind, wrong tiles that are silly, or a bias across the sampled rounds. The review runs in `strata-agent round-review <kit>...`; its output is `<kind>.json` and `<kind>.md` per kind.

Nothing in a kit or a finding may name or describe a person: say "a learner".

## The word list in the kit

A kit of a kind that draws picture words holds `words` in `kit.json`: `table` (every word the kind can draw, up to the highest level of its steps, with picture, category, level, source and other names) and `how`. strata-agent's reviewer reads it with `ShowWords` and reports a fault in the list as a finding of category `words` carrying a `word_change` (word, change, detail). A person adopts it in `packs/words.toml` (docs/words.md "Adding more", "Other names", with the pack version raised).
