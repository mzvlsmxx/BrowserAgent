from playwright.async_api import async_playwright

from logs import actions


class BrowserContext:
    """Manages a single Playwright browser instance."""

    def __init__(self):
        """Initialize the browser context components."""
        self.playwright = None
        self.browser = None
        self.context = None
        self.page = None

    async def ensure_page(self):
        """Ensure a browser page is available, creating it if necessary.

        This method lazily initializes Playwright, launches the browser, creates
        a context with specified viewport, and returns an active page. If a page
        already exists, it is returned without re-initialization.

        Returns:
            page: The active browser page object.
        """
        if self.page is None:
            self.playwright = await async_playwright().start()
            self.browser = await self.playwright.chromium.launch(headless=False)
            self.context = await self.browser.new_context(viewport={'width': 1440, 'height': 900})
            if self.context.pages:
                self.page = self.context.pages[0]
            else:
                self.page = await self.context.new_page()

        actions.debug("BROWSER: Page ensured")
        return self.page


_browser_context: BrowserContext | None = None


def _get_browser_context():
    """Get or create the single browser context instance.

    This ensures all tools share the same browser instance, preventing
    multiple browser windows from opening.

    Returns:
        BrowserContext: The shared browser context instance.
    """
    global _browser_context
    
    if _browser_context is None:
        _browser_context = BrowserContext()
        actions.debug("BROWSER: BrowserContext() initialized")
    
    actions.debug("BROWSER: got _browser_context")
    
    return _browser_context