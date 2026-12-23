"""Асинхронный клиент KumaFlow Brain 0.5.10 для Music Assistant.

Только read-запросы к каталогу/рекомендациям и запись событий прослушивания.
Секреты (BRAIN_API_TOKEN) не логируются и не покидают процесс MA.
"""

from __future__ import annotations

from typing import Any

import aiohttp


class BrainError(Exception):
    """Ошибка обращения к KumaFlow Brain."""


class BrainClient:
    def __init__(
        self,
        url: str,
        token: str,
        timeout: float = 30.0,
        session: aiohttp.ClientSession | None = None,
    ) -> None:
        self._base = url.rstrip("/")
        self._token = token.strip()
        self._timeout = aiohttp.ClientTimeout(total=timeout)
        self._session = session

    @property
    def _sess(self) -> aiohttp.ClientSession:
        if self._session is None or self._session.closed:
            self._session = aiohttp.ClientSession(timeout=self._timeout)
        return self._session

    async def close(self) -> None:
        if self._session is not None and not self._session.closed:
            await self._session.close()
        self._session = None

    def _headers(self) -> dict[str, str]:
        headers = {"Accept": "application/json"}
        if self._token:
            headers["Authorization"] = f"Bearer {self._token}"
        return headers

    async def _request(
        self,
        method: str,
        path: str,
        *,
        json: dict[str, Any] | None = None,
        params: dict[str, Any] | None = None,
        timeout: float | None = None,
    ) -> Any:
        try:
            async with self._sess.request(
                method,
                f"{self._base}{path}",
                headers=self._headers(),
                json=json,
                params=params,
                timeout=aiohttp.ClientTimeout(total=timeout) if timeout else self._timeout,
            ) as resp:
                text = await resp.text()
                if resp.status >= 400:
                    raise BrainError(f"{method} {path} -> HTTP {resp.status}: {text[:200]}")
                if not text:
                    return None
                return await resp.json(content_type=None)
        except aiohttp.ClientError as err:
            raise BrainError(f"{method} {path} -> {err}") from err

    # --- служебное -------------------------------------------------------

    async def health(self) -> dict[str, Any]:
        return await self._request("GET", "/api/health")

    async def version(self) -> dict[str, Any]:
        return await self._request("GET", "/api/version")

    async def scan_runs(self) -> list[dict[str, Any]]:
        """Последние фоновые задачи (цепочки пачек уже свёрнуты мозгом)."""
        data = await self._request("GET", "/api/scan/runs")
        if isinstance(data, dict):
            return data.get("runs") or []
        return data or []

    async def now_playing(self, user_id: str | None = None) -> dict[str, Any]:
        params: dict[str, Any] = {}
        if user_id:
            params["user_id"] = user_id
        return await self._request("GET", "/api/now-playing/", params=params)

    # --- рекомендации и поиск ---------------------------------------------

    async def wave_continue(self, user_id: str, *, count: int = 30,
                            settings: dict[str, Any] | None = None) -> dict[str, Any]:
        return await self._request(
            "POST", "/api/wave/continue",
            json={"user_id": user_id, "queue": [], "count": count, "settings": settings or {}},
            timeout=120.0,
        )

    async def wave_preset(self, user_id: str, preset: str) -> dict[str, Any]:
        return await self._request(
            "POST", "/api/wave/preset", json={"user_id": user_id, "preset": preset}
        )

    async def wave_seed(self, kind: str, item_id: str) -> dict[str, Any]:
        """Радио по треку/артисту: POST /api/wave/seed."""
        return await self._request(
            "POST", "/api/wave/seed", json={"kind": kind, "id": item_id}, timeout=120.0
        )

    async def cold_start(self, user_id: str | None = None, *, n: int = 30) -> dict[str, Any]:
        params: dict[str, Any] = {"n": n}
        if user_id:
            params["user_id"] = user_id
        return await self._request("GET", "/api/analysis/cold-start", params=params)

    async def generate_daily(self, *, n: int = 30) -> dict[str, Any]:
        return await self._request("POST", "/api/playlists/generate-daily",
                                   json={"n": n}, timeout=600.0)

    async def search_by_text(self, q: str, *, top_k: int = 20) -> dict[str, Any]:
        return await self._request(
            "POST", "/api/analysis/search-by-text", json={"q": q, "top_k": top_k}
        )

    async def recommend_by_track(self, track_id: str, *, n: int = 20) -> dict[str, Any]:
        return await self._request(
            "GET", f"/api/analysis/recommend/by-track/{track_id}", params={"n": n}
        )

    async def get_track(self, track_id: str) -> dict[str, Any]:
        """Нужен, чтобы достать external_id для результатов CLAP-поиска."""
        return await self._request("GET", f"/api/tracks/{track_id}")

    async def push_events(self, user_id: str, events: list[dict[str, Any]]) -> dict[str, Any]:
        """Скробблинг: [{track_id|external_id, action, position_sec}]."""
        return await self._request(
            "POST", f"/api/users/{user_id}/events", json={"events": events}
        )
