"""HTTP API used by the Godot game.

Run:  .venv/Scripts/python -m uvicorn agent_service.app:app --port 8000   (from agent/)
The game also starts it by itself when /health does not answer.
"""
import asyncio
from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException

from .config import settings
from .llm import OllamaChat
from .memory import Memory
from .schema import ChatRequest, GreetRequest, NpcReply, PlayerRequest
from .service import KeeperService

llm = OllamaChat(settings.ollama_url, settings.model, settings.temperature, settings.request_timeout_s)
keeper = KeeperService(llm, settings.persona_dir, settings.log_path, settings.history_exchanges, settings.model,
                       memory=Memory(settings.db_path))


@asynccontextmanager
async def lifespan(_: FastAPI):
    # The service owns its dependency: if the local Ollama is down, start it.
    up = await asyncio.to_thread(llm.ensure_running)
    print(f"Ollama {'ready' if up else 'NOT reachable'} at {settings.ollama_url}", flush=True)
    yield


app = FastAPI(title="Keeper Agent Service", version="0.3.0", lifespan=lifespan)


@app.get("/health")
def health() -> dict:
    return {"status": "ok", "model": settings.model, "ollama": llm.is_up()}


@app.post("/greet", response_model=NpcReply)
def greet(req: GreetRequest) -> NpcReply:
    try:
        return keeper.greet(req.player_id, req.language)
    except Exception as exc:
        raise HTTPException(status_code=503, detail=f"model unavailable: {type(exc).__name__}") from exc


@app.post("/chat", response_model=NpcReply)
def chat(req: ChatRequest) -> NpcReply:
    try:
        return keeper.chat(req.player_id, req.message, req.language)
    except Exception as exc:
        raise HTTPException(status_code=503, detail=f"model unavailable: {type(exc).__name__}") from exc


@app.post("/forget")
def forget(req: PlayerRequest) -> dict:
    """Erases what the Keeper remembers about the Player."""
    keeper.forget(req.player_id)
    return {"forgotten": True}
