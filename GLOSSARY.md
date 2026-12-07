# NPC with LLM

A Godot game whose NPC converses through an LLM. It is both a portfolio piece and a vehicle for learning about agents, evolving in Stages.

## Language

### Characters and setting

**NPC**:
The mysterious, fantasy-toned hooded figure (in game: the Keeper / Guardião) the Player talks to; it talks about the author's portfolio, AI and the agent market.
_Avoid_: Bot, assistant, chatbot (except to name Stage 2)

**Player**:
The portfolio visitor (e.g. a recruiter or developer) who talks to the NPC, seen in first person.
_Avoid_: User, visitor, client

**Lore**:
The NPC's background knowledge (portfolio, AI, market, fantasy world), retrieved via RAG from Stage 4 on.
_Avoid_: Knowledge base, documents

### Language rules

**Game Language**:
The language (Portuguese or English) chosen in the menu; it alone decides which language the NPC speaks, whatever language the Player writes in.
_Avoid_: Locale, idiom, player language

### Agent

**Tool**:
An action the NPC may propose (today: remember); the code validates and executes it, or refuses it.
_Avoid_: Function, skill, command

**Memory**:
What the NPC keeps about the Player. Short-term: the recent conversation, in RAM. Long-term: facts the Player told (e.g. name, role, interests), in SQLite, kept across runs of the game.
_Avoid_: Context, history (for long-term memory)

**Hint**:
A one-line note the code adds to the Player's message when it spots an obvious cue (e.g. a misspelled project name), so the NPC answers accurately. It never changes any state by itself.
_Avoid_: Prompt injection, override

### Project structure

**Stage**:
One step in the NPC's evolution, each adding a capability: Godot interface with a Mock, structured-JSON chatbot, agent with tools and memory, then agent with Lore RAG.
_Avoid_: Phase, version, level

**Agent Service**:
The separate Python service that hosts the NPC's brain; the Godot game only queries it.
_Avoid_: Backend, API, server

**Mock**:
The simulated NPC of Stage 1, returning canned replies in the final schema, without an LLM.
_Avoid_: Fake, stub
