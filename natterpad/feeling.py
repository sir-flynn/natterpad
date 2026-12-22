"""What goes with how somebody says that they felt. Nobody else can say if a day was a good one for their mind."""
from .mind import MEASURES, Reading
from .mind_words import CHANCE, DRIVERS, Insight
from .stats import FEELINGS
from .trend import chance_with_ties, slope

_NEEDED = 14  # rated days, as there are only three answers


def feeling_in_words(readings: list[Reading]) -> Insight | None:
    """None until a day has been rated."""
    rated = [reading.day for reading in readings if reading.day.feeling]
    if not rated:
        return None
    if len(rated) < _NEEDED:
        left = _NEEDED - len(rated)
        days = "day" if left == 1 else "days"
        return "How you felt is noted.", f"After {left} more rated {days}, you see what goes with it."
    found = []
    for measure in MEASURES:
        known = [(day.feeling, day.values[measure]) for day in rated if measure in day.values]
        if len(known) >= _NEEDED:
            felt, values = map(list, zip(*known))
            found.append((chance_with_ties(felt, values), measure, slope(felt, values) > 0))
    likely, measure, more = min(found, key=lambda link: link[0], default=(1.0, None, False))
    if likely > CHANCE:
        return "No link with how you felt.", f"That is over {len(rated)} days that you rated."
    return (f"{FEELINGS[-1]} days have {DRIVERS[measure][more != measure.more_is_flow]}.",
            f"Over {len(rated)} rated days. Neither has to cause the other.")
