"""Settings from environment variables."""
import os
import sys


def _get(name, default=None, required=False):
    value = os.environ.get(name, "").strip()
    if not value:
        if required:
            sys.exit(f"pley: environment variable {name} is required")
        return default
    return value


class Config:
    def __init__(self, need_plex=True):
        self.plex_url = (_get("PLEX_URL", required=need_plex) or "").rstrip("/")
        self.plex_token = _get("PLEX_TOKEN", required=need_plex)
        self.apple_tv_host = _get("APPLE_TV_HOST", required=True)
        self.api_key = _get("API_KEY")
        self.port = int(_get("PORT", "4010"))
        self.config_dir = _get("CONFIG_DIR", "/config")
        self.select_delay = float(_get("SELECT_DELAY", "2"))
        self.wake_delay = float(_get("WAKE_DELAY", "3"))
        self.library_refresh = int(_get("LIBRARY_REFRESH_MINUTES", "15"))
        self.log_level = _get("LOG_LEVEL", "info").upper()
        self.log_retention_days = int(_get("LOG_RETENTION_DAYS", "30"))

    @property
    def pyatv_storage(self):
        return os.path.join(self.config_dir, "pyatv.conf")
