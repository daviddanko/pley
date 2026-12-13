import asyncio

from pley.server import Target, resolve


class FakeLibrary:
    def __init__(self, session=None):
        self.session = session

    def match(self, prompt):
        return [{"title": "Twin Peaks", "year": 1990, "type": "show", "ratingKey": "10"}] \
            if prompt == "twin peaks" else []

    def target(self, item):
        return {"ratingKey": "12", "parentIndex": 2, "index": 4}, "Playing Twin Peaks, season 2 episode 4."

    def apple_tv_session(self, rating_key=None):
        return self.session


async def find_app(prompt):
    return ("YouTube", "com.google.ios.youtube") if prompt in ("youtube", "twin peaks") else None


def run(library, prompt):
    return asyncio.run(resolve(library, prompt, find_app))


def test_plays_when_tv_is_free():
    assert run(FakeLibrary(), "twin peaks") == (
        True, "Playing Twin Peaks, season 2 episode 4.", Target("plex", "12"))


def test_never_plays_over_something_else():
    busy = {"type": "episode", "title": "Pilot", "grandparentTitle": "The Office",
            "ratingKey": "99", "Player": {"address": "192.168.1.20", "state": "paused"}}
    ok, message, key = run(FakeLibrary(busy), "twin peaks")
    assert (ok, key) == (False, None)
    assert message == "The Office is already paused on the TV. Stop it first, then ask again."


def test_unknown_title():
    assert run(FakeLibrary(), "interstellar")[0] is False


def test_opens_an_app_when_no_title_matches():
    assert run(FakeLibrary(), "youtube") == (True, "Opening YouTube.", Target("app", "com.google.ios.youtube"))


def test_never_opens_an_app_over_something_playing():
    busy = {"type": "movie", "title": "Heat", "Player": {"state": "playing"}}
    assert run(FakeLibrary(busy), "youtube") == (
        False, "Heat is already playing on the TV. Stop it first, then ask again.", None)
