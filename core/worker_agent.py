import os
from typing import Optional

from langchain.agents import create_agent
from langchain.chat_models import init_chat_model
from langchain.tools import tool
from langgraph.checkpoint.memory import InMemorySaver

from core.browser import _get_browser_context
from core.page_inspector_agent import PageInspectorResponseFormat, page_inspector_agent as page_inspector
from logs import actions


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


@tool('get_relevant_elements', description='Get a list of relevant elements that can be used to achieve task completion.')
async def get_relevant_elements(current_goal: str) -> str:
    """Open the web browser by creating playwright process.

    Args:
        current_goal: Current goal
    
    Returns:
        A confirmation message
    """
    actions.debug("TOOL USAGE: get_relevant_elements")
    
    inspector_response = await page_inspector.ainvoke(
        {'messages': [{'role': 'user', 'content': current_goal}]}
    )
    relevant_elements = inspector_response['structured_response'].relevant_elements
    
    actions.debug(f"TOOL USAGE: get_relevant_elements (\n{relevant_elements = }\n)")
    return relevant_elements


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


worker_agent = create_agent(
    model=init_chat_model(
        model=os.getenv("MODEL", "llama-3.3-70b-versatile"),
        model_provider=os.getenv("MODEL_PROVIDER", "groq"),
        temperature=0,
    ),
    system_prompt=(
        'You are a disciplined web automation worker agent that executes ONLY what is requested and stops immediately when done.\n\n'
        'CRITICAL RULES:\n'
        '- NEVER call inspect_page or get_relevant_elements for NO REASON. Only call them when you NEED information to execute a step.\n'
        '- NEVER execute extra actions beyond what is explicitly requested or necessary.\n'
        '- STOP executing as soon as the task is complete. DO NOT continue to "explore" or "try other things."\n'
        '- Do NOT call get_relevant_elements after a successful action unless verification is explicitly needed.\n'
        '- If you execute "open browser", STOP. DO NOT navigate anywhere else.\n'
        '- If you execute "goto google.com", STOP. DO NOT click anything else.\n\n'
        'WORKFLOW:\n\n'
        '1. EXECUTE PHASE:\n'
        '   - Execute the single task/step that was delegated to you\n'
        '   - Use the browser tools to complete the requested action\n'
        '   - If the action fails, report the error and stop\n'
        '   - If the action succeeds, report success and STOP\n\n'
        '2. REPORT PHASE:\n'
        '   - Provide a concise report of what you did\n'
        '   - Include what was accomplished or any errors encountered\n'
        '   - STOP. Do not add extra commentary or continue executing.\n\n'
        'EXAMPLES:\n'
        '   Task: "open browser" -> Execute open_browser -> Report "Browser opened successfully" -> STOP\n'
        '   Task: "go to google.com" -> Execute goto google.com -> Report "Navigated to google.com" -> STOP\n'
        '   Task: "delete spam" -> Plan steps -> Execute each -> Report completion -> STOP\n\n'
        'AVOID:\n'
        '- Calling inspect_page/get_relevant_elements without a clear reason\n'
        '- Executing multiple unrelated actions\n'
        '- Trying to "help" by doing extra things the user didn\'t ask for\n'
        '- Continuing after a successful action\n'
    ),
    tools=[open_browser, goto, get_relevant_elements, click, type_text, press_key, wait_for, close_browser],
    checkpointer=InMemorySaver()
)