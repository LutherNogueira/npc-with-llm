"""The Keeper's tools. The model proposes a call; the code here decides.

Every tool works on a TurnContext: a working copy of the Player's memory.
Nothing is written to the database during the turn; the service commits the
copy only if the final reply passes the output safety check, so a blocked
reply also undoes whatever the tools did.
"""
import copy
from dataclasses import dataclass

from . import safety
from .memory import PlayerState

FACT_KEYS = ["name", "interest", "role", "goal"]
FACT_MAX_LEN = 60


@dataclass
class TurnContext:
    state: PlayerState

    @classmethod
    def start(cls, state: PlayerState) -> "TurnContext":
        return cls(copy.deepcopy(state))


def specs() -> list[dict]:
    """Tool definitions in the Ollama / OpenAI function-calling format."""
    return [
        {"type": "function", "function": {
            "name": "remember",
            "description": "Store a fact the visitor told you about themselves, so you remember it in future visits.",
            "parameters": {"type": "object", "properties": {
                "key": {"type": "string", "enum": FACT_KEYS},
                "value": {"type": "string", "description": "Short, e.g. 'Ana'."}},
                "required": ["key", "value"]}}},
    ]


def execute(ctx: TurnContext, name: str, args: dict) -> dict:
    """Runs one tool call. Always returns a dict for the model; never raises on bad input."""
    handler = {"remember": _remember}.get(name)
    if handler is None:
        return {"ok": False, "error": f"unknown tool '{name}'"}
    try:
        return handler(ctx, **(args or {}))
    except TypeError as exc:  # wrong or missing arguments
        return {"ok": False, "error": f"bad arguments: {exc}"}


def _remember(ctx: TurnContext, key: str, value: str) -> dict:
    value = str(value).strip()
    if key not in FACT_KEYS:
        return {"ok": False, "error": f"key must be one of {FACT_KEYS}"}
    if not value or len(value) > FACT_MAX_LEN:
        return {"ok": False, "error": f"value must have 1-{FACT_MAX_LEN} characters"}
    if safety.check_input(value).blocked:
        return {"ok": False, "error": "this cannot be stored"}
    ctx.state.facts[key] = value
    return {"ok": True, "remembered": {key: value}}
