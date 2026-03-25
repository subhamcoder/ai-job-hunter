"""
run.py — Correct startup script for Windows.

ALWAYS use this instead of `python main.py`.
Sets WindowsProactorEventLoopPolicy BEFORE uvicorn creates its event loop,
which is required for Playwright (used by Crawl4AI) to spawn browser processes.
"""
import sys
import asyncio

# Must be set BEFORE uvicorn is imported/started
if sys.platform == "win32":
    asyncio.set_event_loop_policy(asyncio.WindowsProactorEventLoopPolicy())

import uvicorn

if __name__ == "__main__":
    uvicorn.run(
        "main:app",
        host="0.0.0.0",
        port=8000,
        reload=False,   # reload=True causes a child reloader process that resets the loop policy
        loop="asyncio",
    )
