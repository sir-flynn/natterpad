"""Makes natterpad/spellings.py from varcon/varcon.txt in https://github.com/en-wl/wordlist, release 2020.12.07, commit
5ef55f9c42730ebe4394a78b77855468a6f15dd2.

    python packaging/make_spellings.py varcon.txt american-english british-english

The other two are Debian's packages wamerican and wbritish. A word is taken only if one has it and the other doesn't,
and if its spelling doesn't depend on what is meant: a "check" can be a cheque, so it is left alone.
"""
import hashlib
import re
import sys
from pathlib import Path

_SHA256 = "340858b990255ec409adcf7faaf2b992aa2a76a16f30b4b9e2663863191dba33"
_COMMON = 70  # the highest level of words that are found in an ordinary dictionary
_TARGET = Path(__file__).parents[1] / "natterpad/spellings.py"
_NOTICE = '"""British and American spellings. Made by packaging/make_spellings.py. See LICENSE-spellings."""\n'
_LEFT = {"fagot", "fagots", "faggot", "faggots",  # an insult in one of the two spellings
         "prized", "prised", "whiskey", "whiskeys", "whisky", "whiskies", "naught", "naughts", "nought", "noughts",
         "asshole", "assholes", "arsehole", "arseholes",  # these mean, or sound, something else
         "snowshed", "snowshoed", "mantes", "mantoes"}  # and these are mistakes in the list


def main() -> None:
    varcon = Path(sys.argv[1]).read_bytes()
    if hashlib.sha256(varcon).hexdigest() != _SHA256:
        sys.exit("This is another version of varcon.txt.")
    words = {country: set(Path(path).read_text(encoding="utf-8").split())
             for country, path in zip("AB", sys.argv[2:4], strict=True)}
    first: dict[str, dict[str, str]] = {"A": {}, "B": {}}  # the spelling in the other country
    fine: dict[str, set[str]] = {"A": set(), "B": set()}  # all that can be written in this one
    common = False
    for line in varcon.decode("latin-1").splitlines():
        if line.startswith("#"):
            level = re.search(r"\(level (\d+)\)", line)
            common = int(level[1]) <= _COMMON if level else common
            continue
        spellings, _, meaning = line.partition(" | ")
        if not common or "(-)" in meaning:
            continue
        by_tag = {tag: word.strip() for tags, _, word in (part.partition(": ") for part in spellings.split(" / "))
                  for tag in tags.split()}
        for here, there in ("AB", "BA"):
            fine[here] |= {word for tag, word in by_tag.items() if tag in {here, f"{here}.", f"{here}v"}}
            if here in by_tag and there in by_tag and by_tag[here] != by_tag[there]:
                first[here].setdefault(by_tag[here], by_tag[there])
    parts = [_NOTICE]
    for name, here, there in (("TO_BRITISH", "A", "B"), ("TO_AMERICAN", "B", "A")):
        pairs = sorted(f"{word} {other}" for word, other in first[here].items()
                       if word in words[here] - words[there] - fine[there] - _LEFT and other in words[there]
                       and re.fullmatch(r"[a-z]+ [a-z]+", f"{word} {other}"))
        parts.append(f'{name} = """\n' + "\n".join(pairs) + '\n"""\n')
    _TARGET.write_text("\n".join(parts), encoding="utf-8")


if __name__ == "__main__":
    main()
