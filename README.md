# DJ Dizzychesse — Party DJ Plugin for Music Assistant

An interactive **Dual-Deck Party DJ Console** plugin for [Music Assistant](https://music-assistant.io) (`2.11+`), built right into Music Assistant's sidebar UI — with scratchable vinyl platters, 3-band EQ + Kill switches, bipolar DJ filter, tempo/brake control, party soundboard pads, and live streaming to any Music Assistant speaker.

## Features

- **Dual-Deck Vinyl Turntables (Deck A & Deck B):**
  - Interactive spinning vinyl platters with album art center labels, tonearm animation, and **real-time bidirectional scratching** (forward & reverse audio scrubbing via mouse or touch).
  - **Vinyl Brake** (motor slowdown), **Spinback FX**, **Reverse**, **4-second Loop**, **Hot Cue**, and **Tempo/Pitch fader** (`50%–150%` + quick Slow button).
  - Clickable waveform display with live playhead & cue marker.
- **Center DJ Mixer:**
  - Per-deck **3-Band EQ** (`HIGH`, `MID`, `BASS`) with instant **KILL** switches.
  - Per-deck bipolar **DJ Filter** (resonant Low-Pass ← Neutral → High-Pass) and **Echo/Delay FX**.
  - Smooth equal-power **Crossfader** and live **Stereo LED VU Meter**.
- **8 Party Soundboard FX Pads** (zero-latency Web Audio synth, also triggered via keys `1`–`8`):
  - Airhorn, Siren, Bass Drop, Vinyl Scratch, Laser, Riser, Sub Boom, Hype Clap.
- **Music Assistant Integration:**
  - Opens directly from Music Assistant's sidebar (`DJ Dizzychesse`).
  - Search & load tracks from your Music Assistant library directly onto Deck A or Deck B — or use the track context menu (**Load on Deck A / Deck B**).
  - Drag & drop local audio files or jam immediately with the built-in **Demo Party Beats**.
  - **Live AudioSource Broadcast:** Stream your live mixed & scratched audio directly to any Music Assistant player (Sonos, AirPlay, Chromecast, Sendspin, etc.) with one click.

## Installation

### Via Music Assistant Community Catalog (once listed)
1. Enable the **Community Catalog** in Music Assistant under **Settings → Marketplace**.
2. Search for **DJ Dizzychesse** under **Plugins** and install it.
3. Open **DJ Dizzychesse** from the Music Assistant sidebar.

### Manual / Docker (`--dev-providers-dir`)
1. Copy `dj_dizzychesse/` into a local folder mounted in your Music Assistant container (e.g. `/custom_providers/dj_dizzychesse`).
2. Start Music Assistant with `PYTHONDEVMODE=1` and `--dev-providers-dir /custom_providers`.
3. Enable **DJ Dizzychesse** under **Settings → Plugins → Add Plugin**.

## License

Apache-2.0
