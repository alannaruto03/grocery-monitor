from fastapi.testclient import TestClient

from grocery_monitor.app import create_app


def build_client(sample_config_dict, tmp_path):
    sample_config_dict["database"]["path"] = str(tmp_path / "api.db")
    from grocery_monitor.models import AppConfig

    config = AppConfig.model_validate(sample_config_dict)
    app = create_app(config)
    return TestClient(app), app


def test_health_endpoint(sample_config_dict, tmp_path):
    client, _ = build_client(sample_config_dict, tmp_path)
    with client:
        r = client.get("/api/health")
    assert r.status_code == 200
    body = r.json()
    assert body["status"] == "ok"
    assert body["slots"] == 2


def test_slots_endpoint_returns_live_data(sample_config_dict, tmp_path):
    client, app = build_client(sample_config_dict, tmp_path)
    # Drive one poll synchronously so there is live data.
    with client:
        app.state.poller.poll_once()
        r = client.get("/api/slots")
    assert r.status_code == 200
    slots = {s["id"]: s for s in r.json()}
    assert set(slots) == {"coffee", "rice"}
    assert slots["coffee"]["percent"] is not None


def test_history_endpoint(sample_config_dict, tmp_path):
    client, app = build_client(sample_config_dict, tmp_path)
    with client:
        app.state.poller.poll_once()
        r = client.get("/api/slots/coffee/history?hours=1")
    assert r.status_code == 200
    points = r.json()
    assert len(points) >= 1
    assert "percent" in points[0]


def test_history_unknown_slot_404(sample_config_dict, tmp_path):
    client, _ = build_client(sample_config_dict, tmp_path)
    with client:
        r = client.get("/api/slots/nope/history")
    assert r.status_code == 404
