"""LLM client. The service depends on the `ChatModel` protocol, so tests can use a fake."""
import os
import shutil
import subprocess
import time
from typing import Protocol
from urllib.parse import urlparse

import httpx


class ChatModel(Protocol):
    def chat(self, messages: list[dict], json_schema: dict) -> str:
        """Returns the raw text of the assistant message (expected to be JSON)."""
        ...

    def chat_tools(self, messages: list[dict], tools: list[dict]) -> dict:
        """Returns the assistant message: {"content": str, "tool_calls": [...]}."""
        ...


class OllamaChat:
    """Calls Ollama's /api/chat.

    Ollama ignores `tools` when `format` is set, so a turn uses two kinds of call:
    chat_tools (tool calling, free text) and chat (structured JSON output).
    """

    def __init__(self, base_url: str, model: str, temperature: float, timeout_s: float):
        self.base_url = base_url.rstrip("/")
        self.model = model
        self.temperature = temperature
        self.timeout_s = timeout_s

    def chat(self, messages: list[dict], json_schema: dict) -> str:
        return self._post({"messages": messages, "format": json_schema})["content"]

    def chat_tools(self, messages: list[dict], tools: list[dict]) -> dict:
        message = self._post({"messages": messages, "tools": tools})
        return {"content": message.get("content", ""), "tool_calls": message.get("tool_calls") or []}

    def _post(self, body: dict) -> dict:
        payload = {"model": self.model, "stream": False, "options": {"temperature": self.temperature}, **body}
        response = httpx.post(f"{self.base_url}/api/chat", json=payload, timeout=self.timeout_s)
        response.raise_for_status()
        return response.json()["message"]

    def ensure_running(self, wait_s: float = 20.0) -> bool:
        """Starts a local `ollama serve` if Ollama is not answering (local URLs only).
        Returns whether Ollama is up afterwards."""
        if self.is_up():
            return True
        if urlparse(self.base_url).hostname not in ("127.0.0.1", "localhost"):
            return False
        exe = shutil.which("ollama") or os.path.expandvars(r"%LOCALAPPDATA%\Programs\Ollama\ollama.exe")
        if not os.path.exists(exe):
            return False
        flags = (subprocess.CREATE_NO_WINDOW | subprocess.DETACHED_PROCESS) if os.name == "nt" else 0
        subprocess.Popen([exe, "serve"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                         creationflags=flags, start_new_session=os.name != "nt")
        deadline = time.monotonic() + wait_s
        while time.monotonic() < deadline:
            if self.is_up():
                return True
            time.sleep(0.5)
        return False

    def is_up(self) -> bool:
        try:
            return httpx.get(f"{self.base_url}/api/tags", timeout=3).status_code == 200
        except httpx.HTTPError:
            return False
