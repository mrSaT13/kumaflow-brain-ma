"""Общая настройка тестов.

В среде разработки Music Assistant (см. README) доступен фикстурный плагин
`music_assistant.testing`, который поднимает реальный сервер с локальным
провайдером. Без MA unit-тесты этого репозитория работают на заглушках.
"""

from __future__ import annotations

import importlib.util
import sys
import types
from dataclasses import dataclass
from enum import Enum


def _install_ma_stubs() -> None:
    """Минимальные заглушки API Music Assistant для офлайн-тестов."""
    try:
        import music_assistant_models.config_entries  # noqa: F401
        import music_assistant.models.music_provider  # noqa: F401
        return
    except ImportError:
        pass

    class ProviderFeature(Enum):
        RECOMMENDATIONS = "recommendations"
        SIMILAR_TRACKS = "similar_tracks"
        SEARCH = "search"
        SCROBBLE = "scrobble"

    class MediaType(Enum):
        TRACK = "track"
        FOLDER = "folder"
        ARTIST = "artist"
        UNKNOWN = "unknown"

    class ConfigEntryType(Enum):
        STRING = "string"
        SECURE_STRING = "secure_string"

    class QueueOption(Enum):
        PLAY = "play"
        REPLACE = "replace"
        NEXT = "next"
        REPLACE_NEXT = "replace_next"
        ADD = "add"

    @dataclass
    class ConfigEntry:
        key: str
        type: ConfigEntryType
        label: str = ""
        required: bool = False
        description: str = ""
        default_value: object = None
        value: object = None

    @dataclass
    class _Base:
        item_id: str
        provider: str
        name: str
        uri: str = ""

    @dataclass
    class UniqueList(list):
        pass

    @dataclass
    class RecommendationFolder(_Base):
        subtitle: str | None = None
        icon: str | None = None
        enabled_by_default: bool = False

    class PluginProvider:
        def __init__(self, mass, manifest, config, features):
            self.mass = mass
            self.manifest = manifest
            self.config = config
            self.features = features
            self.instance_id = "kumaflow_brain"

        def get_setup_value(self, key, default=None):
            return (self.config or {}).get(key, default)

    mods = {
        "music_assistant_models": {},
        "music_assistant_models.enums": {
            "ProviderFeature": ProviderFeature,
            "MediaType": MediaType,
            "ConfigEntryType": ConfigEntryType,
            "QueueOption": QueueOption,
        },
        "music_assistant_models.config_entries": {
            "ConfigEntry": ConfigEntry,
            "ConfigEntryType": ConfigEntryType,
        },
        "music_assistant_models.media_items": {
            "RecommendationFolder": RecommendationFolder,
            "UniqueList": UniqueList,
        },
        "music_assistant": {},
        "music_assistant.models": {},
        "music_assistant.models.plugin": {"PluginProvider": PluginProvider},
        "music_assistant_models.errors": {
            "ProviderUnavailableError": type("ProviderUnavailableError", (Exception,), {}),
        },
    }
    for name, attrs in mods.items():
        m = types.ModuleType(name)
        for k, v in attrs.items():
            setattr(m, k, v)
        sys.modules[name] = m


_install_ma_stubs()

try:
    if importlib.util.find_spec("music_assistant.testing") is not None:
        pytest_plugins = ["music_assistant.testing"]
except ModuleNotFoundError:
    pass
