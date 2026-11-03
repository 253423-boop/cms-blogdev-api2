import httpx
import pytest

from app.api1 import Api1Client, validate_api1_base_url
from app.config import Settings, get_migration_database_url, get_settings
from app.vercel import VercelHttpAdapter


@pytest.mark.parametrize("url", [
    "https://api1.example.test",
    "http://127.0.0.1:8000",
    "http://localhost:8000",
    "http://[::1]:8000",
])
def test_api1_base_url_allows_https_and_local_loopback(url):
    assert validate_api1_base_url(url) == url.rstrip("/")


@pytest.mark.parametrize("url", ["http://api1.example.test", "http://10.0.0.10:8000", "ftp://api1.example.test"])
def test_api1_base_url_rejects_insecure_remote_destinations(url):
    with pytest.raises(ValueError, match="HTTPS"):
        Api1Client(url, "token")


def test_api1_base_url_validation_applies_with_injected_http_client():
    http_client = httpx.Client(base_url="https://api1.test")
    try:
        with pytest.raises(ValueError, match="HTTPS"):
            Api1Client("http://api1.example.test", "token", http_client)
    finally:
        http_client.close()


def test_vercel_client_does_not_trust_environment_proxies():
    adapter = VercelHttpAdapter("https://vercel.test", "token", "project", "https://site.example")
    try:
        assert adapter._client._trust_env is False
    finally:
        adapter._client.close()


def test_migration_database_url_uses_application_settings(monkeypatch):
    monkeypatch.setenv("API2_DATABASE_URL", "sqlite:///migration-test.db")
    get_settings.cache_clear()
    try:
        assert get_migration_database_url() == "sqlite:///migration-test.db"
    finally:
        get_settings.cache_clear()
