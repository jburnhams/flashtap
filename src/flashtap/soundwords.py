"""Words chosen by how they sound and how early they are learnt, beyond the packaged picture words.

strata-taxonomy gives each word on its `key-concepts` list British sounds and the age it is usually learnt at;
`wordsource` keeps those that have a picture. Here each word's spelling is split into the phonics inventory's own
correspondences so that the sounds are exactly those, or with a split digraph (cake, bike, home). A word that cannot
be spelled so (a schwa, "ice") is left out, so a sound round never teaches a spelling the learner has no rule for.
No pack teaches the split digraphs yet, so only the kinds answered by ear and picture draw those words
(`Lexicon.split`): none shows the letters or has them placed.

Only the sound kinds draw these (`Lexicon.decodable` and `segmented`): they have no category or confusable
information, so the matching kinds keep to the reviewed words."""

from collections.abc import Sequence
from functools import cache

from flashtap.content.model import GPC

# strata-taxonomy writes /a/ where the inventory has /æ/.
_SAME = {"a": "æ"}


# u_e only as /uː/ (rude): the /juː/ of "cube" is two sounds with no recording of its own.
SPLIT = tuple(
    GPC(grapheme=g, phoneme=p) for g, p in (("a_e", "eɪ"), ("e_e", "iː"), ("i_e", "aɪ"), ("o_e", "əʊ"), ("u_e", "uː"))
)


def align(word: str, sounds: Sequence[str], gpcs: Sequence[GPC]) -> tuple[GPC, ...] | None:
    """The correspondences that spell `word` and say exactly `sounds`, fewest first; None when there are none."""
    said = "".join(_SAME.get(s, s) for s in sounds)

    @cache
    def rest(at: int, heard: int) -> tuple[GPC, ...] | None:
        if at == len(word):
            return () if heard == len(said) else None
        best: tuple[GPC, ...] | None = None
        for g in gpcs:
            if word.startswith(g.grapheme, at) and said.startswith(g.phoneme, heard):
                tail = rest(at + len(g.grapheme), heard + len(g.phoneme))
                if tail is not None and (best is None or len(tail) + 1 < len(best)):
                    best = (g, *tail)
        return best

    return rest(0, 0) or _split(word, said, gpcs)


def _split(word: str, said: str, gpcs: Sequence[GPC]) -> tuple[GPC, ...] | None:
    """A word ending vowel, consonant, silent e: the split digraph then the consonant, after whatever `rest` spells."""
    for vowel in SPLIT:
        for end in gpcs:
            tail = vowel.grapheme[0] + end.grapheme + "e"
            heard = vowel.phoneme + end.phoneme
            if end.grapheme[0] in "aeioursxwy" or not (word.endswith(tail) and said.endswith(heard)):
                continue
            # what comes before is spelled on its own: the same search, stopped where the split digraph starts
            head = align(word[: -len(tail)], [said[: -len(heard)]], gpcs) if len(word) > len(tail) else ()
            if head is not None and (head or said == heard):
                return (*head, vowel, end)
    return None
