# Music

Added in 0.102.0 (utility@54). The uses of the last three strata-react components, `BeatTap`, `PitchLadder` and `StepSequencer`, each for a skill of the research graph's music strands: keeping a beat, hearing high and low and loud and quiet, and making a rhythm.

## The skills

Four skills from the research graph (`learning-research`, synced into `curriculum/bundle.json` with their ids in `curriculum/ids.toml`), in a new pack `packs/music.toml` (draft, for a teacher to check):

| Skill | Research id | Band |
|---|---|---|
| `music.pulse.keep` | `music.listening.keep_pulse` | L0.3 |
| `music.pitch.high_low` | `music.listening.pitch_high_low` | L0.4 |
| `music.dynamics.loud_quiet` | `music.listening.loud_quiet_fast_slow` | L1.1 |
| `music.rhythm.make` | `music.performing.play_instruments` | L1.2 |

The research's loud_quiet_fast_slow skill also holds fast and slow; only loud and quiet are built, and a tempo kind would sit on the same skill. The sounds, pulses and rhythms are data in the kinds' modules, small and checked by `tests/unit/test_music.py`, not pack content a teacher edits.

## Kinds

| Kind | Skill | What | Held out |
|---|---|---|---|
| `tap_beat` | `keep` | A pulse lights and clicks; the learner taps along and the board times the taps (`scoreTaps`). Four slow beats, six slow beats, eight quicker ones | `which_steady`: four taps written with their gaps, pick the steady one |
| `hear_higher` | `high_low` | Two or three sounds, each heard from a button and drawn as a bar; pick the higher: an octave apart, a third apart, three close together | `which_higher`: "a mouse's squeak or a lion's roar" |
| `hear_louder` | `loud_quiet` | The same sounds at one pitch and different loudnesses; pick the louder | `which_louder`: "a thunderclap or a whisper" |
| `copy_rhythm` | `make` | "Switch on the beats to make this rhythm: tap, tap, rest, rest." A row of 4 steps, a row of 6, then two rows of 3; a step sounds as it goes on | `which_rhythm`: the beats named by step ("1 and 2 of 4"), pick the rhythm written out |

## How they are judged

- A beat's three options are the verdicts its taps can make, `steady`, `early` and `late` (`web/play/turns.ts` `beatVerdict`: steady when three beats in four are hit, else early or late by which way the taps that landed lay, no taps at all late). The board sends the verdict as the option's id, so the round is judged like any pick, a miss says which way the taps went, and a learner who gets it wrong can press Start again while the round allows tries.
- A sound is an option whose id is its number; `Round.ladder` carries the tones (frequency, volume, length). Only one thing differs between the sounds, so the round asks one question.
- A rhythm is judged as a stamp grid is (`Mechanic.STEP_PATTERN`): the options are every pattern the board can make (16, 64 or 64), an option's id the rows (`#` a beat, `.` a rest, a row to each "/"), and Check sends the one on the screen. `RoundShape.options` counts them, so the chance of a guess is right. A wrong pattern with the right number of beats, one in the wrong place, is named `beat_moved`.

## Said and printed

Every said line is a clip, so the rhythm to copy is printed in the prompt (not said: `say` is one line for every rhythm), the sounds are heard only from their buttons, and the held-out words are read in turn. `voice.BUILT` includes `STEP_PATTERN`, swept like a set clock.

## Left

A tempo kind (fast and slow) on `music.dynamics.loud_quiet`'s research skill, a sequencer with more rows or a longer pattern, and playing the target rhythm aloud (the target is printed, not heard).
