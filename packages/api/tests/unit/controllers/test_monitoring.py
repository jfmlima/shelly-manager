from api.controllers.monitoring import (
    health_check,
)
from litestar.testing import create_test_client


class TestMonitoringController:

    def test_it_returns_health_check_successfully(self, monkeypatch):
        monkeypatch.setattr("api.controllers.monitoring.APP_VERSION", "9.9.9")

        with create_test_client(route_handlers=[health_check]) as client:
            response = client.get("/health")

            assert response.status_code == 200
            data = response.json()
            assert data["status"] == "healthy"
            assert data["version"] == "9.9.9"
            assert data["service"] == "shelly-manager-api"
            assert "timestamp" in data
