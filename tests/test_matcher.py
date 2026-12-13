from pley.matcher import find, norm, parse_prompt

LIB = [
    ("The Wire", 2002, "wire"),
    ("The Lost Room", 2006, "lostroom"),
    ("Dune", 1984, "dune84"),
    ("Dune", 2021, "dune21"),
    ("Rocky II", 1979, "rocky2"),
    ("Blade Runner 2049", 2017, "br2049"),
    ("Evangelion: 3.0+1.0 Thrice Upon a Time", 2021, "eva"),
    ("Amélie", 2001, "amelie"),
    ("Girls", 2012, "girls"),
    ("Gilmore Girls", 2000, "gilmore"),
]


def test_norm():
    assert norm("The Wire") == "wire"
    assert norm("Rocky II") == norm("rocky two") == norm("Rocky 2")
    assert norm("Amélie") == "amelie"
    assert norm("Fast & Furious") == norm("fast and furious")


def test_parse_prompt():
    assert parse_prompt("play Dune from 2021") == ("Dune", 2021)
    assert parse_prompt("Dune (1984)") == ("Dune", 1984)
    assert parse_prompt("the wire") == ("the wire", None)


def test_exact_only():
    assert find(LIB, "the lost room") == ["lostroom"]
    assert find(LIB, "lost room") == ["lostroom"]
    assert find(LIB, "wire") == ["wire"]
    assert find(LIB, "girls") == ["girls"]
    assert find(LIB, "lost") == []
    assert find(LIB, "interstellar") == []


def test_numbers_and_filler():
    assert find(LIB, "rocky two") == ["rocky2"]
    assert find(LIB, "play the wire") == ["wire"]
    assert find(LIB, "blade runner 2049") == ["br2049"]


def test_year_disambiguation():
    assert sorted(find(LIB, "dune")) == ["dune21", "dune84"]
    assert find(LIB, "dune 2021") == ["dune21"]
    assert find(LIB, "dune from 1984") == ["dune84"]
    assert find(LIB, "dune 1999") == []
