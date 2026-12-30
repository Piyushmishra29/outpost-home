# Session handoff: set up Outpost in someone's home

You are probably an AI assistant (Claude Code or similar) that has just been opened in this folder. The person with you wants this running in **their** house. They may not be technical. This page is everything you need. People can follow it too.

**Done means:** they open Outpost on their phone, see their real devices in the right rooms, and switch a light on.

## The picture

```
phone or laptop  ->  Outpost (this repo, port 8686)  ->  Home Assistant (port 8123)  ->  lights, plugs, AC...
```

Home Assistant talks to the devices. Outpost is the simple face on top, and helps add devices. They can be on the same machine or on two different ones.

## Rules

1. **Never put anything private in this folder.** No passwords, tokens, addresses or names of people. Notes about this house go in `~/.outpost/NOTES.md`. A commit hook blocks most slips; don't bypass it.
2. **Never ask for a password or token in chat.** They type those into Outpost or Home Assistant themselves.
3. **Ask before you install software, use sudo, or change their router.** Say what it does in one sentence.
4. **Don't switch real devices to test** without asking. A plug may be running a fridge, a router or medical equipment.
5. **Never open a port on the router.** For use away from home, suggest Tailscale.
6. Go one step at a time, in plain words. Check each step worked before starting the next.

## Step 0: is this a fresh start?

```sh
cat ~/.outpost/NOTES.md        # what an earlier session did, if anything
python3 -m outpost doctor      # what works and what doesn't
```

On Windows, use `py -3` wherever this page says `python3`, and `%USERPROFILE%\.outpost` for `~/.outpost`.

**Nothing set up yet?** (No notes, and `doctor` says no password is chosen.) Ignore its fixes for now and go to Step 1.

**Already set up?** `doctor` is the source of truth. Fix the first `FIX` line, run it again, repeat. If everything is `ok`, ask what they'd like to change.

**Two traps:**

- `python3 -m outpost` on its own runs until it's stopped, so it will block your session. Use `./install.sh`, which returns.
- **With Docker**, settings live inside the container. Put `docker compose exec outpost` in front of every command: `docker compose exec outpost python -m outpost doctor`. Without that you're checking the wrong place.

## Step 1: ask these four things

1. Which machine should this run on, and can it stay on all day?
2. Do you already use Home Assistant?
3. Which brands of smart devices do you have, and are they already working in their own apps?
4. Are your phone, this machine and the devices all on the same Wi-Fi? (Not a guest network.)

Then pick a row:

| Their machine | Outpost | Home Assistant |
|---|---|---|
| Raspberry Pi 4 or 5 | `./install.sh` | Same Pi. `./install.sh --with-home-assistant`, or Home Assistant OS on its own Pi for the least upkeep. Needs Docker Engine first |
| Linux PC, 64-bit, 2 GB RAM or more | `./install.sh` | Same PC: `./install.sh --with-home-assistant`. Needs Docker Engine first |
| NAS or home server with Docker on Linux | `docker compose up -d` | `docker compose --profile homeassistant up -d` |
| Mac | `./install.sh` | On another machine, or a virtual machine. Docker Desktop is not supported by Home Assistant |
| Windows PC | Ask **them** to double-click `start-windows.bat`. Don't run it yourself; it never returns | On another machine, or a virtual machine. Same reason |
| Very old or 32-bit machine, Raspberry Pi Zero or 1 | `./install.sh` | Must be on another, 64-bit machine |

**Is it the machine you're running on?** Often not: Claude Code can't run on a 32-bit or very small machine. If it's another one, every command from here on happens **there**:

- If they can SSH to it, use `ssh USER@MACHINE` and run commands that way. They type any password themselves.
- If not, give them one command at a time to type on it, and ask what it printed.
- Get this folder onto it with `git clone`, or copy it across with a USB stick or `scp`.

Check that machine with `uname -sm` and `python3 -c "import struct; print(struct.calcsize('P')*8)"`.

If they only have a Mac or Windows PC, tell them plainly: a small always-on machine makes this much better. Until then, `python3 -m outpost demo --open` shows what they'd get.

## Step 2: Home Assistant

Skip this if they have it. Check with `python3 -m outpost find-ha`.

Otherwise follow [docs/home-assistant.md](docs/home-assistant.md). **They** create the account at `http://<that machine>:8123`.

Docker may ask them to sign out and in again after installing it, which can end your session. Write `~/.outpost/NOTES.md` (Step 7) before that.

## Step 3: Outpost

Run the command from the table. It prints an address and a one-time setup code. They open the address, choose a password, press **Connect**, and sign in to Home Assistant on its own page. **It must be an administrator account.** The first one made in Home Assistant always is.

- Lost the code: `python3 -m outpost setup-code`
- No browser on hand: they create a long-lived token in Home Assistant (Profile, then Security) and run `python3 -m outpost connect http://ADDRESS:8123` themselves. It asks for the token without showing it.

**Check:** `doctor` says `Signed in to Home Assistant`.

## Step 4: add their devices

Each device must already work in its maker's app. Then, in Outpost, open **Add**:

1. **Found by Home Assistant:** press Add on anything listed. Start here.
2. **Scan my network:** shows gear that answers. Press Add beside it.
3. **Add by brand:** for anything left. Search the brand name.

You can run the same scan with `python3 -m outpost scan`.

Read [docs/devices.md](docs/devices.md) for their brands **before** adding them. Tapo, Tuya and WiZ each have one setting that catches people out.

**Check:** `python3 -m outpost devices` lists what they expect. Go through their list from Step 1 and account for every device.

## Step 5: make it theirs

- Put each device in a room: Home, tap the device's name, choose a room.
- Turn on **Ask before switching it** for fridges, routers, heaters and anything that must stay on.
- Hide what they don't care about.
- Settings: name the home and add their electricity price.
- Energy: if they have a whole-house meter, untick the plugs it already includes.

## Step 6: their phone

Open the "On your phone" address, sign in, then add it to the home screen. If the page doesn't load, see [Troubleshooting](docs/troubleshooting.md).

Ask the router to always give this machine the same address (often called a DHCP reservation), so the phone shortcut keeps working. They do this in the router's app; guide them.

**Now ask them to switch on a light.** If it works, you're done.

## Step 7: leave a note for next time

Write `~/.outpost/NOTES.md`, never a file in this folder:

```markdown
# Our house
Updated: DATE
Machine: what Outpost runs on, how it starts
Home Assistant: where it runs, how it was installed
Devices: brands added, what's still missing and why
Careful with: plugs that must stay on
Next: anything unfinished
```

No passwords or tokens, even there.

## Commands

| Command | What it does |
|---|---|
| `python3 -m outpost doctor` | Check everything. Safe to share |
| `python3 -m outpost scan` | List smart devices on the network |
| `python3 -m outpost find-ha` | Look for Home Assistant |
| `python3 -m outpost devices` | List devices and their state. Has room names, so don't share it |
| `python3 -m outpost setup-code` | Show the address and first-time code |
| `python3 -m outpost reset-password` | Start the password step again. Devices are untouched |
| `python3 -m outpost port 8690` | Use another port. Run `./install.sh` afterwards |
| `python3 -m outpost demo --open` | A pretend house to play with |
| `./install.sh` | Install or restart. Run it after every `git pull` |
| `./install.sh --uninstall` | Stop it and remove auto-start |

Logs: `journalctl --user -u outpost` on Linux, `~/.outpost/outpost.log` on a Mac, `docker compose logs outpost` with Docker.

## Changing the code

Read [docs/how-it-works.md](docs/how-it-works.md). Try changes with `python3 -m outpost demo --port 8690`, and run `python3 -m unittest discover -s tests` before you finish. Keep it free of extra packages, so it still runs on old machines.
