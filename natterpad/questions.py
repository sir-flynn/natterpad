"""Whether the words of a sentence make it a question, however it was said."""
import re

_WHO = r"(?:i|you|we|they|he|she|it|there|anyone|anybody|someone)"
_WHICH = r"(?:the|my|your|our|their|this|that|these|those)"
_BE = (r"(?:can|could|would|will|is|are|was|does|did|has|am|"
       r"(?:ca|could|wo|would|is|are|was|were|does|did|has)n't)")
# Other sentences begin like questions too: "Do it", "Have this ready", "Don't you dare", "Were it not for you"
# and "Should it fail, stop". So these words need more than the others do.
_ASKING = (rf"(?:{_BE} {_WHO}|(?:do|have|haven't) (?:i|you|we|they)|don't (?:i|we|they|you\b(?! dare| worry| forget))|"
           r"were (?:you|they|there)|(?:should|shouldn't) (?:i|we)(?!.*,))\b")
_ASKING_WHICH = rf"(?:{_BE}|were) {_WHICH}\b"  # but not "So is the other one" and "Now is the time"
_MORE = r"(?=,? \w)"  # "So do I" is complete, and no question
_LEAD = r"(?:(?:and|but|or|okay|ok|well|also|hey|yeah|yes|no|oh|right|actually|please|just)\b,? )*"
_LINK = r"(?:(?:so|now|then)\b,? )"
_WH = (r"(?:(?:what|why|how|where|when|who)(?: else)? |what (?:time|day|kind|sort|colour|color) |which \w+ |"
       r"how (?:many|much|long|often|far|big|fast|soon) )")
_OPENING = re.compile(rf"{_LEAD}(?:{_ASKING_WHICH}|(?:{_LINK}{_LEAD})?"
                      rf"(?:{_ASKING}{_MORE}|{_WH}(?:{_ASKING}|{_ASKING_WHICH})))", re.IGNORECASE)
_LATER = re.compile(r", (?:(?:can|could|would|is|are) (?:i|you|we|they|it|there)|(?:do|did) (?:i|you|we|they)|"
                    r"(?:is|are|was|were|do|does|did|can|could|would|should|have|has|wo)n't "
                    r"(?:it|you|they|we|he|she)$)\b",
                    re.IGNORECASE)


def is_question(sentence: str) -> bool:
    """Only clear cases, such as "Can you…", "So what is it…", "If it's done, can you…" and "…, isn't it"."""
    return bool(_OPENING.match(sentence) or _LATER.search(sentence))
