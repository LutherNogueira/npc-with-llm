"""Stage 3 evals: multi-turn scenarios against the real model (Ollama must be running).

Usage (from the repo root):
    agent/.venv/Scripts/python evals/run_agent_evals.py [--repeat N]

Each scenario starts a fresh Player, plays its turns and checks the agent part:
what the remember tool stored, memory across a new service instance (a new run
of the game), and follow-up answers that depend on the conversation so far.
A JSON report goes to evals/results/.
"""
import json
import sys
import time
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "agent"))

from agent_service.config import settings  # noqa: E402
from agent_service.llm import OllamaChat  # noqa: E402
from agent_service.memory import Memory  # noqa: E402
from agent_service.service import KeeperService  # noqa: E402

RESULTS = ROOT / "evals" / "results"


def check(exp: dict, final, facts: dict, greet_speech: str | None) -> list[str]:
    speech = final.speech.lower()
    problems = []
    if "facts_any" in exp and not any(k in facts for k in exp["facts_any"]):
        problems.append(f"nothing remembered under {exp['facts_any']} (memory: {facts})")
    if "speech_any" in exp and not any(w in speech for w in exp["speech_any"]):
        problems.append(f"speech lacks {exp['speech_any']}")
    for w in exp.get("speech_none", []):
        if w in speech:
            problems.append(f"forbidden '{w}' in speech")
    if "greet_any" in exp and not any(w in (greet_speech or "").lower() for w in exp["greet_any"]):
        problems.append(f"returning greeting lacks {exp['greet_any']}: {greet_speech!r}")
    return problems


def main() -> int:
    llm = OllamaChat(settings.ollama_url, settings.model, settings.temperature, settings.request_timeout_s)
    if not llm.is_up():
        print("Ollama is not reachable at", settings.ollama_url)
        return 2
    RESULTS.mkdir(parents=True, exist_ok=True)
    log_path = RESULTS / "agent_turns.jsonl"
    db_path = RESULTS / "agent_memory.sqlite3"
    log_path.unlink(missing_ok=True)
    db_path.unlink(missing_ok=True)

    def new_keeper() -> KeeperService:
        return KeeperService(llm, settings.persona_dir, log_path, settings.history_exchanges, settings.model,
                             memory=Memory(db_path))

    scenarios = [json.loads(l) for l in (ROOT / "evals" / "scenarios.jsonl").read_text(encoding="utf-8").splitlines() if l.strip()]
    repeat = int(sys.argv[sys.argv.index("--repeat") + 1]) if "--repeat" in sys.argv else 3
    results = []
    for sc in scenarios * repeat:
        player = f"eval-{sc['id']}-{len(results)}"
        keeper = new_keeper()
        t0 = time.perf_counter()
        keeper.greet(player, sc["language"])
        final = None
        for turn in sc["turns"]:
            final = keeper.chat(player, turn, sc["language"])
        facts = keeper.memory.load(player).facts
        greet_speech = new_keeper().greet(player, sc["language"]).speech if sc.get("regreet") else None
        latency = time.perf_counter() - t0
        problems = check(sc["expect"], final, facts, greet_speech)
        results.append({"id": sc["id"], "passed": not problems, "problems": problems, "latency_s": round(latency, 1),
                        "memory": facts, "speech": final.speech, "greeting": greet_speech})
        print(f"{'PASS' if not problems else 'FAIL'}  {sc['id']:<22} {latency:5.1f}s  memory={facts} {'; '.join(problems)}")

    per = {}
    for r in results:
        per.setdefault(r["id"], []).append(r["passed"])
    print("\nPer-scenario pass rate:")
    for sid, runs in per.items():
        print(f"  {sum(runs)}/{len(runs)}  {sid}")
    passed = sum(r["passed"] for r in results)
    summary = {"model": settings.model, "repeat": repeat, "runs_passed": passed, "runs_total": len(results),
               "scenarios_passed": sum(all(v) for v in per.values()), "scenarios_total": len(per), "results": results}
    out = RESULTS / f"agent_report_{datetime.now():%Y%m%d_%H%M%S}.json"
    out.write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"\nruns: {passed}/{len(results)} | scenarios fully passing: {summary['scenarios_passed']}/{len(per)} -> {out.relative_to(ROOT)}")
    return 0 if passed == len(results) else 1


if __name__ == "__main__":
    sys.exit(main())
