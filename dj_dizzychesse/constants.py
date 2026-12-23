"""Constants for the DJ Dizzychesse Music Assistant plugin."""

from __future__ import annotations

DOMAIN = "dj_dizzychesse"
AUDIO_SOURCE_ID = "main"

# Live PCM audio format streamed from the browser DJ deck to MA players
PCM_SAMPLE_RATE = 44100
PCM_BIT_DEPTH = 16
PCM_CHANNELS = 2
# 50ms PCM frame size (44100 * 2 channels * 2 bytes / 20 = 8820 bytes)
PCM_SILENCE_CHUNK = b"\x00" * (PCM_SAMPLE_RATE * PCM_CHANNELS * (PCM_BIT_DEPTH // 8) // 20)
PCM_QUEUE_MAX_CHUNKS = 32

# Menu action IDs declared in manifest.json
ACTION_LOAD_DECK_A = "load_deck_a"
ACTION_LOAD_DECK_B = "load_deck_b"
