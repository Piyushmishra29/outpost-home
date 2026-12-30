# Installing Home Assistant

Home Assistant is free software that talks to your devices. Outpost needs one running somewhere in your home. If you already have it, skip this page.

It needs a **64-bit** machine with about **2 GB of memory** that stays on.

## Pick one

### A spare Raspberry Pi 4 or 5, or a mini PC (easiest to live with)

Home Assistant OS takes over the whole machine and looks after its own updates. **It erases the disk or card you install it on.** Follow the official guide for your machine: <https://www.home-assistant.io/installation/>

Then run Outpost on any other machine, even an old one.

### A Linux machine or Pi that also does other things

You need [Docker Engine](https://docs.docker.com/engine/install/). Then, in this folder:

```sh
./install.sh --with-home-assistant
```

Home Assistant keeps its files in `~/homeassistant`. To update it later:

```sh
docker pull ghcr.io/home-assistant/home-assistant:stable
docker stop homeassistant      # give it a moment to save
docker rm homeassistant
./install.sh --with-home-assistant
```

If you used `docker compose` instead, run `docker compose --profile homeassistant pull` and then `docker compose --profile homeassistant up -d`.

Your settings stay, because they live in that folder.

### Only a Mac or Windows PC

Home Assistant doesn't support Docker Desktop. Run Home Assistant OS in a virtual machine instead, using the Mac or Windows page of the [official guide](https://www.home-assistant.io/installation/). In the virtual machine's network settings choose **bridged**, or it won't see your devices. The computer has to stay awake for anything to work.

## First run

1. Open `http://THAT-MACHINE:8123`. The first start can take several minutes.
2. Create your account and set your location.
3. It may show devices it found. You can add them there or later in Outpost.
4. Use this first account for Outpost. It's an administrator, which Outpost needs.
5. Go back to Outpost and press **Connect**.

Home Assistant OS includes backups. Turn on automatic backups in Settings, then System, then Backups.
