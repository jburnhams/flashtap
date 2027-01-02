# Music

Added in 0.102.0 (utility@54). **Tap the beat (`tap_beat`, `BeatTap`) was retired on 2026-12-29**: it needed exact timing (AGENTS.md, What a round may ask). `music.pulse.keep` has no practice round now, so it does not count towards opening a band; logged attempts still read.

The uses of the strata-react components `PitchLadder` and `StepSequencer`, each for a skill of the research graph's music strands: hearing high and low and loud and quiet, and making a rhythm.

## The skills

Four skills from the research graph (`learning-research`, synced into `curriculum/bundle.json` with their ids in `curriculum/ids.toml`), in a new pack `packs/music.toml` (draft, for a teacher to check):

| Skill | Research id | Band |
|---|---|---|
| `music.pulse.keep` | `music.listening.keep_pulse` | L0.3 |
| `music.pitch.high_low` | `music.listening.pitch_high_low` | L0.4 |
| `music.dynamics.loud_quiet` | `music.listening.loud_quiet_fast_slow` | L1.1 |
| `music.rhythm.make` | `music.performing.play_instruments` | L1.2 |

The research's loud_quiet_fast_slow skill also holds fast and slow; fast and slow are a template round (`flashtap.tempo_compare`, below), not a built-in kind. The sounds, pulses and rhythms are data in the kinds' modules, small and checked by `tests/unit/test_music.py`, not pack content a teacher edits.

## Kinds

| Kind | Skill | What | Held out |
|---|---|---|---|
| `hear_higher` | `high_low` | Two or three sounds, each heard from a button and drawn as a bar; pick the higher: an octave apart, a third apart, three close together | `which_higher`: "a mouse's squeak or a lion's roar" |
| `hear_louder` | `loud_quiet` | The same sounds at one pitch and different loudnesses; pick the louder | `which_louder`: "a thunderclap or a whisper" |
| `flashtap.tempo_compare` (template) | `loud_quiet` | Two or three runs of one note, each heard from a button; pick the faster or the slower, far apart in speed or near | none: a template round |
| `copy_rhythm` | `make` | "Switch on the beats to make this rhythm: tap, tap, rest, rest." A row of 4 steps, a row of 6, then two rows of 3; a step sounds as it goes on | `which_rhythm`: the beats named by step ("1 and 2 of 4"), pick the rhythm written out |

## How they are judged

- A sound is an option whose id is its number; `Round.ladder` carries the tones (frequency, volume, length, and for a run of the note its beats and the gap between them). Only one thing differs between the sounds, so the round asks one question.
- A rhythm is judged as a stamp grid is (`Mechanic.STEP_PATTERN`): the options are every pattern the board can make (16, 64 or 64), an option's id the rows (`#` a beat, `.` a rest, a row to each "/"), and Check sends the one on the screen. `RoundShape.options` counts them, so the chance of a guess is right. A wrong pattern with the right number of beats, one in the wrong place, is named `beat_moved`.

## Said and printed

Every said line is a clip, so the rhythm to copy is printed in the prompt (not said: `say` is one line for every rhythm), the sounds are heard only from their buttons, and the held-out words are read in turn. `voice.BUILT` includes `STEP_PATTERN`, swept like a set clock.

## Left

A sequencer with more rows or a longer pattern, and playing the target rhythm aloud (the target is printed, not heard).
