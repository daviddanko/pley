import time
from types import SimpleNamespace

from pley.library import Library

ITEMS = {"1": {"ratingKey": "1", "title": "Old", "addedAt": 10},
         "2": {"ratingKey": "2", "title": "New", "addedAt": 20},
         "9": {"ratingKey": "9", "title": "Some Show", "addedAt": 5}}
EPISODE = {"ratingKey": "91", "grandparentRatingKey": "9", "addedAt": 30}


class FakePlex:
    def __init__(self, last):
        self.last = last

    def sections(self):
        return [{"key": "a", "type": "movie"}, {"key": "b", "type": "movie"}, {"key": "c", "type": "show"}]

    def last_added(self, section_key, item_type):
        return self.last.get((section_key, item_type))

    def item(self, rating_key):
        return ITEMS.get(rating_key)


def library(last, entries=()):
    lib = Library.__new__(Library)
    lib.cfg = SimpleNamespace(library_refresh=15)
    lib.plex = FakePlex(last)
    lib._entries, lib._loaded_at = list(entries), time.time()
    return lib


LAST = {("a", 1): ITEMS["1"], ("b", 1): ITEMS["2"], ("c", 4): EPISODE}


def test_latest_across_libraries():
    assert library(LAST).match("the latest movie") == [ITEMS["2"]]
    assert library(LAST).match("last show") == [ITEMS["9"]]


def test_latest_with_nothing_added():
    assert library({}).match("latest movie") == []


def test_a_real_title_wins():
    assert library(LAST, [("The Last Movie", 1971, "1")]).match("the last movie") == [ITEMS["1"]]
