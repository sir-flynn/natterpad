"""What goes with how somebody says that they felt. Nobody else can say if a day was a good one for their mind."""
from .mind import MEASURES, Day
from .mind_words import DRIVERS, Insight
from .stats import FEELINGS
from .trend import chance_with_ties, slope

WINDOW = 91  # days that are looked at, so that somebody who only rates some of them gets there too
_NEEDED = 14  # rated days, as there are only three answers
_CHANCE = 0.002  # stricter than for a trend, as four measures are looked at every day, for longer


def feeling_in_words(days: list[Day]) -> Insight | None:
    """None until a day has been rated."""
    rated = [day for day in days if day.feeling]
    if not rated:
        return None
    if len(rated) < _NEEDED:
        left = _NEEDED - len(rated)
        noun = "day" if left == 1 else "days"
        return "How you felt is noted.", f"After {left} more rated {noun}, you see what goes with it."
    found = []
    for measure in MEASURES:
        known = [(day.feeling, day.values[measure]) for day in rated if measure in day.values]
        if len(known) >= _NEEDED:
            felt, values = map(list, zip(*known))
            found.append((chance_with_ties(felt, values), measure, slope(felt, values) > 0))
    likely, measure, more = min(found, key=lambda link: link[0], default=(1.0, None, False))
    if likely > _CHANCE:
        return "No link with how you felt.", f"That is over {len(rated)} days that you rated."
    best = max(day.feeling for day in rated)
    return (f"{FEELINGS[best - 1]} days have {DRIVERS[measure][more != measure.more_is_flow]}.",
            f"Over {len(rated)} rated days. Neither has to cause the other.")
