import asyncio
import sys

from langchain_core.runnables import RunnableConfig
from dotenv import find_dotenv, load_dotenv

load_dotenv(find_dotenv())

from core import agent, close_browser_manual
from logs import actions


async def ensure_playwright_ready():
    """Ensure Playwright browsers are installed before starting."""
    try:
        from playwright.async_api import async_playwright
        pw = await async_playwright().start()
        try:
            browser = await pw.chromium.launch(headless=True)
            await browser.close()
        finally:
            await pw.stop()
        actions.debug(f"CHECK: Playwright ready")
    except Exception as exc:
        actions.error(f"CHECK: Playwright not ready: {exc}")
        sys.exit(1)


async def main():
    """Main entry point for the browser agent application."""
    actions.debug(f"SYSTEM START")

    await ensure_playwright_ready()

    while True:
        user_prompt = input('[Request (blank to quit)]\n>> ').strip()
        actions.debug(f"USER PROMPT: {user_prompt}")
        if not user_prompt:
            break

        try:
            print('\n[Processing]')
            response = await agent.ainvoke(
                {'messages': [{'role': 'user', 'content': user_prompt}]},
                config=RunnableConfig(configurable={'thread_id': '1'})
            )
            print('\n\n[Agent response]\n')
            
            actions.debug(f"AGENT RESPONSE MESAGE: {response['messages'][-1].content}")
            print(response['messages'][-1].content)

        except Exception as exc:
            print(f'Error occurred: {exc}')
            import traceback
            traceback.print_exc()

    await close_browser_manual()
    
    actions.debug(f"SYSTEM EXIT")


if __name__ == '__main__':
    asyncio.run(main())
