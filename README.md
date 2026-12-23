<div align="center">

<img src="kumaflow_brain/icon.svg?v=2" width="128" alt="KumaFlow Brain" />

# 🐻‍❄️ KumaFlow Brain · Music Assistant

**Плагин-провайдер [Music Assistant](https://music-assistant.io) для [KumaFlow Brain](https://github.com/mrSaT13/kumaflow-brain)**

*Моя волна · CLAP-поиск по смыслу · Ежедневные плейлисты · Голосовые инструменты · Скробблинг*

[![License: AGPL-3.0](https://img.shields.io/badge/License-AGPL_v3-blue.svg)](LICENSE)
[![Python 3.11](https://img.shields.io/badge/python-3.11-blue?logo=python)](kumaflow_brain/)
[![Music Assistant](https://img.shields.io/badge/Music%20Assistant-plugin-41BDF5.svg)](https://music-assistant.io)
[![Stage: beta](https://img.shields.io/badge/stage-beta-yellow.svg)](#)

[🚀 Установка](#-установка) · [✨ Что даёт](#-что-даёт) · [🏗 Архитектура](#-архитектура) · [🎙 Голос](#-голосовые-команды-и-ии) · [📖 API](#-карта-вызовов-brain) · [🛠 Разработка](#-разработка)

</div>

---

> 🧩 **Экосистема KumaFlow:** 🧠 **[Brain](https://github.com/mrSaT13/kumaflow-brain)** (серверный анализ и рекомендации) + 🏠 **[HA-интеграция](https://github.com/mrSaT13/kumaflow-brain-ha)** (сенсоры, кнопки, сервисы) + 🎵 **[Player](https://github.com/mrSaT13/kumaflow)** + 📱 **[Mobile](https://github.com/mrSaT13/KumaFlow_mobile)** + 🔌 **MA-плагин** (этот репозиторий).

**Зачем отдельный плагин?** Music Assistant уже умеет индексировать и играть библиотеку через `opensubsonic`, `jellyfin`, `emby`. Этот плагин **не дублирует каталог и не тянет стрим** — он подключает к MA «мозг»: волну, CLAP-поиск, ежедневные подборки и обучение вкуса.

## ✨ Что даёт

| | Возможность |
|---|---|
| 🌊 | **Строка рекомендаций «Моя волна»** — динамическая очередь `POST /api/wave/continue` с пилюлями настроения и занятия |
| 📻 | **«KumaFlow Daily»** и **«Открытия CLAP»** — строки рекомендаций в интерфейсе MA (`get_recommendations`) |
| 🔍 | **Поиск по смыслу** — `search()` и `get_similar_tracks()` через CLAP-эмбеддинги с fallback на keyword |
| 🖱 | **Контекстные действия** в меню трека/артиста: «Волна Brain по этому элементу» (`/api/wave/seed`) и «Похоже по смыслу (CLAP)» |
| 🎙 | **Инструменты для ИИ/голоса** (MCP): `play_wave`, `search_clap`, `generate_daily` — работают через Assist Home Assistant и ИИ-ассистента MA; `play_wave` и `generate_daily` **сами запускают очередь** на выбранном плеере через `player_queues.play_media` |
| 📄 | **Страница провайдера в MA** — в главном меню «KumaFlow Brain»: версия мозга и таблица последних фаз задач с прогрессом |
| 🧩 | **Несколько экземпляров** (`multi_instance`) — можно подключить несколько серверов Brain и выбирать их в меню/инструментах |
| 📈 | **Скробблинг обратно в мозг** — `on_media_item_played` шлёт `play` / `complete` / `skip` в `/api/users/{id}/events`, замыкая обучение вкуса |
| 🌐 | **RU и EN локализация** — `translations/ru.json` и `translations/en.json` |

## 🏗 Архитектура

```mermaid
graph LR
  HA[Home Assistant / Assist] --> MA[Music Assistant]
  MA --> PLUGIN[kumaflow_brain<br/>plugin-провайдер]
  MA --> LIB[opensubsonic / jellyfin / emby<br/>каталог и стрим]
  PLUGIN -->|HTTP + Bearer| BRAIN[KumaFlow Brain :8000<br/>волна · CLAP · daily]
  PLUGIN -.->|маппинг по external_id| LIB
  BRAIN -.->|события прослушивания| PLUGIN
```

**Ключевой момент — маппинг по `external_id`.** Brain хранит `external_id` = идентификатор трека в Navidrome/Jellyfin. Плагин через `mass.music.get_library_item_by_prov_id()` находит тот же трек в музыкальном провайдере MA и возвращает его настоящий `uri`. Благодаря этому:

- воспроизведение, обложки и стрим остаются в MA;
- **пароль/токен Navidrome не нужен ни плагину, ни клиентам**;
- все возвращённые элементы — обычные библиотечные треки MA с корректными `provider_mappings`.

## ✅ Требования

- **Запущенный KumaFlow Brain 0.5.10+** с проанализированной библиотекой: адрес доступен из контейнера Music Assistant (`http://<brain-host>:8000`), есть API-токен (`BRAIN_API_TOKEN` или токен со скоупом `wave` из Настройки → API-токены) и `user_id` нужного пользователя.
- **Источник музыки в Music Assistant**: **OpenSubsonic / Navidrome** (или **Jellyfin / Emby**), уже добавленный в MA и синхронизированный. Brain и MA должны смотреть на одну и ту же библиотеку: плагин связывает треки по `external_id` медиасервера.
- Пароль Navidrome плагину не нужен — стрим и обложки остаются на стороне MA.

## 🚀 Установка

1. Убедись, что выполнены требования выше: Brain запущен, источник музыки добавлен в MA и синхронизирован.
2. Открой **Marketplace → Community** (или **Settings → Music providers → Add provider**) и выбери **KumaFlow Brain**.
3. Заполни поля:

| Поле | Пример | Пояснение |
|---|---|---|
| KumaFlow Brain URL | `http://<brain-host>:8000` | из контейнера MA `localhost` — это сам контейнер, нужен LAN-IP |
| Brain API token | `BRAIN_API_TOKEN` | или токен со скоупом `wave` из Настройки → API-токены Brain |
| Brain user ID | UUID из `/api/users/` | нужен для волны и скробблинга |
| Music provider domain | `opensubsonic` | домен провайдера MA с той же библиотекой |

> Укажи тот же домен провайдера, который индексирует библиотеку (`opensubsonic`, `jellyfin`, `emby`), иначе маппинг `external_id` не найдёт треки.

## ✨ Как пользоваться

**Строки рекомендаций:** в MA открой **Recommendations** и включи строки «Моя волна», «KumaFlow Daily», «Открытия CLAP» (по умолчанию выключены, как требуют правила MA). Нажми на строку — MA запросит у Brain очередь и отобразит треки из своей библиотеки.

**Контекстное меню:** правый клик по треку → **KumaFlow Brain → «Волна Brain по этому элементу»** или **«Похоже по смыслу (CLAP)»**.

## 🎙 Голосовые команды и ИИ

Плагин объявляет 3 MCP-инструмента, которые MA отдаёт ассистентам (включая **Home Assistant Assist**):

| Инструмент | Аргументы | Что делает |
|---|---|---|
| `kumaflow_brain__play_wave` | `player` (спрашивает MA), `mood`, `activity`, `preset`, `count` | применяет пилюлю, получает очередь волны и **запускает её на выбранном плеере** (`play_media`, режим `PLAY`) |
| `kumaflow_brain__search_clap` | `query`, `count` | CLAP-поиск по смыслу, возвращает `uris` |
| `kumaflow_brain__generate_daily` | `player` (спрашивает MA), `count` | генерирует KumaFlow Daily и **запускает на выбранном плеере** |

Пример фразы: *«Включи спокойную волну на кухне»* → ассистент вызывает `play_wave {player: "kitchen", mood: "calm"}` → плагин получает очередь из Brain, маппит `external_id` → `library://track/...` и вызывает `player_queues.play_media(player_id, uris, option=PLAY)`. В ответе: `{ok, playing, count, uris}`.

> `player_id` проверяет сам сервер MA (и права пользователя) до вызова плагина; для `search_clap` плеер не нужен.

## 📖 Карта вызовов Brain

| Метод плагина | Эндпоинт Brain 0.5.10 |
|---|---|
| `health()`, `version()` | `GET /api/health`, `/api/version` |
| `wave_continue()` | `POST /api/wave/continue` |
| `wave_preset()` | `POST /api/wave/preset` |
| `wave_seed()` | `POST /api/wave/seed` |
| `cold_start()` | `GET /api/analysis/cold-start` |
| `generate_daily()` | `POST /api/playlists/generate-daily` |
| `search_by_text()` | `POST /api/analysis/search-by-text` |
| `recommend_by_track()` | `GET /api/analysis/recommend/by-track/{track_id}` |
| `get_track()` | `GET /api/tracks/{track_id}` (добирает `external_id` для CLAP-поиска) |
| `push_events()` | `POST /api/users/{user_id}/events` |

## ⚠️ Ограничения

- Перенос очереди между устройствами (handoff) через `/api/wave/publish` пока не поддерживается: MA играет очередь сам, а Brain получает только события прослушивания.
- Плагин работает с уже настроенным медиасервером в Music Assistant: каталог, обложки и стриминг остаются его задачей.

## 🛠 Разработка

```bash
python -m venv .venv && .venv\Scripts\Activate.ps1
pip install pytest aiohttp
python -m pytest -q tests       # 5 тестов: манифест, клиент, рекомендации, MCP, скроббл
```

Структура:

```
kumaflow-brain-ma/
├── kumaflow_brain/
│   ├── __init__.py          # setup() + KumaFlowBrainProvider(PluginProvider)
│   ├── brain_client.py      # асинхронный клиент Brain 0.5.10
│   ├── setup_flow.py        # мастер настройки
│   ├── manifest.json        # type: plugin, provides, menu_actions, mcp_tools, page
│   ├── strings.json         # базовые тексты (EN)
│   ├── icon.svg             # иконка (≤ 5 КБ, только drawing)
│   └── translations/        # en.json, ru.json
├── tests/                   # офлайн-тесты на заглушках + music_assistant.testing
├── pyproject.toml
└── LICENSE                  # AGPL-3.0 (как KumaFlow Brain)
```

При наличии окружения разработки MA (`uv sync` из шаблона community-provider) `tests/conftest.py` автоматически подключает `pytest_plugins = ["music_assistant.testing"]` и поднимает настоящий сервер с локальным провайдером.

## 📄 Лицензия

**AGPL-3.0** — как [KumaFlow Brain](https://github.com/mrSaT13/kumaflow-brain), см. [LICENSE](LICENSE).

Проблемы и идеи — в [issues](https://github.com/mrSaT13/kumaflow-brain-ma/issues).
