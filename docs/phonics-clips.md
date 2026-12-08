# Phonics sound clips

Decision (the owner, 2026-12-08): a phonics sound is a recording, never a clip made by a model, which wraps a consonant in a vowel ("buh") and gets vowels wrong. The set used is the British English isolation clips of [xiaozhah/phoneme_audio](https://github.com/xiaozhah/phoneme_audio): 47 sounds named by IPA, which cover 43 of the 45 sounds of Phases 2 and 3 (`soundclips.py` joins two clips for /ks/ and /kw/). How they are fetched, trimmed and kept is in the module's opening comment and `deploying.md`.

## The three sets compared (2026-12-08; measured, and the choice made by ear)

| | PhonicsFun | phoneme_audio (used) | learn-letters |
|---|---|---|---|
| Audio | Google text-to-speech saying "buh", "kuh" (0.9 s each) | Oxford learner's dictionary IPA chart clips, 0.3 s of trailing silence | recorded set, stops 0.1 to 0.27 s, trimmed |
| Sounds | 130 spellings, Phases 1 to 6 | 47 by IPA, plus a word clip each | 43 spellings, no x, qu or er |
| Licence | none stated | none stated (Oxford's recordings) | "public-use phoneme set", unclear |

## Licence

None of the three states a licence. The clips are fetched at deploy onto the owner's machine and kept in the voice folder, never in the repository, the same as a person's recordings. Do not commit them, and ask the owner of the set before offering Flashtap to anyone else.

## Teaching ideas taken from the other two sets (not built yet)

From learn-letters: blending by ear in three steps (a continuous "mmmaaat", then onset and rime, then three separate sounds) with wrong answers graded from unrelated words to rhymes to minimal pairs; a "bit by bit" rebuild of a word after misses; no picture while a word is being read. From PhonicsFun: a speed setting for blending, a memory-match of sound and word, and its Phase 4 to 6 spelling lists as a starting inventory for the packs.
