<h1 align="center">pley<br><br></h1>

<p align="center">
  <strong>Say a title. Your Apple TV plays it from your Plex library.</strong>
</p>

<p align="center">
  "Hey Siri, Watch" → "What?" → "The Wire" → the Apple TV (and your TV) wake up and the Plex app starts your next episode of The Wire.
</p>

<p align="center">
  pley (PLEx + PLaY) uses no LLM and no guessing: your library is the only source of truth. If it isn't sure, it plays nothing and says so.
</p>

<p align="center">
  <sub>Fully vibecoded • Not affiliated with or endorsed by Plex, Inc. or Apple</sub>
</p>

---

## How it works

```
Siri Shortcut → pley → Plex server (find the title) → Apple TV (wake, open, play)
```

1. The Shortcut sends what you said (e.g. "the lost room") to pley
2. pley looks for an **exact** title match in your Plex library (after normalizing case, punctuation, "the", numbers like "two" / "2" / "II")
3. For a show it picks your next episode (On Deck, else the first unwatched one); for a movie, the movie (Plex resumes where you left off)
4. It answers Siri right away ("Playing The Lost Room, season 1 episode 3."), then in the background:
   - wakes the Apple TV if it's off (your TV follows over HDMI-CEC)
   - opens the item in the Plex app with a deep link
   - presses select once, which starts playback
   - confirms on the Plex server that the Apple TV is really playing it, and retries once if not

### Why it works this way

Plex for Apple TV (2026.x, the new Plex experience) no longer offers *Advertise as Player*, so it can't be controlled remotely through the Plex API like other players. pley talks to the Apple TV directly instead, over Apple's Companion protocol (via [pyatv](https://pyatv.dev)), the same protocol the Remote app on your iPhone uses.

---

## Features

- **Strict matching** — "Girls" plays *Girls*, never *Gilmore Girls*; unknown titles play nothing
- **Next episode** — shows continue where you are; movies resume
- **Wakes the TV** — works from standby (~13 s to playback); ~2 s when the TV is already on
- **Never interrupts** — if something is already playing or paused on the Apple TV, pley does nothing and tells you
- **Only your Apple TV** — other players on the same Plex account are never looked at or touched
- **Same title, different year** — "Dune" in two versions? Siri asks you to say "Dune 2021"
- **Fast answer for Siri** — replies before the TV is done, so Siri doesn't time out
- **Logs** — `GET /logs` shows what happened, step by step with timings

---

## Requirements

- A Plex Media Server and your Plex token ([how to find it](https://support.plex.tv/articles/204059436-finding-an-authentication-token-x-plex-token/))
- An Apple TV with the Plex app, on the same network as pley (give it a fixed IP)
- Docker with **host networking** (pley needs to reach the Apple TV on your LAN)

Tested with: Apple TV 4K (AppleTV18,1), tvOS 27.2, Plex for Apple TV 2026.24.0, Plex Media Server 1.43.

---

## Setup

### 1. Compose file

Add pley to your `docker-compose.yml`:

```yaml
services:
  pley:
    image: daviddanko/pley:latest
    container_name: pley
    restart: unless-stopped
    network_mode: host          # needed to reach the Apple TV on your LAN
    environment:
      # --- Required ---
      - PLEX_URL=http://192.168.1.10:32400
      - PLEX_TOKEN=your_plex_token
      - APPLE_TV_HOST=192.168.1.20
      # --- Optional ---
      # - API_KEY=pick_a_secret
      # - PORT=4010
      - TZ=Europe/London
    volumes:
      - /path/to/config/pley:/config
```

With host networking pley listens on port `4010` of the host (change it with `PORT`). Put it behind your reverse proxy if you want a name like `https://pley.yourdomain.com`.

### 2. Pair with the Apple TV (once)

```bash
docker compose run --rm pley pair
```

Have the TV on.

A 4-digit PIN appears on the TV. Type it in. The pairing is saved in `/config/pyatv.conf`.
Check it any time with `docker compose run --rm pley check`.

### 3. Start it

```bash
docker compose up -d pley
```

Update later with `docker compose pull pley && docker compose up -d pley`.

Try it without touching the TV:

```bash
curl -s -X POST http://your-pley:4010/api/play \
  -H 'Content-Type: application/json' \
  -d '{"prompt": "the wire", "dry": true}'
```

---

## API

- `POST /api/play` — `{"prompt": "the wire"}` → `{"ok": true, "message": "Playing The Wire, season 5 episode 9."}`
  - `"dry": true` — only match, never touch the TV
  - `"wait": true` — answer only after playback is confirmed (can take longer than Siri waits)
  - `GET /api/play?prompt=the+wire` works too
- `GET /health` — `OK`
- `GET /logs` — recent log lines

If `API_KEY` is set, send it as the `X-Api-Key` header (or `?api_key=`) on `/api/play` and `/logs`.

---

## Environment variables

| Variable | Required | Default | Description |
|---|---|---|---|
| `PLEX_URL` | Yes | — | Your Plex server, e.g. `http://192.168.1.10:32400` |
| `PLEX_TOKEN` | Yes | — | Plex token of the account the Apple TV is signed in to |
| `APPLE_TV_HOST` | Yes | — | IP address of the Apple TV |
| `API_KEY` | No | — | Require this key on the API |
| `PORT` | No | `4010` | Port the server listens on |
| `SELECT_DELAY` | No | `2` | Seconds between opening the item and pressing select |
| `WAKE_DELAY` | No | `3` | Extra seconds when the Apple TV was just woken |
| `LIBRARY_REFRESH_MINUTES` | No | `15` | How often the title index is reloaded (it also reloads when a title isn't found) |
| `LOG_LEVEL` | No | `info` | `debug` for more detail |
| `TZ` | No | `UTC` | Timezone for logs |

---

## iOS Shortcut

Siri can't take a title inside a custom Shortcut's name, so the Shortcut asks for it. Name the Shortcut **Watch** and build it in the Shortcuts app:

```
Ask for Text  "What?"
Get Contents of URL  http://your-pley:4010/api/play
    Method: POST
    Headers: Content-Type = application/json
             X-Api-Key    = your API key        ← only if you set API_KEY
    Request Body: JSON
        prompt  (Text)  = Provided Input
Get Value for "message" in Contents of URL
Speak Dictionary Value
```

Then: "Hey Siri, Watch" → "What?" → "The Lost Room".

Tips:
- **Provided Input** and **Contents of URL** are inserted from the variable bar above the keyboard, not typed.
- Siri gives up waiting after about 11 seconds; pley answers before it starts on the TV, so that's never a problem.
- Say the year when you have two titles with the same name: "Dune 2021".

---

## Prompt examples

- The Wire *(next episode)*
- The Lost Room
- Dune 2021
- Rocky two *(matches "Rocky II")*
- Play Blade Runner 2049

---

## Troubleshooting

- **"Apple TV not found"** — check `APPLE_TV_HOST` and that the container uses `network_mode: host`.
- **Pairing errors** — remove `/config/pyatv.conf` and run `pair` again. pley pins `srptools` 1.x because 2.x breaks pyatv pairing.
- **Opens the item but doesn't play** — see `/logs`. If the Plex app was fully closed it can need longer to start; raise `SELECT_DELAY` / `WAKE_DELAY` a little.
- **"… is already playing on the TV"** — by design: stop what's playing first.

---

## Building it yourself

```bash
git clone https://github.com/daviddanko/pley.git && cd pley
docker build -t pley:latest .
```

Run the tests with `pip install -r requirements.txt pytest && pytest`.
