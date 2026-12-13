"""Drive the Apple TV over the Companion protocol (pyatv): wake, open a Plex link or an app, press select."""
import asyncio
import logging
import os
import time

import pyatv
from pyatv import exceptions
from pyatv.const import PowerState, Protocol
from pyatv.storage.file_storage import FileStorage

log = logging.getLogger("pley.appletv")
PAIR_HINT = "run: docker compose run --rm pley pair"


class NotPaired(RuntimeError):
    pass


def deep_link(machine_id, rating_key):
    # The only link format current Plex for Apple TV opens at a specific item.
    return f"plex://libraries/{machine_id}/unmatched/%2Flibrary%2Fmetadata%2F{rating_key}"


async def _storage(cfg):
    os.makedirs(cfg.config_dir, exist_ok=True)
    storage = FileStorage(cfg.pyatv_storage, asyncio.get_running_loop())
    await storage.load()
    return storage


async def _scan(cfg, storage):
    loop = asyncio.get_running_loop()
    confs = await pyatv.scan(loop, hosts=[cfg.apple_tv_host], storage=storage, timeout=5)
    if not confs:
        raise RuntimeError(f"Apple TV not found at {cfg.apple_tv_host}")
    conf = confs[0]
    service = conf.get_service(Protocol.Companion)
    if service is None or not service.credentials:
        raise NotPaired(f"pley is not paired with the Apple TV at {cfg.apple_tv_host}; {PAIR_HINT}")
    return conf


async def _connect(cfg, storage):
    conf = await _scan(cfg, storage)
    return await pyatv.connect(conf, asyncio.get_running_loop(), storage=storage)


async def is_paired(cfg):
    """True if a Companion pairing for the Apple TV is stored. Raises if it can't be reached."""
    try:
        await _scan(cfg, await _storage(cfg))
        return True
    except NotPaired:
        return False


async def play(cfg, library, rating_key, tries=2):
    """Wake the Apple TV, open the item in Plex and press select. True if Plex reports it playing.

    If nothing plays, the link and the press are sent once more: a press that lands while Plex
    is still starting can leave the page half loaded. It never presses again while any Apple TV
    session exists, because select would then pause or resume it.
    """
    storage = await _storage(cfg)
    atv = await _connect(cfg, storage)
    t0 = time.monotonic()
    step = lambda msg: log.info("[%4.1fs] %s", time.monotonic() - t0, msg)
    url = deep_link(library.machine_id, rating_key)
    saved = await asyncio.to_thread(library.plex.item, rating_key)
    saved = int((saved or {}).get("viewOffset") or 0)
    try:
        woke = await _wake(atv, step)
        if await asyncio.to_thread(library.apple_tv_session):
            # Never stop or interrupt anything: the caller checks this before answering.
            step("something is already playing on the Apple TV; doing nothing")
            return False
        for attempt in range(1, tries + 1):
            await atv.apps.launch_app(url)
            step(f"opened item {rating_key} (try {attempt})")
            delay = cfg.select_delay
            if woke and attempt == 1:
                delay += cfg.wake_delay
            if attempt > 1:
                delay += 1
            await asyncio.sleep(delay)
            await atv.remote_control.select()
            step("pressed select")
            session = await _wait_playing(library, rating_key, 10 if attempt < tries else 12)
            if session:
                at = int(session.get("viewOffset") or 0)
                step(f"playing at {clock(at)}")
                if started_over(saved, at):
                    log.warning("Started from the beginning instead of resuming at %s", clock(saved))
                return True
            if await asyncio.to_thread(library.apple_tv_session):
                step("something else is playing; not pressing again")
                return False
            step("nothing playing yet")
        return False
    finally:
        atv.close()


async def _wake(atv, step):
    """Turn the Apple TV on if it's off (the TV follows over HDMI-CEC). True if it was off."""
    if atv.power.power_state == PowerState.On:
        return False
    await atv.power.turn_on()
    for _ in range(30):
        if atv.power.power_state == PowerState.On:
            break
        await asyncio.sleep(0.5)
    step(f"woke the Apple TV ({atv.power.power_state.name})")
    await asyncio.sleep(2)
    return True


async def installed_apps(cfg):
    """[(name, bundle id)] of the apps on the Apple TV's home screen."""
    atv = await _connect(cfg, await _storage(cfg))
    try:
        return [(app.name, app.identifier) for app in await atv.apps.app_list()]
    finally:
        atv.close()


async def open_app(cfg, library, bundle_id):
    """Wake the Apple TV and open an app. False, touching nothing, if Plex is playing on it."""
    atv = await _connect(cfg, await _storage(cfg))
    t0 = time.monotonic()
    step = lambda msg: log.info("[%4.1fs] %s", time.monotonic() - t0, msg)
    try:
        await _wake(atv, step)
        if await asyncio.to_thread(library.apple_tv_session):
            step("something is already playing on the Apple TV; doing nothing")
            return False
        await atv.apps.launch_app(bundle_id)
        step(f"opened {bundle_id}")
        return True
    finally:
        atv.close()


async def _wait_playing(library, rating_key, seconds):
    """The Apple TV's Plex session for the item once it shows up, or None."""
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        session = await asyncio.to_thread(library.apple_tv_session, rating_key)
        if session:
            return session
        await asyncio.sleep(1)
    return None


def clock(ms):
    """Milliseconds as h:mm:ss."""
    s = ms // 1000
    return f"{s // 3600}:{s // 60 % 60:02d}:{s % 60:02d}"


def started_over(saved_ms, playing_ms):
    """True if there was a saved position worth resuming but playback began near the start."""
    return saved_ms > 60_000 and playing_ms < min(30_000, saved_ms - 60_000)


def describe(exc):
    """Name what actually went wrong: pyatv often wraps a timeout or socket error without a message."""
    seen = []
    while exc is not None and exc not in seen:
        seen.append(exc)
        exc = exc.__cause__ or exc.__context__
    for e in reversed(seen):
        if isinstance(e, (TimeoutError, asyncio.TimeoutError)):
            return "the Apple TV did not answer in time (timeout)"
        if isinstance(e, ConnectionRefusedError):
            return "the Apple TV refused the connection"
        if isinstance(e, OSError) and e.strerror:
            return f"network error: {e.strerror}"
    root = seen[-1] if seen else None
    return f"{type(root).__name__}: {root}" if root is not None and str(root) else type(root).__name__


async def pair(cfg):
    """Interactive Companion pairing: a PIN appears on the TV, type it here.

    Any pairing stored before is ignored and replaced once the new one succeeds: if the TV has
    forgotten pley, the old keys would make the TV silently ignore the pairing request.
    """
    storage = await _storage(cfg)
    loop = asyncio.get_running_loop()
    confs = await pyatv.scan(loop, hosts=[cfg.apple_tv_host], storage=storage, timeout=5)
    if not confs:
        raise SystemExit(
            f"No Apple TV found at {cfg.apple_tv_host}. Check APPLE_TV_HOST and that the Apple TV is on "
            "and on the same network as pley.")
    conf = confs[0]
    service = conf.get_service(Protocol.Companion)
    if service is None:
        raise SystemExit(f"{conf.name} at {cfg.apple_tv_host} doesn't offer the Companion protocol pley needs.")
    print(f"Found {conf.name} ({conf.device_info.model_str}). Starting pairing...")
    if service.credentials:
        print("Replacing the pairing saved before.")
        service.credentials = None
    pairing = await pyatv.pair(conf, Protocol.Companion, loop, storage=storage, name="Pley")
    try:
        try:
            await pairing.begin()
        except (exceptions.PairingError, exceptions.ConnectionFailedError, OSError, TimeoutError) as e:
            raise SystemExit(
                f"Pairing could not start: {describe(e)}.\n"
                "Wake the Apple TV so its home screen is showing and try again. If it still fails, on the "
                "Apple TV set Settings > AirPlay and HomeKit > Allow Access to \"Everyone on the same "
                "network\".") from None
        pin = (await asyncio.to_thread(input, "Enter the PIN shown on the TV: ")).strip()
        if not (pin.isdigit() and len(pin) == 4):
            raise SystemExit(f"\"{pin}\" isn't the 4-digit PIN from the TV. Run pair again for a new PIN.")
        pairing.pin(int(pin))
        try:
            await pairing.finish()
        except (exceptions.PairingError, exceptions.AuthenticationError) as e:
            raise SystemExit(
                f"The Apple TV rejected the PIN ({describe(e)}). It may be mistyped or expired: "
                "run pair again for a new PIN.") from None
        except (exceptions.ConnectionFailedError, OSError, TimeoutError) as e:
            raise SystemExit(f"Lost the connection to the Apple TV while pairing: {describe(e)}. "
                             "Run pair again.") from None
        if not pairing.has_paired:
            raise SystemExit("The Apple TV didn't confirm the pairing. Run pair again.")
    finally:
        await pairing.close()
    await storage.save()
    os.chmod(cfg.pyatv_storage, 0o600)
    print(f"Paired. Credentials saved to {cfg.pyatv_storage}")


async def check(cfg):
    """True if the Apple TV is reachable and paired for Companion."""
    storage = await _storage(cfg)
    atv = await _connect(cfg, storage)
    try:
        return atv.power.power_state.name
    finally:
        atv.close()
