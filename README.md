# NPC with LLM

A LucasArts-style point-and-click game in Godot whose NPC, a mysterious hooded Keeper, is powered by a local LLM. The Keeper talks about the author's portfolio, AI and the agent market in a fantasy tone.

The project is built in stages, from a plain structured-JSON chatbot up to a tool-using agent with memory and RAG over the game's lore. It doubles as a hands-on path into AI agent engineering.

## Roadmap

| Stage | What it adds | Status |
|---|---|---|
| 1. Interface | Godot room, dialogue box, verbs, audio, settings menu, talking to a **Mock** NPC that returns the final JSON contract | ✅ Done |
| 2. Chatbot | Python Agent Service with a local LLM (Ollama) returning structured JSON, layered safety and evals | ✅ Done |
| 3. Agent | Hand-written tool loop, long-term memory (SQLite): the Keeper remembers who you are between runs | ✅ Done (on `dev`) |
| 4. Lore RAG | Lore retrieval as one more agent tool (local embeddings + vector store), with cited sources | Planned |

## Architecture

```
Godot 4 game (GDScript)  ──HTTP/JSON──▶  Agent Service (Python, FastAPI)  ──▶  Ollama (local LLM)
     presentation only                     prompts, tools, memory, RAG
```

Key decisions are recorded as ADRs in [`docs/adr/`](docs/adr):

- [Separate Python service with a local LLM via Ollama](docs/adr/0001-separate-python-service-with-ollama.md)
- [The model proposes, the code decides](docs/adr/0002-model-proposes-code-decides.md)
- [Interface first, with a Mock that honors the schema](docs/adr/0003-interface-first-with-mock.md)
- [Hand-written two-phase agent loop, with staged memory and code-side hints](docs/adr/0004-hand-written-agent-loop.md)

Domain vocabulary lives in [`GLOSSARY.md`](GLOSSARY.md).

## JSON contract

Every NPC reply (from the Agent Service, or the Mock when offline) follows this shape, validated in [`npc_schema.gd`](game/scripts/npc_schema.gd):

```json
{
  "speech": "What the Keeper says",
  "language": "pt | en",
  "emotion": "neutral | mysterious | amused | annoyed | curious",
  "gesture": "none | wave | whisper | laugh | vanish",
  "topic": "portfolio | ai | market | world | off_topic | sensitive",
  "safe": true,
  "awaiting": "none | confirmation | free_answer | riddle",
  "suggestions": ["up to 3 short replies"]
}
```

The NPC always answers in the **Game Language** chosen in the menu (Portuguese or English), whatever language the player types in.

## Running

Requirements: [Godot 4.7](https://godotengine.org/download), Python 3.11+, and [Ollama](https://ollama.com) with the model pulled:

```bash
ollama pull qwen2.5:7b-instruct
```

1. Set up the Agent Service once (from `agent/`):

   ```bash
   python -m venv .venv
   .venv/Scripts/python -m pip install -e ".[dev]"
   ```

2. Run the game (or import `game/project.godot` in the editor):

   ```bash
   godot --path game
   ```

   The game starts everything else: if the Agent Service does not answer on `:8000`, the game launches it with the venv's Python, and the service starts Ollama if it is not running. The first reply can take up to a minute while the model loads. When the game closes it stops the service it started; Ollama keeps running. To run the service yourself (e.g. to watch its logs): `.venv/Scripts/python -m uvicorn agent_service.app:app --port 8000`.

3. Pick a language, click the Keeper with **Talk to**, and type freely. **Examine** works on the door, book and mirror. Press **Esc** for the settings menu (language, audio, and making the Keeper forget you). There is no goal to reach: it is a conversation. Tell the Keeper your name and it will remember you next time.

If the Agent Service cannot be started or reached, the game falls back to the local Mock (canned replies, no AI) and shows an "Offline mode" notice, so it always stays playable.

### Agent Service

| Endpoint | Body | Returns |
|---|---|---|
| `GET /health` | | service and Ollama status |
| `POST /greet` | `{player_id, language}` | the Keeper's introduction (by name for a returning Player) |
| `POST /chat` | `{player_id, message, language}` | one reply in the JSON contract |
| `POST /forget` | `{player_id}` | erases what the Keeper remembers about the Player |

Each turn (see [ADR 0004](docs/adr/0004-hand-written-agent-loop.md)):

1. Deterministic input checks.
2. **Tool phase:** the model may call `remember` (name, role, interest, goal), up to 3 steps. The code validates each call and works on a staged copy of the Player's memory. An explicitly stated name ("my name is Ana") is stored by the code itself. A misspelled project name ("clock logger") gets a Hint with the real name.
3. **Reply phase:** Ollama structured outputs (`format` = the reply's JSON schema) and Pydantic validation, with one retry on invalid JSON or wrong language.
4. Output checks.
5. Commit to SQLite (`agent/data/memory.sqlite3`).
6. JSON Lines log, with the tool calls, in `agent/logs/turns.jsonl`.

A blocked reply undoes the turn's tool effects. The last 10 exchanges are resent as short-term memory. Long-term memory survives restarts. What the Keeper knows about the author lives in [`agent/persona/facts.md`](agent/persona/facts.md).

The Keeper never reads LinkedIn live (it needs a login and has no public profile API). To refresh the career facts, download LinkedIn's official export (Settings → Data privacy → Get a copy of your data) and import it (from `agent/`):

```bash
.venv/Scripts/python -m agent_service.linkedin_import path/to/export.zip --dry-run   # preview
.venv/Scripts/python -m agent_service.linkedin_import path/to/export.zip             # update facts.md
```

It reads only the headline, summary, positions, education and skills, and rewrites only the block between the `linkedin` markers in `facts.md`. The Keeper uses it from the next turn on.

Safety has four layers: limits in the system prompt, the model's own `topic`/`safe` fields, rule-based checks on input and output (sensitive topics, prompt injection, a canary that detects prompt leaks), and adversarial evals.

## Tests and evals

```bash
# Agent Service unit tests (fake model, no Ollama needed)
cd agent && .venv/Scripts/python -m pytest

# Evals against the real model: 27 cases x 3 runs (schema, language, safety, injection, no invention, accuracy, scope)
agent/.venv/Scripts/python evals/run_evals.py --repeat 3

# Agent evals: multi-turn scenarios (remember tool, greeting by name on a new run, follow-up answers)
agent/.venv/Scripts/python evals/run_agent_evals.py --repeat 3

# Godot: Mock and schema unit tests, then a smoke test of the full flow
godot --headless --path game --script res://tests/test_mock.gd
godot --headless --path game res://tests/smoke.tscn        # set NPC_SMOKE_BACKEND=1 to use the service
```

Latest runs (qwen2.5:7b-instruct on an RTX 2060 Super):

- Single-turn evals: 81/81 runs passed (27 cases x 3, covering factual accuracy with no "AI is a spell" answers, clear out-of-scope replies and misspelled project names), median latency 3.1 s per turn.
- Agent scenarios: 15/15 runs passed (5 multi-turn scenarios x 3: remember tool, greeting by name on a new run, follow-ups), median 9.4 s per scenario.

## Audio

All sound effects and music are synthesized by [`tools/gen_audio.py`](tools/gen_audio.py) (pure Python, no third-party assets). To regenerate them:

```bash
python tools/gen_audio.py
```

## Project layout

```
game/            Godot project
  scenes/        main room, chat box
  scripts/       room, NPC client, Mock, schema, puppet, audio, settings
  tests/         headless tests
  audio/         generated SFX and music
agent/           Agent Service (FastAPI + Ollama)
  agent_service/ API, agent loop, tools, memory, schema, safety, persona, LLM client
  persona/       the Keeper's instructions and facts about the author
  tests/         unit tests with a fake model
evals/           eval cases, agent scenarios and runners
tools/           audio generator
docs/adr/        architecture decision records
GLOSSARY.md      domain vocabulary
```

Art is placeholder (a code-drawn cut-out puppet and room) until final assets are chosen.
