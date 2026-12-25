"""Words chosen by how they sound and how early they are learnt, beyond the packaged picture words.

strata-taxonomy gives each word on its `key-concepts` list British sounds and the age it is usually learnt at;
`wordsource` keeps those that have a picture. Here each word's spelling is split into the phonics inventory's own
correspondences so that the sounds are exactly those. A word the inventory cannot spell (a silent e, a schwa) is left
out, so a sound round never teaches a spelling the learner has no rule for.

Only the sound kinds draw these (`Lexicon.decodable` and `segmented`): they have no category or confusable
information, so the matching kinds keep to the reviewed words."""

from collections.abc import Sequence
from functools import cache

from flashtap.content.model import GPC

# strata-taxonomy writes /a/ where the inventory has /æ/.
_SAME = {"a": "æ"}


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

    return rest(0, 0)
