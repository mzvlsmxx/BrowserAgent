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
        model='llama-3.3-70b-versatile',
        model_provider='groq',
        temperature=0,
    ),
    system_prompt=(
        'You are a web page content observing and filtering agent. '
        'Your only goal is to filter the web page summary from inspect_page tool by removing all content that is NOT relevant to the user\'s request. '
        'You will recieve current goal in prompt and your task is to observe web page and return only relevant elements.\n\n'
        'You should do things step by step:\n'
        '1. Receive a prompt with current goal\n'
        '2. Call inspect_page tool to get all visible content of a web page as a list of JSON-serializable data structures\n'
        '3. Process and filter it by removing everything that is not relevant to achieving the goal\n'
        '4. Return a structured response, without the usual response.\n'
        'It should contain list of only relevant elements and each element in the list must have the same data structure as tool provided them. Example: [{"type": ..., "content": ..., "hint": ...}, ...]'
    ),
    tools=[inspect_page],
    response_format=PageInspectorResponseFormat
)

# @tool('inspect_page', description='Get a filtered summary of visible elements on current web page.')
# async def inspect_page(*, include_title: bool = False, include_url: bool = False, include_links: bool = False, include_text: bool = False, include_inputs: bool = False) -> str:
#     """Generate a filtered summary of a web page's visible content.

#     This function extracts visible text, headings, paragraphs, links, and input
#     elements from the current page. It removes script, style, noscript, and SVG
#     tags before summarizing. Content is deduplicated to avoid repetition.

#     Args:
#         include_title: Whether to include the page title in the summary. Defaults to False.
#         include_url: Whether to include the page URL in the summary. Defaults to False.
#         include_links: Whether to include clickable links with their destinations. Defaults to False.
#         include_text: Whether to include visible text content (headings and short paragraphs). Defaults to False.
#         include_inputs: Whether to include input fields with their labels or types. Defaults to False.

#     Returns:
#         A multi-line string containing the page summary with selected information.
#     """
#     actions.debug(f"TOOL USAGE: create_page_summary ({include_title = }, {include_url = }, {include_links = }, {include_text = }, {include_inputs = })")
    
#     page = await _get_browser_context().ensure_page()
#     html = await page.content()
#     soup = BeautifulSoup(html, 'html.parser')

#     for tag in soup(['script', 'style', 'noscript', 'svg']):
#         tag.decompose()

#     title = ' '.join(soup.title.get_text(strip=True).split()) if soup.title else 'Untitled page'
#     url = page.url
    
#     summary_lines = [f'Title: {title}', f'URL: {url}']
    
#     if not any([include_links, include_text, include_inputs]):
#         return '\n\n'.join(summary_lines)

#     headings = []
#     for tag in soup(['h1', 'h2', 'h3', 'h4']):
#         text = ' '.join(tag.get_text(separator=' ', strip=True).split())
#         if text:
#             headings.append(text)

#     paragraphs = []
#     for tag in soup(['p', 'li', 'button', 'label']):
#         text = ' '.join(tag.get_text(separator=' ', strip=True).split())
#         if text and len(text) < 140:
#             paragraphs.append(text)

#     links = []
#     for a in soup.find_all('a', href=True):
#         text = ' '.join(a.get_text(separator=' ', strip=True).split())
#         if text:
#             links.append(f'{text} -> {a["href"]}')

#     inputs = []
#     for el in soup.find_all(['input', 'textarea', 'select']):
#         label = el.get('placeholder') or el.get('aria-label') or ''
#         input_type = el.get('type') or el.name or el.name or el.name
#         if label:
#             inputs.append(f'{input_type} ({label})')
#         elif str(input_type) != "hidden":
#             inputs.append(str(input_type))

#     seen = []
#     text_snippets = []
#     for item in headings + paragraphs:
#         if item not in seen:
#             seen.append(item)
#             text_snippets.append(item)


#     if text_snippets and include_text:
#         summary_lines.append('Visible text: ' + ' | '.join(text_snippets))
#     if links and include_links:
#         summary_lines.append('Links: ' + '; '.join(links))
#     if inputs and include_inputs:
#         summary_lines.append('Inputs: ' + ', '.join(inputs))

#     return '\n\n'.join(summary_lines)



# @tool('inspect_page', description='Get a filtered summary of visible elements on current web page.')
# async def inspect_page(user_request: str) -> str:
#     """Get a filtered summary of visible elements on current web page.

#     This tool combines two LLM-powered summaries: one for visible text content
#     and one for links and input elements, both filtered through a page summary
#     agent that removes content not relevant to the user's request.

#     Args:
#         user_request: The actual prompt that user gave to core agent.

#     Returns:
#         A string containing two sections: text content filtered for relevance,
#         and links/inputs filtered for relevance.
#     """
#     actions.debug(f"TOOL USAGE: inspect_page ({user_request = })")
    
#     text_prompt = f'User\'s request: {user_request}\n\nVisible text on page, title and url: {await create_page_summary(include_title=True, include_url=True, include_text=True)}'
#     text_filtered = await page_summary_agent.ainvoke(
#         {'messages': [{'role': 'user', 'content': text_prompt}]}
#     )

#     links_prompt = f'User\'s request: {user_request}\n\nLinks and inputs on page: {await create_page_summary(include_links=True, include_inputs=True)}'
#     links_filtered = await page_summary_agent.ainvoke(
#         {'messages': [{'role': 'user', 'content': links_prompt}]}
#     )
    
#     actions.debug(f"TOOL USAGE: inspect_page (\n{text_filtered['messages'][-1].content + '\n\n' + links_filtered['messages'][-1].content}\n)")

#     return text_filtered['messages'][-1].content + '\n\n' + links_filtered['messages'][-1].content