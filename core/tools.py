from typing import Optional

from bs4 import BeautifulSoup
from langchain.tools import tool
from langchain.agents import create_agent
from langchain.chat_models import init_chat_model
from playwright.async_api import async_playwright

from core.sub_agents import page_summary_agent


class BrowserContext:
    __instance = None
    
    def __new__(cls):
        if cls.__instance is None:
            cls.__instance = super().__new__(cls)
        return cls.__instance
    
    def __init__(self):
        self.playwright = None
        self.browser = None
        self.context = None
        self.page = None

    async def ensure_page(self):
        if self.page is None:
            self.playwright = await async_playwright().start()
            self.browser = await self.playwright.chromium.launch(headless=False)
            self.context = await self.browser.new_context(viewport={'width': 1440, 'height': 900})
            if self.context.pages:
                self.page = self.context.pages[0]
            else:
                self.page = await self.context.new_page()

        return self.page


@tool('open_browser', description='Open a visible browser window for web automation.')
async def open_browser() -> str:
    await BrowserContext().ensure_page()
    return 'Opened a visible browser window that stays open for all subsequent commands.'


@tool('goto', description='Navigate the browser to a URL. Use a single string argument named url, for example: {"url": "https://github.com"}.')
async def goto(url: str) -> str:
    page = await BrowserContext().ensure_page()
    try:
        await page.goto(url, wait_until='domcontentloaded', timeout=30000)
        return f'Navigated to {url}.'
    except Exception as e:
        return f'Failed to navigate to {url}: {str(e)}'


async def create_page_summary(*, include_title: bool = False, include_url: bool = False, include_links: bool = False, include_text: bool = False, include_inputs: bool = False) -> str:
    page = await BrowserContext().ensure_page()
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
    text_prompt = f'User\'s request: {user_request}\n\nVisible text on page, title and url: {await create_page_summary(include_title=True, include_url=True, include_text=True)}'
    text_filtered = await page_summary_agent.ainvoke(
        {'messages': [{'role': 'user', 'content': text_prompt}]}
    )
    
    links_prompt = f'User\'s request: {user_request}\n\nLinks and inputs on page: {await create_page_summary(include_links=True, include_inputs=True)}'
    links_filtered = await page_summary_agent.ainvoke(
        {'messages': [{'role': 'user', 'content': links_prompt}]}
    )
    
    with open('misc/last_page_inspect.txt', 'w') as file:
        file.write(text_filtered['messages'][-1].content + '\n\n' + links_filtered['messages'][-1].content)
    
    return text_filtered['messages'][-1].content + '\n\n' + links_filtered['messages'][-1].content


@tool('click', description='Click a visible element by its text, label, or CSS selector. Prefer meaningful text when possible.')
async def click(target: str) -> str:
    page = await BrowserContext().ensure_page()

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
                return f"Successfully clicked element with text/label: '{target}'."
        except Exception:
            continue

    try:
        await page.locator(target).first.click(timeout=3000)
        return f"Clicked '{target}' via fallback locator."
    except Exception:
        return f"Could not find or click any element matching: '{target}'. Please check the text or CSS selector."


@tool('type_text', description='Type text into a visible input field. Provide the text to enter and an optional field label or selector. Use the same smart matching logic as click().')
async def type_text(text: str, selector: Optional[str] = None) -> str:
    page = await BrowserContext().ensure_page()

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
                    return f"Successfully filled input field labeled/placeholder with text: '{selector}'."
            except Exception:
                continue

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
                return f"Successfully filled input field with text: '{text}'."
        except Exception:
            continue

    return f"Could not find visible input field. Please provide a field label, placeholder, or selector to specify which field to fill."


@tool('press_key', description='Press a keyboard key.')
async def press_key(key: str) -> str:
    page = await BrowserContext().ensure_page()
    await page.keyboard.press(key)
    return f'Pressed {key}.'


@tool('wait_for', description='Wait for an element to appear. Returns success if element appears, or a message if timeout occurs.')
async def wait_for(selector: str, timeout_ms: int = 10000) -> str:
    page = await BrowserContext().ensure_page()
    try:
        await page.locator(selector).wait_for(timeout=timeout_ms)
        return f'Successfully waited for element: {selector}'
    except Exception as e:
        return f'Could not wait for element "{selector}" within {timeout_ms}ms timeout: {str(e)}'


@tool('close_browser', description='Close the browser and cleanup.')
async def close_browser() -> str:
    return await close_browser_manual()


async def close_browser_manual() -> str:
    if BrowserContext().page is not None:
        try:
            await BrowserContext().page.close() # type: ignore
            await BrowserContext().context.close() # type: ignore
            await BrowserContext().browser.close() # type: ignore
            await BrowserContext().playwright.stop() # type: ignore
        except Exception:
            pass

    BrowserContext().playwright = None
    BrowserContext().browser = None
    BrowserContext().context = None
    BrowserContext().page = None
    return 'Closed the browser.'