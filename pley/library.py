"""The Plex library: a cached title index plus live lookups for what to play."""
import logging
import threading
import time

from plexapi.server import PlexServer

from . import matcher

log = logging.getLogger("pley.library")


class Library:
    def __init__(self, cfg):
        self.cfg = cfg
        self.server = PlexServer(cfg.plex_url, cfg.plex_token, timeout=15)
        self.machine_id = self.server.machineIdentifier
        self._entries = []
        self._loaded_at = 0.0
        self._lock = threading.Lock()
        log.info("Connected to Plex server %r (%s)", self.server.friendlyName, self.server.version)

    def refresh(self):
        entries = []
        for section in self.server.library.sections():
            if section.type not in ("movie", "show"):
                continue
            for item in section.all():
                entries.append((item.title, item.year, (item.ratingKey, item.type)))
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
        if not hits and self._stale(60):
            # Maybe it was added since the last refresh.
            self.refresh()
            hits = matcher.find(self._entries, prompt)
        return [self.server.fetchItem(key) for key, _type in hits]

    def target(self, item):
        """(thing to open, spoken reply). thing is None when there is nothing to play."""
        if item.type == "movie":
            if item.viewOffset:
                return item, f"Resuming {item.title}."
            return item, f"Playing {item.title}."
        ep = item.onDeck() or next(iter(item.unwatched()), None)
        if ep is None:
            return None, f"You've watched all of {item.title}."
        return ep, f"Playing {item.title}, season {ep.seasonNumber} episode {ep.episodeNumber}."

    def apple_tv_session(self, rating_key=None):
        """This Apple TV's current Plex session (optionally only for one item), or None.

        Matched by the player's IP address, so other players on the same Plex account
        (another Apple TV, a phone, a friend's TV) are never looked at.
        """
        for s in self.server.sessions():
            if s.player.address == self.cfg.apple_tv_host:
                if rating_key is None or str(s.ratingKey) == str(rating_key):
                    return s
        return None
