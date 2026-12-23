# Samsung Smart Monitor Local

A small Home Assistant custom integration for Samsung smart monitors and Tizen TVs that uses the
device's **local** API (ports 8001 and 8002) and Wake-on-LAN. No SmartThings, no cloud.

Built for a Samsung M7 (LS43AM702UNXZA) that powers up to an HDMI "no signal" countdown. The local
API is reachable during that countdown, and launching an app over it skips straight past the
countdown.

## What you get

| Entity | What it does |
|---|---|
| **Power** (binary sensor) | On when the monitor reports `PowerState: on`, including the HDMI countdown screen. Polled every 10 seconds. |
| **Power state** (sensor) | `on`, `standby` or `offline` (not reachable, e.g. off Wi-Fi overnight). Model and network details as attributes. |
| **{App} state** (sensor, diagnostic) | The default app: `foreground`, `background`, `not_running` or `unknown`. |
| **Launch {app}** (button) | Launches the default app, or brings it to the front. |
| **Wake** (button) | Sends a Wake-on-LAN packet. Only created if a MAC address is configured. |
| **Wake and launch {app}** (button) | Wakes the monitor, waits until it reports on, then launches the default app. |
| **Auto-launch {app}** (switch) | When on, launches the default app whenever the monitor powers on inside the time window. Remembers its state across restarts. |

### Actions

All take `config_entry_id` (pick the monitor) and an optional `app_id` (defaults to the configured app).

- `samsung_monitor_local.launch_app`
- `samsung_monitor_local.close_app`
- `samsung_monitor_local.start`: wake, wait for on, then launch

```yaml
action: samsung_monitor_local.start
data:
  config_entry_id: YOUR_ENTRY_ID   # the UI picker fills this in
```

## Install

### HACS (custom repository)

1. HACS → three-dot menu → **Custom repositories**.
2. Add this repository's URL, type **Integration**.
3. Find **Samsung Smart Monitor Local** in HACS, download it, and restart Home Assistant.

### Manual

Copy `custom_components/samsung_monitor_local` into `/config/custom_components/` and restart Home Assistant.

## Set up

1. Turn the monitor on and give it a fixed IP reservation on your router.
2. **Settings → Devices & services → Add integration → Samsung Smart Monitor Local**.
3. Enter the IP. The next screen fills in the name and MAC from the monitor. Check the
   **Wake-on-LAN broadcast address**: it should be the broadcast address of the monitor's own
   network (for example `10.0.20.255`), so the packet reaches it from Home Assistant.
4. Open **Configure** on the entry to set the default app, the auto-launch delay and the time window
   (default 05:00–11:00; clear both times to allow any time).

### Pick a YouTube profile automatically

If YouTube opens on its "Who's watching" screen, the integration can choose your profile. In
**Configure**, set **Keys to press after launch**:

- `KEY_ENTER` if your profile is the one already highlighted
- `KEY_RIGHT, KEY_ENTER` if yours is one to the right (or `KEY_LEFT`)

The first time, the monitor asks whether to allow **Samsung Monitor Local**. Choose **Allow** with the
remote within about 30 seconds. If the keys arrive before the profile screen is ready, increase
**Delay before pressing keys** (default 8 seconds).

The keys are only pressed when the default app wasn't already running and is on screen, so they won't
pause a video. The integration can't see the profile screen itself: if YouTube stops showing it, clear
this option, or Enter will select whatever is highlighted. Home Assistant needs to reach the monitor on
TCP port 8002 for this.

## Notes

- **App IDs.** Newer Samsung firmware doesn't list installed apps, so you need the Tizen app ID.
  YouTube is `111299001912`. You can check an ID with
  `curl http://MONITOR_IP:8001/api/v2/applications/APP_ID`. A 404 means it's wrong or not installed.
- **Auto-launch and the Start button together.** Pressing **Wake and launch** while auto-launch is
  on can launch the app twice. That's harmless: the second launch just brings the app to the front.
- **Works alongside the core Samsung Smart TV integration.** That one still handles the off command,
  volume and remote keys. Both attach to the same device page because they share the MAC address.
- **Restarts don't count as power-on.** Auto-launch only fires on a real change from standby or
  offline to on, never on the first poll after Home Assistant starts.

## Requirements

Home Assistant 2026.10 or newer. No extra Python packages.
