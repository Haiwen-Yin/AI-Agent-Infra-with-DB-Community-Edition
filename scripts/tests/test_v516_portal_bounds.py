"""Exercise the Portal bridge with real worker threads and no external calls."""
import asyncio
import threading
from unittest.mock import AsyncMock

import pytest

import web_app as web

HEADER = b"HTTP/1.1 200 OK\r\nContent-Type: text/event-stream\r\n\r\n"


def test_application_lifespan_cleanup(monkeypatch):
    calls = []
    monkeypatch.setattr(web, "on_startup", lambda: calls.append("start"))
    monkeypatch.setattr(web, "on_shutdown", lambda: calls.append("stop"))

    async def exercise():
        async with web.app.router.lifespan_context(web.app):
            assert calls == ["start"]
            raise RuntimeError("simulated interruption")

    with pytest.raises(RuntimeError, match="simulated interruption"):
        asyncio.run(exercise())
    assert calls == ["start", "stop"]


@pytest.fixture
def dispatch(monkeypatch):
    slots = threading.BoundedSemaphore(1)
    monkeypatch.setattr(web, "_PORTAL_STREAM_SLOTS", slots)
    monkeypatch.setattr(web, "_clear_legacy_thread_context", lambda: None)
    monkeypatch.setattr(web, "_build_legacy_handler", lambda *args: args[-1])

    async def call(run, disconnected=False):
        monkeypatch.setattr(web, "_run_legacy_handler", lambda writer, method: run(writer))
        request = AsyncMock()
        request.is_disconnected.return_value = disconnected
        return await web._legacy_stream_dispatch("POST", "/", "", {}, b"", request=request)

    yield call
    assert slots.acquire(timeout=2), "stream slot leaked"


def test_order_bound_and_saturation(dispatch):
    body = "川序a".encode() * 23000

    def send(writer):
        writer.write(HEADER[:-1])
        writer.write(HEADER[-1:] + body)

    async def test():
        response = await dispatch(send)
        assert response.status_code == 200
        busy = await dispatch(lambda writer: pytest.fail("must not execute"))
        assert busy.status_code == 503 and b"STREAM_BUSY" in busy.body
        chunks = [chunk async for chunk in response.body_iterator]
        assert b"".join(chunks) == body
        assert max(map(len, chunks)) <= 16384

    asyncio.run(test())


def test_idle_consumer_wakes_and_drains_in_order(dispatch):
    import time
    expected = [str(i).encode() for i in range(500)]

    def send(writer):
        writer.write(HEADER)
        for i, chunk in enumerate(expected):
            if i % 7 == 0:
                time.sleep(.001)
            writer.write(chunk)

    async def test():
        response = await dispatch(send)
        async with asyncio.timeout(5):
            assert [chunk async for chunk in response.body_iterator] == expected
    asyncio.run(test())


@pytest.mark.parametrize("disconnected", [False, True])
def test_disconnect_or_timeout_keeps_slot_until_worker_stops(dispatch, monkeypatch, disconnected):
    release = threading.Event()
    monkeypatch.setattr(web, "_PORTAL_HEADER_TIMEOUT", 0.05)

    def delayed(writer):
        release.wait(2)
        writer.write(HEADER)

    async def test():
        try:
            response = await dispatch(delayed, disconnected)
            assert response.status_code == (499 if disconnected else 504)
            if not disconnected:
                assert b"STREAM_OUTCOME_UNKNOWN" in response.body
            assert (await dispatch(delayed)).status_code == 503
        finally:
            release.set()

    asyncio.run(test())


def test_cancel_full_queue_without_consuming_body(dispatch):
    stopped = threading.Event()

    def send(writer):
        try:
            writer.write(HEADER)
            for _ in range(200):
                writer.write(b"x"*16384)
        finally:
            stopped.set()

    async def test():
        response = await dispatch(send)
        for _ in range(100):
            if response.writer._chunks.full():
                break
            await asyncio.sleep(0.01)
        assert response.writer._chunks.full()

        async def cancel(message):
            raise asyncio.CancelledError

        with pytest.raises(asyncio.CancelledError):
            await response({"type": "http", "asgi": {"spec_version": "2.4"}}, None, cancel)
        assert await asyncio.to_thread(stopped.wait, 1)

    asyncio.run(test())


@pytest.mark.parametrize("data", [b"x"*65537, b""])
def test_invalid_response_is_redacted(dispatch, data):
    def send(writer):
        writer.write(data)
        raise RuntimeError("sensitive detail")

    async def test():
        response = await dispatch(send)
        assert response.status_code == 502
        assert b"sensitive" not in response.body and b"STREAM_OUTCOME_UNKNOWN" in response.body

    asyncio.run(test())
