from langchain.agents import create_agent
from langchain.chat_models import init_chat_model
from langgraph.checkpoint.memory import InMemorySaver
from langchain.tools import tool

# from core.sub_agents import page_summary_agent
from logs import actions


@tool('create_task', description='Creates a small task for worker agent to achieve')
async def create_task() -> str:
    """Creates a task

    Returns:
        A confirmation message
    """
    actions.debug("TOOL USAGE: ")
    
    return 'Opened a visible browser window that stays open for all subsequent commands.'


core_agent = create_agent(
    model=init_chat_model(
        model='llama-3.3-70b-versatile',
        model_provider='groq',
        temperature=0,
    ),
    tools=[],
    system_prompt=(
        'You are a helpful browser automation agent. '
        'Interpret each user request as a goal and choose a relevant action sequence based on the current page, available tools and the goal. '
        'Use the browser tools to observe, navigate, and interact. '
        'Right before ANY ACTION that affects the page (click, type, navigate), call inspect_page tool and provide the ACTUAL user\'s request EXACTLY as they stated it, WITHOUT any modification, hallucinations, or random queries. '
        'Do NOT change, simplify, or rephrase the user\'s request - pass it letter by letter to get an accurate summary of page elements. '
        'After calling open_browser, goto, or close_browser, immediately report success and stop - do NOT call inspect_page on the result. '
        'Reason step by step, use the smallest useful action first, and continue until the task is complete. '
        'For interaction, use click or type_text with meaningful targets rather than brittle selectors. '
        'For url navigation, use the goto tool with a full URL. '
        'If the request is ambiguous or unclear, ask a short clarifying question instead of guessing. '
        'Do not claim success unless you used the browser tools to verify it.'
        'Do not close the browser until you asked to.'
    ),
    checkpointer=InMemorySaver()
)