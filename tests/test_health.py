from sqlalchemy.exc import OperationalError


def test_health_reports_database_reachable(client):
    response = client.get("/health")

    assert response.status_code == 200
    assert response.json() == {"status": "healthy", "database": "reachable"}


def test_health_returns_service_unavailable_when_database_is_unreachable(
    client, monkeypatch
):
    def raise_database_error() -> None:
        raise OperationalError("SELECT 1", {}, Exception("database unavailable"))

    monkeypatch.setattr("main.check_database_connection", raise_database_error)

    response = client.get("/health")

    assert response.status_code == 503
    assert response.json() == {
        "detail": {"status": "unhealthy", "database": "unreachable"}
    }
