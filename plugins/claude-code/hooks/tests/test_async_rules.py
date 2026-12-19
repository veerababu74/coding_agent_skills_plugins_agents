import textwrap
from pathlib import Path

import pytest
from framework_check import check_source


def codes(source: str) -> list[str]:
    findings = check_source(textwrap.dedent(source), Path("src/app/service.py"))
    return [finding.code for finding in findings]


@pytest.mark.parametrize(
    ("imports", "call"),
    [
        ("import time", "time.sleep(1)"),
        ("from time import sleep", "sleep(1)"),
        ("import requests", "requests.get(url, timeout=5)"),
        ("import httpx", "httpx.post(url)"),
        ("import subprocess", "subprocess.run(['ls'], check=True)"),
        ("from urllib.request import urlopen", "urlopen(url)"),
        ("import os", "os.system('ls')"),
    ],
)
def test_blocking_calls_inside_async_def(imports: str, call: str) -> None:
    source = f"{imports}\n\nasync def handler(url: str) -> None:\n    {call}\n"
    assert codes(source) == ["PCF501"]


def test_blocking_calls_in_sync_code_and_nested_sync_helpers_are_fine() -> None:
    source = """
        import asyncio
        import time

        def warm_up() -> None:
            time.sleep(1)

        async def handler() -> None:
            def blocking() -> None:
                time.sleep(1)

            await asyncio.to_thread(blocking)
            await asyncio.sleep(1)
    """
    assert codes(source) == []


def test_dropped_task() -> None:
    source = """
        import asyncio

        async def main(loop: asyncio.AbstractEventLoop) -> None:
            asyncio.create_task(work())
            asyncio.ensure_future(work())
            loop.create_task(work())
    """
    assert codes(source) == ["PCF502", "PCF502", "PCF502"]


def test_kept_tasks_and_task_groups_are_fine() -> None:
    source = """
        import asyncio

        async def main() -> None:
            task = asyncio.create_task(work())
            async with asyncio.TaskGroup() as tg:
                tg.create_task(work())
            await task
    """
    assert codes(source) == []


def test_swallowed_cancellation() -> None:
    source = """
        import asyncio

        async def worker() -> None:
            try:
                await asyncio.sleep(10)
            except asyncio.CancelledError:
                log.info("stopped")
            try:
                await asyncio.sleep(10)
            except (ValueError, asyncio.CancelledError):
                pass
    """
    assert codes(source) == ["PCF503", "PCF503"]


def test_reraised_cancellation_is_fine() -> None:
    source = """
        from asyncio import CancelledError

        async def worker() -> None:
            try:
                await job()
            except CancelledError:
                await cleanup()
                raise
    """
    assert codes(source) == []


def test_get_event_loop() -> None:
    source = """
        import asyncio

        loop = asyncio.get_event_loop()
        running = asyncio.get_running_loop
    """
    assert codes(source) == ["PCF504"]


def test_requests_without_timeout() -> None:
    source = """
        import requests

        def fetch(url: str, **options: object) -> None:
            requests.get(url)
            requests.post(url, json={}, timeout=(3.05, 10))
            requests.request("GET", url, **options)
    """
    assert codes(source) == ["PCF505"]


def test_other_libraries_with_the_same_method_names_are_fine() -> None:
    source = """
        import client

        def fetch(session: client.Session) -> None:
            client.get("x")
            session.get("x")
    """
    assert codes(source) == []


def test_ignore_marker() -> None:
    source = """
        import time

        async def handler() -> None:
            time.sleep(0.01)  # frameworks: ignore[PCF501] measured: sub-millisecond in tests
    """
    assert codes(source) == []
