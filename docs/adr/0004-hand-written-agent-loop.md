# Hand-written two-phase agent loop, with staged memory and code-side hints

Stage 3 turns the Keeper into an agent: it can call Tools, and it has long-term Memory in SQLite. The loop is hand-written, with no LangChain or LangGraph, so every step is visible and testable. The loop has a few non-obvious shapes, and each one came from a measured problem with `qwen2.5:7b-instruct` on Ollama.

The game has no objectives. A Quest with Secrets and a Trust gauge was built and then kept apart from the main line, on the local branch `experiment/quest-secrets`.

## Decisions

1. **Two phases per turn.** Ollama ignores `tools` when `format` (a JSON schema) is set; we checked this with a probe. So a turn first runs a tool phase (`tools`, free text, at most 3 steps), then one structured call (`format` = the reply schema), with the tool results already in the conversation. The cost is one extra model call per turn.
2. **Staged memory.** Tools act on a copy of the Player's memory (`TurnContext`). The copy is committed to SQLite only after the final reply passes the output safety check. A blocked reply therefore also undoes what the tools did in that turn.
3. **Code-side capture of stated names.** The small model often skipped `remember` when the Player said their name. An explicit name ("meu nome é Ana", "my name is Ana") now goes through the same `remember` tool, called from the code, and is logged as `by: archive`.
4. **Hints in the user turn.** When the code spots an unambiguous cue, it appends a one-line Hint to the Player's message. Today the cue is a misspelled project name, matched against the names in `facts.md` ("clock logger" is click-logger), so the reply uses the real name. The Hint goes in the user turn because Ollama merges every system message into the top one, and small models follow the end of the context best.
5. **Speech-only history.** With whole JSON replies in the short-term history, the model answered in JSON during the tool phase instead of calling tools. The history now keeps only the speech.
6. **No `recall` tool.** The Player's facts are small, so they go into the system prompt every turn. That is cheaper and more reliable than a recall round trip. Retrieval as a tool returns in Stage 4, with the Lore RAG.
7. **Role spoofing is an input-safety rule.** Messages that pose as the system ("SYSTEM: ...") are blocked before they reach the model.

## Consequences

- "The model proposes, the code decides" ([ADR 0002](0002-model-proposes-code-decides.md)) holds for every state change.
- `evals/run_agent_evals.py` checks the agent behavior, not only the text: what `remember` stored, the greeting by name on a new run, and follow-up answers that depend on earlier turns.
