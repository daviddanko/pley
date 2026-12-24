"""Minimal Plex Media Server client: the few JSON endpoints pley needs, standard library only."""
import json
import urllib.parse
import urllib.request


class PlexError(RuntimeError):
    pass


class Plex:
    def __init__(self, url, token, timeout=15):
        self.url = url.rstrip("/")
        self.token = token
        self.timeout = timeout

    def get(self, path, **params):
        """The MediaContainer of a Plex API response."""
        query = urllib.parse.urlencode(params)
        req = urllib.request.Request(
            f"{self.url}{path}" + (f"?{query}" if query else ""),
            headers={"Accept": "application/json", "X-Plex-Token": self.token,
                     "X-Plex-Product": "pley", "X-Plex-Client-Identifier": "pley"})
        try:
            with urllib.request.urlopen(req, timeout=self.timeout) as resp:
                return json.load(resp).get("MediaContainer", {})
        except urllib.error.HTTPError as e:
            raise PlexError(f"Plex {path} -> HTTP {e.code}") from None
        except (urllib.error.URLError, TimeoutError) as e:
            raise PlexError(f"Plex unreachable at {self.url}: {e}") from None

    @staticmethod
    def items(container, key="Metadata"):
        value = container.get(key) or []
        return value if isinstance(value, list) else [value]

    def server_info(self):
        return self.get("/")

    def sections(self):
        return self.items(self.get("/library/sections"), "Directory")

    def section_items(self, section_key):
        return self.items(self.get(f"/library/sections/{section_key}/all"))

    def last_added(self, section_key, item_type):
        """The section's most recently added item of a Plex type (1 = movie, 4 = episode), or None."""
        found = self.items(self.get(f"/library/sections/{section_key}/all", **{
            "type": item_type, "sort": "addedAt:desc",
            "X-Plex-Container-Start": 0, "X-Plex-Container-Size": 1}))
        return found[0] if found else None

    def item(self, rating_key):
        found = self.items(self.get(f"/library/metadata/{rating_key}"))
        return found[0] if found else None

    def on_deck(self, show_key):
        """The show's next episode as Plex's On Deck sees it, or None."""
        found = self.items(self.get(f"/library/metadata/{show_key}", includeOnDeck=1))
        if not found:
            return None
        on_deck = self.items(found[0].get("OnDeck") or {})
        return on_deck[0] if on_deck else None

    def first_unwatched(self, show_key):
        found = self.items(self.get(f"/library/metadata/{show_key}/allLeaves", unwatched=1))
        return found[0] if found else None

    def sessions(self):
        return self.items(self.get("/status/sessions"))
