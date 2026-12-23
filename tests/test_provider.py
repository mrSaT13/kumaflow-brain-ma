"""Тесты манифеста и логики провайдера на заглушках Music Assistant."""

from __future__ import annotations

import asyncio
import json
import sys
import types
from dataclasses import dataclass, field
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
PKG = ROOT / "kumaflow_brain"


from kumaflow_brain import (  # noqa: E402
    CONF_LIBRARY_PROVIDER,
    CONF_TOKEN,
    CONF_URL,
    CONF_USER_ID,
    KumaFlowBrainProvider,
    RECOMMENDATION_ROWS,
)


def test_manifest_rules():
    man = json.loads((PKG / "manifest.json").read_text(encoding="utf-8"))
    assert man["type"] == "plugin"
    assert man["domain"] == "kumaflow_brain"
    assert man["stage"] == "beta"
    assert set(man["provides"]) == {"recommendations", "scrobble", "assistant"}
    assert man.get("has_setup_flow") is True
    assert man.get("multi_instance") is True
    assert len(man["mcp_tools"]) <= 10
    assert len(man["menu_actions"]) <= 10
    for a in man["menu_actions"]:
        assert len(a["label"]) <= 40
        assert a["icon"].startswith("mdi-")
    for t in man["mcp_tools"]:
        assert len(t["description"]) <= 300
        assert t["scope"] in ("library.read", "queues.control", "library.write")
    icon = PKG / "icon.svg"
    assert icon.stat().st_size <= 5120
    assert "<svg" in icon.read_text(encoding="utf-8")
    for lang in ("en", "ru"):
        strings = json.loads((PKG / "translations" / f"{lang}.json").read_text(encoding="utf-8"))
        assert set(strings["menu_actions"]) == {a["id"] for a in man["menu_actions"]}


class FakeMusic:
    def __init__(self):
        self.mapped = {"ext1": types.SimpleNamespace(item_id="ext1", provider="opensubsonic", name="Track 1", uri="library://track/opensubsonic/ext1")}

    async def get_library_item_by_prov_id(self, media_type, item_id, provider):
        return self.mapped.get(item_id)

    async def get_item_by_uri(self, uri):
        for item in self.mapped.values():
            if item.uri == uri:
                return item
        return None


class FakePlayerQueues:
    def __init__(self):
        self.calls = []

    async def play_media(self, queue_id, media, option=None):
        self.calls.append((queue_id, media, option))


class FakeMass:
    def __init__(self):
        self.music = FakeMusic()
        self.player_queues = FakePlayerQueues()


class FakeBrain:
    def __init__(self):
        self.calls = []

    async def wave_preset(self, user_id, preset):
        self.calls.append(("wave_preset", user_id, preset))
        return {"ok": True}

    async def wave_continue(self, user_id, *, count=20, settings=None):
        self.calls.append(("wave_continue", user_id, count, settings))
        return {"tracks": [{"external_id": "ext1", "title": "Track 1"}]}

    async def search_by_text(self, q, *, top_k=20):
        self.calls.append(("search_by_text", q, top_k))
        return {"items": [{"track_id": "uuid-1", "title": "Track 1"}], "mode": "keyword"}

    async def get_track(self, track_id):
        self.calls.append(("get_track", track_id))
        return {"external_id": "ext1"}

    async def push_events(self, user_id, events):
        self.calls.append(("push_events", user_id, events))
        return {"ok": True}


def _provider():
    cfg = {
        CONF_URL: "http://brain:8000",
        CONF_TOKEN: "tok",
        CONF_USER_ID: "user-1",
        CONF_LIBRARY_PROVIDER: "opensubsonic",
    }
    p = KumaFlowBrainProvider(FakeMass(), None, cfg, set())
    p.brain = FakeBrain()
    return p


def test_recommendation_descriptors():
    p = _provider()
    rows = asyncio.run(p.get_recommendations())
    assert [r.item_id for r in rows] == [r[0] for r in RECOMMENDATION_ROWS]
    assert all(not r.enabled_by_default for r in rows)


def test_mcp_play_wave_and_clap():
    p = _provider()
    out = asyncio.run(p.handle_mcp_tool("play_wave", {"preset": "calm", "count": 10}, "player-1"))
    assert out["ok"] is True
    assert out["playing"] is True
    assert out["uris"] == ["library://track/opensubsonic/ext1"]
    assert ("wave_preset", "user-1", "calm") in p.brain.calls
    assert p.mass.player_queues.calls == [
        ("player-1", ["library://track/opensubsonic/ext1"], __import__("music_assistant_models.enums", fromlist=["QueueOption"]).QueueOption.PLAY)
    ]

    out2 = asyncio.run(p.handle_mcp_tool("search_clap", {"query": "грустный инди"}, None))
    assert out2["ok"] is True
    assert out2["mode"] == "keyword"
    assert ("get_track", "uuid-1") in p.brain.calls
    assert out2["uris"] == ["library://track/opensubsonic/ext1"]


def test_scrobble_action():
    @dataclass(frozen=True)
    class Mapping:
        provider_domain: str
        item_id: str

    p = _provider()
    item = types.SimpleNamespace(
        uri="library://track/opensubsonic/ext1",
        provider_mappings={Mapping("opensubsonic", "ext1")},
    )
    p.mass.music.mapped["ext1"] = item

    # прогресс-репорт в начале воспроизведения -> один play
    play = types.SimpleNamespace(uri=item.uri, is_playing=True, fully_played=False, seconds_played=5)
    asyncio.run(p.on_media_item_played(play))
    asyncio.run(p.on_media_item_played(play))
    plays = [c for c in p.brain.calls if c[0] == "push_events"]
    assert plays == [("push_events", "user-1", [{"track_id": "ext1", "action": "play", "position_sec": 5}])]

    # тот же трек дослушан -> один complete
    done = types.SimpleNamespace(uri=item.uri, is_playing=False, fully_played=True, seconds_played=210)
    asyncio.run(p.on_media_item_played(done))
    asyncio.run(p.on_media_item_played(done))
    plays = [c for c in p.brain.calls if c[0] == "push_events"]
    assert plays[-1] == ("push_events", "user-1", [{"track_id": "ext1", "action": "complete", "position_sec": 210}])
    assert len(plays) == 2

    # новый трек скипнут на 12 секунде -> skip
    skip = types.SimpleNamespace(uri=item.uri, is_playing=False, fully_played=False, seconds_played=12)
    asyncio.run(p.on_media_item_played(skip))
    plays = [c for c in p.brain.calls if c[0] == "push_events"]
    assert plays[-1] == ("push_events", "user-1", [{"track_id": "ext1", "action": "skip", "position_sec": 12}])


def test_page_status():
    p = _provider()

    async def runs():
        return [{"phase": "clap_audio", "status": "running", "processed_items": 40, "total_items": 100}]

    p.brain.scan_runs = runs

    async def version():
        return {"version": "0.5.10"}

    p.brain.version = version
    resp = asyncio.run(p.handle_page_request(None, "status"))
    import json
    payload = json.loads(resp.text)
    assert payload["ok"] is True
    assert payload["version"] == "0.5.10"
    assert payload["runs"][0]["pct"] == 40.0
    html = asyncio.run(p.handle_page_request(None, ""))
    assert "KumaFlow Brain" in html.text

