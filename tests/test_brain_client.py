"""Тесты BrainClient без сети и без Music Assistant."""

from __future__ import annotations

import asyncio
import json
import sys
import types
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

# минимальная заглушка aiohttp, если пакет не установлен
if "aiohttp" not in sys.modules:
    try:
        import aiohttp  # noqa: F401
    except ImportError:
        m = types.ModuleType("aiohttp")

        class ClientError(Exception):
            pass

        class ClientTimeout:
            def __init__(self, total=30):
                self.total = total

        class ClientSession:
            def __init__(self, *a, **kw):
                self.closed = False
                self.calls = []

            async def __aenter__(self):
                return self

            async def __aexit__(self, *a):
                return None

            def request(self, method, url, **kw):
                self.calls.append((method, url, kw))
                return _FakeResponse(self.calls[-1])

            async def close(self):
                self.closed = True

        class _FakeResponse:
            def __init__(self, call):
                self.status = 200
                self._call = call

            async def __aenter__(self):
                return self

            async def __aexit__(self, *a):
                return None

            async def text(self):
                return json.dumps({"status": "ok"})

            async def json(self, content_type=None):
                return {"status": "ok"}

        m.ClientError = ClientError
        m.ClientTimeout = ClientTimeout
        m.ClientSession = ClientSession
        sys.modules["aiohttp"] = m

from kumaflow_brain.brain_client import BrainClient  # noqa: E402


def test_client_headers_and_close():
    class FakeResponse:
        status = 200

        async def __aenter__(self):
            return self

        async def __aexit__(self, *a):
            return None

        async def text(self):
            return '{"status": "ok"}'

        async def json(self, content_type=None):
            return {"status": "ok"}

    class FakeSession:
        def __init__(self):
            self.closed = False
            self.last = None

        def request(self, method, url, **kwargs):
            self.last = (method, url, kwargs)
            return FakeResponse()

        async def close(self):
            self.closed = True

    async def run():
        sess = FakeSession()
        client = BrainClient("http://brain:8000/", "secret-token", session=sess)
        assert client._base == "http://brain:8000"
        assert client._headers()["Authorization"] == "Bearer secret-token"
        data = await client.health()
        assert data == {"status": "ok"}
        assert sess.last[0] == "GET" and sess.last[1] == "http://brain:8000/api/health"
        assert sess.last[2]["headers"]["Authorization"] == "Bearer secret-token"
        await client.close()
        assert sess.closed

    asyncio.run(run())
