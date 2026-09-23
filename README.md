# Disclaimer!

This is a BETA Project ATM. You have been warned. Especially the hardware design and schematics are - let's say - creatively cobbled together. If you know how to improve them, feel free to open a pull request!

# GalvOS

<img width="1800" height="450" alt="90546" src="https://github.com/user-attachments/assets/8de820e4-a9df-43d1-8eac-350729139a18" />

[![License: GPL v3](https://img.shields.io/badge/License-GPLv3-blue.svg)](LICENSE)
[![Hardware License: CERN-OHL-S](https://img.shields.io/badge/HW_License-CERN--OHL--S-orange.svg)](https://ohwr.org/cern_ohl_s_v2.txt)
[![Platform: ESP32-S3](https://img.shields.io/badge/Platform-ESP32--S3-red.svg)](https://www.espressif.com/en/products/socs/esp32-s3)
[![Framework: Arduino](https://img.shields.io/badge/Framework-Arduino-teal.svg)](https://www.arduino.cc/)

---

## What Is GalvOS?

GalvOS replaces the original control board of an RGB galvo laser projector (specifically the Mikoy 5W) with an ESP32-S3-based system. The result is a firmware platform that is more capable, fully open, and frankly more fun to work with than whatever the OEM shipped.

The origin story: the stock firmware couldn't dim the laser — it was full-brightness or nothing. What started as a quick bug investigation turned into a complete hardware and firmware replacement. Classic "Well, that escalated quickly..." moment.

**Key capabilities:**

- 16-bit galvo DAC (vs. OEM 12-bit) via SPI DAC8562
- Browser-based WebUI — no app install, works from any phone or desktop
- DMX-512, Art-Net, sACN/E1.31, and OSC input; Ether Dream and Helios (network) DAC protocols
- ILDA file playback from SD card
- Per-point laser modulation with full RGB PWM control
- BPM-synced show engine: global tempo clock (Tap/DMX/Manual), preset sequencer, and an 8-slot modulation matrix (LFO/Noise/Envelope/Step-Sequencer → any live pattern parameter)
- Watchdog, scan-command activity and E-stop interfaces — [safety qualification remains open](hardware/reviews/2026-09-14-shutdown-boundary.md)
- Point optimizer pipeline with adaptive density, S-curve blanking, and ringing compensation
- Camera-in-the-loop auto-tuning of optimizer parameters via a companion Python tool (see [Chapter 6](docs/06-camera-autotuning.md))
- Community Presets — browse, download, and activate GitHub-hosted preset bundles straight from the WebUI
- Temperature monitoring (up to 5× DS18B20 sensors)

---

## Full Feature List

Yes, all of this is real, and yes, it's all running on a 6 Freedom Money ($) microcontroller.
(That exclude all the other components you need - but hey, sounds much more impressive this way:-) )

### Output & Rendering

| Feature | What it does |
| --- | --- |
| 16-bit galvo DAC (DAC8562) | 4× the resolution of the OEM's 12-bit — lines that were jagged are now just... lines. |
| 9-stage point optimizer pipeline | Turns "draw a hexagon" into a stream the mirrors can physically survive — corner dwell, blanking, velocity/acceleration clamp, ZV ringing compensation. |
| 8 optimizer profiles (Vector, Smooth, Waves, Wireframe, MultiObject, Particles, Trails, Text) | One-size-fits-all optimizer settings don't exist, so pick per preset class instead. Auto-switches with the active preset. |
| Curvature-adaptive resampling | Spends points where the path actually bends and thins them out on straight runs, instead of pretending every millimetre is equally interesting. |
| Jump-order optimization (nearest-neighbour + 2-opt) | Reorders which segment gets drawn when, so the beam stops zigzagging across the canvas with the laser off. |
| Optimizer live telemetry | Lit/blank counts, truncated points, jump distance, which budget stage fired — tuning with numbers instead of vibes. |
| Smart Defaults button | Computes sane optimizer parameters from your kpps and frame budget. For when guessing sliders gets old. |
| Adjustable galvo sample rate (12–60 kpps) with Autotune | Binary-searches the highest rate your hardware handles before it starts buffering complaints. |
| CIE 1931 gamma correction | γ≈2.2 so "50% brightness" actually looks like 50% brightness to your eyeballs, not to a linear sensor. |
| Projection zone clipping | Draw a polygon, laser respects it. Points outside get blanked instead of redecorating your neighbor's wall. |
| Grid warp (keystone / surface correction) | Up to 5×5 control points to bend the image onto an off-axis or non-flat wall — corrects everything the projector draws, presets to ILDA files. |
| Brightness compensation grid | Same grid editor aimed at photons: evens out the exposure falloff you get from throw distance and angle. |
| Model-based inverse filter | Per-axis deconvolution of the galvo's measured resonance, applied to every point — the mirrors track the commanded path instead of ringing around it. |
| Output pre-scale | Shrinks the image proportionally so extreme corners stay in the galvo's linear range, instead of being flattened by the DAC clamp. |

### Patterns & Effects

| Feature | What it does |
| --- | --- |
| Built-in preset library (Geometry, Waves, 3D, Scenes, math curves) | A whole gallery of shapes so you don't have to parametrize a Lissajous curve at 2 AM. |
| Auto-rotation (independent X/Y/Z) + static rotation offset | Spin any pattern on any axis, at its own speed, because static geometry is for cowards. |
| 7 color animation modes (Gradient, Chase, Strobe, Pulse, Twinkle, Flip, Seg) | Layer a light show on top of any preset's own color without touching its code. |
| Points-Only Mode | Turns any pattern into a dot cloud with configurable fade-in/out and fade direction — instant particle show. |
| True Kaleidoscope (dihedral mirror-fold, 2/4/6-fold) + Radial Repeat mode & Mirror | Symmetric multiplication of whatever's on screen, because one hexagon is never enough. |
| Global BPM clock (Manual / Tap Tempo / DMX) | The whole show keeps a beat — priority DMX > Tap > Manual, with a big satisfying TAP button. |
| Preset Sequencer | A BPM-synced set list: walk presets step by step, beat-quantized, with optional blank transitions. Never auto-starts on boot — Class 4 lasers don't get autoplay. |
| Modulation engine (8 slots × 16 bindings) | LFOs, noise, multi-point envelopes, and step sequencers routed onto scale, rotation, hue, speed, density... Patterns that breathe on their own. |
| Modular modules: Camera, Duplicator, Spatial Noise, Dotter | Self-registering firmware modules that add 3D camera moves, frame cloning (grid/radial/spiral), organic wobble, and dot scatter — the UI discovers them automatically. |
| Freehand Paint tab | Draw with your finger or mouse, project it as vectors. Shape tools, mirror modes, undo/redo, and text insertion included for people who can't draw circles. |
| Laser Welding effect | A travelling torch head with a fading afterglow and ballistic sparks, rendered from the same Paint canvas. Pure theatre, and worth it. |
| SVG import | Load a vector drawing in the browser, simplify it to fit the point budget, and project it. Files can live on the SD card too. |
| Per-segment colors | Give a polygon or star a different color per edge, with an optional travelling animation. |
| Laser Text mode | 3 fonts, 10 animations (scroll, bounce, typewriter, Star Wars crawl,...), up to 127 characters. |
| Countdown timer with laser payoff | Set a timer, and when it hits zero: show text or fire off an ILDA file. Genuinely useful for events. |
| Community Presets (GitHub-hosted) | Browse a shared preset library straight from GitHub in the WebUI, download to the device, activate with one tap — each bundle carries a full optimizer tuning plus playback params. Now the internet can pick your colors too. |
| Community Preset Builder | Offline browser tool ([`community-presets/builder.html`](community-presets/builder.html)) for creating those bundles — for people who'd rather drag sliders than write C++. Advanced Mode even has a point/curve editor that exports C++ snippets for new built-in presets. |

### Control Inputs

| Feature | What it does |
| --- | --- |
| DMX-512 input (MAX485, 25 channels) | Talks to any real lighting desk like a grown-up fixture. |
| Art-Net input | DMX over Ethernet/Wi-Fi for the desk-less crowd. |
| sACN / E1.31 input | The standards-blessed way to do DMX over IP multicast. Same channel map, lowest priority of the three DMX-shaped sources. |
| OSC input | `/galvos/*` on UDP 9000 — preset, color, speed, brightness, and override from TouchOSC & friends. |
| Ether Dream protocol receiver | Laser software that speaks Ether Dream can stream point data straight to the projector. |
| Helios DAC network emulation | Helios point-stream framing over TCP 7768. The USB variant is not implemented (TinyUSB vendor class vs. the USB-CDC console). |
| Live software DMX console (WebUI) | 25 sliders, no physical desk required, with instant test patterns (red circle, rainbow). |
| WebUI override priority | WebUI wins over DMX on demand — for when you need to grab manual control mid-show. |
| Master dimmer (WebUI + DMX CH1 combined) | One dial to rule the overall brightness, regardless of source. |

### Storage & Playback

| Feature | What it does |
| --- | --- |
| ILDA file playback from SD card | Plays the industry-standard laser show format straight off a memory card — subfolders, live speed/size/color-override controls, browser upload included. |
| Playlist manager | Queue multiple ILDA files with per-entry loop count and pause duration. |
| PSRAM budget guard for ILDA files | Files too big to load safely are grayed out *before* you play them, instead of rebooting the controller mid-show. |
| SD auto-mount watcher | Insert a card whenever — it gets picked up within 5 seconds. Eject means eject, until you say otherwise. |
| SD file management from the browser | Download, rename, or delete `.ild` and `.svg` files on the card without pulling it out of the projector. |
| Independent SPI3 bus for SD | SD reads no longer corrupt the DAC output mid-frame — SD card lives on its own SPI3 bus (GPIO5/6/1/42), fully independent of the DAC's SPI2. |

### Calibration & Tuning

| Feature | What it does |
| --- | --- |
| Galvo geometry calibration | Offset, gain (linked X/Y), swap, invert — dial in a perfectly centered, correctly proportioned image. |
| Color/gamma calibration patterns | White fill, per-channel fill, three-circle white balance, crosshair, grid, DAC range box, official ILDA test pattern. |
| Visibility threshold calibration | Finds each laser diode's "dead zone" so 0–100% brightness maps to what's actually visible instead of a chunk of invisible PWM range. |
| Auto White Balance | Calculates per-channel gain from configured laser power so R/G/B actually look equally bright. |
| Camera-in-the-loop auto-tuning | A USB camera + Optuna search auto-tunes optimizer profiles against measured beam quality — no more "nudge a slider, squint at the wall" loop. See [Chapter 6](docs/06-camera-autotuning.md). |
| Resonance sweep | Drives one axis with a pure sine at a chosen frequency so you can actually measure the galvo's resonance instead of guessing at it. |

### Safety & Reliability

| Feature | What it does |
| --- | --- |
| Hardware E-Stop input | A physical kill switch the firmware cannot override. |
| NE555 scan-fail detection | If the galvo stops moving (or firmware hangs), the laser cuts — hardware-level, no software in the loop. |
| NE555 hardware watchdog | Independent of the ESP32's own watchdog; catches the case where the ESP32 itself locks up. |
| Fail-safe opto-isolated RGB TTL | 10kΩ pull-ups keep every laser channel OFF by default on boot, reset, panic, or brownout. |
| OTA update lockout while armed | Can't push new firmware to a live, armed laser. On purpose. |
| Browser OTA for firmware *and* WebUI | An `/update` page that flashes either partition, reports real error strings, and refuses to auto-reboot into a half-finished update. |
| Safety Assessment card | Live laser-class and audience-distance estimate from your configured power and beam angles. |
| Thermal protection | Up to 5× DS18B20 sensors with per-sensor names and calibration offsets, configurable warn/reduce/shutdown thresholds, auto or manual fan control, and a °C/°F/K display switch. |

### Connectivity & UI

| Feature | What it does |
| --- | --- |
| Browser-based WebUI, installable as a PWA | No app store, no native install — works full-screen from any phone, tablet, or desktop. |
| Three switchable themes | Cyberpunk/Glitch, Terminal CLI, Minimalist Dark — same controls, three personalities, zero flash-of-wrong-theme on reload. |
| Mobile-first safety controls | ARM/DISARM and Master Dimmer pinned in an always-visible top bar, 44 px touch targets — the kill switch never scrolls away. |
| Per-protocol debug logging | A "snitch switch" per network protocol (DMX, Art-Net, Ether Dream, Helios, OSC, sACN) — raw traffic straight into the Log tab. |
| Live Dashboard | Safety status, telemetry, CPU load, temperature history, DAC output rate, and frame composition — all scrolling in real time. |
| Live log console + memory viewer | Streamed over WebSocket, color-coded by severity, plus a heap/PSRAM breakdown by subsystem for hunting leaks. |
| Wi-Fi AP + STA mode, mDNS | Joins your network and answers at `galvOS.local`; falls back to its own WPA-protected access point when the network is unreachable, while still retrying in the background. |
| Static IP / DHCP configuration | For the tinfoil hatters who don't trust DHCP leases. |
| REST API with token auth | Full external control surface — see [API Reference](docs/08-api-reference.md). |
| Factory reset | Nukes all NVS config back to defaults when you've fat-fingered one setting too many. |

---

## Quick Start

Feeling yolo? Take this route then:

1. **Read the [Safety section](docs/01-introduction.md#safety--read-this-first)** — seriously.
2. **Check [Prerequisites](docs/02-prerequisites.md)** — tools and hardware needed.
3. **[Build & Flash](docs/03-build-and-config.md)** — PlatformIO build, firmware + WebUI upload.
4. **[Connect to WebUI](docs/04-ui-guide.md)** — Wi-Fi, browser, done.

No board on the bench yet? Try the WebUI first at **[www.galvos.de](https://www.galvos.de)** — see [Live Simulator](#live-simulator-no-hardware-required) below.

---

## Live Simulator (No Hardware Required)

**[www.galvos.de](https://www.galvos.de)** runs the exact WebUI as a self-contained browser simulation — a fake firmware backend behind the same frontend, no ESP32, no flashing, no install. Click around every tab, fire presets, tune the optimizer, and watch a simulated galvo trace respond, all before you own a single component. Handy for evaluating the UI, planning a build, or just seeing what the fuss is about.

It is **not** identical to a real device — no camera-in-the-loop tuning, no actual laser/galvo output, and it can lag a patch or two behind the firmware/UI shipped here (maintained by hand, see [Known Issues](docs/10-known-issues-and-todos.md#ui-issues)). For the real thing, [build one](docs/03-build-and-config.md).

---

## Documentation

Need a good sleep aid? This is the one for you here:

| Chapter | Description |
| --- | --- |
| [01 — Introduction](docs/01-introduction.md) | Project background, safety, disclaimer, hardware overview |
| [02 — Prerequisites](docs/02-prerequisites.md) | Tools, hardware, software, and skills needed |
| [03 — Build & Configuration](docs/03-build-and-config.md) | PlatformIO setup, all configurable parameters, flash instructions |
| [04 — UI Guide](docs/04-ui-guide.md) | Complete walkthrough of all WebUI tabs and controls |
| [05 — The Optimizer](docs/05-optimizer.md) | Deep-dive into the point optimizer pipeline |
| [06 — Auto-Tuning (CAM-based)](docs/06-camera-autotuning.md) | Automated optimizer tuning via `scripts/optimizeGalvo/optimizeGalvo.py` and a USB camera |
| [07 — Troubleshooting](docs/07-troubleshooting.md) | Common problems and how to solve them |
| [08 — API Reference](docs/08-api-reference.md) | REST API endpoints for integration and automation |
| [09 — Contributing](docs/09-contributing.md) | How to contribute, code style, patch workflow |
| [10 — Known Issues & To-dos](docs/10-known-issues-and-todos.md) | Open bugs, missing features, planned work |
| [11 — Glossary & Terminology](docs/11-glossary.md) | All (no but most) abbreviations and technical terms explained |

Release history: [CHANGELOG.md](CHANGELOG.md).

---

## Hardware at a Glance

Don't like one's and zero's that much? Well, this one is for you then:

| Component | Part |
| --- | --- |
| MCU | ESP32-S3-WROOM-1 N16R8 (16 MB Flash, 8 MB OPI PSRAM) |
| DAC | DAC8562 (16-bit, dual-channel, SPI) |
| Output Stage | OPA4134UA quad op-amp — differential ±5V galvo drive |
| Galvo Set | Jolooyo JY-15K-BL (15 kpps, ±20° optical) |
| Laser Driver | MN-1M5AT (3-channel constant-current buck, active-HIGH) |
| DMX | MAX485 module (receive-only, XLR) |
| Safety | NE555 scan-fail + NE555 hardware watchdog, 6N137 optocouplers |
| Temperature | DS18B20 × up to 5, 1-Wire bus |
| Power | HW-613 buck converter (+5V rail); external ±15V galvo PSU |
| Construction | Perfboard 15 × 9 cm; Gerber File for custom PCB is in progress |

Full netlist: [`hardware/`](hardware/)

---

## Repository Structure

```text
GalvOS/
├── src/                    # Firmware source (C++, Arduino/PlatformIO)
│   ├── control/            # DMX, Art-Net, safety control
│   ├── ilda/               # ILDA file parser
│   ├── net/                # WebUI server, REST API, Art-Net/sACN/OSC/Ether Dream/Helios receivers
│   ├── output/             # Galvo ISR, DAC output, RGB PWM
│   ├── patterns/           # Pattern engine, presets, optimizer
│   ├── safety/             # E-Stop, watchdog, scan-fail
│   ├── sensors/            # DS18B20, temperature monitoring
│   ├── storage/            # SD card, ILDA playlists, SVG storage
│   └── util/               # Shared utilities (log buffer, CPU/mem monitors, PSRAM scratch)
├── include/
│   ├── config.h            # Runtime config struct, optimizer defaults
│   └── pinmap.h            # All GPIO assignments
├── data/
│   └── index.html          # WebUI (single-file PWA, served via LittleFS)
├── community-presets/      # GitHub-hosted community preset library
│   ├── index.json          # Preset index fetched by the WebUI's GitHub Browser
│   ├── builder.html        # Community Preset Builder (offline browser tool, no backend)
│   └── *.json              # The preset bundles themselves
├── test/                   # Host-side (native) test suites
├── hardware/               # Netlist, schematics, wiring diagrams
├── scripts/
│   ├── upload_all.py       # PlatformIO target: flash firmware + LittleFS
│   ├── gzip_assets.py      # Pre-build hook: gzip data/ assets
│   ├── test_protocols.py   # Manual Ether Dream/Helios stream test client
│   └── optimizeGalvo/      # Camera-in-the-loop auto-tuning tool (see docs/06)
├── docs/                   # Full documentation (you are here)
│   ├── index.html          # Standalone WebUI simulator (served at galvos.de, no backend)
│   └── assets/             # Screenshots, diagrams, photos
├── platformio.ini          # Build configuration
└── partitions.csv          # Flash partition table
```

---

## ⚠️ SAFETY WARNING — READ BEFORE PROCEEDING

(I know - BORING! But hey - at least you read this far. So keep going!)

**This project involves CLASS IIIB or CLASS IV laser devices.**

Lasers at these power levels are capable of causing **immediate and permanent eye injury** and skin burns, and can ignite materials at close range.

- **Never** look into the beam or at specular (mirror-like) reflections.
- **Always** use appropriate laser safety eyewear — OD rating matched to your specific wavelengths and power level.
- **Never** operate the laser without proper enclosure or beam stops in place.
- By modifying this device, the original CE marking and safety certification are **void**.
- **You are solely responsible** for the safe operation of any device built using this project.
- Check your local laws — modifying laser equipment may require licensing in your jurisdiction.

> 🔴 **This project is intended for experienced makers and engineers who understand laser safety. Treat every beam as dangerous until proven otherwise.**

---

## License

- **Firmware & Software:** [GNU General Public License v3.0](LICENSE)
- **Hardware Designs:** [CERN Open Hardware License v2 — Strongly Reciprocal (CERN-OHL-S)](https://ohwr.org/cern_ohl_s_v2.txt)

Contributions welcome under the same license terms. See [Contributing](docs/09-contributing.md).
