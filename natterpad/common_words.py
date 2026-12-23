"""Everyday words, so that an agent can't make Natterpad write something else for them. Not complete: it holds the
words that people say most, and those they say to computers and agents. Their usual endings are allowed for. Words are
judged the way that name_matcher.py compares them, so "thıs" is "this", and an apostrophe doesn't count.
"""
from .folding import fold

_WORDS = frozenset("""
a able about above accept access account across act add after again against age ago agree ahead air all allow almost
alone along already also always am among an and another answer any anybody anyone anything anyway app apple apply are
area around as ask at away back bad bag ball bank base be bean bear beat because become bed been before begin behind
being believe below best better between big bill bit black blue board boat body book both bottom box boy branch break
bring brother browser brown bug build bus business but button buy by bye call came can cancel cannot car card care carry
case cat catch cause change chat check child children choose city class clean clear click client close code cold colour
color come command comment commit common company complete computer confirm connect contact continue control cook cool copy
correct cost could country couple course create cross cup current cut dad daily data date daughter day dead deal dear
decide deep delete deploy desk detail did different dinner disable discard do doctor document dog done door down download
draft draw dream dress drink drive drop dry due during each early earth ease east easy eat edit eight either else email
empty enable end enough enter error even evening ever every everybody everyone everything example execute exit expect
explain eye face fact fail fall family far fast father feel feet few field fight file fill final find fine finger finish
fire first fish fit five fix floor fly folder follow food foot for force forget form forward found four free friday
friend from front full fun game garden gave get girl give glad go goal goes gone good goodbye got great green grey gray
ground group grow guess had hair half hand happen happy hard has hat have he head hear heard heart heat heavy hello help
her here hers herself hey hi high him himself his hit hold hole home hope horse hot hotel hour house how however hundred
hurry i ice idea if ignore image important in include install instead into is issue it item its itself job join june july
jump just keep key kid kill kind king kitchen knew knife know known lady land language large last late laugh lay lead
learn least leave left leg less let letter level lie life light like line link list listen little live local lock log
login long look lose lost lot loud love low lunch machine made mail main make man many march mark match matter may maybe
me mean meet meeting men merge message middle might mile milk million mind mine minute miss moment monday money month
moon more morning most mother mouth move mr mrs much mum music must my myself name near need never new news next nice
night nine no nobody none noon nor north nose not note nothing notice now number of off offer office often oh okay ok
old on once one only open option or orange order other our ours out outside over own page paper parent park part party
pass password paste pay pen people perhaps person phone photo pick picture piece place plan plant play please point poor
possible post power present press pretty previous price print private problem process product program project proud public
publish pull push put question queen quick quiet quit quite rain raise ran reach read ready real really reason receive
red release remember remove rename repeat replace reply report repository request reset rest restart result return review
revert rich ride right ring river road rock role roll room root round rule run sad safe said sale same sat saturday save
saw say school screen sea search seat second secret section see seem seen sell send sent sentence server set setting
seven several shall shape share she ship shirt shoe shop short should shoulder show shut side sign simple since sing
sister sit six size skin skip sky sleep slow small smile snow so some somebody someone something sometimes son song soon
sorry sort sound south speak special spell spend spoke spring stand star start state stay step stick still stop store
story straight street strong stuff style submit such sudo summer sun sunday support suppose sure swim system table take
talk tall task tea teach team tell ten terminal test text than thank thanks that the their them themselves then there
these they thing think third this those though thought thousand three through throw thursday time tired to today together
told tomorrow tonight too took top total touch towards town train travel tree trip true try tuesday turn twelve twenty
two type under understand undo until up update upload upon us use user usual very view visit voice wait wake walk wall
want war warm was wash watch water way we wear weather website wednesday week weight welcome well went were west what
wheel when where whether which while white who whole whom whose why wide wife wild will win wind window winter wish with
within without woman women wonder wood word work world worry worse worst would write wrong wrote yard yeah year yellow
yep yes yesterday yet you young your yours yourself zero

aint cant im shant wont
""".split())
_IN_PHRASES = frozenset(("cloud", "object"))  # everyday words that are also parts of what some names are heard as
_ENDINGS = ("s", "es", "d", "ed", "r", "er", "ing", "ly", "ll", "re", "ve", "nt")


def is_common(word: str) -> bool:
    return not _stems(word).isdisjoint(_WORDS)


def is_everyday(word: str) -> bool:
    """Also the few that a name can be heard as together with others: "cloud code", but not "cloud"."""
    return is_common(word) or not _stems(word).isdisjoint(_IN_PHRASES)


def is_joined(text: str) -> bool:
    """Whether it is one or more everyday words, as in "Donot". A name's letters can also be found with spaces between.

    A single letter only counts at an end, as in "have a", so that Notion isn't taken for "not I on".
    """
    letters = fold(text)
    ends = {0}  # where a word can begin
    for end in range(1, len(letters) + 1):
        if any(is_common(letters[start:end]) and (end - start > 1 or start == 0 or end == len(letters))
               for start in ends):
            ends.add(end)
    return len(letters) in ends


def _stems(word: str) -> set[str]:
    word = fold(word)
    stems = {word, *(word.removesuffix(ending) for ending in _ENDINGS)}
    stems |= {stem + "e" for stem in stems if word == stem + "ing"}  # "making"
    return stems | {stem[:-1] for stem in stems if len(stem) > 2 and stem[-1] == stem[-2]}  # "running"
