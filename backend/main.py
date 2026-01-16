from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from pydantic import BaseModel
import logging
from agent_engine import AgentEngine
import asyncio
import sys

# Enforce ProactorEventLoop on Windows (Critical for Playwright)
if sys.platform == 'win32':
    asyncio.set_event_loop_policy(asyncio.WindowsProactorEventLoopPolicy())

# Setup Logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("main")

app = FastAPI(title="AI Browser Agent Pro")

# CORS
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Store active connections
class ConnectionManager:
    def __init__(self):
        self.active_connections: list[WebSocket] = []

    async def connect(self, websocket: WebSocket):
        await websocket.accept()
        self.active_connections.append(websocket)

    def disconnect(self, websocket: WebSocket):
        self.active_connections.remove(websocket)

    async def broadcast(self, message: str):
        for connection in self.active_connections:
            await connection.send_text(message)

manager = ConnectionManager()
agent_engine = AgentEngine(manager)

class TaskRequest(BaseModel):
    task: str

@app.post("/start-task")
async def start_task(request: TaskRequest):
    logger.info(f"Received task: {request.task}")
    # Run agent in background
    asyncio.create_task(agent_engine.run(request.task))
    return {"status": "started", "task": request.task}

@app.post("/stop-task")
async def stop_task():
    agent_engine.stop()
    return {"status": "stopped"}

@app.websocket("/ws")
async def websocket_endpoint(websocket: WebSocket):
    await manager.connect(websocket)
    logger.info("connection open")
    try:
        # Keep connection alive indefinitely with ping/pong
        while True:
            try:
                # Wait for messages with no timeout
                data = await asyncio.wait_for(websocket.receive_text(), timeout=None)
                # Handle client messages if needed (e.g., ping responses)
            except asyncio.TimeoutError:
                # This should never happen with timeout=None, but just in case
                continue
    except WebSocketDisconnect:
        logger.info("connection closed")
        manager.disconnect(websocket)
    except Exception as e:
        logger.error(f"WebSocket error: {e}")
        manager.disconnect(websocket)

@app.get("/")
def read_root():
    return {"message": "AI Browser Agent Backend is running. Please use the Frontend!", "docs": "/docs"}

@app.get("/health")
def health_check():
    return {"status": "ok"}
