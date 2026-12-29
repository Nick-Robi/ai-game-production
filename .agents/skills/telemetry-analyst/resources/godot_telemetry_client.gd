extends Node
class_name StudioTelemetryClient
# WHY(platform): Godot client starts OPTED_OUT for EEA/UK and under-18 cohorts (ePrivacy Art. 5(3), UK AADC): no disk IDs, no network before opt-in.
enum ConsentState { OPTED_OUT = 0, STRICTLY_NECESSARY_ONLY = 1, CONSENTED_ANALYTICS = 2 }

const SCHEMA_VERSION := "1.0.0"
const SPOOL_DIR := "user://telemetry_spool"
const MAX_SEGMENTS := 8
const MAX_SEGMENT_BYTES := 1048576
const MAX_QUEUE_EVENTS := 2048
const HIGH_WATERMARK := 1638
const FLUSH_INTERVAL_SEC := 20.0
const BATCH_MAX_EVENTS := 200
const MAX_RAW_BYTES := 524288

@export var collector_base_url: String = "http://127.0.0.1:8787"
@export var build_sha: String = "dev-local"
@export var ruleset_rev: String = "0.1.0"
@export var platform_name: String = "auto"

var consent_state: ConsentState = ConsentState.OPTED_OUT
var session_id: String = ""
var player_hash: String = ""
var bearer_token: String = ""

var _provider_uid: String = ""
var _platform_ticket: String = ""
var _event_seq: int = 0
var _boot_usec: int = 0
var _dropped_total: int = 0
var _queue: Array[Dictionary] = []
var _http_session: HTTPRequest
var _http_batch: HTTPRequest
var _in_flight: bool = false
var _session_in_flight: bool = false
var _compress_task_id: int = -1
var _in_flight_raw_utf8: PackedByteArray = PackedByteArray()
var _in_flight_spool_path: String = ""
var _prefix_count := 0
var _in_flight_tail := PackedByteArray()
var _in_flight_items: Array[Dictionary] = []
var _restrict_in_flight := false
var _flush_timer: float = 0.0
var _frame_samples_ms: PackedFloat32Array = PackedFloat32Array()
var _frame_window_timer: float = 0.0
var _breadcrumbs: Array[String] = []
var _hitch_tokens: float = 3.0

func _init() -> void:
	_rotate_volatile_session()

func _ready() -> void:
	if platform_name == "auto" or platform_name.is_empty(): platform_name = _detect_platform()
	if session_id.is_empty(): _rotate_volatile_session()
	get_tree().set_auto_accept_quit(false)
	_http_session = HTTPRequest.new()
	_http_session.use_threads = true
	add_child(_http_session)
	_http_session.request_completed.connect(_on_session_completed)
	_http_batch = HTTPRequest.new()
	_http_batch.use_threads = true
	add_child(_http_batch)
	_http_batch.request_completed.connect(_on_batch_completed)
	if consent_state != ConsentState.OPTED_OUT: _resume_delivery()

func _exit_tree() -> void:
	_reap_compress_task()

func _reap_compress_task() -> void:
	if _compress_task_id != -1:
		WorkerThreadPool.wait_for_task_completion(_compress_task_id)
		_compress_task_id = -1

func _base_url() -> String:
	return collector_base_url.trim_suffix("/")

func set_platform_attestation(provider_uid: String, platform_ticket: String) -> void:
	_provider_uid = provider_uid
	_platform_ticket = platform_ticket

func _detect_platform() -> String:
	match OS.get_name():
		"macOS": return "macos"
		"iOS": return "ios"
		"Android": return "android"
		"Web": return "web"
		"Linux", "FreeBSD", "NetBSD", "OpenBSD", "BSD":
			return "steamos_deck" if OS.has_environment("SteamDeck") else "linux"
		_: return "windows"

func set_consent(new_state: ConsentState) -> void:
	if new_state == ConsentState.STRICTLY_NECESSARY_ONLY:
		_queue = _queue.filter(_necessary)
		_restrict_in_flight = _in_flight
	consent_state = new_state
	if consent_state == ConsentState.OPTED_OUT:
		_queue.clear()
		bearer_token = ""
		_in_flight_items.clear()
		_in_flight_tail = PackedByteArray()
		_in_flight_raw_utf8 = PackedByteArray()
		_in_flight_spool_path = ""
		return
	if is_node_ready(): _resume_delivery()

func _resume_delivery() -> void:
	DirAccess.make_dir_recursive_absolute(SPOOL_DIR)
	if bearer_token.is_empty(): _open_remote_session()
	else: _drain_next_spool_segment()

func record_breadcrumb(marker: String) -> void:
	if _breadcrumbs.size() >= 16: _breadcrumbs.pop_front()
	_breadcrumbs.push_back(marker.substr(0, 96))

func emit_event(event_name: String, payload: Dictionary, priority: int = 1, necessary: bool = false) -> void:
	if consent_state == ConsentState.OPTED_OUT: return
	if consent_state == ConsentState.STRICTLY_NECESSARY_ONLY and not necessary: return
	if platform_name == "auto" or platform_name.is_empty(): platform_name = _detect_platform()
	if session_id.is_empty(): _rotate_volatile_session()
	if _queue.size() >= MAX_QUEUE_EVENTS or (_queue.size() >= HIGH_WATERMARK and priority >= 2):
		_dropped_total += 1
		return
	var mono_ms: int = int((Time.get_ticks_usec() - _boot_usec) / 1000)
	var ev := {
		"schema_version": SCHEMA_VERSION, "event_id": _uuid_v4(),
		"event_name": event_name, "session_id": session_id,
		"player_hash": player_hash,
		"event_seq": _event_seq, "session_mono_ms": maxi(0, mono_ms),
		"client_ts_ms": int(Time.get_unix_time_from_system() * 1000.0),
		"build_sha": build_sha, "platform": platform_name,
		"engine": "godot4", "ruleset_rev": ruleset_rev,
		"consent_tier": "strictly_necessary" if necessary else "consented_analytics",
		"source_trust": "c2s_unattested", "priority": clampi(priority, 0, 2),
		"client_dropped_events_total": _dropped_total,
		"payload": payload
	}
	_event_seq += 1
	_queue.push_back(ev)

func _process(delta: float) -> void:
	if consent_state == ConsentState.OPTED_OUT: return
	if consent_state == ConsentState.CONSENTED_ANALYTICS:
		var dt_ms: float = delta * 1000.0
		_frame_samples_ms.push_back(dt_ms)
		_hitch_tokens = minf(3.0, _hitch_tokens + delta * (3.0 / 60.0))
		if dt_ms > 33.33 and _hitch_tokens >= 1.0:
			_hitch_tokens -= 1.0
			emit_event("perf.hitch.spike", {
				"frame_dt_ms": snappedf(dt_ms, 0.01), "zone_id": "active_scene",
				"breadcrumbs": _breadcrumbs.duplicate()
			}, 2)
		_frame_window_timer += delta
		if _frame_window_timer >= FLUSH_INTERVAL_SEC and _frame_samples_ms.size() > 0:
			_emit_frame_window(_frame_window_timer)
			_frame_samples_ms.clear()
			_frame_window_timer = 0.0
	_flush_timer += delta
	if _flush_timer >= FLUSH_INTERVAL_SEC or _queue.size() >= BATCH_MAX_EVENTS:
		_flush_timer = 0.0
		flush_async()

func _notification(what: int) -> void:
	if what == NOTIFICATION_APPLICATION_PAUSED or what == NOTIFICATION_APPLICATION_FOCUS_OUT:
		_spool_queue_sync()
	elif what == NOTIFICATION_APPLICATION_RESUMED:
		if consent_state != ConsentState.OPTED_OUT:
			bearer_token = ""
			_rotate_volatile_session()
			if is_node_ready():
				_open_remote_session()
	elif what == NOTIFICATION_WM_CLOSE_REQUEST:
		_reap_compress_task()
		_spool_queue_sync()
		get_tree().quit()

func flush_async() -> void:
	if _in_flight or consent_state == ConsentState.OPTED_OUT: return
	if bearer_token.is_empty():
		_open_remote_session()
		return
	if _drain_next_spool_segment() or _queue.is_empty(): return
	var body := _queue_prefix(false)
	if not body.is_empty():
		_queue = _queue.slice(_in_flight_items.size())
		_dispatch_compressed_upload(body, "")

func _necessary(item: Dictionary) -> bool:
	return item.get("consent_tier") == "strictly_necessary"

func _queue_prefix(persist: bool) -> PackedByteArray:
	var body := PackedByteArray()
	var mono := maxi(0, int((Time.get_ticks_usec() - _boot_usec) / 1000))
	var count := 0
	while count < _queue.size() and (persist or count < BATCH_MAX_EVENTS):
		var item: Dictionary = _queue[count].duplicate()
		if persist: item["persisted_session_flag"] = true
		else: item["batch_sent_mono_ms"] = mono
		var row := (JSON.stringify(item) + "\n").to_utf8_buffer()
		if row.size() > MAX_RAW_BYTES:
			_queue.remove_at(count)
			_dropped_total += 1
			continue
		if body.size() + row.size() > (MAX_SEGMENT_BYTES if persist else MAX_RAW_BYTES): break
		body.append_array(row)
		count += 1
	_prefix_count = count
	if not persist: _in_flight_items = _queue.slice(0, count)
	return body

func _segments(dir: DirAccess) -> Array[String]:
	var segs: Array[String] = []
	for fname in dir.get_files():
		if fname.begins_with("seg_") and fname.ends_with(".jsonl"): segs.push_back(fname)
	segs.sort()
	return segs

func _drain_next_spool_segment() -> bool:
	if _in_flight or bearer_token.is_empty() or consent_state == ConsentState.OPTED_OUT: return false
	var dir := DirAccess.open(SPOOL_DIR)
	if dir == null: return false
	var segs := _segments(dir)
	if segs.is_empty(): return false
	var seg_path := "%s/%s" % [SPOOL_DIR, segs[0]]
	var file := FileAccess.open(seg_path, FileAccess.READ)
	if file == null: return false
	var size := file.get_length()
	var raw := file.get_buffer(size) if size > 0 else PackedByteArray()
	if file.get_error() != OK or raw.size() != size:
		file.close()
		return false
	file.close()
	var body := PackedByteArray()
	var tail := PackedByteArray()
	for line in raw.get_string_from_utf8().split("\n", false):
		if consent_state == ConsentState.STRICTLY_NECESSARY_ONLY:
			var item: Variant = JSON.parse_string(line)
			if not item is Dictionary or not _necessary(item): continue
		var row := (line + "\n").to_utf8_buffer()
		if row.size() > MAX_RAW_BYTES:
			_dropped_total += 1
			continue
		if not tail.is_empty() or body.size() + row.size() > MAX_RAW_BYTES:
			tail.append_array(row)
		else:
			body.append_array(row)
	if body.is_empty():
		dir.remove(segs[0])
		return false
	_in_flight_tail = tail
	_dispatch_compressed_upload(body, seg_path)
	return true

func _dispatch_compressed_upload(raw_utf8: PackedByteArray, spool_path: String) -> void:
	_reap_compress_task()
	_in_flight = true
	_restrict_in_flight = false
	_in_flight_raw_utf8 = raw_utf8
	_in_flight_spool_path = spool_path
	# WHY(platform): gzip runs on Godot's WorkerThreadPool so compression never stalls the main thread.
	_compress_task_id = WorkerThreadPool.add_task(func() -> void:
		var gz: PackedByteArray = raw_utf8.compress(FileAccess.COMPRESSION_GZIP)
		call_deferred("_send_compressed_batch", gz)
	)

func _send_compressed_batch(gz: PackedByteArray) -> void:
	_reap_compress_task()
	# WHY(invariant): ePrivacy Art. 5(3): under `ConsentState.OPTED_OUT` there is zero network send and zero disk spool write.
	if not is_inside_tree() or _http_batch == null or consent_state == ConsentState.OPTED_OUT or _in_flight_raw_utf8.is_empty():
		_finish_batch()
		return
	if _restrict_in_flight or bearer_token.is_empty():
		_retry_batch()
		return
	var headers := PackedStringArray(["Authorization: Bearer " + bearer_token, "Content-Type: application/x-ndjson"])
	var body := _in_flight_raw_utf8
	if not gz.is_empty() and gz.size() <= 131072 and (body.size() <= 65536 or body.size() <= gz.size() * 20):
		headers.push_back("Content-Encoding: gzip")
		body = gz
	var err := _http_batch.request_raw(_base_url() + "/v1/telemetry/batch", headers, HTTPClient.METHOD_POST, body)
	if err != OK: _retry_batch()

func _finish_batch() -> void:
	_in_flight = false
	_in_flight_items.clear()
	_in_flight_raw_utf8 = PackedByteArray()
	_in_flight_spool_path = ""
	_in_flight_tail = PackedByteArray()

func _retry_batch() -> void:
	if _in_flight_spool_path.is_empty() and consent_state != ConsentState.OPTED_OUT:
		if _restrict_in_flight or not _write_spool_segment(_in_flight_raw_utf8):
			var retry := _in_flight_items.filter(_necessary) if _restrict_in_flight else _in_flight_items
			var room := MAX_QUEUE_EVENTS - _queue.size()
			_dropped_total += maxi(0, retry.size() - room)
			_queue = retry.slice(0, room) + _queue
	_finish_batch()

func _spool_queue_sync() -> void:
	while not _queue.is_empty() and consent_state != ConsentState.OPTED_OUT:
		var raw := _queue_prefix(true)
		if not _write_spool_segment(raw): return
		_queue = _queue.slice(_prefix_count)

func _publish_segment(path: String, raw: PackedByteArray) -> bool:
	var temp := path + "." + _uuid_v4() + ".tmp"
	var file := FileAccess.open(temp, FileAccess.WRITE)
	if file == null: return false
	file.store_buffer(raw)
	file.flush()
	var complete := file.get_error() == OK and file.get_length() == raw.size()
	file.close()
	if complete and FileAccess.get_file_as_bytes(temp) == raw and DirAccess.rename_absolute(temp, path) == OK:
		return true
	DirAccess.remove_absolute(temp)
	return false

func _write_spool_segment(raw_utf8: PackedByteArray) -> bool:
	if consent_state == ConsentState.OPTED_OUT or raw_utf8.is_empty() or raw_utf8.size() > MAX_SEGMENT_BYTES:
		return false
	DirAccess.make_dir_recursive_absolute(SPOOL_DIR)
	var dir := DirAccess.open(SPOOL_DIR)
	if dir == null: return false
	var segs := _segments(dir)
	var path := "%s/seg_%d_%s.jsonl" % [SPOOL_DIR, int(Time.get_unix_time_from_system() * 1000.0), _uuid_v4()]
	if not _publish_segment(path, raw_utf8): return false
	while segs.size() >= MAX_SEGMENTS:
		dir.remove(segs.pop_front())
	return true

func _emit_frame_window(window_s: float) -> void:
	var sorted := _frame_samples_ms.duplicate()
	sorted.sort()
	var n := sorted.size()
	var hitches := 0
	for v in sorted:
		if v > 33.33: hitches += 1
	emit_event("perf.frame.window", {
		"window_s": snappedf(window_s, 0.1), "frame_count": n,
		"p50_ms": snappedf(sorted[int(n * 0.50)], 0.01), "p95_ms": snappedf(sorted[mini(n - 1, int(n * 0.95))], 0.01),
		"p99_ms": snappedf(sorted[mini(n - 1, int(n * 0.99))], 0.01),
		"hitch_gt_33ms": hitches,
		"ram_mb": snappedf(Performance.get_monitor(Performance.MEMORY_STATIC) / 1048576.0, 0.1)
	}, 2)

func _open_remote_session() -> void:
	if _session_in_flight or _http_session == null or consent_state == ConsentState.OPTED_OUT: return
	_session_in_flight = true
	var req_obj := {"build_sha": build_sha, "platform": platform_name}
	if not _provider_uid.is_empty():
		req_obj["provider_uid"] = _provider_uid
		req_obj["platform_ticket"] = _platform_ticket
	var body := JSON.stringify(req_obj)
	var headers := PackedStringArray(["Content-Type: application/json"])
	var err := _http_session.request(_base_url() + "/v1/telemetry/session", headers, HTTPClient.METHOD_POST, body)
	if err != OK: _session_in_flight = false

func _on_session_completed(result: int, response_code: int, _headers: PackedStringArray, body: PackedByteArray) -> void:
	_session_in_flight = false
	if consent_state == ConsentState.OPTED_OUT: return
	if result == HTTPRequest.RESULT_SUCCESS and response_code >= 200 and response_code < 300:
		var parsed: Variant = JSON.parse_string(body.get_string_from_utf8())
		if parsed is Dictionary:
			bearer_token = String(parsed.get("token", ""))
			session_id = String(parsed.get("session_id", session_id))
			player_hash = String(parsed.get("player_hash", player_hash))
			if not bearer_token.is_empty(): _drain_next_spool_segment()

func _on_batch_completed(result: int, response_code: int, _headers: PackedStringArray, _body: PackedByteArray) -> void:
	var succeeded := (result == HTTPRequest.RESULT_SUCCESS and response_code >= 200 and response_code < 300)
	var poison := (result == HTTPRequest.RESULT_SUCCESS and response_code in [400, 413, 422])
	if succeeded or poison:
		if not _in_flight_spool_path.is_empty():
			if _in_flight_tail.is_empty():
				DirAccess.remove_absolute(_in_flight_spool_path)
			else:
				_publish_segment(_in_flight_spool_path, _in_flight_tail)
		_finish_batch()
	else:
		if response_code == 401: bearer_token = ""
		# WHY(invariant): failed 5xx/401/network batches write to `_write_spool_segment` so telemetry survives outages.
		_retry_batch()

func _rotate_volatile_session() -> void:
	var crypto := Crypto.new()
	var rand_hex := crypto.generate_random_bytes(12).hex_encode()
	session_id = "s_" + rand_hex
	player_hash = "anon_session:" + session_id
	_event_seq = 0
	_boot_usec = Time.get_ticks_usec()

func _uuid_v4() -> String:
	var b := Crypto.new().generate_random_bytes(16)
	b[6] = (b[6] & 0x0f) | 0x40
	b[8] = (b[8] & 0x3f) | 0x80
	var h := b.hex_encode()
	return "%s-%s-%s-%s-%s" % [h.substr(0, 8), h.substr(8, 4), h.substr(12, 4), h.substr(16, 4), h.substr(20, 12)]
