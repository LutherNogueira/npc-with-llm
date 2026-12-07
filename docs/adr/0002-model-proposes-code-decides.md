# The model proposes, the code decides

The LLM never changes game state directly. It proposes actions through tool calls (e.g. remember a fact about the Player) and the code validates each one (allowed keys, length, safety checks) before anything is stored. If a proposal is invalid, the code rejects it and returns the error to the model. This guards against hallucination and prompt injection, and it is the standard pattern for production agents.
