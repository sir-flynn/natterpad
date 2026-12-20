"""Whether the words of a sentence make it a question, however it was said."""
import re

_WHO = r"(?:i|you|we|they|he|she|it|this|that|there|these|those|the|my|your|our|their|anyone|anybody|someone)"
# Orders such as "Do it", "Do that" and "Have this ready" begin like questions, so those two need more than this.
# "Had I known" and "Should you need" are no questions at all.
_ASKING = (r"(?:(?:can|could|would|will|is|are|was|were|does|did|has|am|isn't|aren't|wasn't|weren't|doesn't|didn't|"
           rf"can't|couldn't|won't|wouldn't|hasn't) {_WHO}|(?:do|don't|have|haven't) (?:i|you|we|they)|"
           r"(?:should|shouldn't) (?:i|we|it|they|this|that|the))\b")
_LEAD = r"(?:(?:so|and|but|or|okay|ok|well|also|hey|now|then|yeah|yes|no|oh|right|actually|please|just)\b,? )*"
_WH = r"(?:(?:what|why|how|where|when|who)(?: else)? |(?:how|what|which) \w+ )"
_OPENING = re.compile(rf"{_LEAD}{_WH}?{_ASKING}", re.IGNORECASE)
_LATER = re.compile(r", (?:(?:can|could|would|is|are|did) (?:i|you|we|they|it|there)|"
                    r"do (?:i|you|we|they)|"
                    r"(?:is|are|was|were|do|does|did|can|could|would|should|have|has|wo)n't "
                    r"(?:it|you|they|we|he|she)$)\b",
                    re.IGNORECASE)


def is_question(sentence: str) -> bool:
    """Only clear cases, such as "Can you…", "So what is it…", "If it's done, can you…" and "…, isn't it"."""
    return bool(_OPENING.match(sentence) or _LATER.search(sentence))
