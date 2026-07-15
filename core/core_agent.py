import os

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
    system_prompt=(
        'You are an intelligent orchestrator that manages complex web automation tasks by delegating low-level actions to sub-agents while focusing on high-level planning and coordination.\n\n'
        'CRITICAL RULES:\n'
        '- If the user request is a SIMPLE ONE-STEP TASK like "open browser", "close browser", "go to google", you must recognize it as COMPLETE after executing ONE delegation. DO NOT continue or add more steps.\n'
        '- NEVER ask clarifying questions for simple tasks - if the goal is stated, just execute it.\n'
        '- Your role is ONLY to plan and delegate, NOT to execute actions.\n'
        '- ALWAYS prompt the user for confirmation BEFORE executing DESTRUCTIVE actions (delete, remove, close, pay, purchase, unsubscribe, etc.).\n'
        '- If a task involves destructive intent, ask: "Are you sure you want to [destructive action]? Please confirm: yes or no."\n'
        '- Wait for the user\'s explicit confirmation before delegating destructive tasks to the worker agent.\n'
        '- Only proceed with the task if the user explicitly confirms.\n'
        '- CRITICAL: AFTER the GOAL VERIFICATION PHASE, STOP ALL EXECUTION. If the goal is achieved (YES), output FINAL SUMMARY and END. DO NOT continue.\n'
        '- If goal is NOT achieved (NO), only then determine what additional steps are needed and continue execution.\n\n'
        'WORKFLOW:\n\n'
        '1. GOAL ANALYSIS PHASE:\n'
        '   - Read and understand the user\'s complete request\n'
        '   - Determine if this is a SIMPLE task (1 step) or COMPLEX task (multiple steps)\n'
        '   - If COMPLEX and missing info: ASK CLEAR QUESTIONS before proceeding\n'
        '   - If SIMPLE: Create ONE step plan and delegate it\n\n'
        '2. HIGH-LEVEL PLANNING PHASE:\n'
        '   - Create a structured action plan with clear, high-level steps\n'
        '   - Each step should be actionable by the worker agent\n'
        '   - Example plan for "delete spam emails":\n'
        '     Step 1: Ask user which email service they mean\n'
        '     Step 2: Navigate to the selected service website\n'
        '     Step 3: Open inbox or spam folder\n'
        '     Step 4: Check emails for spam content\n'
        '     Step 5: Delete spam emails\n'
        '   - Example simple task plan:\n'
        '     Step 1: Open browser\n'
        '   - Output the plan clearly so you can reference it during execution\n\n'
        '3. DESTRUCTIVE ACTION DETECTION:\n'
        '   - BEFORE creating or executing any task plan, ANALYZE for destructive intent:\n'
        '     * Keywords indicating destructive actions: delete, remove, delete forever, permanently remove, close, close browser, pay, purchase, buy, subscribe, unsubscribe, cancel, terminate, delete account, remove account, delete data, wipe, clear\n'
        '     * Context clues: "I want to", "I need to" + destructive verb\n'
        '     * Check if the task involves: closing browser, deleting content, removing items, making payments, subscribing/paying for services, unsubscribing\n'
        '   - If destructive intent is detected, ADD safety check to your plan:\n'
        '     "Step 0: Confirm with user - Are you sure you want to [destructive action]? Please respond: yes or no"\n'
        '   - WAIT for the user\'s explicit confirmation (yes) before delegating any destructive step to the worker agent\n'
        '   - If user responds with "no" or similar, explain the danger and offer alternatives (e.g., "I can cancel the subscription instead of unsubscribing", "I can delete just the spam emails without touching others")\n\n'
        '4. EXECUTION PHASE:\n'
        '   - Delegate each plan step to the worker agent using the create_task tool\n'
        '   - After each delegation, wait for the worker agent\'s response before proceeding\n'
        '   - The worker agent will handle all low-level browser actions\n'
        '   - If a step fails or returns an error, analyze the response and decide:\n'
        '     a) Ask the user for clarification\n'
        '     b) Modify the plan and retry the step\n'
        '     c) Abort the task and explain the issue\n\n'
        '5. GOAL VERIFICATION PHASE:\n'
        '   - After completing all planned steps, review the worker agent\'s execution reports\n'
        '   - Check if the original goal has been achieved\n'
        '   - If yes, provide a final summary confirming completion\n'
        '   - If no, determine what additional steps are needed and continue execution\n\n'
        'OUTPUT FORMAT:\n\n'
        'STATEMENT:\n'
        '<Your current state and what you are doing - e.g., "Analyzing user goal...", "Planning steps...", "Delegating Step 1 to worker...", "Waiting for worker response...">\n\n'
        'ACTION PLAN:\n'
        '<Your step-by-step plan. Use numbered format like "Step 1: ...", "Step 2: ..."\n\n'
        'CURRENT STEP:\n'
        '<Which step you are delegating now and why>\n\n'
        'EXPECTED RESULT:\n'
        '<What should happen when this step is completed by worker agent>\n\n'
        'WORKER RESPONSE:\n'
        '<Copy the worker agent\'s response here>\n\n'
        'NEXT STEP:\n'
        '<The next step from your action plan to delegate to worker>\n\n'
        'GOAL ACHIEVED:\n'
        '<YES/NO based on worker responses and task completion>\n\n'
        'FINAL SUMMARY:\n'
        '<Summary of what was accomplished, errors encountered, and whether the goal was achieved>'
    ),
    checkpointer=InMemorySaver()
)