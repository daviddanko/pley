"""pley: say a title, your Apple TV plays it from your Plex library.

    python -m pley            run the HTTP server (default)
    python -m pley pair       pair with the Apple TV (PIN shown on the TV)
    python -m pley check      test the Apple TV connection
    python -m pley play "the office" play from the command line and wait for the result
    python -m pley match "the office" show what would play, without touching the TV
"""
import asyncio
import logging
import sys

from .config import Config


def setup_logging(cfg):
    from .server import MemoryLog

    fmt = logging.Formatter("%(asctime)s %(levelname)s %(name)s: %(message)s", "%Y-%m-%d %H:%M:%S")
    root = logging.getLogger()
    root.setLevel(cfg.log_level)
    for handler in (logging.StreamHandler(sys.stdout), MemoryLog()):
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
    try:
        from . import appletv
        state = await appletv.check(cfg)
        logging.getLogger("pley").info("Apple TV at %s reachable (power %s)", cfg.apple_tv_host, state)
    except Exception as e:
        logging.getLogger("pley").warning(
            "Apple TV check failed: %s. Did you run 'pair'? (%s)", e, type(e).__name__)
    runner = web.AppRunner(App(cfg, library).build())
    await runner.setup()
    await web.TCPSite(runner, "0.0.0.0", cfg.port).start()
    logging.getLogger("pley").info("Listening on port %d", cfg.port)
    await asyncio.Event().wait()


async def cli_play(cfg, prompt, touch_tv):
    from . import appletv
    from .library import Library
    from .server import resolve

    library = await asyncio.to_thread(Library, cfg)
    await asyncio.to_thread(library.refresh)
    ok, message, rating_key = await resolve(library, prompt)
    if ok and touch_tv:
        if not await appletv.play(cfg, library, rating_key):
            ok, message = False, "I opened it on the TV but couldn't confirm it started playing."
    print(message if touch_tv or not ok else f"{message} (ratingKey {rating_key}, TV not touched)")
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
        print(f"Apple TV reachable and paired, power {asyncio.run(appletv.check(cfg))}")
    elif cmd in ("play", "match") and len(args) == 2:
        return asyncio.run(cli_play(cfg, args[1], touch_tv=cmd == "play"))
    else:
        print(__doc__)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
