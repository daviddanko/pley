"""HTTP API for the Siri Shortcut."""
import asyncio
import collections
import hmac
import logging

from aiohttp import web

from . import appletv

log = logging.getLogger("pley.server")
LOG_LINES = collections.deque(maxlen=1000)


class MemoryLog(logging.Handler):
    def emit(self, record):
        LOG_LINES.append(self.format(record))


def speak_list(names):
    return names[0] if len(names) == 1 else ", ".join(names[:-1]) + " or " + names[-1]


async def resolve(library, prompt):
    """Returns (ok, message, rating_key or None). Never plays over something already on."""
    prompt = (prompt or "").strip()
    if not prompt:
        return False, "Tell me what to play.", None
    hits = await asyncio.to_thread(library.match, prompt)
    if not hits:
        return False, f"I couldn't find {prompt} in your library.", None
    if len(hits) > 1:
        names = [f"{h['title']} from {h.get('year')}" for h in hits]
        return False, f"I found {speak_list(names)}. Say the title with the year.", None
    item, reply = await asyncio.to_thread(library.target, hits[0])
    if item is None:
        return False, reply, None
    busy = await asyncio.to_thread(library.apple_tv_session)
    if busy is not None:
        what = busy.get("grandparentTitle") if busy.get("type") == "episode" else busy.get("title")
        state = "paused" if (busy.get("Player") or {}).get("state") == "paused" else "playing"
        return False, f"{what} is already {state} on the TV. Stop it first, then ask again.", None
    return True, reply, item["ratingKey"]


class App:
    def __init__(self, cfg, library, paired=True):
        self.cfg = cfg
        self.library = library
        self.paired = paired
        self.lock = asyncio.Lock()
        self.tasks = set()

    def authorized(self, request):
        if not self.cfg.api_key:
            return True
        given = request.headers.get("X-Api-Key") or request.query.get("api_key") or ""
        return hmac.compare_digest(given, self.cfg.api_key)

    async def run_playback(self, rating_key, label):
        async with self.lock:
            try:
                ok = await appletv.play(self.cfg, self.library, rating_key)
            except appletv.NotPaired as e:
                self.paired = False
                log.error("%s", e)
                return False
            except Exception as e:
                log.error("Playback of %s failed: %s: %s", label, type(e).__name__, e)
                return False
            (log.info if ok else log.warning)(
                "%s: %s", label, "playing" if ok else "could not confirm playback")
            return ok

    async def handle_play(self, request):
        if not self.authorized(request):
            return web.json_response({"ok": False, "message": "Wrong API key."}, status=401)
        body = {}
        if request.method == "POST" and request.can_read_body:
            try:
                body = await request.json()
            except Exception:
                return web.json_response({"ok": False, "message": "Send JSON."}, status=400)
        prompt = body.get("prompt") or request.query.get("prompt", "")
        flag = lambda k: body.get(k) in (True, "true", "1") or request.query.get(k) in ("true", "1")
        wait, dry = flag("wait"), flag("dry")
        log.info("Prompt: %r", prompt)
        ok, message, rating_key = await resolve(self.library, prompt)
        if not ok:
            log.info("No play: %s", message)
            return web.json_response({"ok": False, "message": message})
        if not self.paired:
            try:
                self.paired = await appletv.is_paired(self.cfg)
            except Exception as e:
                log.error("Apple TV check failed: %s", e)
            if not self.paired:
                log.error("Not playing: pley is not paired with the Apple TV; %s", appletv.PAIR_HINT)
                return web.json_response(
                    {"ok": False, "message": "pley isn't paired with your Apple TV yet."})
        if dry:
            return web.json_response({"ok": True, "message": message, "dry": True, "ratingKey": rating_key})
        if wait:
            playing = await self.run_playback(rating_key, message)
            if not playing:
                message = "I opened it on the TV but couldn't confirm it started playing."
            return web.json_response({"ok": playing, "message": message})
        # Siri gives up after ~11 s and a cold start takes longer: answer now, play in background.
        task = asyncio.create_task(self.run_playback(rating_key, message))
        self.tasks.add(task)
        task.add_done_callback(self.tasks.discard)
        return web.json_response({"ok": True, "message": message})

    async def handle_health(self, request):
        return web.Response(text="OK")

    async def handle_logs(self, request):
        if not self.authorized(request):
            return web.Response(text="Wrong API key.", status=401)
        return web.Response(text="\n".join(LOG_LINES) + "\n")

    def build(self):
        app = web.Application()
        app.router.add_post("/api/play", self.handle_play)
        app.router.add_get("/api/play", self.handle_play)
        app.router.add_get("/health", self.handle_health)
        app.router.add_get("/logs", self.handle_logs)
        return app
