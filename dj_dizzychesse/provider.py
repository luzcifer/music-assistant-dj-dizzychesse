"""DJ Dizzychesse PluginProvider implementation for Music Assistant."""

from __future__ import annotations

import asyncio
import mimetypes
from collections.abc import AsyncGenerator
from contextlib import suppress
from pathlib import Path
from typing import TYPE_CHECKING, Any
from urllib.parse import quote

from aiohttp import WSMsgType, web

from music_assistant.models.plugin import PluginProvider
from music_assistant_models.config_entries import ConfigActionResult
from music_assistant_models.enums import ContentType, MediaType, StreamType
from music_assistant_models.errors import MediaNotFoundError
from music_assistant_models.media_items import AudioFormat, AudioSource, ProviderMapping
from music_assistant_models.streamdetails import StreamDetails, StreamMetadata

from .constants import (
    ACTION_LOAD_DECK_A,
    ACTION_LOAD_DECK_B,
    AUDIO_SOURCE_ID,
    PCM_BIT_DEPTH,
    PCM_CHANNELS,
    PCM_QUEUE_MAX_CHUNKS,
    PCM_SAMPLE_RATE,
    PCM_SILENCE_CHUNK,
)

if TYPE_CHECKING:
    from music_assistant_models.config_entries import ConfigEntry

UI_INDEX_PATH = Path(__file__).resolve().parent / "ui" / "index.html"


def _serialize_track(item: Any) -> dict[str, Any]:
    """Serialize a Music Assistant Track (or MediaItem) into a compact JSON dict for the UI."""
    artists_raw = getattr(item, "artists", None) or []
    artist_names = [
        str(getattr(a, "name", a)) for a in artists_raw if getattr(a, "name", a)
    ]
    album = getattr(item, "album", None)
    album_name = str(getattr(album, "name", "") or "") if album else ""
    uri = str(getattr(item, "uri", "") or "")
    has_image = bool(getattr(item, "image", None)) or bool(
        getattr(getattr(item, "metadata", None), "images", None)
    )
    return {
        "uri": uri,
        "name": str(getattr(item, "name", "Unknown Track") or "Unknown Track"),
        "artist": ", ".join(artist_names) if artist_names else "Unknown Artist",
        "album": album_name,
        "duration": int(getattr(item, "duration", 0) or 0),
        "image_url": f"./api/image?uri={quote(uri, safe='')}" if (uri and has_image) else "",
    }


class DjDizzychessePlugin(PluginProvider):
    """Interactive Dual-Deck Party DJ console plugin for Music Assistant."""

    _in_use_by_player: str | None = None
    _active_session_id: str | None = None

    async def handle_async_init(self) -> None:
        """Initialize runtime state, deck slots, and live PCM streaming queue."""
        self._decks: dict[str, dict[str, Any] | None] = {"a": None, "b": None}
        self._deck_revision: int = 0
        self._pcm_queue: asyncio.Queue[bytes] = asyncio.Queue(maxsize=PCM_QUEUE_MAX_CHUNKS)
        self._ws_clients: set[web.WebSocketResponse] = set()
        self._in_use_by_player = None
        self._active_session_id = None

    async def unload(self, is_removed: bool = False) -> None:
        """Close active audio WebSockets on plugin unload."""
        for ws in list(self._ws_clients):
            if not ws.closed:
                await ws.close()
        self._ws_clients.clear()
        self._in_use_by_player = None
        self._active_session_id = None

    async def get_config_entries(self) -> tuple[ConfigEntry, ...]:
        """Return runtime options (none required; all controls live in the DJ console UI)."""
        return ()

    # ------------------------------------------------------------------
    # Menu Actions (Load track onto Deck A / Deck B from MA Library UI)
    # ------------------------------------------------------------------

    async def handle_menu_action(
        self, action_id: str, uri: str, player_id: str | None
    ) -> ConfigActionResult | None:
        """Handle 'Load on Deck A/B' menu actions from Music Assistant track menus."""
        if action_id not in (ACTION_LOAD_DECK_A, ACTION_LOAD_DECK_B):
            return await super().handle_menu_action(action_id, uri, player_id)

        item = await self.mass.music.get_item_by_uri(uri)
        deck_key = "a" if action_id == ACTION_LOAD_DECK_A else "b"
        self._deck_revision += 1
        track_info = _serialize_track(item)
        track_info["revision"] = self._deck_revision
        self._decks[deck_key] = track_info

        translation_key = "loaded_deck_a" if deck_key == "a" else "loaded_deck_b"
        deck_label = "A" if deck_key == "a" else "B"
        return ConfigActionResult(
            message=f"Loaded {track_info['name']} onto DJ Dizzychesse Deck {deck_label}.",
            translation_key=translation_key,
            translation_args=[track_info["name"]],
        )

    # ------------------------------------------------------------------
    # Live AudioSource (Stream DJ Mix from Browser to MA Players)
    # ------------------------------------------------------------------

    async def get_audio_sources(self) -> list[AudioSource]:
        """Expose 'DJ Dizzychesse Live' as a playable AudioSource in Music Assistant."""
        return [
            AudioSource(
                item_id=AUDIO_SOURCE_ID,
                provider=self.instance_id,
                name="DJ Dizzychesse Live",
                provider_mappings={
                    ProviderMapping(
                        item_id=AUDIO_SOURCE_ID,
                        provider_domain=self.domain,
                        provider_instance=self.instance_id,
                        audio_format=AudioFormat(
                            content_type=ContentType.PCM_S16LE,
                            sample_rate=PCM_SAMPLE_RATE,
                            bit_depth=PCM_BIT_DEPTH,
                            channels=PCM_CHANNELS,
                        ),
                    )
                },
                can_play_pause=False,
                can_seek=False,
                can_next_previous=False,
                exclusive=True,
                allow_external_trigger=False,
            )
        ]

    async def on_source_selected(
        self, source_id: str, player_id: str, owner_player_id: str, stream_session_id: str
    ) -> None:
        """Claim exclusive ownership when a player selects DJ Dizzychesse Live."""
        if self._in_use_by_player and self._in_use_by_player != owner_player_id:
            await self.mass.players.cmd_stop(self._in_use_by_player)
        self._in_use_by_player = owner_player_id
        self._active_session_id = stream_session_id

    async def on_source_unselected(
        self, source_id: str, owner_player_id: str, stream_session_id: str
    ) -> None:
        """Release ownership when the active player stops streaming."""
        if self._active_session_id != stream_session_id:
            return
        self._active_session_id = None
        if self._in_use_by_player == owner_player_id:
            self._in_use_by_player = None

    async def get_stream_details(self, item_id: str, media_type: MediaType) -> StreamDetails:
        """Return StreamDetails for the live PCM stream from the DJ Dizzychesse web deck."""
        if item_id != AUDIO_SOURCE_ID:
            raise MediaNotFoundError(f"Unknown AudioSource: {item_id}")
        return StreamDetails(
            provider=self.instance_id,
            item_id=item_id,
            audio_format=AudioFormat(
                content_type=ContentType.PCM_S16LE,
                sample_rate=PCM_SAMPLE_RATE,
                bit_depth=PCM_BIT_DEPTH,
                channels=PCM_CHANNELS,
            ),
            media_type=MediaType.AUDIO_SOURCE,
            stream_type=StreamType.CUSTOM,
            stream_metadata=StreamMetadata(title="DJ Dizzychesse Live Mix"),
        )

    async def get_audio_stream(
        self, streamdetails: StreamDetails, seek_position: int = 0
    ) -> AsyncGenerator[bytes]:
        """Yield live Int16LE stereo PCM bytes pushed from the browser DJ console."""
        consumer_queue = self._in_use_by_player
        captured_session_id = self._active_session_id
        try:
            while True:
                try:
                    chunk = await asyncio.wait_for(self._pcm_queue.get(), timeout=0.05)
                    if chunk:
                        yield chunk
                except TimeoutError:
                    # Keep the stream alive with silence when decks are paused
                    yield PCM_SILENCE_CHUNK
        finally:
            if (
                self._in_use_by_player == consumer_queue
                and self._active_session_id == captured_session_id
            ):
                self._in_use_by_player = None

    def _enqueue_pcm(self, chunk: bytes) -> None:
        """Push a PCM audio frame into the live queue, dropping stale frames if full."""
        if not chunk:
            return
        if self._pcm_queue.full():
            with suppress(asyncio.QueueEmpty):
                self._pcm_queue.get_nowait()
        with suppress(asyncio.QueueFull):
            self._pcm_queue.put_nowait(chunk)

    # ------------------------------------------------------------------
    # Plugin Web Page & Relative API Routes
    # ------------------------------------------------------------------

    async def handle_page_request(self, request: web.Request, path: str) -> web.StreamResponse:
        """Serve the DJ Dizzychesse web UI and its relative API/WebSocket endpoints."""
        clean_path = path.lstrip("/")

        if clean_path in ("", "index.html"):
            return await self._serve_index()
        if clean_path == "api/state":
            return await self._handle_api_state()
        if clean_path == "api/tracks":
            return await self._handle_api_tracks(request)
        if clean_path == "api/audio":
            return await self._handle_api_audio(request)
        if clean_path == "api/image":
            return await self._handle_api_image(request)
        if clean_path == "api/players":
            return await self._handle_api_players()
        if clean_path == "api/stream/start" and request.method == "POST":
            return await self._handle_stream_start(request)
        if clean_path == "api/stream/stop" and request.method == "POST":
            return await self._handle_stream_stop()
        if clean_path == "ws/audio":
            return await self._handle_ws_audio(request)

        return web.json_response({"error": f"Unknown route: {clean_path}"}, status=404)

    async def _serve_index(self) -> web.Response:
        """Serve the standalone DJ Dizzychesse HTML/CSS/JS interface."""
        html_text = await asyncio.to_thread(UI_INDEX_PATH.read_text, encoding="utf-8")
        return web.Response(text=html_text, content_type="text/html")

    async def _handle_api_state(self) -> web.Response:
        """Return current deck assignments and live streaming status."""
        return web.json_response(
            {
                "revision": self._deck_revision,
                "decks": self._decks,
                "in_use_by_player": self._in_use_by_player,
                "ws_clients": len(self._ws_clients),
                "audio_source_uri": f"{self.instance_id}://audio_source/{AUDIO_SOURCE_ID}",
            }
        )

    async def _handle_api_tracks(self, request: web.Request) -> web.Response:
        """Search Music Assistant's library tracks for loading onto Deck A or B."""
        query = request.query.get("q", "").strip()
        try:
            limit = max(1, min(int(request.query.get("limit", "30")), 100))
        except ValueError:
            limit = 30

        tracks_ctrl = getattr(self.mass.music, "tracks", None)
        if tracks_ctrl is None:
            return web.json_response({"tracks": []})

        try:
            items = await tracks_ctrl.library_items(
                search=query or None,
                limit=limit,
                offset=0,
            )
        except TypeError:
            items = await tracks_ctrl.library_items(search=query or None, limit=limit)
        except Exception as err:
            self.logger.warning("DJ Dizzychesse track search failed: %s", err)
            return web.json_response({"tracks": [], "error": str(err)})

        return web.json_response({"tracks": [_serialize_track(t) for t in items]})

    async def _handle_api_audio(self, request: web.Request) -> web.StreamResponse:
        """Stream a Music Assistant track's audio file/bytes to the browser DJ deck."""
        uri = request.query.get("uri", "").strip()
        if not uri:
            return web.json_response({"error": "Missing uri parameter"}, status=400)

        try:
            item = await self.mass.music.get_item_by_uri(uri)
        except Exception as err:
            return web.json_response({"error": f"Track not found: {err}"}, status=404)

        mappings = list(getattr(item, "provider_mappings", None) or [])
        if not mappings:
            return web.json_response({"error": "Track has no provider mappings"}, status=404)

        # Prefer local filesystem providers for instant zero-overhead loading
        mappings.sort(
            key=lambda m: (
                0 if str(getattr(m, "provider_domain", "")).startswith("filesystem") else 1,
                0 if getattr(m, "available", True) else 1,
            )
        )

        last_err: str = "No playable provider stream available"
        for mapping in mappings:
            prov = self.mass.get_provider(mapping.provider_instance)
            if prov is None:
                continue
            try:
                details = await prov.get_stream_details(mapping.item_id, MediaType.TRACK)
            except Exception as err:
                last_err = str(err)
                continue

            if details.stream_type == StreamType.LOCAL_FILE and details.path:
                file_path = Path(details.path)
                if await asyncio.to_thread(file_path.is_file):
                    return web.FileResponse(file_path)

            if details.stream_type == StreamType.HTTP and details.path:
                async with self.mass.http_session.get(details.path) as upstream:
                    if upstream.status < 400:
                        content_type = upstream.headers.get("Content-Type", "audio/mpeg")
                        resp = web.StreamResponse(
                            status=200, headers={"Content-Type": content_type}
                        )
                        await resp.prepare(request)
                        async for chunk in upstream.content.iter_chunked(65536):
                            await resp.write(chunk)
                        await resp.write_eof()
                        return resp

            if details.stream_type == StreamType.CUSTOM:
                ext = getattr(getattr(details, "audio_format", None), "content_type", None)
                ext_val = getattr(ext, "value", "") if ext else ""
                mime = mimetypes.guess_type(f"track.{ext_val}")[0] or "audio/mpeg"
                resp = web.StreamResponse(status=200, headers={"Content-Type": mime})
                await resp.prepare(request)
                async for chunk in prov.get_audio_stream(details):
                    await resp.write(chunk)
                await resp.write_eof()
                return resp

        return web.json_response({"error": last_err}, status=502)

    async def _handle_api_image(self, request: web.Request) -> web.StreamResponse:
        """Serve cover art for a Music Assistant track so it appears on the vinyl label."""
        uri = request.query.get("uri", "").strip()
        if not uri:
            return web.Response(status=404)

        try:
            item = await self.mass.music.get_item_by_uri(uri)
        except Exception:
            return web.Response(status=404)

        img = getattr(item, "image", None)
        if img is None:
            images = getattr(getattr(item, "metadata", None), "images", None) or []
            img = images[0] if images else None
        if img is None:
            return web.Response(status=404)

        img_path = str(getattr(img, "path", "") or "")
        if not img_path:
            return web.Response(status=404)

        if img_path.startswith(("http://", "https://")):
            try:
                async with self.mass.http_session.get(img_path) as upstream:
                    if upstream.status == 200:
                        data = await upstream.read()
                        return web.Response(
                            body=data,
                            content_type=upstream.headers.get("Content-Type", "image/jpeg"),
                        )
            except Exception:
                return web.Response(status=404)

        # Resolve provider-managed image (e.g. Downtify / Local files)
        prov_id = getattr(img, "provider", None)
        prov = self.mass.get_provider(prov_id) if prov_id else None
        if prov is not None and hasattr(prov, "resolve_image"):
            try:
                resolved = await prov.resolve_image(img_path)
                if isinstance(resolved, bytes) and resolved:
                    return web.Response(body=resolved, content_type="image/jpeg")
                if isinstance(resolved, str) and await asyncio.to_thread(Path(resolved).is_file):
                    return web.FileResponse(resolved)
            except Exception:
                pass

        if await asyncio.to_thread(Path(img_path).is_file):
            return web.FileResponse(img_path)

        return web.Response(status=404)

    async def _handle_api_players(self) -> web.Response:
        """Return available Music Assistant players for live DJ broadcast."""
        players_list: list[dict[str, Any]] = []
        all_players = getattr(self.mass.players, "all", None)
        players = all_players() if callable(all_players) else []
        for player in players:
            if not getattr(player, "enabled", True):
                continue
            players_list.append(
                {
                    "player_id": str(getattr(player, "player_id", "")),
                    "name": str(
                        getattr(player, "display_name", None)
                        or getattr(player, "name", "Player")
                    ),
                    "available": bool(getattr(player, "available", False)),
                    "active": getattr(player, "player_id", None) == self._in_use_by_player,
                }
            )
        players_list.sort(key=lambda p: (not p["available"], p["name"].lower()))
        return web.json_response({"players": players_list})

    async def _handle_stream_start(self, request: web.Request) -> web.Response:
        """Start playing DJ Dizzychesse Live AudioSource on the selected MA player."""
        try:
            body = await request.json()
        except Exception:
            return web.json_response({"error": "Invalid JSON body"}, status=400)

        player_id = str(body.get("player_id") or "").strip()
        if not player_id:
            return web.json_response({"error": "Missing player_id"}, status=400)

        source_uri = f"{self.instance_id}://audio_source/{AUDIO_SOURCE_ID}"
        try:
            await self.mass.player_queues.play_media(player_id, source_uri)
        except Exception as err:
            self.logger.warning("Failed to start DJ Dizzychesse on %s: %s", player_id, err)
            return web.json_response({"error": str(err)}, status=500)

        return web.json_response({"status": "started", "player_id": player_id, "uri": source_uri})

    async def _handle_stream_stop(self) -> web.Response:
        """Stop playback on the player currently streaming DJ Dizzychesse Live."""
        if self._in_use_by_player:
            try:
                await self.mass.players.cmd_stop(self._in_use_by_player)
            except Exception as err:
                self.logger.debug("Error stopping player %s: %s", self._in_use_by_player, err)
        return web.json_response({"status": "stopped"})

    async def _handle_ws_audio(self, request: web.Request) -> web.WebSocketResponse:
        """Receive live stereo Int16LE 44.1kHz PCM audio frames from the browser DJ deck."""
        ws = web.WebSocketResponse(max_msg_size=1024 * 1024)
        await ws.prepare(request)
        self._ws_clients.add(ws)
        try:
            async for msg in ws:
                if msg.type == WSMsgType.BINARY:
                    self._enqueue_pcm(msg.data)
                elif msg.type == WSMsgType.ERROR:
                    self.logger.debug("DJ Dizzychesse WS error: %s", ws.exception())
        finally:
            self._ws_clients.discard(ws)
        return ws
