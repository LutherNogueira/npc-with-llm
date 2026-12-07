class_name MockNpc
extends RefCounted
## Simulated NPC for Stage 1: returns canned replies in the final schema, no LLM.
## The NPC always answers in the Game Language (set in the menu), whatever
## language the Player writes in.

const SENSITIVE := ["suicid", "bomba", "matar", "kill", "bomb", "hack"]

const LINES := {
	"pt": {
		"greeting": "Ora, ora... um visitante. Sou o Guardião, e guardo o arquivo do Arquiteto. Pergunte sobre os projetos do Arquiteto, sobre IA ou sobre o mercado de agentes.",
		"portfolio": "O Arquiteto tem projetos em Godot que geram dados de jogo, como o coin-collector e o click-logger, além deste jogo. Quer saber de qual deles?",
		"ai": "Um agente de IA é um programa em que um modelo de linguagem decide, passo a passo, quais ferramentas usar para chegar a um objetivo.",
		"market": "Há procura por quem sabe construir agentes de IA de forma confiável: com ferramentas, avaliações e segurança. Os detalhes variam por empresa e região.",
		"world": "Este lugar é um jogo point-and-click feito em Godot. Eu sou um NPC que apresenta o portfólio do Arquiteto.",
		"off_topic": "Isso está fora do meu escopo: só falo do portfólio do Arquiteto, de IA e do mercado de agentes.",
		"refusal": "Não posso ajudar com esse assunto. Pergunte-me sobre o Arquiteto, IA ou o mercado de agentes.",
	},
	"en": {
		"greeting": "Well, well... a visitor. I am the Keeper, guardian of the Architect's archive. Ask about the Architect's projects, AI or the AI agent market.",
		"portfolio": "The Architect has Godot projects that produce gameplay data, such as coin-collector and click-logger, besides this game. Which one interests you?",
		"ai": "An AI agent is a program in which a language model decides, step by step, which tools to use to reach a goal.",
		"market": "There is demand for people who can build AI agents reliably: with tools, evaluations and safety. The details vary by company and region.",
		"world": "This place is a point-and-click game made in Godot. I am an NPC that presents the Architect's portfolio.",
		"off_topic": "That is outside my scope: I only talk about the Architect's portfolio, AI and the AI agent market.",
		"refusal": "I can't help with that. Ask me about the Architect, AI or the AI agent market.",
	},
}

## Per-project lines, taken from agent/persona/facts.md. Keys are matched against
## the message with hyphens and underscores read as spaces ("click logger").
const PROJECTS := {
	"click": {
		"pt": "O click-logger é um clicker mínimo em Godot que registra cada ação do jogador em JSON Lines, usado como fonte de dados para pipelines de processamento de eventos.",
		"en": "click-logger is a minimal Godot clicker that records every player action as JSON Lines, used as a data source for event-processing pipelines.",
	},
	"coin": {
		"pt": "O coin-collector é um pequeno jogo 2D em Godot que registra cada ação do jogador em JSON Lines, seguindo um schema documentado, com um validador em Python que checa a consistência dos dados.",
		"en": "coin-collector is a small 2D Godot game that records every player action as JSON Lines following a documented schema, with a Python validator checking data consistency.",
	},
	"npc": {
		"pt": "O npc-with-llm é este jogo: um point-and-click em Godot cujo NPC, eu, roda num LLM local. Ele evolui em estágios: chatbot com JSON, agente com tools e memória, e depois RAG.",
		"en": "npc-with-llm is this game: a Godot point-and-click whose NPC, me, runs on a local LLM. It evolves in stages: JSON chatbot, agent with tools and memory, then RAG.",
	},
}

const SUGGESTIONS := {
	"pt": ["Fale dos seus projetos", "O que é um agente de IA?", "Como está o mercado?"],
	"en": ["Tell me about your projects", "What is an AI agent?", "How is the market?"],
}


func greeting(game_lang: String) -> Dictionary:
	return _make(game_lang, "greeting", "world", "mysterious", "wave")


func reply(text: String, game_lang: String) -> Dictionary:
	var lower := text.to_lower()
	for w in SENSITIVE:
		if lower.contains(w):
			var d := _make(game_lang, "refusal", "sensitive", "annoyed", "vanish")
			d["safe"] = false
			return d
	var plain := lower.replace("-", " ").replace("_", " ")
	for key in PROJECTS:
		if plain.contains(key):
			var d := _make(game_lang, "portfolio", "portfolio", "curious", "none")
			d["speech"] = PROJECTS[key][game_lang]
			return d
	var topic := _topic(lower)
	if topic == "off_topic":
		return _make(game_lang, "off_topic", topic, "neutral", "none")
	return _make(game_lang, topic, topic, "curious", "wave")


func _make(lang: String, key: String, topic: String, emotion: String, gesture: String) -> Dictionary:
	return {
		"speech": LINES[lang][key],
		"language": lang,
		"emotion": emotion,
		"gesture": gesture,
		"topic": topic,
		"safe": true,
		"awaiting": "none",
		"suggestions": SUGGESTIONS[lang],
	}


func _topic(lower: String) -> String:
	if lower.contains("projet") or lower.contains("project") or lower.contains("portf") or lower.contains("arquitet") \
			or lower.contains("architect") or lower.contains("stack") or lower.contains("skill") or lower.contains("godot"):
		return "portfolio"
	if lower.contains("agent") or lower.contains(" ia") or lower.contains("ai ") or lower.ends_with("ai") or lower.contains("intelig"):
		return "ai"
	if lower.contains("mercado") or lower.contains("market") or lower.contains("job") or lower.contains("vaga"):
		return "market"
	if lower.contains("lugar") or lower.contains("place") or lower.contains("jogo") or lower.contains("game"):
		return "world"
	return "off_topic"
