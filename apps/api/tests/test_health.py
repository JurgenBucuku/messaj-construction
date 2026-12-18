from fastapi.testclient import TestClient

from app.core.i18n import negotiate_locale, t


def test_health(client: TestClient) -> None:
    res = client.get("/health")
    assert res.status_code == 200
    assert res.json()["status"] == "ok"
    assert res.headers["x-request-id"]


def test_openapi_is_published(client: TestClient) -> None:
    spec = client.get("/api/v1/openapi.json").json()
    assert "/api/v1/reservations" in spec["paths"]
    assert "/api/v1/auth/login" in spec["paths"]


def test_locale_negotiation() -> None:
    assert negotiate_locale(None) == "sq"
    assert negotiate_locale("en-GB,en;q=0.9") == "en"
    assert negotiate_locale("de-DE") == "sq"
    assert t("unit.not_available", "en").startswith("The unit")


def test_unauthenticated_error_is_localized(client: TestClient) -> None:
    sq = client.get("/api/v1/auth/me", headers={"Accept-Language": "sq"})
    en = client.get("/api/v1/auth/me", headers={"Accept-Language": "en"})
    assert sq.status_code == en.status_code == 401
    assert sq.json() == {"code": "auth.not_authenticated", "message": "Nuk jeni i identifikuar."}
    assert en.json()["message"] == "Not authenticated."
