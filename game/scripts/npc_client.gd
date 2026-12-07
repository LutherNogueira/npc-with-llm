extends Node
## NPC client (autoload "NpcClient").
## Talks to the Agent Service over HTTP. If the service cannot be reached, it
## falls back to the local MockNpc so the game stays playable.
## `language` is the Game Language: changed only through the menu.
## `player_id` is stable across runs (user://player.cfg), so the Keeper's
## long-term memory (e.g. the Player's name) follows the Player.
## When running from the repo, the client starts the Agent Service itself if
## /health does not answer (and the service starts Ollama), then stops it on exit.

signal thinking_started
signal response_received(data: Dictionary)
signal language_changed(lang: String)
signal backend_changed(online: bool)

const PLAYER_FILE := "user://player.cfg"

## Empty string = always use the mock.
var backend_url := "http://127.0.0.1:8000"
var language := "pt"
var player_id := ""
## True once a connection attempt failed; the rest of the session uses the mock.
var using_mock := false

var _mock := MockNpc.new()
var _boot_state := "unchecked"  # unchecked | booting | online | offline
var _service_pid := -1  # set when this game started the Agent Service


func _ready() -> void:
	randomize()
	var cfg := ConfigFile.new()
	cfg.load(PLAYER_FILE)
	player_id = cfg.get_value("player", "id", "")
	if player_id == "":
		player_id = "godot-%d-%d" % [Time.get_unix_time_from_system(), randi() % 100000]
		cfg.set_value("player", "id", player_id)
		cfg.save(PLAYER_FILE)


## Makes sure the Agent Service is up, starting it when needed. Safe to call
## many times; requests wait for it. Called early (language screen) to warm up.
func warm_up() -> void:
	if backend_url == "" or _boot_state != "unchecked":
		return
	_boot_state = "booting"
	if await _health_ok():
		_boot_state = "online"
		return
	if not _start_service():
		_boot_state = "offline"
		return
	var waited := 0.0
	while waited < 45.0:  # uvicorn import + Ollama start
		await get_tree().create_timer(1.0).timeout
		waited += 1.0
		if await _health_ok():
			_boot_state = "online"
			return
	_boot_state = "offline"


func _health_ok() -> bool:
	var http := HTTPRequest.new()
	http.timeout = 2.0
	add_child(http)
	if http.request(backend_url + "/health") != OK:
		http.queue_free()
		return false
	var res: Array = await http.request_completed
	http.queue_free()
	return res[0] == HTTPRequest.RESULT_SUCCESS and res[1] == 200


## Launches `uvicorn agent_service.app:app` with the repo's venv. Only works when
## the game runs from the repository (editor or `godot --path game`).
func _start_service() -> bool:
	var agent_dir := ProjectSettings.globalize_path("res://").path_join("../agent").simplify_path()
	var python := agent_dir.path_join(".venv/Scripts/python.exe" if OS.get_name() == "Windows" else ".venv/bin/python")
	if not FileAccess.file_exists(python):
		push_warning("Agent Service not found at %s; using the mock." % agent_dir)
		return false
	var port := backend_url.get_slice(":", 2).to_int()
	_service_pid = OS.create_process(python, ["-m", "uvicorn", "--app-dir", agent_dir,
		"agent_service.app:app", "--port", str(port)])
	return _service_pid > 0


func _exit_tree() -> void:
	if _service_pid > 0:
		OS.kill(_service_pid)  # only the service this game started; Ollama keeps running


func set_language(lang: String) -> void:
	if lang == language:
		return
	language = lang
	language_changed.emit(lang)


func greet() -> void:
	_request("/greet", {"player_id": player_id, "language": language},
		func() -> Dictionary: return _mock.greeting(language))


func send_message(text: String) -> void:
	thinking_started.emit()
	_request("/chat", {"player_id": player_id, "message": text, "language": language},
		func() -> Dictionary: return _mock.reply(text, language))


## Asks the service to erase what the Keeper remembers about this Player.
func forget_me() -> void:
	if backend_url == "" or using_mock:
		return
	var http := HTTPRequest.new()
	add_child(http)
	http.request(backend_url + "/forget", ["Content-Type: application/json"], HTTPClient.METHOD_POST,
		JSON.stringify({"player_id": player_id}))
	await http.request_completed
	http.queue_free()


func _request(path: String, body: Dictionary, fallback: Callable) -> void:
	if backend_url != "" and not using_mock:
		warm_up()
		while _boot_state == "booting":
			await get_tree().create_timer(0.2).timeout
		if _boot_state == "offline":
			_fall_back("Agent Service did not start", true)
	if backend_url == "" or using_mock:
		_deliver(fallback.call(), true)
		return
	var http := HTTPRequest.new()
	http.timeout = 150.0  # a cold local model can take a while to load
	add_child(http)
	var err := http.request(backend_url + path, ["Content-Type: application/json"],
		HTTPClient.METHOD_POST, JSON.stringify(body))
	if err != OK:
		http.queue_free()
		_fall_back("request error %d" % err, true)
		_deliver(fallback.call(), true)
		return
	var res: Array = await http.request_completed  # [result, code, headers, body]
	http.queue_free()
	var result: int = res[0]
	var code: int = res[1]
	if result != HTTPRequest.RESULT_SUCCESS or code != 200:
		# Connection failures switch to the mock for good; a 503 only for this turn.
		_fall_back("result %d, HTTP %d" % [result, code], result == HTTPRequest.RESULT_CANT_CONNECT)
		_deliver(fallback.call(), true)
		return
	var data = JSON.parse_string((res[3] as PackedByteArray).get_string_from_utf8())
	if typeof(data) != TYPE_DICTIONARY:
		_fall_back("reply is not a JSON object", false)
		_deliver(fallback.call(), true)
		return
	_deliver(data, false)


func _fall_back(reason: String, sticky: bool) -> void:
	push_warning("Agent Service unavailable (%s); using the mock." % reason)
	if sticky and not using_mock:
		using_mock = true
		backend_changed.emit(false)


func _deliver(data: Dictionary, simulate_delay: bool) -> void:
	var err := NpcSchema.validate(data)
	if err != "":
		push_error("Reply outside the schema: %s" % err)
		return
	if simulate_delay:
		await get_tree().create_timer(randf_range(0.7, 1.4)).timeout
	response_received.emit(data)
