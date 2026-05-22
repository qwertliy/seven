from __future__ import annotations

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
        await self.context.close()


class StationBrowserManager:
    """Create isolated browser sessions for station sync."""

    def __init__(self) -> None:
        """Initialize the browser manager state."""
        self._playwright = None

    async def start(self) -> None:
        """Keep the public API stable; browser lifecycle is session-scoped now."""
        if self._playwright is None:
            self._playwright = await async_playwright().start()

    async def stop(self) -> None:
        """Stop the shared Playwright driver."""
        with suppress(Exception):
            if self._playwright is not None:
                await self._playwright.stop()
        self._playwright = None

    async def _ensure_playwright(self):
        """Return a live Playwright driver."""
        if self._playwright is None:
            self._playwright = await async_playwright().start()
        return self._playwright

    @asynccontextmanager
    async def session(self) -> StationBrowserSession:
        """Open one isolated browser instance, context and page."""
        settings = get_settings()
        playwright = await self._ensure_playwright()
        browser: Browser | None = None
        context: BrowserContext | None = None
        page: Page | None = None
        try:
            browser = await playwright.chromium.launch(
                headless=settings.station_sync_headless,
                args=[
                    "--disable-blink-features=AutomationControlled",
                    "--disable-dev-shm-usage",
                ],
            )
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
                if context is not None:
                    await context.close()
            with suppress(Exception):
                if browser is not None:
                    await browser.close()


_BROWSER_MANAGER: StationBrowserManager | None = None


def get_station_browser_manager() -> StationBrowserManager:
    """Return singleton browser manager."""
    global _BROWSER_MANAGER
    if _BROWSER_MANAGER is None:
        _BROWSER_MANAGER = StationBrowserManager()
    return _BROWSER_MANAGER
