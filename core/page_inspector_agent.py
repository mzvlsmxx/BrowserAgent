import os
from pathlib import Path
from dataclasses import dataclass

from langchain.agents import create_agent
from langchain.chat_models import init_chat_model
from langchain.tools import tool
from bs4 import BeautifulSoup

from core.browser import _get_browser_context
from logs import actions


@tool('inspect_page', description='Get a filtered summary of visible content on current web page as list of JSON-serializable data structure that represents type, content and some additional info about element.')
async def inspect_page() -> list[dict]:
    """Generate a summary of a web page's visible text content.

    Returns:
        A list of JSON-serializable data structures
    """
    actions.debug(f"TOOL USAGE: inspect_page")
    
    page = await _get_browser_context().ensure_page()
    html = await page.content()
    soup = BeautifulSoup(html, 'html.parser')

    for tag in soup(['script', 'style', 'noscript', 'svg']):
        tag.decompose()

    title = ' '.join(soup.title.get_text(strip=True).split()) if soup.title else 'Untitled page'
    url = page.url
    
    result = [
        {'type': 'title', 'content': title, 'hint': 'Page title'}, 
        {'type': 'page_url', 'content': url, 'hint': 'Current url'}
    ]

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

    seen = []
    for item in headings + paragraphs:
        if item not in seen:
            seen.append(item)
            result.append(
                {'type': 'visible_text', 'content': item, 'hint': ''}
            )
    
    for a in soup.find_all('a', href=True):
        result.append(
            {'type': 'link', 'content': str(a["href"]), 'hint': ' '.join(a.get_text(separator=' ', strip=True).split())}
    )

    for el in soup.find_all(['input', 'textarea', 'select']):
        label = el.get('placeholder') or el.get('aria-label') or ''
        input_type = el.get('type') or el.name or el.name or el.name
        
        if label:
            result.append(
                {'type': 'input', 'content': str(input_type), 'hint': str(label)}
            )
        elif str(input_type) != "hidden":
            result.append(
                {'type': 'input', 'content': str(input_type), 'hint': ''}
            )

    actions.debug(f"TOOL USAGE: inspect_page (\n{result}\n)")
    
    return result


@dataclass
class PageInspectorResponseFormat:
    relevant_elements: list[dict]


page_inspector_agent = create_agent(
    model=init_chat_model(
        model=os.getenv("MODEL", "llama-3.3-70b-versatile"),
        model_provider=os.getenv("MODEL_PROVIDER", "groq"),
        temperature=0,
    ),
    system_prompt=Path("core/prompts/page_inspector.md").read_text(),
    tools=[inspect_page],
    response_format=PageInspectorResponseFormat
)