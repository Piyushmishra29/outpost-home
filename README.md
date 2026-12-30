# Outpost

**Every light, plug, fan and sensor in your home, on one private page that runs on your own machine.**

![Switching lights, dimming, changing the AC, then the Remote and Energy screens](docs/media/tour.gif)

<sub>Every picture here shows a pretend house. You can open the same one in a minute: see [Try it first](#try-it-first).</sub>

**Contents:** [What it is](#what-is-outpost) · [Why it matters](#why-this-matters) · [Try it](#try-it-first) · [Set it up](#set-it-up) · [The screens](#the-screens) · [Adding devices](#how-adding-a-device-works) · [How it works](#how-it-works) · [The database](#how-the-database-works) · [Privacy and safety](#privacy-and-safety) · [Fixing problems](#if-somethings-wrong) · [Questions](#questions)

## What is Outpost?

Outpost is a web page for your smart home. You open it on your phone, tablet or laptop, and everyone at home can use it.

It sits on top of [Home Assistant](https://www.home-assistant.io), the free software that knows how to talk to almost every brand of smart device. Home Assistant does the talking. Outpost gives you a simple page, finds your devices, and helps you add them.

```mermaid
flowchart LR
    phone["Your phone<br/>or laptop"] -->|"home Wi-Fi"| outpost["Outpost<br/>port 8686"]
    outpost --> ha["Home Assistant<br/>port 8123"]
    ha --> tapo["Tapo plugs"]
    ha --> hue["Hue lights"]
    ha --> tuya["Tuya devices"]
    ha --> more["Sensors, AC,<br/>speakers and more"]
```

| You get | What that means |
|---|---|
| **One page for every brand** | No more jumping between the Tapo, Hue and Smart Life apps |
| **A scanner** | Shows the smart gear on your network, with a button to add it |
| **A big-button remote** | Large tiles that are easy to hit in the dark |
| **An energy meter** | What's using power now, today's total, and the cost |
| **Very low needs** | Python 3.7 and nothing else, so an old laptop is plenty |
| **A guide for your AI** | Claude Code can set the whole thing up with you |

## Why this matters

**Your home shouldn't need five apps.** Each brand wants its own app and account. Guests and family end up unable to turn on a lamp.

**It should stay yours.** Outpost has no account, no cloud and no tracking. Your password, history and settings are files on your own machine. Some brands still use their own cloud to reach their devices; Outpost doesn't add another.

**You can't cut a bill you can't see.** If your plugs measure power, Outpost shows which ones cost you money.

**Old computers still have a job.** That laptop in the cupboard can run this.

**You can read all of it.** It's a small amount of plain code with no hidden packages. You, or your AI, can check exactly what it does.

## Try it first

No smart devices needed. This opens a pretend house where nothing is real and nothing is saved.

```sh
git clone https://github.com/Piyushmishra29/outpost-home.git
cd outpost-home
python3 -m outpost demo --open
```

On Windows, use `py -3` instead of `python3`.

## Set it up

![Choosing a password, finding Home Assistant, signing in, and seeing the devices](docs/media/setup.gif)

### The easy way: ask Claude

Open this folder in [Claude Code](https://claude.com/claude-code) and say:

> Set up Outpost for my house.

It reads [SESSION_HANDOFF.md](SESSION_HANDOFF.md), asks what machine and devices you have, and takes you through it one step at a time. It writes down where you stopped, so you can carry on another day. It never asks for your passwords; you type those into the pages yourself.

### By hand

**1. Pick where things run.** Outpost runs on nearly anything. Home Assistant needs a 64-bit machine that stays on, with about 2 GB of memory. They can be the same machine.

```mermaid
flowchart TD
    start{"Do you already have<br/>Home Assistant?"}
    start -->|Yes| any["Install Outpost on<br/>any machine at home"]
    start -->|No| what{"What can stay<br/>on all day?"}
    what -->|"Raspberry Pi 4 or 5,<br/>or a Linux PC"| both["Run both on it<br/>./install.sh --with-home-assistant"]
    what -->|"Only a Mac or<br/>Windows PC"| vm["Home Assistant in a<br/>virtual machine,<br/>Outpost beside it"]
    what -->|"Only a very old or<br/>32-bit machine"| old["Outpost on that one,<br/>Home Assistant on another"]
```

**2. Install Outpost.**

| Your machine | Do this |
|---|---|
| Linux or Raspberry Pi | `./install.sh` |
| The same, with Home Assistant too | `./install.sh --with-home-assistant` (needs [Docker Engine](https://docs.docker.com/engine/install/)) |
| Mac | `./install.sh` |
| Windows | Double-click `start-windows.bat` |
| NAS or home server with Docker on Linux | `docker compose up -d` |

On Linux and Mac it then starts by itself whenever the machine does.

**3. Choose a password.** Open the address the installer prints. The setup code is already filled in, and it works only once, so nobody else on your Wi-Fi can claim your page first.

**4. Connect Home Assistant.** Outpost looks for it. Press **Connect**, sign in on Home Assistant's own page with an administrator account, and you come straight back.

| Choose a password | Connect Home Assistant |
|---|---|
| ![The first page asks for the setup code, a name and a password](docs/media/setup-password.png) | ![Outpost has found Home Assistant and shows a Connect button](docs/media/setup-connect.png) |

**5. Add your devices.** Open **Add** and press **Scan my network**. Some brands need one setting changed first: see [tips for each brand](docs/devices.md).

**6. Put it on your phone.** Open the "On your phone" address, sign in, and use your browser's *Add to Home Screen*.

Don't have Home Assistant yet? [Install it first](docs/home-assistant.md).

## The screens

### Home

Everything, sorted by room. Switch, dim, change the AC, open the curtains. Lit names are on. Anything that has stopped answering is dimmed and says so.

![Home, with devices grouped by room](docs/media/home.png)

Tap a device's name to change its room or warmth, hide it, or make Outpost **ask before switching it**. Use that for a fridge or router.

![A device's own panel, with warmth, room and safety options](docs/media/device.png)

### Remote

Big tiles for quick taps, plus **All lights off**.

![Remote, with large tiles](docs/media/remote.png)

### Energy

What's drawing power now, today's total, the last 24 hours, and each device's share. Add your electricity price in Settings to see the cost.

![Energy, with the current total, a day of bars and a list of devices](docs/media/energy.png)

It counts only devices that measure power, so it isn't your whole house unless your main meter is connected. If one meter already includes another, untick one so nothing is counted twice.

### Add

What Home Assistant found, what the scan sees, and a search across every brand.

![Add, with found devices, scan results and brands](docs/media/add.png)

### On a phone

| Home | Remote | Energy | In use |
|---|---|---|---|
| ![Home on a phone](docs/media/phone-home.png) | ![Remote on a phone](docs/media/phone-remote.png) | ![Energy on a phone](docs/media/phone-energy.png) | ![Tapping tiles, then All lights off](docs/media/phone.gif) |

## How adding a device works

![Scanning the network, adding a bulb, naming it, and seeing it on Home](docs/media/add-device.gif)

Set the device up in its maker's app first, so it's on your Wi-Fi. Then:

```mermaid
sequenceDiagram
    actor You
    participant O as Outpost
    participant N as Your network
    participant H as Home Assistant
    You->>O: Scan my network
    O->>N: Who's there?
    N-->>O: A bulb and a plug answer
    O-->>You: Here's what I found
    You->>O: Add the plug
    O->>H: Start adding it
    H-->>O: I need its sign-in
    O-->>You: Shows that as a simple form
    You->>O: Fill it in
    O->>H: Pass it on
    H-->>O: Added
    O-->>You: It's on your Home page
```

The scan recognises WiZ, Tapo and Kasa, Hue, Yeelight, LIFX, Govee, Tuya, Shelly, ESPHome, WLED, Sonos, Google Cast, Matter, HomeKit and more. It only says hello, using the same messages the brands' own apps use. It never signs in to a device by itself.

Zigbee and Bluetooth devices aren't on your Wi-Fi, so they don't show in a scan. Add those by brand.

## How it works

Outpost is one small Python program. It serves the page, checks your password, and passes your taps to Home Assistant.

```mermaid
flowchart TB
    subgraph browser["Your browser"]
        page["The page"]
    end
    subgraph machine["Your machine"]
        server["Web server<br/>checks who is asking"]
        model["Device list<br/>decides what is allowed"]
        scan["Network scanner"]
        rec["Recorder<br/>once a minute"]
        subgraph files["~/.outpost, readable only by you"]
            conf[("config.json<br/>settings")]
            sess[("sessions.json<br/>who is signed in")]
            hist[("history.db<br/>power readings")]
        end
    end
    ha["Home Assistant"]
    page <--> server
    server --> model
    server --> scan
    model <--> ha
    rec --> hist
    ha --> rec
    server <--> conf
    server <--> sess
    hist --> server
```

**When you tap a switch**, Outpost checks that you're signed in, that the device exists and is answering, and that the action is on a short fixed list. Then it asks Home Assistant to do it, and reads the device again to show its real state.

The page checks for changes every 5 seconds while it's open. There's a map of the code in [How it works](docs/how-it-works.md).

## How the database works

Outpost keeps three files in a private folder, `~/.outpost`. Only one is a database.

| File | What's in it | How long it stays |
|---|---|---|
| `config.json` | Home name, electricity price, your choices for each device, a scrambled password, the key that links Home Assistant | Until you change it |
| `sessions.json` | A fingerprint of each signed-in browser | 60 days |
| `history.db` | Power readings | 14 days |

Your devices, rooms and automations aren't copied. They stay in Home Assistant, and Outpost reads them fresh. So you can delete Outpost and lose nothing but your power history and page settings.

### The power history

`history.db` is an [SQLite](https://sqlite.org) file: a whole database in one file, with no server to look after. Python already includes it. It has a single table:

```mermaid
erDiagram
    POWER {
        INTEGER time PK "when, in seconds"
        TEXT id PK "which meter"
        REAL watts "how much power"
    }
```

A few minutes of it might look like this:

| id | time | watts |
|---|---|---|
| `sensor.fridge_power` | 10:00 | 62.0 |
| `sensor.fridge_power` | 10:01 | 61.4 |
| `sensor.desk_power` | 10:00 | 118.2 |
| `sensor.desk_power` | 10:01 | 117.9 |

```mermaid
flowchart LR
    a["Every minute:<br/>read each meter"] --> b[("Save one row<br/>per meter")]
    b --> c["Join neighbouring<br/>readings"]
    c --> d["kWh today<br/>and 24 hourly bars"]
    d --> e["× your price<br/>= cost"]
    b --> f["Once a day:<br/>delete rows older<br/>than 14 days"]
```

- **From watts to kWh.** Power is a speed; energy is the distance. Outpost takes the average of two neighbouring readings and multiplies by the time between them. A 1,000 W heater running for one hour uses 1 kWh.
- **Gaps stay gaps.** If two readings are more than 5 minutes apart, because the machine was off, that time isn't counted. A bar that was only partly recorded looks faded.
- **It stays small.** Ten meters for the full 14 days come to about 20 MB.
- **It's quick.** Rows are stored in order by meter and time, so reading a day takes a fraction of a second.

Curious? Look inside:

```sh
python3 -c "import sqlite3, os; print(*sqlite3.connect(os.path.expanduser('~/.outpost/history.db')).execute('SELECT id, count(*), round(avg(watts), 1) FROM power GROUP BY id'), sep='\n')"
```

## Privacy and safety

- **Your details never enter this folder.** They live in `~/.outpost`. A check runs before every commit and stops keys, home addresses and emails from being shared by accident.
- **Your password isn't stored.** Only a scrambled form of it is. After 8 wrong tries, there's a 5-minute wait.
- **You can cut the link at any time** from your profile in Home Assistant.
- **Locks are view-only.** Outpost shows them but can't open them. Garage doors and gates always ask first, and so does anything you mark.
- **Don't open Outpost's port on your router.** To use it away from home, use a private network such as [Tailscale](https://tailscale.com).
- **Know the limits.** Everyone with the password can control everything Outpost shows. On your home network it uses plain `http`, so only run it on a network you trust.

## If something's wrong

```sh
python3 -m outpost doctor
```

It checks everything and tells you what to fix:

```text
ok    Outpost 0.1.0, Python 3.13.1, Linux aarch64, 64-bit
ok    Settings folder is writable
ok    Settings file is private to you
ok    Outpost is running on port 8686
ok    Password chosen
FIX   Home Assistant linked
        -> Open Outpost and choose Connect

1 thing to fix.
```

There are no addresses, names or keys in it, so you can safely send it to a friend. For more, see [Troubleshooting](docs/troubleshooting.md).

| Useful command | What it does |
|---|---|
| `python3 -m outpost scan` | Lists smart devices on your network |
| `python3 -m outpost devices` | Lists your devices and their state |
| `python3 -m outpost setup-code` | Shows the address and the first-time code |
| `python3 -m outpost reset-password` | For a forgotten password. Your devices are untouched |
| `git pull && ./install.sh` | Updates Outpost |
| `./install.sh --uninstall` | Stops it and removes auto-start |

## Questions

**Do I really need Home Assistant?** Yes, for real devices. It's free, and it's what lets Outpost work with so many brands.

**I already use Home Assistant. Will this change it?** Only when you ask: adding a device or changing its room in Outpost does the same in Home Assistant.

**Does it work without internet?** Outpost does. Your devices do if their brand works locally, as WiZ, Hue, Shelly and Tapo do. Tuya needs the internet.

**Can I make automations?** Do that in Home Assistant. Its scenes and scripts then appear in Outpost as buttons.

**Can several people use it?** Yes. Share the household password.

## More to read

[Setup handoff for you or your AI](SESSION_HANDOFF.md) · [Installing Home Assistant](docs/home-assistant.md) · [Tips for each brand](docs/devices.md) · [Troubleshooting](docs/troubleshooting.md) · [How the code works](docs/how-it-works.md)

MIT licensed. The Geologica typeface is under the [Open Font License](outpost/static/Geologica-OFL.txt).
