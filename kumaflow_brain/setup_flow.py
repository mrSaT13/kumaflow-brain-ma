"""Мастер настройки провайдера KumaFlow Brain."""

from __future__ import annotations

from dataclasses import replace
from typing import TYPE_CHECKING

from . import _config_entries
from .brain_client import BrainClient, BrainError

if TYPE_CHECKING:
    from music_assistant.models.setup_flow import SetupSession


async def run_setup(session: SetupSession) -> None:
    """Собрать URL/токен/пользователя и проверить связь с мозгом."""
    entries = list(_config_entries())
    errors: dict[str, str] = {}
    data = dict(session.context.setup_data)
    while True:
        form_entries = [
            replace(entry, value=data.get(entry.key, entry.value)) for entry in entries
        ]
        submitted = await session.form(form_entries, step_id="user", errors=errors or None, last_step=True)
        # Пустое поле токена при реконфигурации = оставить прежний секрет
        data.update(
            (k, v) for k, v in submitted.items()
            if k != "token" or v not in (None, "")
        )
        client = BrainClient(str(data.get("url") or ""), str(data.get("token") or ""))
        try:
            await client.health()
        except BrainError as err:
            errors = {"base": str(err)}
            continue
        finally:
            await client.close()
        try:
            await session.finish(data)
            return
        except Exception as err:  # noqa: BLE001 — SetupFlowError от сервера
            errors = {"base": str(err)}
