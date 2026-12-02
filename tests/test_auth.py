"""Tests for the optional Blendkit login."""

from .conftest import run_godot_script

AUTH_CHECKS = r"""extends SceneTree

const Auth = preload("res://addons/blendkit/auth.gd")
const MainMenuButton = preload("res://addons/blendkit/ui/gallery/main_menu_button.gd")
const Plans = preload("res://addons/blendkit/ui/plans.gd")

var failures := 0

func check(ok: bool, what: String) -> void:
    if not ok:
        failures += 1
        print("CHECK FAILED: " + what)

func _initialize():
    # RFC 7636 appendix B
    var challenge := Auth.pkce_challenge("dBjftJeZ4CVP-mB92K27uhbUJU1p1r_wW1gFWFOEjXk")
    check(challenge == "E9Melhoa2OwvFrEMTJguCHaoeK1t8URWbuGJSstw-cM", challenge)
    var verifier := Auth.new_pkce_verifier()
    check(verifier.length() == 128, "verifier length")
    check(RegEx.create_from_string("^[A-Za-z0-9]+$").search(verifier) != null, verifier)
    check(Auth.new_pkce_verifier() != verifier, "random verifier")

    var url := Auth.authorize_url("https://blendkit.com", "62485", "st", "ch", false)
    check(url == "https://blendkit.com/o/authorize?client_id=" + Auth.OAUTH_CLIENT_ID + "&response_type=code&state=st&redirect_uri=http://localhost:62485/consumer/exchange/&code_challenge=ch&code_challenge_method=S256", url)
    var signup := Auth.authorize_url("https://blendkit.com", "62485", "st", "ch", true)
    check(signup.begins_with("https://blendkit.com/accounts/register/?next=%2Fo%2Fauthorize%3Fclient_id%3D"), signup)
    check(not signup.substr(signup.find("next=")).contains("&"), "next is one parameter")

    var day := 24 * 3600.0
    check(not Auth.needs_refresh(1000.0 + 4 * day, 1000.0), "fresh token")
    check(Auth.needs_refresh(1000.0 + 2 * day, 1000.0), "token near expiry")
    # Client 1.13.15+ classifies the failure in the task result.
    var refused := "Failed to refresh token: Wrong response status: 400 Bad Request"
    check(Auth.classify_refresh_error({"refresh_error": true, "reauth_required": true, "retryable": false}, refused, "") == Auth.RefreshError.REAUTH, "new: expired")
    check(Auth.classify_refresh_error({"refresh_error": true, "reauth_required": false, "retryable": true}, refused, "") == Auth.RefreshError.RETRY, "new: temporary")
    check(Auth.classify_refresh_error({"refresh_error": true, "reauth_required": false, "retryable": false}, refused, ", body: {\"error\":\"invalid_grant\"}") == Auth.RefreshError.GIVE_UP, "new: result wins")
    # Older Clients send no result, only messages.
    var body := ", response: &{400 Bad Request 400 HTTP/2.0 2 0 map[] {} -1 [] false false map[] 0xc000 0xc000}, body: %s"
    check(Auth.classify_refresh_error(null, refused, body % "{\"error\": \"invalid_grant\"}") == Auth.RefreshError.REAUTH, "old: expired")
    check(Auth.classify_refresh_error(null, refused, body % "{\"error\": \"invalid_request\"}") == Auth.RefreshError.GIVE_UP, "old: other 400")
    check(Auth.classify_refresh_error(null, "Failed to refresh token: Wrong response status: 401 Unauthorized", body % "{\"error\": \"invalid_client\"}") == Auth.RefreshError.GIVE_UP, "old: 401")
    check(Auth.classify_refresh_error(null, "Failed to refresh token: Wrong response status: 429 Too Many Requests", "") == Auth.RefreshError.RETRY, "old: rate limit")
    check(Auth.classify_refresh_error(null, "Failed to refresh token: Wrong response status: 503 Service Unavailable", "") == Auth.RefreshError.RETRY, "old: server error")
    check(Auth.classify_refresh_error(null, "Failed to refresh token: Making request error: dial tcp 104.18.40.1:443: i/o timeout", ", response: <nil>") == Auth.RefreshError.RETRY, "old: network error")
    check(Auth.classify_refresh_error({}, "Failed to refresh token: Error decoding response JSON: unexpected end of JSON input", "") == Auth.RefreshError.RETRY, "old: bad response")
    check(Auth.refresh_retry_delay(0) == 30 * 1000, "first retry")
    check(Auth.refresh_retry_delay(1) == 60 * 1000, "second retry")
    check(Auth.refresh_retry_delay(4) == 480 * 1000, "fifth retry")
    check(Auth.refresh_retry_delay(5) == 15 * 60 * 1000, "longest retry")
    check(Auth.refresh_retry_delay(100) == 15 * 60 * 1000, "no overflow")

    var auth: Node = Auth.new()
    check(auth.renewal_status() == "", "logged out needs no renewal")
    auth.access_token = "token"
    auth.expires_at = Auth.now() + 60
    auth.refresh_failing = true
    check(auth.renewal_status() == "", "valid token needs no renewal")
    auth.expires_at = Auth.now() - 60
    check(auth.renewal_status() == "Could not renew your login", auth.renewal_status())
    auth.refresh_failing = false
    check(auth.renewal_status() == "Renewing your login…", auth.renewal_status())
    auth.free()

    check(Auth.plan_label({}) == "", "unknown plan")
    check(Auth.plan_label({"currentPlanName": "Free", "hasFreePlan": true}) == "Free", "free")
    check(Auth.plan_label({"currentPlanName": "Full", "hasFreePlan": false}) == "Full Plan", "full")
    check(Auth.plan_label({"currentPlanName": "Full Plan"}) == "Full Plan", "full plan")
    check(Auth.plan_label({"currentPlanName": null, "hasFreePlan": true}) == "Free", "null name")
    check(Auth.plan_label({"currentPlanName": "Business", "hasFreePlan": false}) == "Business Plan", "business")
    check(Plans.user_plan({}) == "", "unknown plan kind")
    check(Plans.user_plan({"currentPlanName": "Free", "hasFreePlan": true}) == "free", "free kind")
    check(Plans.user_plan({"currentPlanName": "Full", "hasFreePlan": false}) == "full", "full kind")
    check(Plans.user_plan({"currentPlanName": "Business Plan"}) == "business", "business kind")
    check(Plans.user_plan({"currentPlanName": "Education"}) == "", "other plan kind")
    check(Plans.asset_plan({}) == "", "unknown asset plan")
    check(Plans.asset_plan({"isFree": true}) == "free", "free asset")
    check(Plans.asset_plan({"isFree": false}) == "full", "full asset")
    var star := Image.create(4, 4, false, Image.FORMAT_RGBA8)
    star.set_pixel(1, 1, Color(0.9, 0.9, 0.9, 0.5))
    var tinted := Plans.tint_icon(ImageTexture.create_from_image(star), "full", Color(0.1, 0.1, 0.1))
    var pixel := tinted.get_image().get_pixel(1, 1)
    check(pixel.to_html(false) == "b35935" and absf(pixel.a - 0.5) < 0.01, "tinted star " + pixel.to_html())
    check(tinted.get_image().get_pixel(0, 0).a == 0.0, "transparent stays")
    check(Plans.tint_icon(ImageTexture.create_from_image(star), "business", Color(0.95, 0.95, 0.95)) == null, "pale on light")
    check(Auth.display_name({"fullName": " ", "username": "ann"}) == "ann", "username fallback")
    check(Auth.display_name({"fullName": null}) == "", "no name")

    var image := Image.create(8, 6, false, Image.FORMAT_RGB8)
    image.fill(Color.RED)
    var round := MainMenuButton.circle_crop(image)
    check(round.get_size() == Vector2i(6, 6), str(round.get_size()))
    check(round.get_pixel(0, 0).a == 0.0, "corner transparent")
    check(round.get_pixel(3, 3).a == 1.0, "center opaque")

    if failures == 0:
        print("AUTH_CHECKS_PASSED")
    quit(failures)
"""


def test_auth_helpers(godot_executable, tmp_path):
    result = run_godot_script(godot_executable, tmp_path, AUTH_CHECKS)
    output = result.stdout + result.stderr
    assert result.returncode == 0, output
    assert "AUTH_CHECKS_PASSED" in result.stdout, output
    assert "SCRIPT ERROR" not in result.stderr, output
