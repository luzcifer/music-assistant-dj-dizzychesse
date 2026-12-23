"""Pytest configuration and Music Assistant model shims for standalone testing."""

from __future__ import annotations

import logging
import sys
import types
from dataclasses import dataclass, field
from enum import StrEnum
from typing import Any


def _install_music_assistant_stubs() -> None:
    """Install minimal stubs for music_assistant_models / music_assistant if not installed."""
    if "music_assistant_models" in sys.modules:
        return
    try:
        import music_assistant_models  # noqa: F401

        return
    except ImportError:
        pass

    # --- music_assistant_models.enums ---
    enums_mod = types.ModuleType("music_assistant_models.enums")

    class MediaType(StrEnum):
        ARTIST = "artist"
        ALBUM = "album"
        TRACK = "track"
        PLAYLIST = "playlist"
        RADIO = "radio"
        AUDIO_SOURCE = "audio_source"
        UNKNOWN = "unknown"

    class ProviderFeature(StrEnum):
        BROWSE = "browse"
        SEARCH = "search"
        RECOMMENDATIONS = "recommendations"
        LIBRARY_ARTISTS = "library_artists"
        LIBRARY_ALBUMS = "library_albums"
        LIBRARY_TRACKS = "library_tracks"
        LIBRARY_PLAYLISTS = "library_playlists"
        LIBRARY_TRACKS_EDIT = "library_tracks_edit"
        LIBRARY_ALBUMS_EDIT = "library_albums_edit"
        LIBRARY_PLAYLISTS_EDIT = "library_playlists_edit"
        ARTIST_ALBUMS = "artist_albums"
        ARTIST_TOPTRACKS = "artist_toptracks"
        PLAYLIST_CREATE = "playlist_create"
        AUDIO_SOURCE = "audio_source"

    class StreamType(StrEnum):
        HTTP = "http"
        LOCAL_FILE = "local_file"
        CUSTOM = "custom"

    class ContentType(StrEnum):
        MP3 = "mp3"
        FLAC = "flac"
        AAC = "aac"
        M4A = "m4a"
        ALAC = "alac"
        OPUS = "opus"
        OGG = "ogg"
        WAV = "wav"
        PCM_S16LE = "s16le"
        UNKNOWN = "?"

        @classmethod
        def try_parse(cls, value: str) -> ContentType:
            try:
                return cls(value.lower())
            except ValueError:
                return cls.UNKNOWN

    class ImageType(StrEnum):
        THUMB = "thumb"
        FANART = "fanart"

    class ConfigEntryType(StrEnum):
        STRING = "string"
        SECURE_STRING = "secure_string"
        BOOLEAN = "boolean"
        INTEGER = "integer"
        ACTION = "action"

    enums_mod.MediaType = MediaType  # type: ignore[attr-defined]
    enums_mod.ProviderFeature = ProviderFeature  # type: ignore[attr-defined]
    enums_mod.StreamType = StreamType  # type: ignore[attr-defined]
    enums_mod.ContentType = ContentType  # type: ignore[attr-defined]
    enums_mod.ImageType = ImageType  # type: ignore[attr-defined]
    enums_mod.ConfigEntryType = ConfigEntryType  # type: ignore[attr-defined]

    # --- music_assistant_models.errors ---
    errors_mod = types.ModuleType("music_assistant_models.errors")

    class MusicAssistantError(Exception):
        pass

    class LoginFailed(MusicAssistantError):
        pass

    class MediaNotFoundError(MusicAssistantError):
        pass

    class ProviderUnavailableError(MusicAssistantError):
        pass

    class ActionUnavailable(MusicAssistantError):
        pass

    errors_mod.MusicAssistantError = MusicAssistantError  # type: ignore[attr-defined]
    errors_mod.LoginFailed = LoginFailed  # type: ignore[attr-defined]
    errors_mod.MediaNotFoundError = MediaNotFoundError  # type: ignore[attr-defined]
    errors_mod.ProviderUnavailableError = ProviderUnavailableError  # type: ignore[attr-defined]
    errors_mod.ActionUnavailable = ActionUnavailable  # type: ignore[attr-defined]

    # --- music_assistant_models.config_entries ---
    cfg_mod = types.ModuleType("music_assistant_models.config_entries")

    @dataclass
    class ConfigValueOption:
        title: str
        value: Any

    @dataclass
    class ConfigEntry:
        key: str
        type: ConfigEntryType
        label: str = ""
        default_value: Any = None
        required: bool = True
        options: list[ConfigValueOption] = field(default_factory=list)
        action: str | None = None

    @dataclass
    class ConfigActionResult:
        message: str | None = None
        translation_key: str | None = None
        translation_args: list[Any] | None = None
        url: str | None = None

    @dataclass
    class ProviderConfig:
        values: dict[str, Any] = field(default_factory=dict)

        def get_value(self, key: str, default: Any = None) -> Any:
            return self.values.get(key, default)

    cfg_mod.ConfigActionResult = ConfigActionResult  # type: ignore[attr-defined]
    cfg_mod.ConfigValueOption = ConfigValueOption  # type: ignore[attr-defined]
    cfg_mod.ConfigEntry = ConfigEntry  # type: ignore[attr-defined]
    cfg_mod.ProviderConfig = ProviderConfig  # type: ignore[attr-defined]

    # --- music_assistant_models.media_items ---
    media_mod = types.ModuleType("music_assistant_models.media_items")

    class UniqueList(list):
        def append(self, item: Any) -> None:
            if item not in self:
                super().append(item)

    @dataclass(frozen=True)
    class AudioFormat:
        content_type: ContentType = ContentType.UNKNOWN
        sample_rate: int = 44100
        bit_depth: int = 16
        channels: int = 2
        bit_rate: int = 0

    @dataclass(frozen=True)
    class MediaItemImage:
        type: ImageType
        path: str
        provider: str
        remotely_accessible: bool = False

    @dataclass
    class MediaItemMetadata:
        explicit: bool | None = None
        images: UniqueList = field(default_factory=UniqueList)

    @dataclass(frozen=True)
    class ProviderMapping:
        item_id: str
        provider_domain: str
        provider_instance: str
        available: bool = True
        audio_format: AudioFormat = field(default_factory=AudioFormat)
        url: str | None = None

    @dataclass(frozen=True)
    class ItemMapping:
        media_type: MediaType
        item_id: str
        provider: str
        name: str

    @dataclass
    class Artist:
        item_id: str
        provider: str
        name: str
        provider_mappings: set[ProviderMapping] = field(default_factory=set)
        metadata: MediaItemMetadata = field(default_factory=MediaItemMetadata)
        media_type: MediaType = MediaType.ARTIST

    @dataclass
    class Album:
        item_id: str
        provider: str
        name: str
        year: int | None = None
        artists: UniqueList = field(default_factory=UniqueList)
        provider_mappings: set[ProviderMapping] = field(default_factory=set)
        metadata: MediaItemMetadata = field(default_factory=MediaItemMetadata)
        media_type: MediaType = MediaType.ALBUM

    @dataclass
    class Track:
        item_id: str
        provider: str
        name: str
        duration: int = 0
        artists: UniqueList = field(default_factory=UniqueList)
        album: ItemMapping | Album | None = None
        track_number: int = 0
        provider_mappings: set[ProviderMapping] = field(default_factory=set)
        metadata: MediaItemMetadata = field(default_factory=MediaItemMetadata)
        media_type: MediaType = MediaType.TRACK

    @dataclass
    class Playlist:
        item_id: str
        provider: str
        name: str
        owner: str = ""
        is_editable: bool = False
        provider_mappings: set[ProviderMapping] = field(default_factory=set)
        metadata: MediaItemMetadata = field(default_factory=MediaItemMetadata)
        media_type: MediaType = MediaType.PLAYLIST

    @dataclass
    class SearchResults:
        artists: list[Artist] = field(default_factory=list)
        albums: list[Album] = field(default_factory=list)
        tracks: list[Track] = field(default_factory=list)
        playlists: list[Playlist] = field(default_factory=list)

    @dataclass
    class AudioSource:
        item_id: str
        provider: str
        name: str
        provider_mappings: set[ProviderMapping] = field(default_factory=set)
        can_play_pause: bool = False
        can_seek: bool = False
        can_next_previous: bool = False
        exclusive: bool = True
        allow_external_trigger: bool = False
        media_type: MediaType = MediaType.AUDIO_SOURCE

    media_mod.AudioSource = AudioSource  # type: ignore[attr-defined]
    media_mod.UniqueList = UniqueList  # type: ignore[attr-defined]
    media_mod.AudioFormat = AudioFormat  # type: ignore[attr-defined]
    media_mod.MediaItemImage = MediaItemImage  # type: ignore[attr-defined]
    media_mod.MediaItemMetadata = MediaItemMetadata  # type: ignore[attr-defined]
    media_mod.ProviderMapping = ProviderMapping  # type: ignore[attr-defined]
    media_mod.ItemMapping = ItemMapping  # type: ignore[attr-defined]
    media_mod.Artist = Artist  # type: ignore[attr-defined]
    media_mod.Album = Album  # type: ignore[attr-defined]
    media_mod.Track = Track  # type: ignore[attr-defined]
    media_mod.Playlist = Playlist  # type: ignore[attr-defined]
    media_mod.SearchResults = SearchResults  # type: ignore[attr-defined]
    media_mod.MediaItemType = Any  # type: ignore[attr-defined]

    # --- music_assistant_models.streamdetails ---
    stream_mod = types.ModuleType("music_assistant_models.streamdetails")

    @dataclass
    class StreamMetadata:
        title: str = ""
        artist: str | None = None
        album: str | None = None

    @dataclass
    class StreamDetails:
        provider: str
        item_id: str
        audio_format: AudioFormat
        media_type: MediaType = MediaType.TRACK
        stream_type: StreamType = StreamType.HTTP
        path: str | None = None
        data: Any = None
        stream_metadata: StreamMetadata | None = None
        allow_seek: bool = True
        can_seek: bool = True

    stream_mod.StreamMetadata = StreamMetadata  # type: ignore[attr-defined]
    stream_mod.StreamDetails = StreamDetails  # type: ignore[attr-defined]

    # --- music_assistant.models.music_provider ---
    ma_root = types.ModuleType("music_assistant")
    ma_models = types.ModuleType("music_assistant.models")
    ma_mp = types.ModuleType("music_assistant.models.music_provider")

    class MusicProvider:
        def __init__(
            self,
            mass: Any,
            manifest: Any,
            config: Any,
            supported_features: set[ProviderFeature] | None = None,
        ) -> None:
            self.mass = mass
            self.manifest = manifest
            self.config = config
            self.supported_features = supported_features or set()
            self.domain = getattr(manifest, "domain", "downtify")
            self.instance_id = getattr(config, "instance_id", f"{self.domain}--test")
            self.logger = logging.getLogger(f"music_assistant.providers.{self.domain}")

        async def handle_config_action(self, action: str) -> Any:
            raise ActionUnavailable(f"Unknown action: {action}")

    ma_mp.MusicProvider = MusicProvider  # type: ignore[attr-defined]

    ma_plugin = types.ModuleType("music_assistant.models.plugin")

    class PluginProvider(MusicProvider):
        async def handle_menu_action(
            self, action_id: str, uri: str, player_id: str | None
        ) -> Any:
            raise ActionUnavailable(f"Unknown menu action: {action_id}")

    ma_plugin.PluginProvider = PluginProvider  # type: ignore[attr-defined]

    root_models = types.ModuleType("music_assistant_models")
    sys.modules["music_assistant_models"] = root_models
    sys.modules["music_assistant_models.enums"] = enums_mod
    sys.modules["music_assistant_models.errors"] = errors_mod
    sys.modules["music_assistant_models.config_entries"] = cfg_mod
    sys.modules["music_assistant_models.media_items"] = media_mod
    sys.modules["music_assistant_models.streamdetails"] = stream_mod
    sys.modules["music_assistant"] = ma_root
    sys.modules["music_assistant.models"] = ma_models
    sys.modules["music_assistant.models.music_provider"] = ma_mp
    sys.modules["music_assistant.models.plugin"] = ma_plugin


_install_music_assistant_stubs()
