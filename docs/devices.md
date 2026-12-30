# Tips for each brand

**Set the device up in its own app first**, so it's on your Wi-Fi. Then open **Add** in Outpost. Most smart devices only use 2.4 GHz Wi-Fi.

| Brand | Search for | Know this first |
|---|---|---|
| Tapo, Kasa | Tapo | Turn on **Third-Party Compatibility** in the app (Tapo: Tapo Lab. Kasa: Settings). Newer devices ask for your TP-Link email and password |
| Tuya, Smart Life, and many shop brands | Tuya | You need the **User Code** from the Smart Life app, then you scan a QR code. Outpost sends you to Home Assistant for this one |
| WiZ | WiZ | Turn on **local communication** in the WiZ app's settings |
| Philips Hue | Hue | Press the round button on the bridge when asked |
| Shelly | Shelly | Battery models must be woken by pressing their button |
| Matter | Matter | Pair new ones with the Home Assistant phone app. It works best with Home Assistant OS |
| Google and Android TV, Chromecast | Google Cast | Nothing special |
| ESPHome, WLED | ESPHome, WLED | Usually found without a scan |
| Zigbee sensors and bulbs | ZHA | Needs a Zigbee USB stick, or the brand's own hub |
| Bluetooth devices | the brand's name | Home Assistant's machine needs Bluetooth and must be close by |

**Can't find your brand?** Many are Tuya underneath: if it works in the Smart Life app, search for Tuya. Or look for a Matter logo on the box. The [full list](https://www.home-assistant.io/integrations/) is on Home Assistant's site.

**Air conditioners** without Wi-Fi need an infrared remote hub. Outpost shows what the hub last sent, which may not match the AC if someone used the normal remote.

**Power readings** appear by themselves for plugs that measure power. Not every smart plug does.
