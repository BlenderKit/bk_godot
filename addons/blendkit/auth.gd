@tool
extends Node
## Optional Blendkit login, the same OAuth2 PKCE flow as the Blender add-on.
##
## The Client receives the browser redirect on /consumer/exchange/ and
## reports the tokens as a "login" task. It broadcasts login, token refresh
## and logout tasks to every connected app, so a login is shared with other
## Blendkit add-ons using the same Client.
##
## Tokens are kept per user outside any project, in the editor's data dir.

## UI state changed: login pending, profile or avatar arrived.
signal changed
## The account the searches run as changed: logged in, out or switched.
signal account_changed

const GalleryApi = preload("res://addons/blendkit/ui/gallery/gallery_api.gd")

## Baked into the Client, which redeems the code with it.
const OAUTH_CLIENT_ID = "IdFRwa3SGA8eMpzhRVFMg5Ts8sPK93xBjif93x0F"
## Refresh tokens this long before they expire, like the Blender add-on.
const REFRESH_RESERVE := 3 * 24 * 3600
## Give up waiting for the browser after this long.
const LOGIN_TIMEOUT := 180.0
## Give up on a refresh the Client never answered after this long. The
## Client's own request to the server times out after a minute.
const REFRESH_REQUEST_TIMEOUT_MS := 60 * 1000
## Retry a failed refresh after this long, doubling with each failure.
const REFRESH_RETRY_BASE_MS := 30 * 1000
## Longest wait between retries, and the wait after the server refused a
## refresh for a reason other than an expired login.
const REFRESH_RETRY_MAX_MS := 15 * 60 * 1000
const AUTH_FILE := "blendkit_auth.json"
const PKCE_CHARS := "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789"

## Set by the plugin before adding the node to the tree.
var plugin: EditorPlugin

var access_token := ""
var refresh_token := ""
var expires_at := 0.0
## User part of /api/v1/me/, cached so the account shows before connecting.
var profile: Dictionary = {}
var avatar_path := ""
var login_pending := false
var login_error := ""
## A refresh failed and none has succeeded since.
var refresh_failing := false
## A login waits for the Client to connect: -1 none, else signup as 0 or 1.
var _queued_login := -1

## How a failed refresh is handled.
enum RefreshError {
	RETRY, ## Temporary, like a network error: retry soon.
	GIVE_UP, ## Refused, but the login may still be valid: retry rarely.
	REAUTH, ## The login expired or was revoked: log in again.
}

## "Wrong response status: 400 Bad Request" in older Clients' messages.
static var _refresh_status_regex := RegEx.create_from_string("Wrong response status: (\\d{3})")

var _login_timer: Timer
var _refresh_started := -1
var _refresh_retry_after := 0
var _refresh_retry_count := 0


func _ready() -> void:
	_login_timer = Timer.new()
	_login_timer.one_shot = true
	_login_timer.wait_time = LOGIN_TIMEOUT
	_login_timer.timeout.connect(_on_login_timeout)
	add_child(_login_timer)
	_load()
	plugin.connection.connected.connect(_on_client_connected)
	plugin.connection.stopped.connect(_on_client_stopped)
	plugin.connection.tasks_reported.connect(func(tasks: Array):
		for task in tasks:
			handle_task(task))


func is_logged_in() -> bool:
	return not access_token.is_empty()


## Why searches run without the login, "" while its access token is valid.
func renewal_status() -> String:
	if not is_logged_in() or expires_at <= 0 or now() < expires_at:
		return ""
	return "Could not renew your login" if refresh_failing else "Renewing your login…"


## Access token for searches and downloads, "" when anonymous. An expired
## token counts as anonymous until the refresh arrives, so searches keep
## working meanwhile.
func api_key() -> String:
	if not is_logged_in():
		return ""
	maybe_refresh()
	if expires_at > 0 and now() >= expires_at:
		return ""
	return access_token


func _on_client_connected() -> void:
	if _queued_login >= 0:
		var signup := _queued_login == 1
		_queued_login = -1
		_start_login(signup)
		return
	if not is_logged_in():
		return
	maybe_refresh()
	fetch_profile()


# MARK: login and logout

## Log in through the browser. Without a Client connection, turn the Client
## on and log in once it connects.
func login(signup := false) -> void:
	if plugin.connection.is_client_connected():
		_start_login(signup)
		return
	_queued_login = 1 if signup else 0
	login_pending = true
	login_error = ""
	# Also gives up when the Client never connects.
	_login_timer.start()
	changed.emit()
	if not plugin.client_enabled:
		plugin.log_info("Enabling the Client to log in")
		plugin.set_client_enabled(true)


## The login waits for the Client to connect before opening the browser.
func is_waiting_for_client() -> bool:
	return login_pending and _queued_login >= 0


## The Client failed or was turned off.
func _on_client_stopped() -> void:
	if is_waiting_for_client():
		_login_failed("Blendkit Client is not connected.")


func _start_login(signup: bool) -> void:
	var verifier := new_pkce_verifier()
	var state := Crypto.new().generate_random_bytes(16).hex_encode()
	login_pending = true
	login_error = ""
	changed.emit()
	var body: Dictionary = plugin.connection.client_data()
	body["code_verifier"] = verifier
	body["state"] = state
	var response := await GalleryApi.post_json(self, plugin.connection.client_url("oauth2/verification_data"), body)
	if not login_pending:
		return # cancelled meanwhile
	if not response.ok:
		_login_failed("Could not start login: %s" % response.error)
		return
	var url := authorize_url(plugin.SERVER, plugin.connection.port, state, pkce_challenge(verifier), signup)
	plugin.log_info("Opening login page in the browser")
	OS.shell_open(url)
	_login_timer.start()


func cancel_login() -> void:
	if not login_pending:
		return
	login_pending = false
	_queued_login = -1
	_login_timer.stop()
	changed.emit()


## Forget the tokens and ask the Client to revoke them. The Client reports
## the logout to all connected add-ons, which log out too.
func logout() -> void:
	var old_access := access_token
	var old_refresh := refresh_token
	_clear()
	plugin.log_info("Logged out")
	if old_refresh.is_empty() or not plugin.connection.is_client_connected():
		return
	var body: Dictionary = plugin.connection.client_data(old_access)
	body["refresh_token"] = old_refresh
	var response := await GalleryApi.post_json(self, plugin.connection.client_url("oauth2/logout"), body)
	if not response.ok:
		plugin.log_warning("Could not revoke tokens: %s" % response.error)


func maybe_refresh() -> void:
	if refresh_token.is_empty() or not needs_refresh(expires_at, now()) or not plugin.connection.is_client_connected():
		return
	var ticks := Time.get_ticks_msec()
	if _refresh_started >= 0:
		if ticks - _refresh_started < REFRESH_REQUEST_TIMEOUT_MS:
			return
		_refresh_started = -1
		_schedule_refresh_retry()
	if ticks < _refresh_retry_after:
		return
	_refresh_started = ticks
	var body: Dictionary = plugin.connection.client_data(access_token)
	body["refresh_token"] = refresh_token
	plugin.log_verbose("Refreshing login tokens")
	var response := await GalleryApi.post_json(self, plugin.connection.client_url("refresh_token"), body)
	if not response.ok:
		_refresh_started = -1
		_schedule_refresh_retry()
		plugin.log_warning("Could not ask the Client to refresh login: %s" % response.error)


func fetch_profile() -> void:
	if not is_logged_in() or not plugin.connection.is_client_connected():
		return
	var response := await GalleryApi.post_json(self, plugin.connection.client_url("profiles/get_user_profile"), plugin.connection.client_data(api_key()))
	if not response.ok:
		plugin.log_warning("Could not request profile: %s" % response.error)


func _fetch_avatar() -> void:
	if profile.is_empty() or not plugin.connection.is_client_connected():
		return
	var body: Dictionary = plugin.connection.client_data()
	body["id"] = int(profile.get("id", 0))
	body["avatar128"] = str(profile.get("avatar128", "")) if profile.get("avatar128") else ""
	body["gravatarHash"] = str(profile.get("gravatarHash", "")) if profile.get("gravatarHash") else ""
	await GalleryApi.post_json(self, plugin.connection.client_url("profiles/download_gravatar_image"), body)


# MARK: tasks

func handle_task(task: Dictionary) -> void:
	var status: String = task.get("status", "")
	var result = task.get("result")
	match task.get("task_type"):
		"login":
			if status == "finished" and result is Dictionary and result.get("access_token"):
				_on_tokens(result)
			elif status == "error":
				_on_login_error(result, str(task.get("message", "")), str(task.get("message_detailed", "")))
		"oauth2/logout":
			# Logged out from this or another add-on.
			if is_logged_in():
				plugin.log_info("Logged out: %s" % task.get("message", ""))
				_clear()
		"profiles/get_user_profile":
			if status == "finished" and result is Dictionary and result.get("user") is Dictionary:
				if not is_logged_in():
					return
				var old_id = profile.get("id")
				profile = result.user
				var switched: bool = old_id != profile.get("id")
				if switched:
					avatar_path = ""
				_save()
				changed.emit()
				# Tokens from another add-on look like a refresh, so a different
				# user shows only here. After a fresh login old_id is null and
				# account_changed was emitted already.
				if switched and old_id != null:
					account_changed.emit()
				_fetch_avatar()
			elif status == "error":
				plugin.log_warning("Could not load profile: %s" % task.get("message", ""))
		"profiles/fetch_gravatar_image":
			if status == "finished" and result is Dictionary and result.get("gravatar_path"):
				var data = task.get("data")
				if data is Dictionary and int(data.get("id", -1)) != int(profile.get("id", -2)):
					return
				avatar_path = str(result.gravatar_path)
				_save()
				changed.emit()


func _on_tokens(result: Dictionary) -> void:
	var switched := access_token.is_empty() or login_pending
	var was_pending := login_pending
	access_token = str(result.access_token)
	refresh_token = str(result.get("refresh_token", ""))
	expires_at = now() + float(result.get("expires_in", 36000))
	_refresh_started = -1
	_refresh_retry_after = 0
	_refresh_retry_count = 0
	refresh_failing = false
	login_pending = false
	login_error = ""
	_login_timer.stop()
	if switched:
		# A fresh login, possibly a different user.
		profile = {}
		avatar_path = ""
	_save()
	plugin.log_info("Logged in" if was_pending else ("Login received from another Blendkit add-on" if switched else "Login refreshed"))
	changed.emit()
	if switched:
		account_changed.emit()
	fetch_profile()


## Login errors are broadcast to all add-ons and carry no token, so only
## act on our own login or refresh.
func _on_login_error(result: Variant, message: String, details: String) -> void:
	if login_pending:
		_login_failed(message)
		return
	if _refresh_started < 0:
		plugin.log_verbose("Ignoring login error of another add-on: %s" % message)
		return
	_refresh_started = -1
	match classify_refresh_error(result, message, details):
		RefreshError.REAUTH:
			plugin.log_warning("Login expired: %s" % message)
			_clear()
			login_error = "Your Blendkit login expired. Please log in again."
			changed.emit()
		RefreshError.GIVE_UP:
			_schedule_refresh_retry(true)
			plugin.log_warning("Server refused to refresh login, retrying in %d minutes: %s" % [REFRESH_RETRY_MAX_MS / 60000.0, message])
		_:
			_schedule_refresh_retry()
			plugin.log_warning("Could not refresh login, retrying later: %s" % message)


func _login_failed(message: String) -> void:
	login_pending = false
	_queued_login = -1
	login_error = message
	_login_timer.stop()
	plugin.log_warning("Login failed: %s" % message)
	changed.emit()


func _on_login_timeout() -> void:
	if login_pending:
		_login_failed("Login timed out.")


func _clear() -> void:
	var had_account := is_logged_in()
	access_token = ""
	refresh_token = ""
	expires_at = 0.0
	profile = {}
	avatar_path = ""
	_refresh_started = -1
	_refresh_retry_after = 0
	_refresh_retry_count = 0
	refresh_failing = false
	_save()
	changed.emit()
	if had_account:
		account_changed.emit()


# MARK: storage

func _auth_path() -> String:
	return EditorInterface.get_editor_paths().get_data_dir().path_join(AUTH_FILE)


func _load() -> void:
	var path := _auth_path()
	if not FileAccess.file_exists(path):
		return
	var data = JSON.parse_string(FileAccess.get_file_as_string(path))
	if not data is Dictionary:
		return
	access_token = str(data.get("access_token", ""))
	refresh_token = str(data.get("refresh_token", ""))
	expires_at = float(data.get("expires_at", 0))
	profile = data.get("profile", {}) if data.get("profile") is Dictionary else {}
	avatar_path = str(data.get("avatar_path", ""))


func _save() -> void:
	var path := _auth_path()
	if not is_logged_in():
		if FileAccess.file_exists(path):
			DirAccess.remove_absolute(path)
		return
	if not FileAccess.file_exists(path):
		# Restrict access before the tokens are written.
		var created := FileAccess.open(path, FileAccess.WRITE)
		if created == null:
			plugin.log_warning("Could not save login to %s" % path)
			return
		created.close()
		if not OS.has_feature("windows"):
			FileAccess.set_unix_permissions(path, FileAccess.UNIX_READ_OWNER | FileAccess.UNIX_WRITE_OWNER)
	var file := FileAccess.open(path, FileAccess.WRITE)
	if file == null:
		plugin.log_warning("Could not save login to %s" % path)
		return
	file.store_string(JSON.stringify({
		"access_token": access_token,
		"refresh_token": refresh_token,
		"expires_at": expires_at,
		"profile": profile,
		"avatar_path": avatar_path,
	}, "\t"))


# MARK: helpers

static func now() -> float:
	return Time.get_unix_time_from_system()


static func needs_refresh(token_expires_at: float, time_now: float) -> bool:
	return time_now + REFRESH_RESERVE >= token_expires_at


## How to handle a failed refresh, from the Client's "login" error task.
## Client 1.13.15+ classifies the failure in the task result; older Clients
## send no result, so apply the same rules to their messages: an
## invalid_grant from the server means the login expired or was revoked,
## other client errors (4xx but 429) won't pass on retry, and the rest, like
## network and server errors, are temporary.
static func classify_refresh_error(result: Variant, message: String, details: String) -> RefreshError:
	if result is Dictionary and result.get("refresh_error") == true:
		if result.get("reauth_required") == true:
			return RefreshError.REAUTH
		return RefreshError.RETRY if result.get("retryable") == true else RefreshError.GIVE_UP
	if details.contains("invalid_grant"):
		return RefreshError.REAUTH
	var found := _refresh_status_regex.search(message)
	var status := int(found.get_string(1)) if found else -1
	if status >= 400 and status < 500 and status != 429:
		return RefreshError.GIVE_UP
	return RefreshError.RETRY


## Wait before retrying a refresh that failed the given number of times
## before, from 0.
static func refresh_retry_delay(failures: int) -> int:
	return mini(REFRESH_RETRY_BASE_MS << mini(failures, 5), REFRESH_RETRY_MAX_MS)


## After a failed refresh, retry soon with a growing delay, or slow at the
## longest delay.
func _schedule_refresh_retry(slow := false) -> void:
	var delay := REFRESH_RETRY_MAX_MS if slow else refresh_retry_delay(_refresh_retry_count)
	_refresh_retry_count += 1
	_refresh_retry_after = Time.get_ticks_msec() + delay
	if not refresh_failing:
		refresh_failing = true
		changed.emit()


static func new_pkce_verifier() -> String:
	var verifier := ""
	for b in Crypto.new().generate_random_bytes(128):
		verifier += PKCE_CHARS[b % PKCE_CHARS.length()]
	return verifier


static func pkce_challenge(verifier: String) -> String:
	var ctx := HashingContext.new()
	ctx.start(HashingContext.HASH_SHA256)
	ctx.update(verifier.to_utf8_buffer())
	return Marshalls.raw_to_base64(ctx.finish()).replace("+", "-").replace("/", "_").replace("=", "")


## Login page URL. The browser returns to the Client on the given port,
## which must be one of the ports registered for the OAuth app.
static func authorize_url(server: String, client_port: String, state: String, challenge: String, signup: bool) -> String:
	var path := "/o/authorize?client_id=%s&response_type=code&state=%s&redirect_uri=http://localhost:%s/consumer/exchange/&code_challenge=%s&code_challenge_method=S256" % [
		OAUTH_CLIENT_ID, state, client_port, challenge]
	if signup:
		return "%s/accounts/register/?next=%s" % [server, path.uri_encode()]
	return server + path


## Short plan name for the account button, "" when unknown.
static func plan_label(user: Dictionary) -> String:
	var plan := str(user.get("currentPlanName", "")).strip_edges() if user.get("currentPlanName") else ""
	if user.get("hasFreePlan") == true or plan.to_lower() in ["free", "free plan"]:
		return "Free"
	if plan.is_empty():
		return ""
	return plan if plan.to_lower().ends_with("plan") else plan + " Plan"


static func display_name(user: Dictionary) -> String:
	for key in ["fullName", "username", "email"]:
		var value := str(user.get(key, "")).strip_edges() if user.get(key) else ""
		if not value.is_empty():
			return value
	return ""
