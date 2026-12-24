"""The Plex library: a cached title index plus live lookups for what to play.

Items are plain dicts as Plex's JSON API returns them (title, year, type, ratingKey, ...).
"""
import logging
import threading
import time

from . import matcher
from .plex import Plex

log = logging.getLogger("pley.library")


class Library:
    def __init__(self, cfg):
        self.cfg = cfg
        self.plex = Plex(cfg.plex_url, cfg.plex_token)
        info = self.plex.server_info()
        self.machine_id = info["machineIdentifier"]
        self._entries = []
        self._loaded_at = 0.0
        self._lock = threading.Lock()
        log.info("Connected to Plex server %r (%s)", info.get("friendlyName"), info.get("version"))

    def refresh(self):
        entries = []
        for section in self.plex.sections():
            if section.get("type") not in ("movie", "show"):
                continue
            for item in self.plex.section_items(section["key"]):
                entries.append((item.get("title", ""), item.get("year"), item["ratingKey"]))
        with self._lock:
            self._entries = entries
            self._loaded_at = time.time()
        log.info("Library index: %d movies and shows", len(entries))

    def _stale(self, seconds):
        return time.time() - self._loaded_at > seconds

    def match(self, prompt):
        """List of matching library items (movies/shows). Refreshes the index when needed."""
        if self._stale(self.cfg.library_refresh * 60):
            self.refresh()
        hits = matcher.find(self._entries, prompt)
        # A real title wins, so a movie called "The Last Movie" can still be asked for.
        kind = None if hits else matcher.latest_kind(prompt)
        if kind:
            item = self.latest(kind)
            return [item] if item else []
        if not hits and self._stale(60):
            # Maybe it was added since the last refresh.
            self.refresh()
            hits = matcher.find(self._entries, prompt)
        return [item for item in map(self.plex.item, hits) if item]

    def latest(self, kind):
        """The last added movie, or the show that last got a new episode. None if there is none."""
        item_type = 1 if kind == "movie" else 4
        found = [self.plex.last_added(s["key"], item_type)
                 for s in self.plex.sections() if s.get("type") == kind]
        newest = max(filter(None, found), key=lambda i: i.get("addedAt") or 0, default=None)
        if newest is None:
            return None
        return self.plex.item(newest["ratingKey" if kind == "movie" else "grandparentRatingKey"])

    def target(self, item):
        """(thing to open, spoken reply). thing is None when there is nothing to play."""
        title = item["title"]
        if item["type"] == "movie":
            return item, (f"Resuming {title}." if item.get("viewOffset") else f"Playing {title}.")
        ep = self.plex.on_deck(item["ratingKey"]) or self.plex.first_unwatched(item["ratingKey"])
        if ep is None:
            return None, f"You've watched all of {title}."
        return ep, f"Playing {title}, season {ep.get('parentIndex')} episode {ep.get('index')}."

    def apple_tv_session(self, rating_key=None):
        """This Apple TV's current Plex session (optionally only for one item), or None.

        Matched by the player's IP address, so other players on the same Plex account
        (another Apple TV, a phone, a friend's TV) are never looked at.
        """
        for s in self.plex.sessions():
            if (s.get("Player") or {}).get("address") == self.cfg.apple_tv_host:
                if rating_key is None or str(s.get("ratingKey")) == str(rating_key):
                    return s
        return None
