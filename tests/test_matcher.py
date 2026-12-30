from pley.matcher import find, find_app, latest_kind, norm, parse_prompt

LIB = [
    ("The Office", 2005, "office"),
    ("Twin Peaks", 1990, "twinpeaks"),
    ("The Thing", 1982, "thing82"),
    ("The Thing", 2011, "thing11"),
    ("Rocky II", 1979, "rocky2"),
    ("Wonder Woman 1984", 2020, "ww84"),
    ("Spider-Man: Across the Spider-Verse", 2023, "spiderverse"),
    ("Amélie", 2001, "amelie"),
    ("Girls", 2012, "girls"),
    ("Gilmore Girls", 2000, "gilmore"),
]


def test_norm():
    assert norm("The Office") == "office"
    assert norm("Rocky II") == norm("rocky two") == norm("Rocky 2")
    assert norm("Amélie") == "amelie"
    assert norm("Fast & Furious") == norm("fast and furious")


def test_parse_prompt():
    assert parse_prompt("play The Thing from 1982") == ("The Thing", 1982)
    assert parse_prompt("The Thing (2011)") == ("The Thing", 2011)
    assert parse_prompt("the office") == ("the office", None)


def test_exact_only():
    assert find(LIB, "twin peaks") == ["twinpeaks"]
    assert find(LIB, "the office") == ["office"]
    assert find(LIB, "office") == ["office"]
    assert find(LIB, "girls") == ["girls"]
    assert find(LIB, "twin") == []
    assert find(LIB, "interstellar") == []


def test_numbers_punctuation_and_filler():
    assert find(LIB, "rocky two") == ["rocky2"]
    assert find(LIB, "play the office") == ["office"]
    assert find(LIB, "wonder woman 1984") == ["ww84"]
    assert find(LIB, "spider man across the spider verse") == ["spiderverse"]


def test_year_disambiguation():
    assert sorted(find(LIB, "the thing")) == ["thing11", "thing82"]
    assert find(LIB, "the thing 1982") == ["thing82"]
    assert find(LIB, "the thing from 2011") == ["thing11"]
    assert find(LIB, "the thing 1999") == []


def test_title_without_its_subtitle():
    t2 = ("Terminator 2: Judgment Day", 1991, "t2")
    for prompt in ("Terminator 2", "play terminator two", "terminator 2 1991", "terminator 2 judgment day"):
        assert find([t2], prompt) == ["t2"], prompt
    for prompt in ("terminator", "judgment day", "terminator 2 1984", ""):
        assert find([t2], prompt) == [], prompt
    # The exact title wins; without one, all with the same start are returned.
    motion = ("Star Trek: The Motion Picture", 1979, "motion")
    contact = ("Star Trek: First Contact", 1996, "contact")
    assert find([motion, ("Star Trek", 2009, "exact")], "star trek") == ["exact"]
    assert find([motion, contact], "star trek") == ["motion", "contact"]
    assert find([motion, contact], "star trek 1996") == ["contact"]


APPS = [("YouTube", "com.google.ios.youtube"), ("Voyo.sk", "sk.voyo.tv"), ("TV", "com.apple.TVWatchList"),
        ("Disney+", "com.disney.disneyplus"), ("HBO Max", "com.wbd.stream")]


def test_app_by_name():
    for prompt in ("YouTube", "youtube", "open YouTube", "the YouTube app", "voyo", "Voyo.sk", "voyo dot sk"):
        assert find_app(APPS, prompt) is not None, prompt
    assert find_app(APPS, "voyo.sk")[1] == "sk.voyo.tv"
    assert find_app(APPS, "Voyo") == ("Voyo.sk", "sk.voyo.tv")
    assert find_app(APPS, "Royal") == ("Voyo.sk", "sk.voyo.tv")
    assert find_app(APPS, "open royal")[1] == "sk.voyo.tv"
    assert find_app(APPS, "TV")[1] == "com.apple.TVWatchList"
    assert find_app(APPS, "Disney plus")[1] == "com.disney.disneyplus"
    assert find_app(APPS, "HBO max")[1] == "com.wbd.stream"


def test_app_needs_the_whole_name():
    for prompt in ("you", "tube", "youtube kids", "netflix", ""):
        assert find_app(APPS, prompt) is None, prompt


def test_title_starting_with_a_filler_word():
    lib = [("Open Range", 2003, "range"), ("Range", 2019, "other")]
    assert find(lib, "Open Range") == ["range"]
    assert find(lib, "play Open Range") == ["range"]


def test_latest():
    for prompt in ("the last movie", "Latest movie.", "play the latest movie", "last added movie",
                   "newest film", "most recent movie", "recently added movies", "the last movie added"):
        assert latest_kind(prompt) == "movie", prompt
    for prompt in ("last show", "the latest TV show", "latest series", "play the last added show", "newest shows"):
        assert latest_kind(prompt) == "show", prompt
    for prompt in ("the last of us", "last man standing", "movie", "scary movie", "the last movie star", ""):
        assert latest_kind(prompt) is None, prompt
