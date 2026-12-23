<div align="center">

<img src="kumaflow_brain/icon.svg?v=2" width="128" alt="KumaFlow Brain" />

# 🐻‍❄️ KumaFlow Brain · Music Assistant

**A [Music Assistant](https://music-assistant.io) plugin provider for [KumaFlow Brain](https://github.com/mrSaT13/kumaflow-brain)**

*My Wave · CLAP semantic search · Daily playlists · AI voice tools · Scrobbling*

[![License: AGPL-3.0](https://img.shields.io/badge/License-AGPL_v3-blue.svg)](LICENSE)
[![Python 3.11](https://img.shields.io/badge/python-3.11-blue?logo=python)](kumaflow_brain/)
[![Music Assistant](https://img.shields.io/badge/Music%20Assistant-plugin-41BDF5.svg)](https://music-assistant.io)
[![Stage: beta](https://img.shields.io/badge/stage-beta-yellow.svg)](#)

[🇷🇺 Русский](README.md) · English

</div>

---

> 🧩 **KumaFlow ecosystem:** 🧠 **[Brain](https://github.com/mrSaT13/kumaflow-brain)** (analysis & recommendations) + 🏠 **[HA integration](https://github.com/mrSaT13/kumaflow-brain-ha)** (sensors, buttons, services) + 🎵 **[Player](https://github.com/mrSaT13/kumaflow)** + 📱 **[Mobile](https://github.com/mrSaT13/KumaFlow_mobile)** + 🔌 **MA plugin** (this repo).

Music Assistant already indexes and streams your library via `opensubsonic`, `jellyfin`, or `emby`. This plugin does **not** duplicate the catalog or stream audio — it connects Brain's intelligence to MA: wave, CLAP search, daily playlists, and taste feedback.

## ✨ Features

| | Feature |
|---|---|
| 🌊 | **My Wave** recommendation row — dynamic queue via `POST /api/wave/continue` |
| 📻 | **KumaFlow Daily** and **CLAP Discoveries** rows in MA's Recommendations |
| 🔍 | **Semantic search** — `search()` and `get_similar_tracks()` via CLAP with keyword fallback |
| 🖱 | **Menu actions** on a track/artist: "Start Brain wave from this item" and "Similar by meaning (CLAP)" |
| 🎙 | **MCP tools for AI/voice assistants**: `play_wave`, `search_clap`, `generate_daily`; `play_wave` and `generate_daily` start playback on the selected player via `player_queues.play_media` |
| 📄 | **Provider page in MA**: main-menu entry "KumaFlow Brain" with Brain version and recent job progress |
| 🧩 | **Multiple instances** (`multi_instance`) to connect more than one Brain server |
| 📈 | **Scrobbling back to Brain** — `on_media_item_played` sends `play` / `complete` / `skip` to `/api/users/{id}/events` |
| 🌐 | **RU and EN localization** — `translations/ru.json`, `translations/en.json` |

## 🏗 Architecture

```mermaid
graph LR
  HA[Home Assistant / Assist] --> MA[Music Assistant]
  MA --> PLUGIN[kumaflow_brain<br/>plugin provider]
  MA --> LIB[opensubsonic / jellyfin / emby<br/>catalog & streaming]
  PLUGIN -->|HTTP + Bearer| BRAIN[KumaFlow Brain :8000<br/>wave · CLAP · daily]
  PLUGIN -.->|external_id mapping| LIB
  BRAIN -.->|playback events| PLUGIN
```

Brain stores `external_id` (the track id in Navidrome/Jellyfin). The plugin resolves it with `mass.music.get_library_item_by_prov_id()` to a real MA library item and returns its `uri`. Streaming, covers and playback stay in MA, and **the Navidrome password never leaves Brain**.

## ✅ Requirements

- **A running KumaFlow Brain 0.5.10+** with an analyzed library: the address is reachable from the Music Assistant container (`http://<brain-host>:8000`), plus an API token (`BRAIN_API_TOKEN` or a `wave`-scoped token from Settings → API tokens) and the `user_id`.
- **A music source in Music Assistant**: **OpenSubsonic / Navidrome** (or **Jellyfin / Emby**), already added and synced. Brain and MA must point at the same library: the plugin matches tracks by the media server's `external_id`.
- The Navidrome password is not needed by the plugin — streaming and covers stay with MA.

## 🚀 Installation

1. Make sure the requirements above are met: Brain is running, and the music source is added and synced in MA.
2. Open **Marketplace → Community** (or **Settings → Music providers → Add provider**) and choose **KumaFlow Brain**.
3. Fill in the fields:

| Field | Example | Notes |
|---|---|---|
| KumaFlow Brain URL | `http://<brain-host>:8000` | use the LAN IP or hostname from inside MA's container |
| Brain API token | `BRAIN_API_TOKEN` | or a `wave`-scoped token from Brain's web UI |
| Brain user ID | UUID from `/api/users/` | needed for wave and scrobbling |
| Music provider domain | `opensubsonic` | domain of the MA music provider indexing the same library |

> Use the provider domain that indexes your library (`opensubsonic`, `jellyfin`, `emby`), otherwise `external_id` mapping cannot resolve tracks.

## 🎙 Voice & AI tools

| Tool | Arguments | Result |
|---|---|---|
| `kumaflow_brain__play_wave` | `player` (asked by MA), `mood`, `activity`, `preset`, `count` | applies the pill, resolves the wave and plays it on the chosen player (`play_media`, `PLAY` mode) |
| `kumaflow_brain__search_clap` | `query`, `count` | semantic search, returns `uris` |
| `kumaflow_brain__generate_daily` | `player` (asked by MA), `count` | generates and plays KumaFlow Daily on the chosen player |

## 🛠 Development

```bash
python -m venv .venv && .venv\Scripts\Activate.ps1
pip install pytest aiohttp
python -m pytest -q tests       # 5 offline tests
```

With the MA development environment installed, `tests/conftest.py` automatically loads `pytest_plugins = ["music_assistant.testing"]` to boot a real local MA server with this provider.

## 📄 License

**AGPL-3.0** — same as [KumaFlow Brain](https://github.com/mrSaT13/kumaflow-brain), see [LICENSE](LICENSE).
