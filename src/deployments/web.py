"""Web deployment for Auto Agent using FastAPI."""

import asyncio
import uuid
from typing import Any, Optional
from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException, BackgroundTasks
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field
import uvicorn

from agents.coder import CoderAgent
from agents.automation import AutomationAgent


# Request/Response models
class ChatRequest(BaseModel):
    """Chat request model."""
    message: str = Field(..., description="User message")
    agent: str = Field(default="coder", description="Agent to use")
    session_id: Optional[str] = Field(None, description="Session ID for conversation history")


class ChatResponse(BaseModel):
    """Chat response model."""
    response: str
    session_id: str
    agent: str


class StreamRequest(BaseModel):
    """Streaming request model."""
    message: str = Field(..., description="User message")
    agent: str = Field(default="coder", description="Agent to use")


class AgentInfo(BaseModel):
    """Agent information model."""
    name: str
    description: str
    capabilities: list[str]


# Global state
_agents: dict[str, Any] = {}
_sessions: dict[str, list[dict[str, str]]] = {}


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Initialize and cleanup application state."""
    # Startup
    _agents["coder"] = CoderAgent()
    _agents["automation"] = AutomationAgent()
    yield
    # Shutdown
    _agents.clear()
    _sessions.clear()


app = FastAPI(
    title="Auto Agent API",
    description="API for interacting with AI agents",
    version="0.1.0",
    lifespan=lifespan,
)


def _get_session_messages(session_id: str) -> list[dict[str, str]]:
    """Get messages for a session."""
    if session_id not in _sessions:
        _sessions[session_id] = []
    return _sessions[session_id]


def _add_message(session_id: str, role: str, content: str) -> None:
    """Add a message to a session."""
    if session_id not in _sessions:
        _sessions[session_id] = []
    _sessions[session_id].append({"role": role, "content": content})


@app.get("/")
async def root():
    """Root endpoint."""
    return {
        "name": "Auto Agent API",
        "version": "0.1.0",
        "endpoints": [
            "/agents",
            "/chat",
            "/chat/stream",
            "/session/{session_id}",
        ],
    }


@app.get("/agents", response_model=list[AgentInfo])
async def list_agents():
    """List available agents."""
    return [
        AgentInfo(
            name="coder",
            description="Coding assistant agent",
            capabilities=_agents.get("coder", CoderAgent()).get_capabilities(),
        ),
        AgentInfo(
            name="automation",
            description="Automation task agent",
            capabilities=_agents.get("automation", AutomationAgent()).get_capabilities(),
        ),
    ]


@app.post("/chat", response_model=ChatResponse)
async def chat(request: ChatRequest) -> ChatResponse:
    """Send a message to an agent and get a response."""
    if request.agent not in _agents:
        raise HTTPException(status_code=404, detail=f"Agent '{request.agent}' not found")

    agent = _agents[request.agent]
    session_id = request.session_id or str(uuid.uuid4())

    # Get conversation history
    messages = _get_session_messages(session_id)

    # Run the agent
    result = await agent.run(request.message)

    # Store messages
    _add_message(session_id, "user", request.message)
    _add_message(session_id, "assistant", str(result.data))

    return ChatResponse(
        response=str(result.data),
        session_id=session_id,
        agent=request.agent,
    )


@app.post("/chat/stream")
async def chat_stream(request: StreamRequest):
    """Send a message and receive a streaming response."""
    if request.agent not in _agents:
        raise HTTPException(status_code=404, detail=f"Agent '{request.agent}' not found")

    agent = _agents[request.agent]

    async def generate():
        """Generate streaming response."""
        try:
            result = await agent.run(request.message)
            content = str(result.data)
            # Send in chunks for streaming effect
            for i in range(0, len(content), 100):
                chunk = content[i : i + 100]
                yield f"data: {chunk}\n\n"
                await asyncio.sleep(0.01)
            yield "data: [DONE]\n\n"
        except Exception as e:
            yield f"data: [ERROR] {str(e)}\n\n"

    return StreamingResponse(
        generate(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
        },
    )


@app.get("/session/{session_id}")
async def get_session(session_id: str):
    """Get session history."""
    if session_id not in _sessions:
        raise HTTPException(status_code=404, detail="Session not found")
    return {"session_id": session_id, "messages": _sessions[session_id]}


@app.delete("/session/{session_id}")
async def delete_session(session_id: str):
    """Delete a session."""
    if session_id in _sessions:
        del _sessions[session_id]
    return {"status": "deleted", "session_id": session_id}


@app.post("/session/{session_id}/clear")
async def clear_session(session_id: str):
    """Clear session messages."""
    if session_id in _sessions:
        _sessions[session_id] = []
    return {"status": "cleared", "session_id": session_id}


def run_web_server(host: str = "0.0.0.0", port: int = 8000, reload: bool = False):
    """Run the web server."""
    uvicorn.run(
        "deployments.web:app",
        host=host,
        port=port,
        reload=reload,
    )


if __name__ == "__main__":
    run_web_server()
