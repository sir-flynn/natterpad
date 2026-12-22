"""Whether numbers go up or down together, or only seem to. Made for a few weeks of days, so nothing assumes many."""
from itertools import combinations
from statistics import median


def chance(first: list[float], second: list[float]) -> float:
    """How likely it is that two unrelated lists agree, or disagree, at least as much as these.

    This is Kendall's test with its exact distribution, which is right for few numbers. Ties count as no agreement.
    """
    count = len(first)
    if count < 2:
        return 1.0
    score = abs(sum(_sign(a[0] - b[0]) * _sign(a[1] - b[1]) for a, b in combinations(zip(first, second), 2)))
    ways = [1]  # in which the pairs can be ordered, by the number of pairs that disagree
    for size in range(2, count + 1):
        ways = [sum(ways[max(0, wrong - size + 1):wrong + 1]) for wrong in range(len(ways) + size - 1)]
    pairs = len(ways) - 1
    return sum(way for wrong, way in enumerate(ways) if abs(pairs - 2 * wrong) >= score) / sum(ways)


def slope(places: list[float], values: list[float]) -> float:
    """How much the values change from one place to the next, which one odd day can't upset."""
    steps = [(b[1] - a[1]) / (b[0] - a[0]) for a, b in combinations(zip(places, values), 2) if a[0] != b[0]]
    return median(steps) if steps else 0.0


def _sign(number: float) -> int:
    return (number > 0) - (number < 0)
