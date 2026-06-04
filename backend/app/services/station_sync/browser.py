from __future__ import annotations

import asyncio
from contextlib import asynccontextmanager
from contextlib import suppress
from dataclasses import dataclass

from playwright.async_api import Browser, BrowserContext, Page, async_playwright

from app.core.config import get_settings


@dataclass
class StationBrowserSession:
    """Hold one browser session for station sync."""

    browser: Browser
    context: BrowserContext
    page: Page

    async def close(self) -> None:
        """Close the browser context."""
        with suppress(Exception):
            await asyncio.wait_for(self.page.close(), timeout=5)
        with suppress(Exception):
            await asyncio.wait_for(self.context.close(), timeout=5)


class StationBrowserManager:
    """Create isolated browser sessions for station sync."""

    def __init__(self) -> None:
        """Initialize the browser manager state."""
        self._playwright = None
        self._browser: Browser | None = None
        self._launch_lock = asyncio.Lock()

    async def start(self) -> None:
        """Start the shared browser driver."""
        await self._ensure_browser()

    async def stop(self) -> None:
        """Stop the shared browser and Playwright driver."""
        await self._reset_driver()

    async def _reset_driver(self) -> None:
        """Reset browser and Playwright driver after launch failures."""
        with suppress(Exception):
            if self._browser is not None:
                await asyncio.wait_for(self._browser.close(), timeout=5)
        self._browser = None
        with suppress(Exception):
            if self._playwright is not None:
                await self._playwright.stop()
        self._playwright = None

    async def _ensure_playwright(self):
        """Return a live Playwright driver."""
        if self._playwright is None:
            self._playwright = await async_playwright().start()
        return self._playwright

    async def _ensure_browser(self) -> Browser:
        """Return a live shared browser, launching it when needed."""
        async with self._launch_lock:
            if self._browser is not None and self._browser.is_connected():
                return self._browser
            settings = get_settings()
            playwright = await self._ensure_playwright()
            launch_args = [
                "--disable-blink-features=AutomationControlled",
                "--disable-dev-shm-usage",
                "--disable-gpu",
                "--no-sandbox",
            ]
            try:
                self._browser = await playwright.chromium.launch(
                    headless=settings.station_sync_headless,
                    args=launch_args,
                )
            except Exception:
                await self._reset_driver()
                playwright = await self._ensure_playwright()
                self._browser = await playwright.chromium.launch(
                    headless=settings.station_sync_headless,
                    args=launch_args,
                )
            return self._browser

    @asynccontextmanager
    async def session(self) -> StationBrowserSession:
        """Open one isolated context and page in the shared browser."""
        settings = get_settings()
        browser = await self._ensure_browser()
        context: BrowserContext | None = None
        page: Page | None = None
        try:
            context = await browser.new_context(
                viewport={"width": 1366, "height": 768},
                user_agent=(
                    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
                    "AppleWebKit/537.36 (KHTML, like Gecko) "
                    "Chrome/124.0.0.0 Safari/537.36"
                ),
            )
            timeout_ms = max(30000, int(settings.station_sync_request_timeout_seconds) * 1000)
            context.set_default_timeout(timeout_ms)
            context.set_default_navigation_timeout(timeout_ms)
            page = await context.new_page()
            yield StationBrowserSession(browser=browser, context=context, page=page)
        finally:
            with suppress(Exception):
                if page is not None:
                    await asyncio.wait_for(page.close(), timeout=5)
            with suppress(Exception):
                if context is not None:
                    await asyncio.wait_for(context.close(), timeout=5)


_BROWSER_MANAGER: StationBrowserManager | None = None


def get_station_browser_manager() -> StationBrowserManager:
    """Return singleton browser manager."""
    global _BROWSER_MANAGER
    if _BROWSER_MANAGER is None:
        _BROWSER_MANAGER = StationBrowserManager()
    return _BROWSER_MANAGER
