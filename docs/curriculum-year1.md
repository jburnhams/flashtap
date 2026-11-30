# Curriculum audit: everything to the end of Year 1

What a learner can practise in Flashtap, checked on 2026-11-29 against the EYFS Early Learning Goals and the Year 1 programmes of study of the national curriculum in England (mathematics; English reading and spelling). Flashtap's rounds are taps, drags and listening, so goals that are met by writing, speaking or reading a book aloud are marked out of scope here and left to the grown-up. The packs map skills to objectives (`src/flashtap/packs/curriculum-uk-*.toml`); this page is the gap list behind the next milestones in [implementation-plan.md](implementation-plan.md).

Legend: **played** (a kind of round practises it), **pack only** (a skill in a pack with no round yet), **missing** (not in any pack), **out** (not a tap round).

## Mathematics

| Goal (EYFS ELG or Year 1) | Now | Plan |
|---|---|---|
| Count objects, subitise to 5, numerals to 10 (ELG number) | played | |
| Number bonds to 5, some to 10; doubles (ELG number) | played (0.36.0) | Bonds to 5 and Bonds to 10 (one part drawn, a spot for each one missing at first), Doubles (two groups, then numerals) |
| Compare quantities to 10: more, fewer, the same (ELG patterns) | played (0.36.0) | More or fewer (at its last step the group with fewer spread out wider); More, fewer or the same (transfer) |
| Odd and even, sharing fairly (ELG patterns) | played (0.35.0, 0.36.0) | Odd or even (pictures set out in pairs, then the numeral to 20); Share fairly |
| Count beyond 20, across a decade (ELG patterns) | played (0.37.0) | Count on: a run with a gap across a ten, to 30 and then to 100 |
| Count to and across 100, forwards and backwards (Y1) | played (0.37.0) | Count on, forwards then back, the ten itself missing at its last step; What comes next (transfer) |
| Count in 2s, 5s and 10s (Y1) | played (0.37.0) | Count in steps: 10s, then 2s, then 5s, then any, forwards or back; Count the groups (transfer: groups of 2, 5 or 10 drawn) |
| One more, one less to 100 (Y1) | played (0.37.0) | Count on and What comes next to 100 |
| Equal to, more than, less than, most, least (Y1) | played (0.36.0) | More or fewer, Biggest number; More, fewer or the same |
| Read numbers to 20 in words (Y1) | played (0.37.0) | Number words (the word for a numeral, the -ty word beside each -teen at its last step); Word to number (transfer). Not read aloud: reading the word is the skill |
| +, − and = statements; bonds within 20; add and take away to 20; missing numbers (Y1) | played (0.36.0) | Add and Take away (pictures to 5, to 10, then numerals to 10 and to 20, one-digit to or from two-digit); Missing number: add and take away (transfer) |
| Doubling, sharing, grouping, arrays (Y1) | doubling and sharing played (0.35.0, 0.36.0) | Grouping and arrays: groups of pictures, how many in all |
| A half and a quarter of a shape and of an amount (Y1) | played (0.35.0) | Halves, then quarters, of shapes, then of amounts; quarter past and quarter to lean on them |
| Long and short, tall, heavy and light, full and empty, half full (Y1) | played (0.44.0) | Longer and taller (bars drawn to size on one frame, far apart, then towers, then cubes one apart), Heavier (a balance read; a big light thing against a small heavy one from its third step; level pans and "the same" at its last), Full and empty (full or empty, half full, the most or least water); How many cubes, Which balance, How full (transfer). Measuring in units beyond counting cubes is still to come |
| Quicker, slower, earlier, later (Y1) | played (earlier, later) | |
| Coins and notes (Y1) | played (0.44.0) | Find the coin (drawn to scale with their shapes and metals, never a photo: two metals, then coins alike, then a note beside the coin with the same digits), Worth more (the bigger coin worth less from its third step); Name the coin, More pence (transfer). Adding coins is still to come |
| Sequence events; days, weeks, months; the hour and half past (Y1) | played | Quarter past and quarter to now wait on quarters |
| Name 2-D shapes (Y1) | played | |
| Name 3-D shapes (Y1) | played (0.44.0) | 3-D shapes: the cube, sphere, cone and cylinder, then all seven with look-alikes, then a face's flat shape among them; Name the shape (transfer) |
| Position, direction; whole, half, quarter, three-quarter turns (Y1) | turns played (0.44.0) | Turns: where an arrow points after a half or whole turn, then quarter turns clockwise and anticlockwise (the other way round as the trap), then three quarters; Name the turn (transfer). Position words (above, behind, left of) are still to come |

## English (reading and spelling)

| Goal | Now | Plan |
|---|---|---|
| Letter sounds, first sounds, letter shapes, capitals and small letters (ELG word reading) | played | |
| Blend sounds into a word; read simple words (ELG, Y1) | played (0.42.0) | Sound talk ("/k/ /æ/ /t/", find the cat), then Read the word (written, never said); Robot talk and Word for the picture (transfer). Two-syllable words (rocket, chicken) at the last step |
| Split a word into sounds (ELG) | how many sounds played (0.42.0) | Count the sounds; Sounds to picture (transfer). Which sound is in the middle or at the end, and building a word from its sounds, are still to come |
| Rhyme, alliteration (EYFS) | rhyme played (0.42.0) | Rhyme, with a word that starts the same as the trap; Odd one out (transfer). Alliteration by ear is still to come (Same first sound plays it with letters) |
| Phase 5 graphemes and their alternatives (Y1) | missing | extend the phonics pack and Sounds |
| Common exception words (ELG, Y1) | played (0.42.0) | Tricky words: Letters and Sounds Phases 2 to 4, then the Year 1 list, beside words spelt alike; Missing word (transfer: a sentence heard, the word missing from it) |
| Endings -s, -es, -ing, -ed, -er, -est; un-; compound words (Y1) | missing | Which word fits the picture (one cat, two cats) |
| Letter names and the alphabet in order (Y1 spelling) | missing | Order the letters; the missing letter |
| Days of the week spelt (Y1 spelling) | played as reading | |
| Answer a question about a story; put its events in order; predict (ELG comprehension) | pack only | Short spoken story with picture answers (later milestone) |
| Writing, handwriting, saying sentences aloud | out | |

## Order

Each new strand opens from the one before it, so the engine leads a learner in at the easiest step and on at their own pace; nothing is gated by age or year. 1) Fractions of shapes and amounts, with quarter past and quarter to behind quarters (done, 0.35.0). 2) More, fewer and the same, then bonds and doubles, then add and take away (done, 0.36.0: More or fewer waits on counting, Bonds to 5 on Give a number, Add on Bonds to 5 and Take away on Add, so each opens only on the one before). 3) Counting on to 100 and in 2s, 5s and 10s, and number words (done, 0.37.0: Count on waits on Missing number, Count in steps on Count on, Number words on Missing number and Letters). 4) Oral blending, rhyme and segmenting, then reading words and exception words (done, 0.42.0: Rhyme waits on the first words, Sound talk on a word's first sound and the letters, Count the sounds on Sound talk, Read the word on Sound talk and Sounds, Tricky words on Sounds). 5) Measures, money, 3-D shapes and turns (done, 0.44.0: Longer and taller waits on More or fewer, Heavier and Full and empty on Longer and taller, Find the coin on numerals, Worth more on Find the coin, 3-D shapes on Shapes, Turns on a quarter of a shape). 6) Word endings, alphabet order, stories.
