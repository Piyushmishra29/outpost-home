# How it works

One Python process serves one web page. There is nothing to build and nothing to install beyond Python 3.7.

| File | Job |
|---|---|
| `outpost/__main__.py` | Command line and `doctor` |
| `outpost/server.py` | Web server, sign-in checks, every `/api/` address |
| `outpost/ha.py` | All conversation with Home Assistant, including adding devices |
| `outpost/ws.py` | Small WebSocket client |
| `outpost/model.py` | Turns Home Assistant entities into devices, and decides what may be controlled |
| `outpost/scan.py` | Finds devices on the network |
| `outpost/history.py` | Power readings, one a minute, kept 14 days in SQLite |
| `outpost/store.py`, `auth.py` | Settings, password, sessions |
| `outpost/demo.py` | The pretend house |
| `outpost/static/` | The page |

## Worth knowing

- **Signing in to Home Assistant** uses its normal sign-in page (OAuth). Outpost keeps a refresh token in `~/.outpost/config.json`, readable only by you. Remove access any time from your Home Assistant profile.
- **Control is a fixed list.** `ACTIONS` in `model.py` is everything Outpost can do. Locks are left out on purpose.
- **Adding devices** passes Home Assistant's own questions through to the page. If a question is a kind the page can't show, it links to Home Assistant.
- **Scanning** sends the same "who's there?" messages the brands' own apps use. It never signs in to devices. If Home Assistant doesn't announce itself, Outpost checks port 8123 on nearby addresses.
- **Other websites can't control your home.** Changes need a header they can't send and a cookie they can't use.
- **Traffic on your home network isn't encrypted** (plain `http`). For https, put it behind Tailscale Serve or a reverse proxy that sets `X-Forwarded-Proto`.

## Adding a brand to the scan

Add a line to `SERVICES` in `scan.py` if it announces itself over mDNS, or a small `scan_` function if it has its own hello message. The handler is the last part of its page address on home-assistant.io/integrations.

## Checks

`python3 -m unittest discover -s tests` and `python3 scripts/check_private.py`. Both run on GitHub for every push, on Linux, Mac and Windows.
