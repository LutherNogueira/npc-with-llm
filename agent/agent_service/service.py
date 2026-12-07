"""One conversation turn of the Keeper agent.

    safety in -> tool loop (model proposes, tools decide) -> structured reply
    -> safety out -> commit memory -> log

The hand-written agent loop: Ollama ignores tools when a JSON format is forced,
so the turn first lets the model call tools (free text), then asks for the final
reply with the JSON schema, with the tool results already in the conversation.
"""
import json
import time
from collections import defaultdict, deque
from datetime import datetime, timezone
from pathlib import Path

from pydantic import ValidationError

from . import safety, tools
from .language import detect as detect_language
from .llm import ChatModel
from .memory import Memory
from .persona import memory_block, project_names, stated_name, system_prompt, turn_hints
from .schema import NpcReply, ollama_format

MAX_TOOL_STEPS = 3

GREETING_PROMPT = {
    "pt": "(O visitante acabou de chegar e ainda não disse nada. Apresente-se como o Guardião.)",
    "en": "(The visitor has just arrived and has not said anything yet. Introduce yourself.)",
}
RETURNING_PROMPT = {
    "pt": "(Quem volta é {name}, um visitante que você já conhece. Dê as boas-vindas chamando-o de {name}.)",
    "en": "(The visitor {name}, whom you already know, has come back. Welcome them back, calling them {name}.)",
}


class KeeperService:
    def __init__(self, model: ChatModel, persona_dir: Path, log_path: Path, history_exchanges: int = 10,
                 model_name: str = "", memory: Memory | None = None):
        self.model = model
        self.persona_dir = persona_dir
        self.log_path = log_path
        self.model_name = model_name
        self.memory = memory or Memory(log_path.parent / "memory.sqlite3")
        self.tool_specs = tools.specs()
        self.project_names = project_names(persona_dir)
        # player_id -> recent messages (short-term memory), oldest dropped first.
        self._history: dict[str, deque] = defaultdict(lambda: deque(maxlen=history_exchanges * 2))

    def greet(self, player_id: str, language: str) -> NpcReply:
        self._history.pop(player_id, None)
        prompt = GREETING_PROMPT[language]
        name = self.memory.load(player_id).facts.get("name")
        if name:
            prompt = RETURNING_PROMPT[language].format(name=name)
        return self._turn(player_id, prompt, language, is_greeting=True)

    def chat(self, player_id: str, message: str, language: str) -> NpcReply:
        return self._turn(player_id, message, language, is_greeting=False)

    def forget(self, player_id: str) -> None:
        """Erases the long-term memory about the Player and the current conversation."""
        self.memory.forget(player_id)
        self._history.pop(player_id, None)

    # ----------------------------------------------------------------- turn
    def _turn(self, player_id: str, message: str, language: str, is_greeting: bool) -> NpcReply:
        started = time.perf_counter()
        log = {"player_id": player_id, "game_language": language, "player_message": message,
               "model": self.model_name, "tool_calls": [], "raw_outputs": [], "retries": 0,
               "safety": None, "error": None}
        saved = self.memory.load(player_id)
        ctx = tools.TurnContext.start(saved)

        verdict = safety.Verdict(False) if is_greeting else safety.check_input(message)
        if verdict.blocked:
            reply = safety.refusal(language)
            log["safety"] = verdict.reason
        else:
            if not is_greeting:
                self._capture_name(ctx, message, log)
            reply = self._run_agent(ctx, message, language, log, use_tools=not is_greeting)
            out = safety.check_output(reply)
            if out.blocked:
                log["safety"] = out.reason
                reply = safety.refusal(language)
            if log["safety"]:  # blocked or invalid reply: undo the tools' effects
                ctx = tools.TurnContext.start(saved)

        reply.language = language  # the Game Language is authoritative
        self.memory.save(ctx.state)

        if not is_greeting and not verdict.blocked:
            self._history[player_id].append({"role": "user", "content": message})
            # Only the speech: whole JSON replies in the history make the model answer
            # in JSON during the tool phase instead of calling tools.
            self._history[player_id].append({"role": "assistant", "content": reply.speech})

        log["reply"] = reply.model_dump()
        log["memory"] = ctx.state.facts
        log["latency_ms"] = round((time.perf_counter() - started) * 1000)
        self._write_log(log)
        return reply

    @staticmethod
    def _capture_name(ctx: tools.TurnContext, message: str, log: dict) -> None:
        """An explicitly stated name goes through the remember tool without waiting for
        the model, which often forgets to call it. Same validation, logged as 'archive'."""
        name = stated_name(message)
        if name and ctx.state.facts.get("name") != name:
            args = {"key": "name", "value": name}
            log["tool_calls"].append({"name": "remember", "args": args, "result": tools.execute(ctx, "remember", args), "by": "archive"})

    # ---------------------------------------------------------------- agent
    def _run_agent(self, ctx: tools.TurnContext, message: str, language: str, log: dict, use_tools: bool) -> NpcReply:
        system = system_prompt(self.persona_dir, language) + "\n\n" + memory_block(ctx.state)
        messages = [{"role": "system", "content": system}]
        messages += list(self._history[ctx.state.player_id])
        hints = turn_hints(self.project_names, message) if use_tools else ""
        if hints:
            # Appended to the user turn: Ollama merges every system message into the
            # top one, and small models follow the end of the context best.
            log["hints"] = hints
        messages.append({"role": "user", "content": message + (f"\n\n({hints})" if hints else "")})

        # Phase 1: the model may call tools; each call is validated and executed by the code.
        for _ in range(MAX_TOOL_STEPS if use_tools else 0):
            out = self._call(log, lambda: self.model.chat_tools(messages, self.tool_specs))
            calls = out.get("tool_calls") or []
            if not calls:
                if out.get("content"):
                    log["raw_outputs"].append({"draft": out["content"]})
                break
            messages.append({"role": "assistant", "content": out.get("content", ""), "tool_calls": calls})
            for call in calls:
                fn = call.get("function", {})
                name, args = fn.get("name", ""), fn.get("arguments") or {}
                if isinstance(args, str):
                    try:
                        args = json.loads(args)
                    except json.JSONDecodeError:
                        args = {}
                result = tools.execute(ctx, name, args)
                log["tool_calls"].append({"name": name, "args": args, "result": result})
                messages.append({"role": "tool", "tool_name": name, "content": json.dumps(result, ensure_ascii=False)})

        # Phase 2: the final reply, forced into the JSON contract.
        return self._structured_reply(messages, language, log)

    def _structured_reply(self, messages: list[dict], language: str, log: dict) -> NpcReply:
        schema = ollama_format()
        for attempt in range(2):  # one retry on invalid output or wrong language
            raw = self._call(log, lambda: self.model.chat(messages, schema))
            log["raw_outputs"].append(raw)
            try:
                reply = NpcReply.model_validate(json.loads(raw))
            except (json.JSONDecodeError, ValidationError) as exc:
                log["retries"] = attempt + 1
                messages.append({"role": "user", "content": f"(Your last reply was invalid: {type(exc).__name__}. Reply again with valid JSON only.)"})
                continue
            wrong_language = reply.language != language or detect_language(reply.speech) not in (None, language)
            if wrong_language and attempt == 0:
                log["retries"] = 1
                messages.append({"role": "assistant", "content": raw})
                messages.append({"role": "user", "content": f"(Rewrite your last reply in the required language: {language}.)"})
                continue
            return reply
        log["safety"] = "output:invalid_after_retry"
        return safety.refusal(language)

    @staticmethod
    def _call(log: dict, fn):
        try:
            return fn()
        except Exception as exc:  # network / server failure
            log["error"] = f"{type(exc).__name__}: {exc}"
            raise

    def _write_log(self, entry: dict) -> None:
        entry["ts"] = datetime.now(timezone.utc).isoformat()
        self.log_path.parent.mkdir(parents=True, exist_ok=True)
        with self.log_path.open("a", encoding="utf-8") as f:
            f.write(json.dumps(entry, ensure_ascii=False) + "\n")
