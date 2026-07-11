from typing import Optional

from bs4 import BeautifulSoup
from langchain.tools import tool
from langchain.agents import create_agent
from langchain.chat_models import init_chat_model
from playwright.async_api import async_playwright

from core.sub_agents import page_summary_agent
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


@tool('open_browser', description='Open a visible browser window for web automation.')
async def open_browser() -> str:
    """Open the web browser by creating playwright process.

    Returns:
        A confirmation message
    """
    actions.debug("TOOL USAGE: open_browser")
    
    await _get_browser_context().ensure_page()
    return 'Opened a visible browser window that stays open for all subsequent commands.'


@tool('goto', description='Navigate the browser to a URL. Use a single string argument named url, for example: {"url": "https://github.com"}.')
async def goto(url: str) -> str:
    """Navigate the browser to a URL.

    Args:
        url: The URL to navigate to.

    Returns:
        A confirmation message with the URL, or an error message if navigation fails.
    """
    actions.debug("TOOL USAGE: goto")
    
    page = await _get_browser_context().ensure_page()
    
    try:
        await page.goto(url, wait_until='domcontentloaded', timeout=30000)
        actions.debug(f"TOOL USAGE: goto (Navigated to {url}) ")
        return f'Navigated to {url}.'
    
    except Exception as e:
        actions.debug(f"TOOL USAGE: goto (Failed to navigate to {url}: {str(e)})")
        return f'Failed to navigate to {url}: {str(e)}'


async def create_page_summary(*, include_title: bool = False, include_url: bool = False, include_links: bool = False, include_text: bool = False, include_inputs: bool = False) -> str:
    """Generate a filtered summary of a web page's visible content.

    This function extracts visible text, headings, paragraphs, links, and input
    elements from the current page. It removes script, style, noscript, and SVG
    tags before summarizing. Content is deduplicated to avoid repetition.

    Args:
        include_title: Whether to include the page title in the summary. Defaults to False.
        include_url: Whether to include the page URL in the summary. Defaults to False.
        include_links: Whether to include clickable links with their destinations. Defaults to False.
        include_text: Whether to include visible text content (headings and short paragraphs). Defaults to False.
        include_inputs: Whether to include input fields with their labels or types. Defaults to False.

    Returns:
        A multi-line string containing the page summary with selected information.
    """
    actions.debug(f"TOOL USAGE: create_page_summary ({include_title = }, {include_url = }, {include_links = }, {include_text = }, {include_inputs = })")
    
    page = await _get_browser_context().ensure_page()
    html = await page.content()
    soup = BeautifulSoup(html, 'html.parser')

    for tag in soup(['script', 'style', 'noscript', 'svg']):
        tag.decompose()

    title = ' '.join(soup.title.get_text(strip=True).split()) if soup.title else 'Untitled page'
    url = page.url
    
    summary_lines = [f'Title: {title}', f'URL: {url}']
    
    if not any([include_links, include_text, include_inputs]):
        return '\n\n'.join(summary_lines)

    headings = []
    for tag in soup(['h1', 'h2', 'h3', 'h4']):
        text = ' '.join(tag.get_text(separator=' ', strip=True).split())
        if text:
            headings.append(text)

    paragraphs = []
    for tag in soup(['p', 'li', 'button', 'label']):
        text = ' '.join(tag.get_text(separator=' ', strip=True).split())
        if text and len(text) < 140:
            paragraphs.append(text)

    links = []
    for a in soup.find_all('a', href=True):
        text = ' '.join(a.get_text(separator=' ', strip=True).split())
        if text:
            links.append(f'{text} -> {a["href"]}')

    inputs = []
    for el in soup.find_all(['input', 'textarea', 'select']):
        label = el.get('placeholder') or el.get('aria-label') or ''
        input_type = el.get('type') or el.name or el.name or el.name
        if label:
            inputs.append(f'{input_type} ({label})')
        elif str(input_type) != "hidden":
            inputs.append(str(input_type))

    seen = []
    text_snippets = []
    for item in headings + paragraphs:
        if item not in seen:
            seen.append(item)
            text_snippets.append(item)


    if text_snippets and include_text:
        summary_lines.append('Visible text: ' + ' | '.join(text_snippets))
    if links and include_links:
        summary_lines.append('Links: ' + '; '.join(links))
    if inputs and include_inputs:
        summary_lines.append('Inputs: ' + ', '.join(inputs))

    return '\n\n'.join(summary_lines)


@tool('inspect_page', description='Get a filtered summary of visible elements on current web page.')
async def inspect_page(user_request: str) -> str:
    """Get a filtered summary of visible elements on current web page.

    This tool combines two LLM-powered summaries: one for visible text content
    and one for links and input elements, both filtered through a page summary
    agent that removes content not relevant to the user's request.

    Args:
        user_request: The actual prompt that user gave to core agent.

    Returns:
        A string containing two sections: text content filtered for relevance,
        and links/inputs filtered for relevance.
    """
    actions.debug(f"TOOL USAGE: inspect_page ({user_request = })")
    
    text_prompt = f'User\'s request: {user_request}\n\nVisible text on page, title and url: {await create_page_summary(include_title=True, include_url=True, include_text=True)}'
    text_filtered = await page_summary_agent.ainvoke(
        {'messages': [{'role': 'user', 'content': text_prompt}]}
    )

    links_prompt = f'User\'s request: {user_request}\n\nLinks and inputs on page: {await create_page_summary(include_links=True, include_inputs=True)}'
    links_filtered = await page_summary_agent.ainvoke(
        {'messages': [{'role': 'user', 'content': links_prompt}]}
    )
    
    actions.debug(f"TOOL USAGE: inspect_page (\n{text_filtered['messages'][-1].content + '\n\n' + links_filtered['messages'][-1].content}\n)")

    return text_filtered['messages'][-1].content + '\n\n' + links_filtered['messages'][-1].content


@tool('click', description='Click a visible element by its text, label, or CSS selector. Prefer meaningful text when possible.')
async def click(target: str) -> str:
    """Click a visible element by its text, label, or CSS selector.

    This tool attempts multiple click strategies: CSS selectors, button role,
    text content, labels, and placeholders. It tries CSS selectors first for
    elements containing special characters (. # [ > = :), then tries Playwright's
    smart locators in order of preference.

    Args:
        target: The text, label, placeholder, or CSS selector of the element to click.

    Returns:
        A confirmation message with the click result, or an error message if
        the element cannot be found or clicked.
    """
    actions.debug(f"TOOL USAGE: click ({target = })")
    
    page = await _get_browser_context().ensure_page()

    if any(char in target for char in ['.', '#', '[', '>', '=', ':']):
        try:
            await page.locator(target).first.click(timeout=5000)
            return f"Successfully clicked CSS selector: '{target}'."
        except Exception as e:
            return f"Failed to click CSS selector '{target}': {str(e)}"

    locators = [
        page.get_by_role("button", name=target, exact=False),
        page.get_by_text(target, exact=False),
        page.get_by_label(target, exact=False),
        page.get_by_placeholder(target, exact=False)
    ]

    for locator in locators:
        try:
            if await locator.first.is_visible(timeout=3000):
                await locator.first.click(timeout=5000)
                await page.wait_for_timeout(1000)
                actions.debug(f"TOOL USAGE: click (Successfully clicked element with text/label: '{target}')")
                return f"Successfully clicked element with text/label: '{target}'."
            
        except Exception:
            continue

    try:
        await page.locator(target).first.click(timeout=3000)
        actions.debug(f"TOOL USAGE: click (Clicked '{target}' via fallback locator)")
        return f"Clicked '{target}' via fallback locator."
    
    except Exception:
        actions.debug(f"TOOL USAGE: click (Could not find or click any element matching: '{target}')")
        return f"Could not find or click any element matching: '{target}'. Please check the text or CSS selector."


@tool('type_text', description='Type text into a visible input field. Provide the text to enter and an optional field label or selector. Use the same smart matching logic as click().')
async def type_text(text: str, selector: Optional[str] = None) -> str:
    """Type text into a visible input field.

    This tool supports two input modes: with a selector (CSS, label, placeholder, or text),
    or without a selector (uses text matching on textbox roles, labels, or placeholders).
    It attempts multiple locator strategies for flexibility.

    Args:
        text: The text to type into the input field.
        selector: An optional CSS selector, label, placeholder, or text content to identify the field.
            If not provided, searches for a textbox by the text content.

    Returns:
        A confirmation message with the fill result, or an error message if
        the field cannot be found or filled.
    """
    actions.debug(f"TOOL USAGE: type_text ({text = }, {selector = })")
    
    page = await _get_browser_context().ensure_page()

    if selector:
        if any(char in selector for char in ['.', '#', '[', '>', '=', ':']):
            try:
                await page.locator(selector).fill(text)
                return f"Successfully filled input field with CSS selector: '{selector}'."
            
            except Exception as e:
                return f"Failed to fill input using CSS selector '{selector}': {str(e)}"


        locators = [
            page.get_by_label(selector, exact=False),
            page.get_by_placeholder(selector, exact=False),
            page.get_by_text(selector, exact=False)
        ]

        for locator in locators:
            try:
                if await locator.first.is_visible(timeout=3000):
                    await locator.first.fill(text)
                    actions.debug(f"TOOL USAGE: type_text (Successfully filled input field labeled/placeholder with text: '{selector}')")
                    return f"Successfully filled input field labeled/placeholder with text: '{selector}'."
            
            except Exception:
                continue
        
        actions.debug(f"TOOL USAGE: type_text (Could not find visible input field matching: '{selector}')")
        return f"Could not find visible input field matching: '{selector}'. Please check the label, placeholder, or text content."

    locators = [
        page.get_by_role("textbox", name=text, exact=False),
        page.get_by_text(text, exact=False),
        page.get_by_label(text, exact=False),
        page.get_by_placeholder(text, exact=False),
        page.get_by_role("textbox")
    ]

    for locator in locators:
        try:
            if await locator.first.is_visible(timeout=3000):
                await locator.first.fill(text)
                actions.debug(f"TOOL USAGE: type_text (Successfully filled input field with text: '{text}')")
                return f"Successfully filled input field with text: '{text}'."
        
        except Exception:
            continue
    
    actions.debug(f"TOOL USAGE: type_text (Could not find visible input field)")
    return f"Could not find visible input field. Please provide a field label, placeholder, or selector to specify which field to fill."


@tool('press_key', description='Press a keyboard key.')
async def press_key(key: str) -> str:
    """Press a keyboard key.

    This tool sends a key press to the active browser page, allowing interaction
    with page elements that respond to keyboard input.

    Args:
        key: The key to press, such as 'Enter', 'Tab', 'Escape', or any custom key name.

    Returns:
        A confirmation message indicating the key was pressed.
    """
    actions.debug(f"TOOL USAGE: press_key ({key = })")
    
    page = await _get_browser_context().ensure_page()
    await page.keyboard.press(key)
    
    actions.debug(f"TOOL USAGE: press_key (Pressed {key})")
    
    return f'Pressed {key}.'


@tool('wait_for', description='Wait for an element to appear. Returns success if element appears, or a message if timeout occurs.')
async def wait_for(selector: str, timeout_ms: int = 10000) -> str:
    """Wait for an element to appear on the page.

    This tool blocks execution until the specified element becomes visible or
    reachable in the DOM. Useful for waiting for dynamic content to load.

    Args:
        selector: The CSS selector, text, role, or label of the element to wait for.
        timeout_ms: Maximum time to wait in milliseconds. Defaults to 10000 (10 seconds).

    Returns:
        A confirmation message if the element appears within timeout, or an error
        message if the timeout is exceeded.
    """
    actions.debug(f"TOOL USAGE: wait_for ({selector = }, {timeout_ms = })")
    
    page = await _get_browser_context().ensure_page()
    
    try:
        await page.locator(selector).wait_for(timeout=timeout_ms)
        actions.debug(f"TOOL USAGE: wait_for (Successfully waited for element: {selector})")
        return f'Successfully waited for element: {selector}'
    
    except Exception as e:
        actions.debug(f"TOOL USAGE: wait_for (Could not wait for element '{selector}' within {timeout_ms}ms timeout: {str(e)})")
        return f'Could not wait for element "{selector}" within {timeout_ms}ms timeout: {str(e)}'


@tool('close_browser', description='Close the browser and cleanup.')
async def close_browser() -> str:
    """Close the browser and cleanup resources.

    This tool delegates to close_browser_manual to properly close the browser
    and release all Playwright resources.

    Returns:
        A confirmation message that the browser has been closed.
    """
    actions.debug(f"TOOL USAGE: close_browser")
    return await close_browser_manual()


async def close_browser_manual() -> str:
    """Manually close the browser and cleanup all Playwright resources.

    This function safely closes the browser context, page, and Playwright
    instance, setting all references to None. It handles exceptions gracefully
    to prevent errors if cleanup is already complete.

    Returns:
        A confirmation message that the browser has been closed.
    """
    if _get_browser_context().page is not None:
        try:
            await _get_browser_context().page.close() # type: ignore
            await _get_browser_context().context.close() # type: ignore
            await _get_browser_context().browser.close() # type: ignore
            await _get_browser_context().playwright.stop() # type: ignore
        except Exception:
            actions.debug(f"TOOL USAGE: close_browser_manual (Exception occured)")
            pass

    _get_browser_context().playwright = None
    _get_browser_context().browser = None
    _get_browser_context().context = None
    _get_browser_context().page = None
    actions.debug(f"TOOL USAGE: close_browser_manual (Closed the browser)")
    return 'Closed the browser.'