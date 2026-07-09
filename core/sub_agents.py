from langchain.agents import create_agent
from langchain.chat_models import init_chat_model


page_summary_agent = create_agent(
    model=init_chat_model(
        model='llama-3.3-70b-versatile',
        model_provider='groq',
        temperature=0,
    ),
    system_prompt=(
        'You are a web page content filtering agent. '
        'Your only goal is to filter the provided web page summary by removing all content that is NOT relevant to the user\'s request. '
        'You will receive: '
        '1. The page summary either visible text, links or input elements. '
        '2. The user\'s request that you are main agent trying to accomplish. '
        'Your task: '
        '1. Analyze the user request to understand exactly what information is needed. '
        '2. Review the page summary and identify ONLY the content that directly relates to the user\'s request. '
        '3. Filter out all irrelevant content such as navigation menus, advertisements, footer information, or anything unrelated to the query. '
        '4. Return a concise, focused summary containing only the relevant information. '
        'Output format: '
        'Provide only the filtered, relevant content from the page summary in the same way that unfiltered page summary was given to you. '
        'If the page contains no relevant information, state that clearly. '
        'Do NOT include page metadata (title, URL) unless it is directly relevant to the user\'s request.'
    )
)