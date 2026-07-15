import os
from pathlib import Path

from langchain.agents import create_agent
from langchain.chat_models import init_chat_model
from langgraph.checkpoint.memory import InMemorySaver
from langchain.tools import tool

from core.worker_agent import worker_agent as worker
from logs import actions


@tool('create_task', description='Creates a small task for worker agent to achieve')
async def create_task(task: str) -> str:
    """Creates a task

    Returns:
        A confirmation message
    """
    actions.debug(f"TOOL USAGE: create_task ({task = })")
    
    worker_response = await worker.ainvoke(
        {'messages': [{'role': 'user', 'content': task}]}
    )
    
    actions.debug(f"TOOL USAGE: create_task (worker_response: {worker_response['messages'][-1].content})")
    
    return worker_response['messages'][-1].content


core_agent = create_agent(
    model=init_chat_model(
        model=os.getenv("MODEL", "llama-3.3-70b-versatile"),
        model_provider=os.getenv("MODEL_PROVIDER", "groq"),
        temperature=0,
    ),
    tools=[create_task],
    system_prompt=Path("core/prompts/core.md").read_text(),
    checkpointer=InMemorySaver()
)