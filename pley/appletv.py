"""Drive the Apple TV over the Companion protocol (pyatv): wake, open a Plex link, press select."""
import asyncio
import logging
import os
import time

import pyatv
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
    try:
        woke = atv.power.power_state != PowerState.On
        if woke:
            await atv.power.turn_on()
            for _ in range(30):
                if atv.power.power_state == PowerState.On:
                    break
                await asyncio.sleep(0.5)
            step(f"woke the Apple TV ({atv.power.power_state.name})")
            await asyncio.sleep(2)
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
            if await _wait_playing(library, rating_key, 10 if attempt < tries else 12):
                step("playing")
                return True
            if await asyncio.to_thread(library.apple_tv_session):
                step("something else is playing; not pressing again")
                return False
            step("nothing playing yet")
        return False
    finally:
        atv.close()


async def _wait_playing(library, rating_key, seconds):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        if await asyncio.to_thread(library.apple_tv_session, rating_key):
            return True
        await asyncio.sleep(1)
    return False


async def pair(cfg):
    """Interactive Companion pairing: a PIN appears on the TV, type it here."""
    storage = await _storage(cfg)
    loop = asyncio.get_running_loop()
    confs = await pyatv.scan(loop, hosts=[cfg.apple_tv_host], storage=storage, timeout=5)
    if not confs:
        raise SystemExit(f"Apple TV not found at {cfg.apple_tv_host}")
    conf = confs[0]
    print(f"Found {conf.name} ({conf.device_info.model_str}). Starting pairing...")
    pairing = await pyatv.pair(conf, Protocol.Companion, loop, storage=storage, name="Pley")
    try:
        await pairing.begin()
        pin = await asyncio.to_thread(input, "Enter the PIN shown on the TV: ")
        pairing.pin(int(pin.strip()))
        await pairing.finish()
        if not pairing.has_paired:
            raise SystemExit("Pairing failed. Try again.")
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
