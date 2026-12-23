"""Music Assistant plugin-провайдер для KumaFlow Brain.

Brain отдаёт рекомендации/волну/CLAP-поиск, а каталог и стриминг остаются
за обычным music-провайдером MA (opensubsonic / jellyfin / emby).
Связка идёт по `external_id` (идентификатор трека в медиасервере), поэтому
пароль Navidrome не нужен ни плагину, ни клиентам.
"""

from __future__ import annotations

import logging
from typing import TYPE_CHECKING, Any

from music_assistant_models.config_entries import ConfigEntry, ConfigEntryType
from music_assistant_models.enums import MediaType, ProviderFeature
from music_assistant_models.media_items import RecommendationFolder, UniqueList

from music_assistant.models.music_provider import PluginProvider

from .brain_client import BrainClient, BrainError

if TYPE_CHECKING:
    from music_assistant_models.config_entries import ConfigActionResult
    from music_assistant_models.provider import ProviderManifest
    from music_assistant.mass import MusicAssistant
    from music_assistant.models import ProviderInstanceType
    from music_assistant.models.config_entries import ProviderConfig

_LOGGER = logging.getLogger(__name__)

CONF_URL = "url"
CONF_TOKEN = "token"
CONF_USER_ID = "user_id"
CONF_LIBRARY_PROVIDER = "library_provider"
DEFAULT_LIBRARY_PROVIDER = "opensubsonic"

SUPPORTED_FEATURES = {
    ProviderFeature.RECOMMENDATIONS,
    ProviderFeature.SIMILAR_TRACKS,
    ProviderFeature.SEARCH,
    ProviderFeature.SCROBBLE,
}

# Стабильные id строк рекомендаций: от них зависят настройки пользователя
# в MA (включена/выключена, порядок). Менять нельзя.
ROW_WAVE = "kf_wave"
ROW_DAILY = "kf_daily"
ROW_CLAP = "kf_clap"

RECOMMENDATION_ROWS: tuple[tuple[str, str, str, str], ...] = (
    (ROW_WAVE, "Моя волна", "Динамическая очередь KumaFlow Brain", "mdi:waves"),
    (ROW_DAILY, "KumaFlow Daily", "Ежедневная подборка по вкусу", "mdi:calendar-today"),
    (ROW_CLAP, "Открытия CLAP", "Похоже по смыслу и аудио", "mdi:brain"),
)


def _config_entries() -> tuple[ConfigEntry, ...]:
    return (
        ConfigEntry(key=CONF_URL, type=ConfigEntryType.STRING,
                    label="KumaFlow Brain URL", required=True,
                    description="Например http://<brain-host>:8000 (из контейнера MA — LAN-IP)"),
        ConfigEntry(key=CONF_TOKEN, type=ConfigEntryType.SECURE_STRING,
                    label="Brain API token", required=True,
                    description="BRAIN_API_TOKEN или токен со скоупом wave из веб-UI Brain"),
        ConfigEntry(key=CONF_USER_ID, type=ConfigEntryType.STRING,
                    label="Brain user ID", required=False,
                    description="ID пользователя для волны и скробблинга"),
        ConfigEntry(key=CONF_LIBRARY_PROVIDER, type=ConfigEntryType.STRING,
                    label="Music provider domain", required=True,
                    default_value=DEFAULT_LIBRARY_PROVIDER,
                    description="Провайдер каталога MA с теми же external_id: opensubsonic / jellyfin / emby"),
    )


async def setup(
    mass: MusicAssistant, manifest: ProviderManifest, config: ProviderConfig
) -> ProviderInstanceType:
    """Создать экземпляр провайдера и проверить связь с мозгом."""
    provider = KumaFlowBrainProvider(mass, manifest, config, SUPPORTED_FEATURES)
    try:
        await provider.brain.health()
    except BrainError as err:
        await provider.brain.close()
        raise RuntimeError(f"KumaFlow Brain недоступен: {err}") from err
    return provider


class KumaFlowBrainProvider(PluginProvider):
    """Плагин-провайдер Brain: рекомендации, похожие треки, инструменты ИИ, скроббл."""

    def __init__(self, mass, manifest, config, features) -> None:
        super().__init__(mass, manifest, config, features)
        self.brain = BrainClient(
            url=str(config.get(CONF_URL) or ""),
            token=str(config.get(CONF_TOKEN) or ""),
        )
        self._user_id = str(config.get(CONF_USER_ID) or "")
        self._library_provider = str(config.get(CONF_LIBRARY_PROVIDER) or DEFAULT_LIBRARY_PROVIDER)

    async def get_config_entries(self) -> tuple[ConfigEntry, ...]:
        return _config_entries()

    async def loaded_in_mass(self) -> None:
        try:
            info = await self.brain.version()
            _LOGGER.info("KumaFlow Brain подключён: %s", info.get("version"))
        except BrainError as err:
            _LOGGER.warning("KumaFlow Brain не ответил при загрузке: %s", err)

    async def unload(self, is_removed: bool = False) -> None:
        await self.brain.close()

    # --- маппинг Brain -> Music Assistant --------------------------------

    async def _resolve_tracks(self, raw_items: list[dict[str, Any]]) -> UniqueList:
        """Превратить строки ответа Brain в элементы библиотеки MA по external_id."""
        result: UniqueList = UniqueList()
        for row in raw_items:
            if not isinstance(row, dict):
                continue
            ext_id = row.get("external_id")
            if not ext_id and row.get("track_id"):
                # /api/analysis/search-by-text отдаёт track_id (uuid Brain),
                # а не external_id — добираем один трек.
                try:
                    detail = await self.brain.get_track(str(row["track_id"]))
                    ext_id = detail.get("external_id")
                except BrainError:
                    continue
            if not ext_id:
                continue
            item = await self.mass.music.get_library_item_by_prov_id(
                MediaType.TRACK, str(ext_id), self._library_provider
            )
            if item is not None:
                result.append(item)
        return result

    async def _queue(self, data: dict[str, Any]) -> UniqueList:
        rows = data.get("tracks") or data.get("items") or []
        if not isinstance(rows, list):
            return UniqueList()
        return await self._resolve_tracks(rows[:50])

    # --- PluginProvider: рекомендации ------------------------------------

    async def get_recommendations(self) -> list[RecommendationFolder]:
        """Быстрые дескрипторы строк — без обращений к Brain."""
        return [
            RecommendationFolder(
                item_id=row_id,
                provider=self.instance_id,
                name=name,
                subtitle=subtitle,
                icon=icon,
                enabled_by_default=False,
            )
            for row_id, name, subtitle, icon in RECOMMENDATION_ROWS
        ]

    async def get_recommendation_items(self, item_id: str) -> UniqueList:
        if not self._user_id and item_id in (ROW_WAVE, ROW_DAILY):
            return UniqueList()
        try:
            if item_id == ROW_WAVE:
                data = await self.brain.wave_continue(self._user_id, count=30)
            elif item_id == ROW_DAILY:
                data = await self.brain.cold_start(self._user_id, n=30)
            elif item_id == ROW_CLAP:
                data = await self.brain.search_by_text("открытия для настроения", top_k=30)
            else:
                return UniqueList()
            return await self._queue(data)
        except BrainError as err:
            _LOGGER.warning("KumaFlow Brain recommendation %s failed: %s", item_id, err)
            return UniqueList()

    # --- PluginProvider: похожие треки и поиск ---------------------------

    async def get_similar_tracks(self, track: Any, limit: int = 25) -> list[Any]:
        """«Похоже по звуку/смыслу» через /api/analysis/recommend/by-track."""
        ext_id = None
        for mapping in getattr(track, "provider_mappings", set()) or ():
            prov = getattr(mapping, "provider_domain", None)
            if prov in (self._library_provider, "opensubsonic", "jellyfin", "emby"):
                ext_id = getattr(mapping, "item_id", None)
                if ext_id:
                    break
        if not ext_id:
            return []
        try:
            data = await self.brain.recommend_by_track(str(ext_id), n=limit)
            items = await self._resolve_tracks(data.get("items") or data.get("tracks") or [])
            return list(items)
        except BrainError as err:
            _LOGGER.warning("KumaFlow Brain similar tracks failed: %s", err)
            return []

    async def search(self, query: str, media_type: MediaType | None = None) -> UniqueList:
        """CLAP-поиск по смыслу (fallback на keyword в Brain)."""
        if media_type not in (None, MediaType.TRACK):
            return UniqueList()
        try:
            data = await self.brain.search_by_text(query, top_k=25)
            return await self._queue(data)
        except BrainError as err:
            _LOGGER.warning("KumaFlow Brain search failed: %s", err)
            return UniqueList()

    # --- PluginProvider: menu actions ------------------------------------

    async def handle_menu_action(
        self, action_id: str, uri: str, player_id: str | None
    ) -> ConfigActionResult | None:
        """Действия из контекстного меню трека/артиста."""
        from music_assistant_models.config_entries import ConfigActionResult

        if action_id not in ("brain_wave", "brain_similar"):
            return None
        try:
            item = await self.mass.music.get_item_by_uri(uri)
        except Exception as err:  # noqa: BLE001
            raise RuntimeError(f"Не удалось найти элемент: {err}") from err

        ext_id = None
        for mapping in getattr(item, "provider_mappings", set()) or ():
            if getattr(mapping, "provider_domain", None) == self._library_provider:
                ext_id = getattr(mapping, "item_id", None)
                break
        if not ext_id:
            return ConfigActionResult(message="Трек не найден в подключённом медиасервере")

        try:
            if action_id == "brain_wave":
                kind = "artist" if str(uri).startswith("library://artist") else "track"
                data = await self.brain.wave_seed(kind, str(ext_id))
                tracks = await self._queue(data)
                return ConfigActionResult(
                    message=f"Волна по «{item.name}»: подобрано {len(tracks)} треков"
                )
            data = await self.brain.recommend_by_track(str(ext_id), n=20)
            tracks = await self._resolve_tracks(data.get("items") or data.get("tracks") or [])
            return ConfigActionResult(
                message=f"Похоже по смыслу на «{item.name}»: {len(tracks)} треков"
            )
        except BrainError as err:
            return ConfigActionResult(message=f"KumaFlow Brain: {err}")

    # --- PluginProvider: MCP tools (HA Assist / ИИ-ассистент MA) ----------

    async def handle_mcp_tool(
        self, tool_id: str, arguments: dict[str, Any], player_id: str | None
    ) -> dict[str, Any]:
        """Инструменты для голосового/ИИ-ассистента через MCP-сервер MA."""
        if tool_id == "play_wave":
            if not self._user_id:
                return {"ok": False, "error": "Не задан Brain user ID в настройках провайдера"}
            preset = arguments.get("mood") or arguments.get("preset")
            settings: dict[str, Any] = {}
            if arguments.get("mood"):
                settings["mood"] = arguments["mood"]
            if arguments.get("activity"):
                settings["activity"] = arguments["activity"]
            if preset:
                try:
                    await self.brain.wave_preset(self._user_id, str(preset))
                except BrainError as err:
                    return {"ok": False, "error": str(err)}
            try:
                data = await self.brain.wave_continue(
                    self._user_id,
                    count=int(arguments.get("count") or 20),
                    settings=settings,
                )
                items = await self._queue(data)
            except BrainError as err:
                return {"ok": False, "error": str(err)}
            return {
                "ok": True,
                "preset": preset,
                "settings": settings,
                "count": len(items),
                "uris": [str(item.uri) for item in items],
            }

        if tool_id == "search_clap":
            q = str(arguments.get("query") or "").strip()
            if not q:
                return {"ok": False, "error": "Пустой запрос"}
            try:
                data = await self.brain.search_by_text(q, top_k=int(arguments.get("count") or 15))
                items = await self._queue(data)
            except BrainError as err:
                return {"ok": False, "error": str(err)}
            return {
                "ok": True,
                "mode": data.get("mode"),
                "count": len(items),
                "uris": [str(item.uri) for item in items],
            }

        if tool_id == "generate_daily":
            try:
                data = await self.brain.generate_daily(n=int(arguments.get("count") or 30))
                items = await self._queue(data)
            except BrainError as err:
                return {"ok": False, "error": str(err)}
            return {"ok": True, "count": len(items), "uris": [str(item.uri) for item in items]}

        return {"ok": False, "error": f"Неизвестный инструмент: {tool_id}"}

    # --- PluginProvider: скробблинг обратно в Brain ----------------------

    async def on_media_item_played(self, report: Any) -> None:
        """Отправить play/complete/skip в Brain для обучения вкуса."""
        if not self._user_id:
            return
        # MA может вызвать отчёт до loaded_in_mass — проверяем готовность
        if getattr(self, "brain", None) is None:
            return
        item = getattr(report, "media_item", None) or getattr(report, "item", None)
        if item is None:
            return
        ext_id = None
        for mapping in getattr(item, "provider_mappings", set()) or ():
            if getattr(mapping, "provider_domain", None) == self._library_provider:
                ext_id = getattr(mapping, "item_id", None)
                break
        if not ext_id:
            return
        action = "play"
        if bool(getattr(report, "is_completed", False)):
            action = "complete"
        elif bool(getattr(report, "is_playing", False)) is False:
            position = getattr(report, "position", None)
            action = "skip" if position is not None and position < 30 else "complete"
        event = {
            "track_id": str(ext_id),
            "action": action,
            "position_sec": getattr(report, "position", None),
        }
        try:
            await self.brain.push_events(self._user_id, [event])
        except BrainError as err:
            _LOGGER.debug("KumaFlow Brain scrobble failed: %s", err)
