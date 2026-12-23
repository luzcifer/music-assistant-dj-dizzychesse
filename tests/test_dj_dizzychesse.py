"""Unit tests for the DJ Dizzychesse Music Assistant plugin."""

from __future__ import annotations

import json
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest

from dj_dizzychesse import SUPPORTED_FEATURES, setup
from dj_dizzychesse.constants import (
    ACTION_LOAD_DECK_A,
    ACTION_LOAD_DECK_B,
    AUDIO_SOURCE_ID,
    PCM_SILENCE_CHUNK,
)
from dj_dizzychesse.provider import DjDizzychessePlugin
from music_assistant_models.config_entries import ProviderConfig
from music_assistant_models.enums import ContentType, MediaType, StreamType
from music_assistant_models.errors import MediaNotFoundError


async def _make_plugin() -> tuple[DjDizzychessePlugin, SimpleNamespace]:
    track_obj = SimpleNamespace(
        uri="library://track/1",
        name="Enter Sandman",
        artists=[SimpleNamespace(name="Metallica")],
        album=SimpleNamespace(name="Metallica"),
        duration=331,
        image=None,
        metadata=SimpleNamespace(images=[]),
        provider_mappings=[],
    )
    player_obj = SimpleNamespace(
        player_id="sonos_lounge",
        display_name="Lounge",
        name="Lounge",
        enabled=True,
        available=True,
    )
    mass = SimpleNamespace(
        http_session=None,
        music=SimpleNamespace(
            get_item_by_uri=AsyncMock(return_value=track_obj),
            tracks=SimpleNamespace(library_items=AsyncMock(return_value=[track_obj])),
        ),
        players=SimpleNamespace(
            all=lambda: [player_obj],
            cmd_stop=AsyncMock(),
        ),
        player_queues=SimpleNamespace(play_media=AsyncMock()),
        get_provider=lambda _id: None,
    )
    manifest = SimpleNamespace(domain="dj_dizzychesse", name="DJ Dizzychesse")
    config = ProviderConfig(values={})
    plugin = DjDizzychessePlugin(mass, manifest, config, SUPPORTED_FEATURES)
    await plugin.handle_async_init()
    return plugin, mass


def test_manifest_and_ui_files_exist() -> None:
    """Validate DJ Dizzychesse manifest, translations, icon, and UI HTML."""
    root = Path(__file__).resolve().parent.parent / "dj_dizzychesse"
    manifest = json.loads((root / "manifest.json").read_text(encoding="utf-8"))
    strings = json.loads((root / "strings.json").read_text(encoding="utf-8"))
    de_strings = json.loads((root / "translations" / "de.json").read_text(encoding="utf-8"))

    assert manifest["domain"] == "dj_dizzychesse"
    assert manifest["type"] == "plugin"
    assert manifest["requirements"] == []
    assert manifest["page"]["label"] == "DJ Dizzychesse"
    assert len(manifest["menu_actions"]) == 2
    assert strings["page"]["label"] == "DJ Dizzychesse"
    assert de_strings["page"]["label"] == "DJ Dizzychesse"
    assert (root / "icon.svg").is_file()
    html = (root / "ui" / "index.html").read_text(encoding="utf-8")
    assert "DJ DIZZYCHESSE" in html
    assert "crossfader" in html


@pytest.mark.asyncio
async def test_setup_and_audio_source() -> None:
    """Verify setup(), AudioSource exposure, and StreamDetails contract."""
    mass = SimpleNamespace(http_session=None)
    manifest = SimpleNamespace(domain="dj_dizzychesse", name="DJ Dizzychesse")
    prov = await setup(mass, manifest, ProviderConfig(values={}))  # type: ignore[arg-type]
    assert isinstance(prov, DjDizzychessePlugin)

    plugin, _ = await _make_plugin()
    sources = await plugin.get_audio_sources()
    assert len(sources) == 1
    assert sources[0].item_id == AUDIO_SOURCE_ID

    details = await plugin.get_stream_details(AUDIO_SOURCE_ID, MediaType.AUDIO_SOURCE)
    assert details.stream_type == StreamType.CUSTOM
    assert details.audio_format.content_type == ContentType.PCM_S16LE
    assert details.audio_format.sample_rate == 44100

    with pytest.raises(MediaNotFoundError):
        await plugin.get_stream_details("unknown", MediaType.AUDIO_SOURCE)


@pytest.mark.asyncio
async def test_menu_actions_load_decks_and_state() -> None:
    """Verify menu actions load tracks into Deck A and Deck B with incremented revision."""
    plugin, _ = await _make_plugin()

    res_a = await plugin.handle_menu_action(ACTION_LOAD_DECK_A, "library://track/1", None)
    assert res_a is not None
    assert res_a.translation_key == "loaded_deck_a"
    assert plugin._decks["a"] is not None
    assert plugin._decks["a"]["name"] == "Enter Sandman"
    assert plugin._decks["a"]["revision"] == 1

    res_b = await plugin.handle_menu_action(ACTION_LOAD_DECK_B, "library://track/1", None)
    assert res_b is not None
    assert res_b.translation_key == "loaded_deck_b"
    assert plugin._decks["b"]["revision"] == 2

    state_resp = await plugin.handle_page_request(SimpleNamespace(method="GET", query={}), "api/state")  # type: ignore[arg-type]
    payload = json.loads(state_resp.text)
    assert payload["revision"] == 2
    assert payload["decks"]["a"]["name"] == "Enter Sandman"


@pytest.mark.asyncio
async def test_live_pcm_stream_and_ownership() -> None:
    """Verify PCM chunks flow into get_audio_stream() and ownership tracks stream_session_id."""
    plugin, mass = await _make_plugin()
    await plugin.on_source_selected(AUDIO_SOURCE_ID, "proto1", "sonos_lounge", "sess-1")
    assert plugin._in_use_by_player == "sonos_lounge"

    # Enqueue a live PCM frame and verify get_audio_stream yields it, then silence when idle
    sample_pcm = b"\x01\x02\x03\x04" * 64
    plugin._enqueue_pcm(sample_pcm)

    details = await plugin.get_stream_details(AUDIO_SOURCE_ID, MediaType.AUDIO_SOURCE)
    gen = plugin.get_audio_stream(details)
    first = await anext(gen)
    assert first == sample_pcm
    second = await anext(gen)
    assert second == PCM_SILENCE_CHUNK
    await gen.aclose()

    # Stale session unselect must NOT clear a newer session
    await plugin.on_source_selected(AUDIO_SOURCE_ID, "proto2", "sonos_lounge", "sess-2")
    await plugin.on_source_unselected(AUDIO_SOURCE_ID, "sonos_lounge", "sess-1")
    assert plugin._in_use_by_player == "sonos_lounge"
    await plugin.on_source_unselected(AUDIO_SOURCE_ID, "sonos_lounge", "sess-2")
    assert plugin._in_use_by_player is None
    mass.players.cmd_stop.assert_not_awaited()


@pytest.mark.asyncio
async def test_page_routes_index_tracks_players_and_stream_start() -> None:
    """Verify HTML page, track search, players listing, and stream start endpoint."""
    plugin, mass = await _make_plugin()

    idx_resp = await plugin.handle_page_request(SimpleNamespace(method="GET", query={}), "")  # type: ignore[arg-type]
    assert idx_resp.status == 200
    assert "DJ DIZZYCHESSE" in idx_resp.text

    tracks_resp = await plugin.handle_page_request(
        SimpleNamespace(method="GET", query={"q": "Sandman", "limit": "10"}),  # type: ignore[arg-type]
        "api/tracks",
    )
    tracks_data = json.loads(tracks_resp.text)
    assert len(tracks_data["tracks"]) == 1
    assert tracks_data["tracks"][0]["name"] == "Enter Sandman"

    players_resp = await plugin.handle_page_request(
        SimpleNamespace(method="GET", query={}),  # type: ignore[arg-type]
        "api/players",
    )
    players_data = json.loads(players_resp.text)
    assert players_data["players"][0]["player_id"] == "sonos_lounge"

    start_req = SimpleNamespace(
        method="POST",
        query={},
        json=AsyncMock(return_value={"player_id": "sonos_lounge"}),
    )
    start_resp = await plugin.handle_page_request(start_req, "api/stream/start")  # type: ignore[arg-type]
    assert start_resp.status == 200
    mass.player_queues.play_media.assert_awaited_once()
