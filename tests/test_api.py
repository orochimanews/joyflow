from __future__ import annotations

import tomllib


def test_health_and_status(api_client):
    health = api_client.get("/api/health")
    assert health.status_code == 200
    assert health.json()["app"] == "joyflow"

    status = api_client.get("/api/status").json()
    assert status["joy_enabled"] is True
    assert status["mode"] == "normal"
    assert status["profile"] == "afirst"
    assert status["modes"] == ["normal", "grid"]
    assert status["config_errors"] == []
    assert status["gamepad"]["connected"] is False
    assert status["tick_hz"] == 125


def test_joy_and_mode_endpoints(api_client):
    assert api_client.post("/api/joy", json={"enabled": False}).json() == {"joy_enabled": False}
    assert api_client.get("/api/status").json()["joy_enabled"] is False
    assert api_client.post("/api/joy/toggle").json() == {"joy_enabled": True}
    assert api_client.post("/api/mode", json={"name": "grid"}).json() == {"mode": "grid"}
    assert api_client.get("/api/status").json()["mode"] == "grid"
    response = api_client.post("/api/mode", json={"name": "nope"})
    assert response.status_code == 400
    assert "nope" in response.json()["detail"]


def test_actions_and_commands(api_client):
    actions = api_client.get("/api/actions").json()
    assert actions["profile"] == "afirst"
    assert actions["errors"] == []
    assert any(action["name"] == "cursor_move" and action["trigger"] == "analog" for action in actions["actions"])
    commands = api_client.get("/api/commands").json()["commands"]
    names = {command["name"] for command in commands}
    assert {"click", "move", "scroll", "mode", "joy", "key"} <= names
    move = next(command for command in commands if command["name"] == "move")
    assert move["analog"] is True
    assert any(param["name"] == "speed" for param in move["params"])


def test_unbound_action_is_listed_without_errors(api_client, context):
    actions_file = context.config.data_dir / "afirst" / "actions" / "main.toml"
    actions_file.write_text(
        actions_file.read_text(encoding="utf-8")
        + """
[[action]]
name = "later"
mode = "normal"
button = ""
commands = ['log(message="plus tard")']
""",
        encoding="utf-8",
    )
    assert api_client.post("/api/profiles/reload").status_code == 200
    payload = api_client.get("/api/actions").json()
    assert payload["errors"] == []
    later = next(item for item in payload["actions"] if item["name"] == "later")
    assert later["button"] == ""
    assert later["trigger"] == "press"
    assert later["errors"] == []


def test_profile_crud_via_api(api_client, context):
    created = api_client.post(
        "/api/profiles",
        json={"name": "apitest", "from_profile": "afirst", "activate": True},
    )
    assert created.status_code == 200
    assert created.json()["activated"] is True
    assert context.controller.status()["profile"] == "apitest"

    listing = api_client.get("/api/profiles").json()
    assert listing["active"] == "apitest"
    assert {item["name"] for item in listing["profiles"]} == {"afirst", "apitest"}

    # The active profile cannot be deleted.
    assert api_client.delete("/api/profiles/apitest").status_code == 400
    assert api_client.post("/api/profiles/afirst/activate").status_code == 200
    assert api_client.delete("/api/profiles/apitest").status_code == 200

    assert api_client.post("/api/profiles", json={"name": "bad name"}).status_code == 400
    assert api_client.post("/api/profiles", json={"name": "afirst"}).status_code == 400


def test_settings_partial_update_keeps_active_profile(api_client, context):
    api_client.post("/api/profiles", json={"name": "settings-probe", "activate": True})
    response = api_client.put("/api/settings", json={"app": {"joy_on_start": False}})
    assert response.status_code == 200
    settings = response.json()["settings"]
    assert settings["app"]["profile"] == "settings-probe"
    assert settings["app"]["joy_on_start"] is False

    raw = tomllib.loads((context.config.data_dir / "settings.toml").read_text(encoding="utf-8"))
    assert raw["app"]["profile"] == "settings-probe"
    assert raw["ui"]["theme"] == "dark"

    response = api_client.put("/api/settings", json={"ui": {"theme": "light", "font_size": 18}})
    assert response.status_code == 200
    assert response.json()["settings"]["ui"] == {"theme": "light", "font_size": 18}
    assert api_client.put("/api/settings", json={"ui": {"font_size": 99}}).status_code == 422


def test_settings_cursor_x_ratio_is_applied_live(api_client, context):
    response = api_client.put("/api/settings", json={"cursor": {"x_ratio": 1.5}})
    assert response.status_code == 200
    assert response.json()["settings"]["cursor"] == {"speed": 1.0, "x_ratio": 1.5}
    assert context.controller._executor._cursor_x_ratio == 1.5

    raw = tomllib.loads((context.config.data_dir / "settings.toml").read_text(encoding="utf-8"))
    assert raw["cursor"]["x_ratio"] == 1.5

    assert api_client.put("/api/settings", json={"cursor": {"x_ratio": 9.0}}).status_code == 422
    assert context.controller._executor._cursor_x_ratio == 1.5


def test_logs_and_stats(api_client):
    api_client.post("/api/joy", json={"enabled": False})
    api_client.post("/api/joy", json={"enabled": True})
    events = api_client.get("/api/logs?limit=50").json()["events"]
    assert events
    assert any(event["category"] == "joy" for event in events)
    assert set(events[0]) >= {"created_at", "level", "category", "message"}
    filtered = api_client.get("/api/logs?level=error").json()["events"]
    assert all(event["level"] == "error" for event in filtered)
    assert "top_actions" in api_client.get("/api/stats").json()


def test_gamepad_snapshot_shape(api_client):
    snapshot = api_client.get("/api/gamepad").json()
    assert set(snapshot) >= {"connected", "name", "buttons", "axes", "hat", "mapping"}
    assert snapshot["connected"] is False
    assert "buttons" in snapshot["mapping"]


def test_profile_detail(api_client):
    detail = api_client.get("/api/profile").json()
    assert detail["name"] == "afirst"
    assert "buttons" in detail["mapping"]
    assert detail["errors"] == []


def test_settings_get_returns_paths(api_client):
    payload = api_client.get("/api/settings").json()
    assert payload["settings"]["ui"]["font_size"] == 15
    assert payload["paths"]["data_dir"]
    assert payload["paths"]["settings_file"].endswith("settings.toml")


def test_unknown_route_is_not_json_error(api_client):
    response = api_client.get("/api/does-not-exist")
    assert response.status_code in {404, 405}


def test_macros_endpoint_lists_profile_macros(api_client):
    payload = api_client.get("/api/macros").json()
    assert payload["profile"] == "afirst"
    names = {macro["name"] for macro in payload["macros"]}
    assert {"capture", "copier", "coller", "afficher_bureau"} <= names
    capture = next(macro for macro in payload["macros"] if macro["name"] == "capture")
    assert capture["label"] == "Capture d'écran"
    assert capture["commands"] == ['key(keys="win+shift+s")']
    assert capture["errors"] == []


def test_app_refresh_reloads_active_profile(api_client):
    response = api_client.post("/api/app/refresh")
    assert response.status_code == 200
    assert response.json()["profile"] == "afirst"


def test_app_quit_and_restart_without_handler_are_unavailable(api_client):
    # build_context() registers no exit handler, so neither endpoint may kill
    # anything: they must fail loudly instead.
    assert api_client.post("/api/app/quit").status_code == 503
    assert api_client.post("/api/app/restart").status_code == 503


def test_overlay_state_and_selection_without_session(api_client):
    assert api_client.get("/api/overlay").json() == {"open": False, "profile": "", "macros": []}
    response = api_client.post("/api/overlay/select", json={"name": "capture"})
    assert response.status_code == 400
    assert "capture" in response.json()["detail"]
    assert api_client.post("/api/overlay/cancel").json() == {"cancelled": False}


def test_overlay_select_validates_payload(api_client):
    assert api_client.post("/api/overlay/select", json={"name": ""}).status_code == 422
    assert api_client.post("/api/overlay/select", json={}).status_code == 422
