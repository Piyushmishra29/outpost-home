# Outpost

A small, private dashboard for the smart home you already have. Lights, plugs, fans, AC, curtains, speakers and sensors in one place, on your own machine, on your own network.

![The Home screen with sample devices](docs/home.png)

- **Finds your devices.** Scans your network, shows what it sees, and adds it with a few taps.
- **Works with almost any brand.** Outpost sits on top of [Home Assistant](https://www.home-assistant.io), which speaks to Tapo, Tuya, Hue, WiZ, Shelly, Matter and hundreds more.
- **Runs on old machines.** It needs Python 3.7 and nothing else. An old laptop or a Raspberry Pi is plenty.
- **Stays private.** No account, no cloud, no tracking.

## Try it first

No devices needed. This opens a pretend house:

```sh
git clone https://github.com/Piyushmishra29/outpost-home.git
cd outpost-home
python3 -m outpost demo --open
```

## Set it up

**The easy way: let Claude do it.** Open this folder in [Claude Code](https://claude.com/claude-code) and say:

> Set up Outpost for my house.

It reads [SESSION_HANDOFF.md](SESSION_HANDOFF.md), asks what you have, and walks you through the rest.

**By hand:**

1. Install it.
   - Linux, Raspberry Pi or Mac: `./install.sh`
   - Windows: double-click `start-windows.bat`
   - NAS or Docker on Linux: `docker compose up -d`
2. Open the address it prints and choose a password.
3. Press **Connect** and sign in to Home Assistant. Don't have it? [Install it first](docs/home-assistant.md).
4. Go to **Add** and press **Scan my network**.

## If something's wrong

```sh
python3 -m outpost doctor
```

It checks everything and says what to fix. The output has no addresses, names or keys in it, so it's safe to send to someone. More help: [Troubleshooting](docs/troubleshooting.md).

## Keep it safe

- Your password, sign-in and history live in `~/.outpost`, not in this folder.
- Don't open Outpost's port on your router. To use it away from home, use a private network such as [Tailscale](https://tailscale.com).
- Everyone with the password can control everything Outpost shows. Locks are shown but can't be opened from here.

## More

[Installing Home Assistant](docs/home-assistant.md) · [Tips for each brand](docs/devices.md) · [Troubleshooting](docs/troubleshooting.md) · [How it works](docs/how-it-works.md)

MIT licensed. The Geologica typeface is under the [Open Font License](outpost/static/Geologica-OFL.txt).
