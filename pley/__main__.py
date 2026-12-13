"""pley: say a title, your Apple TV plays it from your Plex library.

    python -m pley            run the HTTP server (default)
    python -m pley pair       pair with the Apple TV (PIN shown on the TV)
    python -m pley check      test the Apple TV connection
    python -m pley play "the office" play from the command line and wait for the result
    python -m pley play "youtube"    open an Apple TV app by its name
    python -m pley match "the office" show what would play, without touching the TV
"""
import asyncio
import logging
import logging.handlers
import os
import sys

from .config import Config


def setup_logging(cfg):
    from .server import MemoryLog

    fmt = logging.Formatter("%(asctime)s %(levelname)s %(name)s: %(message)s", "%Y-%m-%d %H:%M:%S")
    root = logging.getLogger()
    root.setLevel(cfg.log_level)
    handlers = [logging.StreamHandler(sys.stdout), MemoryLog()]
    try:
        log_dir = os.path.join(cfg.config_dir, "logs")
        os.makedirs(log_dir, exist_ok=True)
        # A new file every midnight (pley.log.2026-12-13); files older than the retention go away.
        handlers.append(logging.handlers.TimedRotatingFileHandler(
            os.path.join(log_dir, "pley.log"), when="midnight",
            backupCount=cfg.log_retention_days, encoding="utf-8"))
    except OSError as e:
        print(f"pley: not writing a log file ({e})", file=sys.stderr)
    for handler in handlers:
        handler.setFormatter(fmt)
        root.addHandler(handler)
    for noisy in ("aiohttp.access", "urllib3", "pyatv"):
        logging.getLogger(noisy).setLevel(logging.WARNING if cfg.log_level != "DEBUG" else logging.DEBUG)


async def serve(cfg):
    from aiohttp import web

    from .library import Library
    from .server import App

    library = await asyncio.to_thread(Library, cfg)
    await asyncio.to_thread(library.refresh)
    from . import appletv
    log = logging.getLogger("pley")
    paired = True
    try:
        state = await appletv.check(cfg)
        log.info("Apple TV at %s reachable and paired (power %s)", cfg.apple_tv_host, state)
    except appletv.NotPaired as e:
        paired = False
        log.error("%s", e)
    except Exception as e:
        log.warning("Apple TV check failed: %s: %s", type(e).__name__, e)
    app = App(cfg, library, paired)
    if paired:
        await app.load_apps()
    runner = web.AppRunner(app.build())
    await runner.setup()
    await web.TCPSite(runner, "0.0.0.0", cfg.port).start()
    logging.getLogger("pley").info("Listening on port %d", cfg.port)
    await asyncio.Event().wait()


async def cli_play(cfg, prompt, touch_tv):
    from . import appletv, matcher
    from .library import Library
    from .server import resolve

    library = await asyncio.to_thread(Library, cfg)
    await asyncio.to_thread(library.refresh)
    async def find_app(text):
        try:
            return matcher.find_app(await appletv.installed_apps(cfg), text)
        except Exception as e:
            print(f"Could not list the Apple TV's apps: {appletv.describe(e)}", file=sys.stderr)
            return None

    ok, message, target = await resolve(library, prompt, find_app)
    if ok and touch_tv:
        if target.kind == "app":
            if not await appletv.open_app(cfg, library, target.id):
                ok, message = False, "I couldn't open it on the TV."
        elif not await appletv.play(cfg, library, target.id):
            ok, message = False, "I opened it on the TV but couldn't confirm it started playing."
    print(message if touch_tv or not ok else f"{message} ({target.kind} {target.id}, TV not touched)")
    return 0 if ok else 1


def main():
    args = sys.argv[1:]
    cmd = args[0] if args else "serve"
    if cmd in ("-h", "--help", "help"):
        print(__doc__)
        return 0
    cfg = Config(need_plex=cmd not in ("pair", "check"))
    setup_logging(cfg)
    if cmd == "serve":
        asyncio.run(serve(cfg))
    elif cmd == "pair":
        from . import appletv
        asyncio.run(appletv.pair(cfg))
    elif cmd == "check":
        from . import appletv
        try:
            print(f"Apple TV reachable and paired, power {asyncio.run(appletv.check(cfg))}")
        except appletv.NotPaired as e:
            print(e)
            return 1
    elif cmd in ("play", "match") and len(args) == 2:
        return asyncio.run(cli_play(cfg, args[1], touch_tv=cmd == "play"))
    else:
        print(__doc__)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
