"""Whether numbers go up or down together, or only seem to. Made for a few weeks of days, so nothing assumes many."""
from collections import Counter
from itertools import combinations
from math import erfc, sqrt
from statistics import median


def chance(first: list[float], second: list[float]) -> float:
    """How likely it is that two unrelated lists agree, or disagree, at least as much as these.

    This is Kendall's test with its exact distribution, which is right for few numbers. Ties count as no agreement.
    """
    count = len(first)
    if count < 2:
        return 1.0
    score = _agreement(first, second)
    ways = [1]  # in which the pairs can be ordered, by the number of pairs that disagree
    for size in range(2, count + 1):
        ways = [sum(ways[max(0, wrong - size + 1):wrong + 1]) for wrong in range(len(ways) + size - 1)]
    pairs = len(ways) - 1
    return sum(way for wrong, way in enumerate(ways) if abs(pairs - 2 * wrong) >= score) / sum(ways)


def chance_with_ties(first: list[float], second: list[float]) -> float:
    """The same for lists with few different values, and at least ten of them. It is close, but not exact."""
    count = len(first)
    one, two = Counter(first).values(), Counter(second).values()

    def ties(sizes, term) -> float:
        return sum(term(size) for size in sizes)
    spread = (count * (count - 1) * (2 * count + 5)
              - ties(one, lambda size: size * (size - 1) * (2 * size + 5))
              - ties(two, lambda size: size * (size - 1) * (2 * size + 5))) / 18
    spread += (ties(one, lambda size: size * (size - 1) * (size - 2))
               * ties(two, lambda size: size * (size - 1) * (size - 2))) / (9 * count * (count - 1) * (count - 2))
    spread += (ties(one, lambda size: size * (size - 1)) * ties(two, lambda size: size * (size - 1))
               ) / (2 * count * (count - 1))
    return erfc(max(0, _agreement(first, second) - 1) / sqrt(2 * spread)) if spread > 0 else 1.0


def _agreement(first: list[float], second: list[float]) -> int:
    """Pairs in the same order minus those in the opposite one, or the other way round."""
    return abs(sum(_sign(a[0] - b[0]) * _sign(a[1] - b[1]) for a, b in combinations(zip(first, second), 2)))


def slope(places: list[float], values: list[float]) -> float:
    """How much the values change from one place to the next, which one odd day can't upset."""
    steps = [(b[1] - a[1]) / (b[0] - a[0]) for a, b in combinations(zip(places, values), 2) if a[0] != b[0]]
    return median(steps) if steps else 0.0


def _sign(number: float) -> int:
    return (number > 0) - (number < 0)
