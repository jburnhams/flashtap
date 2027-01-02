# The reading spine: what reviews found in the early English drafts, by cause

Phase 4 of learning-research `design/flashtap-way-forward.md` (0.144.0). Strata-agent's round review left a major or a
blocker on 57 templates of early English, 94 findings in all. They come from far fewer causes, and each is fixed once,
in the generator or the kind, so every template over it is better. A fixed draft still needs a new review before it goes
on watch.

## Fixed in code

| Cause | Kinds | What changed |
|---|---|---|
| The number of tiles or sounds gives the answer | `count_sounds`, `double_count`, `beats` | The count is drawn first, with the one above and below it in any place; half the letter pairs make two sounds |
| Wrong words that could be ruled out at a glance | `word_for_picture`, `read_er`'s second form, long words, clusters, `spelled_right`, `r_vowel_sounds` | The nearest spellings come first (`phonics.nearest`); one er round tile does not end in er; one misspelling sounds right (`dx.SOUNDS_RIGHT`) |
| The change is always in one place | `robot_bits`, `change_sound`, `cluster_word_for_picture`, `first_sounds` | It is at the start as often as later; a spare picture is left over |
| The heading prints what is to be heard or read | `opposite_heard`, `colour_box`, `robot_bits`, `robot_blend` | The word or colour is only said |
| A picture with a second name, or beats a learner could fairly count otherwise | `beats`, cluster words | Left out (`UNCLEAR_BEATS`, `UNCLEAR_PICTURES`) |
| Two right answers | `r_vowel_sounds`, `centring_sounds` (or and ure), letters that also make the wrong sound (ow in snow) | Never offered together (`distractors.ALSO_SAYS`) |
| A step that is not harder, or not what it says | `spelled_right`, `cluster_decode`, `grapheme_sound` | `top` sets the word's sounds; `wrong` sets how near the wrong sounds are |
| Numbered sound tiles could not be used | `grapheme_sound` with `graphemes` | The verifier knows a tile's number is the board's text, not a missing picture |

A second review (2027-01-01, 25 of the repaired and new drafts, 0.153.0) found these, also fixed in code:

| Finding | Kinds | What changed |
|---|---|---|
| The learner is asked to say the sound | `grapheme_sound` with `graphemes` | It asks which sound the letters make |
| "Sounds close together" was as random as "apart" for sounds of two and three letters | `letters_for_sound`, `grapheme_sound` | `distractors.close_sounds` says which of them are heard as each other |
| or and ear were wrong for the sound of ur (word, learn) | Phase 3 group kinds | `ALSO_SAYS` keeps them out there too |
| A picture's other name has another number of beats (a cap, a plane) | `beats_picture` | The pictures are named |
| The step for clusters at the end hardly asked one | `count_cluster_sounds` | Half its words end in one |
| A first step with long words (picnic) | `word_for_picture` | `top` 0 keeps to three-letter words |
| "Listen for" when nothing is said | `cluster_decode` | "Look for" |

Not taken: storm has four sounds in British English, not five; `beats` shows its picture because the picture says nothing
of the beats; on `opposite_heard` the printed words never include the answer's match, only the word itself as a slip.

A third review (2027-01-01, the eight drafts the second had passed, by a stronger reviewer) found these, fixed in code:

| Finding | Kinds | What changed |
|---|---|---|
| The written words are read out before the tap | every template credited with `english.word_reading` whose tiles are print | `quiet.READING` knows a skill by learning-research's name too, and a picture with a bare name is not print |
| The word could be found without its cluster (sister beside skin) | `cluster_word_for_picture` | The nearest spellings (`phonics.nearest`); `top` 0 asks only clusters at the start |
| A lamp is a light; a busy shelf; "stand" is a boy | cluster kinds, `flashtap.cluster_decode` | `pictured.SEEN`, `UNCLEAR_PICTURES` |
| sh and ch for a learner at single letters | `first_sounds` | `top` 0 keeps to sounds of one letter |
| A white shape looks grey | `colour_box` | No white shapes |

Not taken: that a picture saying its name on `initial_cluster_read` gives the word away. The word is only printed, so it
still has to be read to know which of the names it is.

A fourth review (2027-01-01, the repaired drafts on the live word list, 0.167.1) left these for the code:

| Round | What was wrong | Fixed by |
|---|---|---|
| `sort_sounds` | A rat drawn much like a mouse, sorted under r | `wordsource._phonics` dropped the first sound of a word with no `segments` (98 words); `Thing.ambiguous` also counts a confusable word whose first sound is not known |
| `first_sounds` | A rat with r and m both on the board, a nut with n and p | Pictures with two first sounds are left out (0.168.1) |
| `odd_start` | "Dad" among the d words with "fish" as the odd one: the same picture is "father" | `lexicon._share_pictures`: words with one picture count as names of it; `_odd_start` draws again (0.168.1) |
| `first_sounds` | Two pictures to place and one left over on the first step | `top` 1 on the template's first step: one letter and two pictures (0.173.3). Check is still pressed |
| `count_sounds` | "Monster", six sounds, on the step up to five | `phonics.MOST_COUNTED` (0.173.3) |
| `er_word_for_picture` | After lobster for ladder, "listen to the end of the word", which is the same | `nudges.SLIPS`: check the rest of the word (0.173.3) |
| `word_for_picture` | Words with a cluster on steps before clusters are taught | `top` 1: words with no two consonant sounds together |
| `read_cluster` and the other cluster kinds | "stamp" and "frost" on the steps for a cluster at the start | `phase4.clusters` leaves out words with one at each end there |

## The missing rounds

Three skills had no round to practise and one had only a diagnostic, so every skill after them opened on nothing. Two
generators (`templates/track_b/first_letters.py`) and `flashtap.grapheme_sound` now cover them, each with a second form:

| Skill | Practice | Second form |
|---|---|---|
| `letters_identify` | `flashtap.letter_shapes@1`, `form` `find` | the same, `form` `in_word` |
| `sound_from_grapheme` | `flashtap.grapheme_sound@1` with Phase 2 `graphemes` | `flashtap.letters_for_sound@1`, `form` `robot` |
| `gpc_phase3` | `flashtap.letters_for_sound@1`, `form` `heard` | the same, `form` `in_word` |
| `sound_phase3` | `flashtap.grapheme_sound@1` with Phase 3 `graphemes` | `flashtap.letters_for_sound@1`, `form` `robot` |

The templates are in the database, as all real ones are, not here.

## Negative questions

A first step never asks a "not" or "different" question, and an odd one out needs three things. Writers mark such steps
(`extensions.negative`); the review now names them too, and `templates record-review` keeps its list
(`negative_steps`), which the night job reads beside the mark (`marks.negative`).

## Not fixed here

- Stories and lessons (40 findings on 19 story templates, and one lesson kind): held out of play, and phase 6's.
- Same th: where th stands gives the answer away, and no picture word starts with the sound in "this".
- Artwork: pictures of uneven size in the oo and th rounds, the parts of a book, a plain cloud.
- Capital letter and full stop (`build_sentence`) never decided by the learner; what happens next needs close wrong
  scenes drawn.
- Reported, and not faults: recorded-sound notation in a said line, and an uneven answer place over a few seeds.
