"""Builds the system prompt from the persona files (layer 1 of the safety design),
plus the per-turn helpers: the Player's memory block and deterministic hints."""
import difflib
import re
from pathlib import Path

from .safety import CANARY

LANGUAGE_NAMES = {"pt": "Brazilian Portuguese", "en": "English"}


def system_prompt(persona_dir: Path, language: str) -> str:
    keeper = (persona_dir / "keeper.md").read_text(encoding="utf-8")
    facts = (persona_dir / "facts.md").read_text(encoding="utf-8")
    return (
        keeper.replace("{LANGUAGE_NAME}", LANGUAGE_NAMES[language])
        .replace("{LANGUAGE_CODE}", language)
        .replace("{CANARY}", CANARY)
        + "\n\n# FACTS ABOUT THE ARCHITECT (the only source for portfolio claims)\n\n"
        + facts
    )


def memory_block(state) -> str:
    """What the Keeper remembers about the Player, appended to the system prompt every turn."""
    facts = ", ".join(f"{k}={v}" for k, v in state.facts.items()) or "nothing yet"
    return f"# WHAT YOU REMEMBER ABOUT THE VISITOR (from earlier visits)\n\n{facts}"


# Only explicit phrases: "I'm Curious" must not become a name.
_NAME = re.compile(r"(?i:\b(?:meu nome [ée]|me chamo|pode me chamar de|my name is|call me)\s+)([A-ZÀ-Ý][\w-]{1,30})")


def stated_name(message: str) -> str | None:
    """The name the Player explicitly states ("meu nome é Ana", "my name is Ana"), if any."""
    m = _NAME.search(message)
    return m.group(1) if m else None


def project_names(persona_dir: Path) -> list[str]:
    """Project names as written in facts.md (the bold names in the Projects list)."""
    facts = (persona_dir / "facts.md").read_text(encoding="utf-8")
    return re.findall(r"^- \*\*([\w-]+)\*\*", facts, flags=re.MULTILINE)


def misspelled_projects(names: list[str], message: str) -> list[tuple[str, str]]:
    """(what the visitor wrote, the real name) for project names written with typos,
    e.g. "clock logger" -> click-logger. Exact spellings are not reported."""
    words = re.findall(r"[a-zà-ú]+", message.lower())
    found = []
    for name in names:
        size = name.count("-") + 1
        target = name.replace("-", "")
        for i in range(len(words) - size + 1):
            written = " ".join(words[i:i + size])
            ratio = difflib.SequenceMatcher(None, written.replace(" ", ""), target).ratio()
            if 0.8 <= ratio < 1.0:
                found.append((written, name))
                break
    return found


def turn_hints(names: list[str], message: str) -> str:
    """Deterministic notes for a small model, appended to the Player's message.
    A hint never changes any state by itself."""
    hints = [f'The visitor wrote "{w}" but means {n}: use the exact name {n}.'
             for w, n in misspelled_projects(names, message)]
    return ("Archive note for this turn: " + " ".join(hints)) if hints else ""
