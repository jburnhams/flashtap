# Words by level

Which picture words the kinds that name a picture by ear or by look draw from, and where each one comes from. Added 2026-12-08, after the owner saw "Hear and find" repeat the same few words: `words.toml` had 71 words for every kind, so Matching, Hear and find and Listen had three category pools of 17, 10 and 12 pictures.

## How it works

- A word in [`packs/words.toml`](../src/flashtap/packs/words.toml) has a `level`. **Level 0** (the 71 words that were there) is every kind's, as before, so nothing that counts, sorts, rhymes or sounds out a word changes. **Levels 1 to 3** (121 words) belong to three kinds only among the older ones: Matching, Hear and find (the held-out form of the same skill) and Listen. From 0.69.0 Phase 4's kinds also draw from them (see below).
- Those kinds' steps carry the latest level they draw from in `Level.top`: Matching `2, 3` picks level 0, `4` level 1, `6` level 2, `8` level 3; Hear and find `2, 3, 4, 6` picks levels 0 to 3; Listen `2, 3` level 0, `4` level 1, `6` level 3. A learner climbs a step on right answers (as for every kind), so a word opens as the round gets harder, never all at once. A round made by hand (`flashtap round`, no step) draws from all levels.
- A round stays in one category (a pear is never offered among buses). A category is offered once it has as many words as the step has tiles, so at the first steps the pools are animals, food and vehicles, as before, and at level 1 home, clothes, nature, places and play join as they grow big enough (`Lexicon.pools`).
- Later words carry an `onset`, or from 0.69.0 `segments` when Phase 4's kinds use them (frog, tent, basket, and from 0.71.0 hamster, tractor, handbag and the other words with a cluster in the middle: `Lexicon.segmented`; the pack check wants one of the two, never both). Phase 4's kinds draw from `Lexicon.segmented` (every level that has sounds); there `top` sets where a cluster sits in the word, not which level of word. The other sound-based kinds draw from level 0 only (`Lexicon.decodable`), so none of them picks a later word; Listen uses only those whose first grapheme is one letter (chair, shell and church ask nothing in Listen). Each has a `source`, and the pack check refuses a later word without one, without a picture or with neither an onset nor segments.
- The voice needs nothing by hand: `voice.lines()` sweeps every step, so the new "Find the bear." and "Which letter does bear start with?" lines are in the next build, one band ahead of each learner like every other line.

## Where the levels come from

A word's level is the **earliest** of its sources, following the rule that a skill takes the earliest band any source has it in. A picturable word that none of these sources uses is not added.

| Source | How read | Level it gives |
| --- | --- | --- |
| British (Oxford) CDI word figures, as `CDI N%`: the share of children reported to understand the word, from Wordbank (CC BY 4.0) | counted: [`papers/frank-2017-wordbank`](https://github.com/jburnhams/learning-research/tree/main/papers/frank-2017-wordbank) | half or more: 1, a quarter to a half: 2, fewer: 3 |
| An NHS trust's first 100 words, as `NHS 100` | read: [`reviews/eyfs-vocabulary-lists`](https://github.com/jburnhams/learning-research/tree/main/reviews/eyfs-vocabulary-lists) | 1 |
| Dolch's noun list (95 nouns), as `Dolch nouns` | read, a reprint: [`reviews/dolch-1948-sight-vocabulary`](https://github.com/jburnhams/learning-research/tree/main/reviews/dolch-1948-sight-vocabulary) | 1 |
| Letters and Sounds (2007), as `L&S pN`: the phase whose text first uses the word | read: [`curricula/england-letters-and-sounds`](https://github.com/jburnhams/learning-research/tree/main/curricula/england-letters-and-sounds), whole text searched by phase | Phase 1 and 2: 1, Phase 3 and 4: 2, Phase 5 and 6: 3 |
| National curriculum English Appendix 1, as `NC App 1`: the word occurs in its spelling lists | read: [`curricula/england-nc-english`](https://github.com/jburnhams/learning-research/tree/main/curricula/england-nc-english) | 3 |

Limits: the CDI figures are parents' reports and cover only the words on the inventory, so they rank those words against each other and say nothing about the rest; the cuts at a half and a quarter are our choice. The NHS list names no source of its own. Letters and Sounds has no list of picture nouns, only words its activities use. Dolch's list is American and from 1948. Fry's instant words were fetched too and are not used: they are reading-frequency words, not picture words. The owner can move any word (change `level` and raise the pack's `version`); the pathway band of the skill, `language.vocabulary.receptive`, is unchanged. No source here gives categories or a count per level.

| Category | Level 0 | up to 1 | up to 2 | up to 3 |
| --- | --- | --- | --- | --- |
| animals | 17 | 30 | 41 | 48 |
| food | 10 | 15 | 18 | 21 |
| vehicles | 12 | 13 | 16 | 16 |
| home | 0 | 20 | 28 | 31 |
| clothes | 0 | 3 | 7 | 8 |
| nature | 0 | 6 | 7 | 14 |
| places | 0 | 7 | 9 | 10 |
| play | 0 | 7 | 8 | 12 |

Words added: 62 at level 1, 33 at level 2 and 26 at level 3 (121; recounted from the pack in 0.77.0, which added the th words). A generic word that has kinds of its own in the same pool (bird beside parrot and owl, bug beside ant, shark beside fish) is left out, because a right tap on the kind would be marked wrong.

## Adding more

Add a row with `level`, `source` and `onset` (the first grapheme, as the check expects), use a Noto picture nobody else has, give `plural` and `article = "some"` where "+s" or "a" would be wrong, and raise the pack's `version`. A word of a level is met only from the step that opens it, so a new word at level 3 costs nothing at the first steps.

## Sentences for the words

The owner asked (2026-12-08) for strata-models' language model to write sentences that use the target words. **Hear and find** says one before it asks: "The bear is very sleepy. Find the bear." (the sentence is picked by the round's seed; a word with none is asked as before).

- `flashtap words sentences [word ...] [--per 3]` asks the write role (one call for 12 words at a time, JSON schema) and writes `packs/sentences.toml`, raising its `version`. It runs only for words with fewer than `--per` sentences, so it can be run again after new words. It needs strata-models, so it is run on a machine that reaches it; the file is committed. The first run (2026-12-08) wrote 466 sentences for the picture words (pack version 2, still `draft`); a word whose sentences the check refused has fewer than three, and another run tops it up. It asks at high priority, so the answers come while the command waits.
- They live in a pack and not in a store beside the clips like the talk lines, because a round must rebuild from its seed and the pack versions it records (`rounds.content_of` includes `words.sentences` for Hear and find, the only kind that says one).
- `sentences.check` runs on every pack read and in `flashtap content check`: one plain statement of at most 10 words ending with a full stop, saying the word (or its plural), with no digits or question, none of a short list of unsuitable words, and **no other picture word of the lexicon**, since that word could be a tile and give the answer away. A sentence that fails is a content error.
- The voice build picks the new lines up from `voice.lines()` like any other; a line that ends in a noun is made as two clips as before.

## Other names

A picture can go by more than one name: `aliases = [{ word = "peanut", onset = "p" }]` on the nut picture (an alias gives its first GPC as `onset` does, and the check refuses one that does not start with it). The first name is the one said and shown; the others only count in questions about a first sound. A picture whose names start with different sounds is never a wrong answer for a sound any of them starts with, so "Which picture begins with P?" never offers the nut as wrong, and Sort by sound leaves such a picture out of the piles. Aliases so far: nut (peanut), pepper (chilli), chicken (rooster).

**Overlapping aliases are a red flag** (the owner, 2026-12-20): two words that each go by the other's name are not told apart. An alias that is another word's name is refused by `flashtap content check`; the pair is made `confusable` instead (`confusable = ["ship"]` on the boat; naming it on one word is enough, it is symmetric). The differentiator is `differs` (required on every confusable word, `differs = "a small vessel for a few people"`: words that are interchangeable are one word and an alias, not two words), plus the link and each word's own definition (in the taxonomies repo's `flashtap-words` domain, `Related`, see words-taxonomy.md). Confusable words are never on one board as answer and wrong tile (`Thing.confusable`, in the kinds that draw wrong tiles from a category, unless the board could not be filled without it), and each counts the other's first sound in a sound question, as an alias does. Pairs so far: boat and ship, rat and mouse.

## Read live

With `FLASHTAP_LIVE_WORDS=1` the picture words come from strata-taxonomy (`STRATA_TAXONOMY_URL`), laid over the packaged snapshot, so a new word needs no change here. Without it (tests, CI, a fresh clone) only the snapshot is used. A new word has the sounds strata-taxonomy holds for it, and until it has some only the kinds that need none draw it. Rounds are kept as served (`served.py`). The spelling words are read the same way: a live row replaces the packaged one with its id, where a round can be made of it. Its skill is the one strata-taxonomy gives; a word given no skill there are rounds for is left out. A group never loses a spelling altogether, since a template may name it: its pinned words stay, so one can be asked. A new word is not read: what else it sounds like is reviewed here word by word, so it needs a snapshot update.

The sources, skills and phonics come with the words from strata-taxonomy, where those two lists are now written (`taxonomy switch` there). The pinned provenance in `src/flashtap/snapshots/` serves a start without the service, and a word it holds nothing of.

## Sound words

Read live, Flashtap also takes words from strata-taxonomy's word search (`/api/v1/words`) for the sound kinds: Sound talk, Rhyme, Count the sounds, Read the word, the robot kinds, the start sound kinds, "th" and building words. Matching, colours and the other category kinds keep to the reviewed words.

- A word is kept when it is one lower-case word, is usually learnt by 8, has British sounds, and has a picture (bundled, or drawn by strata-etch). The `describing` and `materials` groups are left out, because their pictures cannot be told apart from pictures of other things.
- `soundwords.py` splits the spelling into the phonics inventory's correspondences, or with a split digraph (a_e, e_e, i_e, o_e, u_e: cake, bike). A word it cannot spell that way (a schwa, "ice") is left out.
- No pack teaches the split digraphs yet (Phase 5), so those words are only asked by ear and picture: Sound talk, Blend continuous, Rhyme and Count the sounds. Nothing shows or spells them.
- A word is looked up by its name, then by what strata-taxonomy understands it to mean (another name will do).
- A later step asks about later words: age 5, then 6, 7 and 8. Wrong options, kinds without steps and the start sound kinds stop at 6.
- The list is kept in `home/wordlists/sound-words.json` and refreshed with the picture words.
