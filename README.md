# NPC with LLM

A point-and-click game in Godot. Its NPC, a hooded Keeper, runs on a local LLM and talks about the author's portfolio, AI and the agent market, in a fantasy tone but with accurate facts. It is built in stages, as a hands-on path into AI agent engineering.

| Stage | What it adds | Status |
|---|---|---|
| 1. Interface | Godot room, dialogue, verbs, audio, settings; a **Mock** NPC that follows the final JSON contract | ✅ |
| 2. Chatbot | Python Agent Service + Ollama: structured JSON, layered safety, evals | ✅ |
| 3. Agent | Hand-written tool loop, long-term memory in SQLite (the Keeper remembers you) | ✅ on `dev` |
| 4. Lore RAG | Lore retrieval as an agent tool, with cited sources | Planned |

```
Godot game (GDScript)  ──HTTP/JSON──▶  Agent Service (FastAPI)  ──▶  Ollama (qwen2.5:7b-instruct)
  presentation only                    prompts, tools, memory, safety
```

Design decisions are recorded in [`docs/adr/`](docs/adr), and the vocabulary in [`GLOSSARY.md`](GLOSSARY.md).

## Running

You need [Godot 4.7](https://godotengine.org/download), Python 3.11+ and [Ollama](https://ollama.com).

```bash
ollama pull qwen2.5:7b-instruct
cd agent && python -m venv .venv && .venv/Scripts/python -m pip install -e ".[dev]"
godot --path game
```

The game starts the Agent Service, and the service starts Ollama. The first reply can take up to a minute while the model loads. If the service can't be reached, the game falls back to the Mock and shows "Offline mode".

How to play: pick a language, click the Keeper with **Talk to**, and type freely. There is no goal. Tell the Keeper your name and it remembers you next time. **Esc** opens the settings (language, audio, forget me).

## How a turn works

`POST /chat {player_id, message, language}` returns one reply in this contract (the NPC always speaks the menu's Game Language):

```json
{"speech": "...", "language": "pt|en", "emotion": "neutral|mysterious|amused|annoyed|curious",
 "gesture": "none|wave|whisper|laugh|vanish", "topic": "portfolio|ai|market|world|off_topic|sensitive",
 "safe": true, "awaiting": "none|confirmation|free_answer|riddle", "suggestions": ["..."]}
```

1. Input safety checks (sensitive topics, prompt injection, role spoofing).
2. **Tool phase:** the model may call `remember` on a staged copy of the Player's memory.
3. **Reply phase:** Ollama structured output and Pydantic validation, with one retry.
4. Output safety checks. A blocked reply undoes the turn's tool effects.
5. Commit to SQLite, then log to `agent/logs/turns.jsonl`.

The full design is in [ADR 0004](docs/adr/0004-hand-written-agent-loop.md). Other endpoints: `GET /health`, `POST /greet`, `POST /forget`.

## The author's facts

Everything the Keeper knows about the author is in [`agent/persona/facts.md`](agent/persona/facts.md). LinkedIn isn't read live. To refresh it, download LinkedIn's export (Settings → Data privacy → Get a copy of your data), then run this from `agent/`:

```bash
.venv/Scripts/python -m agent_service.linkedin_import path/to/export.zip [--dry-run]
```

This reads only the headline, summary, positions, education and skills, and rewrites only the `linkedin` block.

## Tests and evals

```bash
cd agent && .venv/Scripts/python -m pytest                            # unit tests, fake model
agent/.venv/Scripts/python evals/run_evals.py --repeat 3              # 27 single-turn cases, real model
agent/.venv/Scripts/python evals/run_agent_evals.py --repeat 3        # multi-turn agent scenarios
godot --headless --path game --script res://tests/test_mock.gd        # Mock + schema
godot --headless --path game res://tests/smoke.tscn                   # full flow (NPC_SMOKE_BACKEND=1 for the service)
```

Latest runs on an RTX 2060 Super:

- single-turn evals: 81/81, median 3.1 s per turn;
- agent scenarios: 15/15, median 9.4 s.

## Layout

```
game/     Godot project (scenes, scripts, tests, generated audio)
agent/    Agent Service: agent_service/ code, persona/ prompt + facts, tests/
evals/    eval cases, agent scenarios, runners
tools/    audio generator (all sounds synthesized, no third-party assets)
docs/adr/ architecture decision records
```

Art is a placeholder: a code-drawn puppet and room.
