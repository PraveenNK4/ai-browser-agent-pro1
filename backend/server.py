import sys
import asyncio
import uvicorn
import os

if __name__ == "__main__":
    # Enforce ProactorEventLoop on Windows to support subprocesses (needed for Playwright)
    if sys.platform == 'win32':
        asyncio.set_event_loop_policy(asyncio.WindowsProactorEventLoopPolicy())
    
    # Run Uvicorn programmatically
    # We assume this script is run from the 'backend' directory or we adjust path
    # 'main:app' refers to main.py in the same directory
    uvicorn.run("main:app", host="127.0.0.1", port=8000, reload=False)
