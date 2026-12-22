"""Says in plain words what a day looks like, and what changes from day to day. Nothing here is certain, or advice."""
from .mind import FLOW, HESITATION, PACE, VARIETY, Measure, Reading
from .trend import chance, slope

Insight = tuple[str, str]

_NOTABLE = 0.5  # spreads from the usual
_TITLES = ((65, "In full flow"), (55, "Flowing well"), (45, "A usual day"), (35, "Taking your time"),
           (0, "A slower day"))
_SAID = {  # when it leans towards flow, and when it leans away
    PACE: ("You talked faster.", "You talked slower."),
    FLOW: ("You said more in one go.", "You said less in one go."),
    HESITATION: ("You hesitated less.", "You hesitated more."),
    VARIETY: ("Your words were more varied.", "You used the same words more often."),
}
DRIVERS = {PACE: ("faster talking", "slower talking"), FLOW: ("longer phrases", "shorter phrases"),
            HESITATION: ("less hesitation", "more hesitation"), VARIETY: ("more varied words", "words that you repeat")}
_TREND_DAYS, _LINK_DAYS = 7, 10  # the fewest that can show one
CHANCE = 0.005  # so low because people look every day: 1 in 20 see a false one in a month, 1 in 5 if days are alike


def title(score: int) -> str:
    return next(words for least, words in _TITLES if score >= least)


def today_in_words(reading: Reading, most: int) -> list[Insight]:
    """The measures that stand out most."""
    notable = sorted((measure for measure, lean in reading.lean.items() if abs(lean) >= _NOTABLE),
                     key=lambda measure: -abs(reading.lean[measure]))
    if not notable:
        return [("Much like your other days.", "Nothing stands out, which is a finding too.")]
    return [(_SAID[measure][reading.lean[measure] < 0], _compared(measure, reading)) for measure in notable[:most]]


def _compared(measure: Measure, reading: Reading) -> str:
    usual = measure.unit.format(reading.usual[measure]).split(" ")[0]
    return f"{measure.unit.format(reading.day.values[measure])}, against {usual} usually."


def trend_in_words(readings: list[Reading]) -> Insight:
    """Only what is unlikely to be chance is called a trend."""
    places, scores = [reading.day.when.toordinal() for reading in readings], [reading.score for reading in readings]
    if len(readings) < _TREND_DAYS:
        left = _TREND_DAYS - len(readings)
        return "Too early for a trend.", f"It takes {left} more {'day' if left == 1 else 'days'} of dictation."
    weekly = 7 * slope(places, scores)
    if chance(places, scores) > CHANCE or abs(weekly) < 1:
        return "No clear trend.", _link(readings) or _best(readings)
    rising = weekly > 0
    return (f"{'Rising' if rising else 'Falling'} by about {abs(weekly):.0f} points a week.",
            _driver(readings, places, rising) or _link(readings) or _best(readings))


def _driver(readings: list[Reading], places: list[int], rising: bool) -> str:
    """The measure that moved most in the direction of the score."""
    moves = {}
    for measure in DRIVERS:
        known = [(place, reading.lean[measure]) for place, reading in zip(places, readings) if measure in reading.lean]
        if len(known) >= _TREND_DAYS:
            moves[measure] = slope(*map(list, zip(*known))) * (1 if rising else -1)
    if not moves or max(moves.values()) <= 0:
        return ""
    return f"Most of all from {DRIVERS[max(moves, key=moves.get)][not rising]}."


def _link(readings: list[Reading]) -> str:
    # The number of words won't do, as longer phrases raise both that and the score.
    phrases, scores = [reading.day.phrases for reading in readings], [reading.score for reading in readings]
    if len(readings) < _LINK_DAYS or chance(phrases, scores) > CHANCE:
        return ""
    more = slope(phrases, scores) > 0
    return f"You flow {'more' if more else 'less'} on days when you dictate more often."


def _best(readings: list[Reading]) -> str:
    best = max(readings, key=lambda reading: reading.score)
    return f"What was different on {best.day.when:%A} {best.day.when.day} {best.day.when:%b}, your best day?"
