"""Characters that are simplified before typing, on every platform."""

NORMALISE = str.maketrans({
    "‘": "'", "’": "'", "“": '"', "”": '"',
    "–": "-", "—": "-", "…": "...", "\n": " ", "\t": " ",
})
