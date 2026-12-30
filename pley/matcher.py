"""Strict title matching: a spoken title must equal a library title after normalization.

The title may be said without its subtitle ("Terminator 2" for "Terminator 2: Judgment Day").
"""
import re
import unicodedata

NUMBER_WORDS = {
    "zero": "0", "one": "1", "two": "2", "three": "3", "four": "4", "five": "5",
    "six": "6", "seven": "7", "eight": "8", "nine": "9", "ten": "10",
    "eleven": "11", "twelve": "12", "thirteen": "13", "fourteen": "14",
    "fifteen": "15", "sixteen": "16", "seventeen": "17", "eighteen": "18",
    "nineteen": "19", "twenty": "20",
}
ROMAN = {"i": "1", "ii": "2", "iii": "3", "iv": "4", "v": "5", "vi": "6",
         "vii": "7", "viii": "8", "ix": "9", "x": "10"}
FILLER = re.compile(r"^(?:please\s+)?(?:play|watch|start|put on|resume|continue|open|launch)\s+", re.I)
TRAILING_YEAR = re.compile(r"^(.*?)\s*(?:from\s+|\(\s*)?((?:19|20)\d\d)\s*\)?$")
SUBTITLE = re.compile(r":\s|\s[-\u2013\u2014]\s")


def norm(text):
    """Lowercase, drop accents and punctuation, unify numbers, drop a leading 'the'."""
    text = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode()
    text = text.lower().replace("&", " and ")
    words = re.sub(r"[^a-z0-9]+", " ", text).split()
    out = []
    for i, w in enumerate(words):
        if w in NUMBER_WORDS:
            w = NUMBER_WORDS[w]
        elif w in ROMAN and i > 0:  # "Rocky II" yes, a leading "I" no
            w = ROMAN[w]
        out.append(w)
    if out and out[0] == "the":
        out = out[1:]
    return " ".join(out)


def parse_prompt(prompt):
    """Split 'play The Thing from 1982' into ('The Thing', 1982). Year is None when not given."""
    text = FILLER.sub("", prompt.strip()).strip(" .!?")
    m = TRAILING_YEAR.match(text)
    if m and m.group(1).strip():
        return m.group(1).strip(), int(m.group(2))
    return text, None


def short_names(title):
    """The normalized title without its subtitle(s): 'Dune: Part Two' -> {'dune'}. Empty when it has none."""
    return {norm(title[:m.start()]) for m in SUBTITLE.finditer(title)} - {""}


def find(entries, prompt):
    """entries: iterable of (title, year, payload). Returns the payloads that match exactly.

    A prompt starting with a filler word ("play", "open") matches with or without it.
    A title that itself ends in a year (e.g. "Wonder Woman 1984") still matches when the
    whole prompt equals it, so the year split is only tried when the full prompt finds nothing.
    Titles said without their subtitle come last, so "Dune" is the movie Dune when there is one;
    several with the same start are all returned.
    """
    entries = list(entries)
    # The prompt as said comes first, so "Open Range" isn't read as "open" + "Range".
    wholes = (norm(prompt.strip(" .!?")), norm(FILLER.sub("", prompt.strip()).strip(" .!?")))
    title, year = parse_prompt(prompt)
    want = norm(title)
    for names in (lambda t: {norm(t)}, short_names):
        for whole in wholes:
            hits = [p for t, y, p in entries if whole in names(t)]
            if hits:
                return hits
        if year is not None:
            hits = [p for t, y, p in entries if y == year and want in names(t)]
            if hits:
                return hits
    return []


LATEST = re.compile(
    r"(?:my )?(?:last|latest|newest|(?:most )?recent(?:ly)?)(?: added)? "
    r"(?:(movies?|films?)|(?:tv )?(?:shows?|series))(?: added)?")


def latest_kind(prompt):
    """'movie' or 'show' when the prompt asks for the last added one ("the latest movie"), else None."""
    m = LATEST.fullmatch(norm(FILLER.sub("", prompt.strip())))
    return None if m is None else "movie" if m.group(1) else "show"


APP_SUFFIX = re.compile(r"\s+(?:app|(?:dot\s+)?(?:sk|cz|com|tv))$")
# What Siri hears instead of an app's name -> the name.
APP_ALIASES = {"royal": "voyo"}


def app_name(text):
    """An app name as said or as shown: 'the YouTube app' -> 'youtube', 'Voyo.sk' -> 'voyo', 'Disney+' -> 'disney plus'."""
    text = FILLER.sub("", text.strip()).strip(" .!?").replace("+", " plus ")
    return APP_SUFFIX.sub("", norm(text))


def find_app(apps, prompt):
    """apps: iterable of (name, bundle id). The one app whose name equals the prompt, or None.

    A trailing "app" or web domain doesn't count on either side, so "Voyo", "voyo dot sk" and
    "open Voyo" all open the app named "Voyo.sk", and "YouTube app" opens YouTube.
    Siri often hears "Voyo" as "Royal", so that opens Voyo too.
    """
    want = app_name(prompt)
    want = APP_ALIASES.get(want, want)
    if not want:
        return None
    hits = [(name, bid) for name, bid in apps if app_name(name) == want]
    return hits[0] if len(hits) == 1 else None
