# Troubleshooting

Start with `python3 -m outpost doctor`. It names the problem most of the time.

**My phone can't open the page.** Use the same Wi-Fi as the machine running Outpost, not guest Wi-Fi or mobile data. Type `http://` in front of the address. If the machine has a firewall, allow port 8686 from your home network. If the machine uses a VPN, the address shown may be the VPN's; look up its Wi-Fi address instead.

**The scan finds nothing.** The machine and devices must be on the same network. Some routers have "AP isolation" or "client isolation", which hides devices from each other; turn it off. Scans don't work in Docker on a Mac or Windows. Zigbee and Bluetooth devices never show in a scan.

**A device says "Not answering".** Check it works in its own app. If it was unplugged, give it a minute. If its address changed after a router restart, reload that brand in Home Assistant under Settings, then Devices & services. Reserving addresses in your router stops this happening.

**Home Assistant doesn't answer.** Open its page directly. If that works but Outpost can't reach it, its address has changed: disconnect and connect again in Outpost's Settings.

**"No longer recognises Outpost".** Someone removed its access in Home Assistant. Connect it again in Settings.

**"That Home Assistant account isn't an administrator".** Sign in with an administrator account. In Home Assistant, Settings, then People, shows who is one.

**I forgot the password.** On the machine running Outpost: `python3 -m outpost reset-password`. Your devices and settings stay.

**Port 8686 is in use.** Run `python3 -m outpost doctor` to see whether it's Outpost or another program. To move Outpost, run `python3 -m outpost port 8690`, then `./install.sh`.

**It stops when I close the terminal.** Run `./install.sh`, which starts it with the computer. On Windows, press Win+R, type `shell:startup`, and put a shortcut to `start-windows.bat` in that folder.

**Energy looks too high.** A main meter and the plugs behind it are both being counted. Untick the plugs on the Energy page.

**Energy has gaps.** Outpost only records while it's running. It never fills gaps with guesses.
